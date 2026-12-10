#!/usr/bin/env python3
"""Apply reversible launcher masks as the desktop user, never as root."""
import argparse,json,os,re,shutil,uuid
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--list-file',type=Path,required=True);a=p.parse_args()
if os.getuid()==0:raise SystemExit('Run as the desktop user, not root')
ids=a.list_file.read_text().splitlines()
if not all(re.fullmatch(r'[A-Za-z0-9_.-]+\.desktop',n) and not n.startswith('.') for n in ids):raise SystemExit('Invalid desktop ID')
folder=Path.home()/'.local/share/applications';folder.mkdir(parents=True,exist_ok=True)
backup=Path.home()/'.local/state/blossom-gnome-desktop'/uuid.uuid4().hex;backup.mkdir(parents=True,mode=0o700)
manifest=[]
for name in ids:
 target=folder/name;exists=os.path.lexists(target)
 if exists:shutil.copy2(target,backup/name,follow_symlinks=False)
 temp=folder/('.blossom-'+uuid.uuid4().hex)
 temp.write_text('[Desktop Entry]\nType=Application\nName=Legacy desktop utility\nHidden=true\n');temp.chmod(0o644);temp.replace(target)
 manifest.append(dict(id=name,previously_present=exists))
(backup/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(dict(masked=len(ids),backup=str(backup))))
