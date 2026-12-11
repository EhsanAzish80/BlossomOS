#!/usr/bin/python3
"""Explicit GNOME local authentication policy; no passwords, user requests or network."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

BEGIN = '# BEGIN Blossom GNOME authentication policy (ADR-0044)'
END = '# END Blossom GNOME authentication policy'
OPTIONS = {'deny': 3, 'fail_interval': 60, 'unlock_time': 60}

def render_faillock(text):
    if text.count(BEGIN) != text.count(END) or text.count(BEGIN) > 1:
        raise ValueError('Malformed managed PAM policy block')
    text = re.sub(re.escape(BEGIN)+r'.*?'+re.escape(END)+r'\n?', '', text, flags=re.S)
    for line in text.splitlines():
        active = line.split('#',1)[0].strip()
        if re.match(r'^(deny|fail_interval|unlock_time)\s*=', active):
            raise ValueError('Administrator faillock policy already exists; review it explicitly')
    return text.rstrip()+'\n\n'+BEGIN+'\n'+''.join(f'{k} = {v}\n' for k,v in OPTIONS.items())+END+'\n'

def render_profile(text):
    lines = text.splitlines()
    if any(line.strip() == 'system-db:blossom' for line in lines):
        return text
    # Keep administrator databases and user settings in their existing priority order.
    if not lines:
        lines = ['user-db:user']
    return '\n'.join(lines+['system-db:blossom'])+'\n'

def stack_files(service, etc=Path("/etc/pam.d"), vendor=Path("/usr/lib/pam.d")):
    pending=[service];seen=set();result=[]
    while pending:
        name=pending.pop()
        if name in seen:continue
        if len(seen)>=32 or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",name):
            raise ValueError("Invalid or unbounded PAM include chain")
        seen.add(name)
        path=etc/name if (etc/name).exists() else vendor/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>65536:
            raise ValueError("Unsupported PAM service layout")
        result.append(path)
        for line in path.read_text().splitlines():
            words=line.split("#",1)[0].split()
            if len(words)>=3 and words[1] in {"include","substack"}:
                pending.append(words[2])
    return result

def validate_stack(paths):
    for path in paths:
        for line in path.read_text().splitlines():
            line = line.split('#',1)[0]
            if 'pam_faillock.so' in line and re.search(r'\b(deny|fail_interval|unlock_time|conf)\s*=',line):
                raise ValueError('PAM module arguments override the reviewed policy; administrator review required')

def snapshot(path):
    if not path.exists() and not path.is_symlink():
        return None
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode & 0o022 or st.st_nlink!=1 or st.st_size>65536:
            raise ValueError('Unsafe policy file')
        data=os.read(fd,65537)
        return (st,data)
    finally:os.close(fd)

def replace(path,before,text):
    # Parent directories are fixed root-owned /etc locations.
    for parent in [path.parent,*path.parent.parents]:
        if parent.is_symlink() or parent.stat().st_uid!=0 or parent.stat().st_mode & 0o022:
            raise ValueError('Unsafe policy directory')
    current=snapshot(path)
    if before is None:
        if current is not None:raise ValueError('Policy appeared during preparation')
    elif current is None or (current[0].st_dev,current[0].st_ino,current[0].st_mtime_ns,current[1]) != (before[0].st_dev,before[0].st_ino,before[0].st_mtime_ns,before[1]):
        raise ValueError('Policy changed during preparation')
    if before is not None and before[1]==text.encode():return
    fd,temp=tempfile.mkstemp(prefix='.blossom-policy-',dir=path.parent)
    try:
        os.fchmod(fd,stat.S_IMODE(before[0].st_mode) if before else 0o644)
        with os.fdopen(fd,'wb') as stream:
            stream.write(text.encode());stream.flush();os.fsync(stream.fileno())
        os.replace(temp,path)
        directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def main():
    if os.geteuid()!=0:
        raise SystemExit('System policy helper is root-only')
    os.umask(0o077)
    state=Path('/var/lib/blossom-gnome-lock-policy');state.mkdir(mode=0o700,exist_ok=True)
    lock=os.open('/run/blossom-gnome-lock-policy.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        st=os.fstat(lock)
        if st.st_uid!=0 or st.st_nlink!=1 or not stat.S_ISREG(st.st_mode):raise ValueError('Unsafe policy lock')
        fcntl.flock(lock,fcntl.LOCK_EX)
        stack=stack_files('gdm-password')+stack_files('polkit-1')
        for path in stack: snapshot(path)
        validate_stack(stack)
        config=Path('/etc/security/faillock.conf')
        profile=Path('/etc/dconf/profile/user')
        profile.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
        before=snapshot(config);old_profile=snapshot(profile)
        if before is None:raise ValueError('Missing PAM faillock configuration')
        config_text=render_faillock(before[1].decode())
        profile_text=render_profile(old_profile[1].decode() if old_profile else '')
        backup=state/'original-faillock.conf'
        if not backup.exists():
            fd=os.open(backup,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as stream:stream.write(before[1])
        replace(config,before,config_text)
        replace(profile,old_profile,profile_text)
        subprocess.run(['/usr/bin/dconf','update'],check=True)
        result={'policy':'ADR-0044','faillock':OPTIONS,'native_lock_default':True,
                'faillock_sha256':hashlib.sha256(config_text.encode()).hexdigest()}
        (state/'policy.json').write_text(json.dumps(result,sort_keys=True)+'\n')
        print('GNOME authentication policy: 3 failures/60 seconds, 60-second account lockout; native lock default enabled.',flush=True)
    finally:os.close(lock)

if __name__=='__main__':
    main()
