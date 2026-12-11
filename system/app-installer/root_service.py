#!/usr/bin/python3
"""Closed root package service. The local model never connects to this API."""
import hashlib
import json
import os
import pwd
import select
import stat
import subprocess
import threading
import tempfile
import time
from pathlib import Path
from gi.repository import Gio, GLib
from bound_install import Coordinator, Refusal

def resolve_owner_uid():
    try:
        uid = pwd.getpwnam('blossom').pw_uid
    except KeyError as error:
        raise SystemExit('required blossom account is missing') from error
    if uid <= 0:
        raise SystemExit('blossom account must be unprivileged')
    return uid

# Resolve once, before claiming the service name or accepting any request.
OWNER_UID = resolve_owner_uid()

BUS = 'org.blossomos.AppInstall1'
PATH = '/org/blossomos/AppInstall1'
ACTION = 'org.blossomos.app-install.install'
XML = '''<node><interface name="org.blossomos.AppInstall1">
<method name="PrepareRemove1"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
<method name="PrepareInstall1"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
<method name="CommitInstall1"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
<method name="AbortInstall1"><arg type="s" direction="in"/></method>
<method name="ReadInstallState1"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
</interface></node>'''

class Engine:
    def __init__(self, name, operation="install"):
        self.diagnostic = tempfile.TemporaryFile()
        self.child = subprocess.Popen(['/usr/lib/blossom-os/blossom-alpm-engine', *(['--remove'] if operation == 'remove' else []), name], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=self.diagnostic, env={'PATH':'/usr/bin','HOME':'/root','LANG':'C.UTF-8'}, start_new_session=True)
        self.committed = False

    def line(self, seconds):
        # Read raw pipe bytes rather than buffered readline after select.
        deadline = time.monotonic() + seconds
        result = bytearray()
        while len(result) <= 65536:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.child.stdout], [], [], remaining)[0]:
                raise Refusal('worker_timeout')
            block = os.read(self.child.stdout.fileno(), 1)
            if not block:
                raise Refusal('worker_disconnected')
            if block == b'\n':
                return json.loads(result)
            result.extend(block)
        raise Refusal('worker_output_too_large')

    def prepared(self):
        return self.line(25)

    def commit(self, digest):
        self.committed = True
        self.child.stdin.write(('COMMIT ' + digest + '\n').encode())
        self.child.stdin.flush()
        result = self.line(900)
        if result.get('status') != 'verified':
            self.diagnostic.seek(0)
            data = self.diagnostic.read(16384)
            # Administrator-only native diagnostics, not model output or PAM
            # transcripts. Never returned to the frontend or model.
            try:
                fd = os.open('/var/lib/blossom-app-installer/last-native-error.log', os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
                try:
                    os.fchmod(fd, 0o600)
                    os.write(fd, data)
                finally:
                    os.close(fd)
            except OSError:
                pass
        return result

    def abort(self):
        if not self.committed:
            self.close()

    def close(self):
        if self.child.stdin and not self.child.stdin.closed:
            self.child.stdin.close()
        try:
            self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            if not self.committed:
                self.child.terminate()
                self.child.wait(timeout=5)
            # Never kill an authorized package commit merely because a client
            # disconnected. An unfinished commit is reported indeterminate.

class Audit:
    def __init__(self):
        self.lock = threading.Lock()

    def __call__(self, event, record, started):
        with self.lock:
            fd = os.open('/var/lib/blossom-app-installer/audit.jsonl', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o077 or st.st_nlink != 1:
                    raise Refusal('audit_unavailable')
                previous = '0' * 64
                if st.st_size:
                    os.lseek(fd, max(0, st.st_size - 65536), os.SEEK_SET)
                    previous_record = json.loads(os.read(fd, 65536).splitlines()[-1])
                    previous = previous_record.pop('entry_sha256')
                    if hashlib.sha256(json.dumps(previous_record, sort_keys=True, separators=(',', ':')).encode()).hexdigest() != previous:
                        raise Refusal('audit_invalid')
                entry = {'schema': 1, 'time_ms': int(time.time() * 1000), 'event': event,
                         'uid': record.uid, 'session': record.session, 'id': record.identity, 'plan_sha256': record.digest,
                         'operation': record.plan.get('operation','install'), 'requested': record.plan['requested'], 'packages': record.plan['packages'],
                         'started': started, 'previous_sha256': previous}
                canonical = json.dumps(entry, sort_keys=True, separators=(',', ':')).encode()
                entry['entry_sha256'] = hashlib.sha256(canonical).hexdigest()
                data = json.dumps(entry, sort_keys=True, separators=(',', ':')).encode() + b'\n'
                if len(data) > 60000:
                    raise Refusal('audit_unavailable')
                os.lseek(fd, 0, os.SEEK_END)
                position = 0
                while position < len(data):
                    written = os.write(fd, data[position:])
                    if written <= 0:
                        raise Refusal('audit_unavailable')
                    position += written
                os.fsync(fd)
            finally:
                os.close(fd)

class Service:
    def __init__(self, connection):
        self.connection = connection
        self.workers = threading.BoundedSemaphore(2)
        self.coordinator = Coordinator(Engine, self.session_live, self.peer_live, Audit(), on_abort=self.cancel_authorization)
        self.registration = connection.register_object(PATH, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], self.method, None, None)
        connection.signal_subscribe('org.freedesktop.DBus', 'org.freedesktop.DBus', 'NameOwnerChanged', '/org/freedesktop/DBus', None, Gio.DBusSignalFlags.NONE, self.owner_changed)
        GLib.timeout_add_seconds(1, self.expire)

    def call(self, destination, path, interface, method, parameters, signature):
        return self.connection.call_sync(destination, path, interface, method, parameters,
            GLib.VariantType.new(signature), Gio.DBusCallFlags.NONE, 2000, None).unpack()

    def uid(self, peer):
        return self.call('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                         'GetConnectionUnixUser', GLib.Variant('(s)', (peer,)), '(u)')[0]

    def peer_live(self, peer, uid):
        try:
            return self.uid(peer) == uid
        except Exception:
            return False

    def session_live(self, uid):
        try:
            sessions = self.call('org.freedesktop.login1', '/org/freedesktop/login1', 'org.freedesktop.login1.Manager', 'ListSessions', None, '(a(susso))')[0]
            ready = Path('/run/blossom-gnome-approval/unlocked').lstat()
            if not stat.S_ISREG(ready.st_mode) or ready.st_uid != 0 or ready.st_mode & 0o022:
                return None
            active = []
            for identity, owner, _name, _seat, path in sessions:
                if owner != uid:
                    continue
                props = self.call('org.freedesktop.login1', path, 'org.freedesktop.DBus.Properties', 'GetAll', GLib.Variant('(s)', ('org.freedesktop.login1.Session',)), '(a{sv})')[0]
                if _seat and props.get('Class') == 'user' and props.get('State') == 'active' and props.get('Type') == 'wayland' and props.get('Active') and not props.get('Remote'):
                    active.append((identity, not props.get('LockedHint', True)))
            return active[0][0] if len(active) == 1 and active[0][1] else None
        except Exception:
            return False

    def cancel_authorization(self, record):
        self.connection.call('org.freedesktop.PolicyKit1', '/org/freedesktop/PolicyKit1/Authority',
            'org.freedesktop.PolicyKit1.Authority', 'CancelCheckAuthorization',
            GLib.Variant('(s)', (record.identity,)), GLib.VariantType.new('()'),
            Gio.DBusCallFlags.NONE, 2000, None, None, None)

    def expire(self):
        self.coordinator.expire()
        return GLib.SOURCE_CONTINUE

    def owner_changed(self, _c, _sender, _path, _interface, _signal, parameters):
        name, old, new = parameters.unpack()
        if old and not new:
            self.coordinator.disconnected(name)

    def reply(self, invocation, result=None, error=None):
        if error:
            reason = str(error) if isinstance(error, Refusal) else 'service_unavailable'
            # Only content-free application codes leave the service.
            if len(reason) > 64 or not all(c.islower() or c == '_' for c in reason):
                reason = 'request_refused'
            invocation.return_dbus_error(BUS + '.Error.Refused', reason)
        else:
            invocation.return_value(GLib.Variant('(s)', (json.dumps(result, sort_keys=True, separators=(',', ':')),)))
        return GLib.SOURCE_REMOVE

    def work(self, invocation, action):
        if not self.workers.acquire(blocking=False):
            self.reply(invocation, error=Refusal('service_busy'))
            return
        def run():
            try:
                result = action()
                GLib.idle_add(self.reply, invocation, result, None)
            except Exception as error:
                GLib.idle_add(self.reply, invocation, None, error)
            finally:
                self.workers.release()
        threading.Thread(target=run, daemon=True).start()

    def method(self, _connection, sender, _path, _interface, name, parameters, invocation):
        try:
            if self.uid(sender) != OWNER_UID:
                raise Refusal('caller_not_allowed')
            args = parameters.unpack()
            if name in {'PrepareInstall1','PrepareRemove1'}:
                if len(args[0]) > 64:
                    raise Refusal('invalid_package_name')
                self.work(invocation, lambda: self.coordinator.prepare(sender, OWNER_UID, args[0], 'remove' if name == 'PrepareRemove1' else 'install'))
            elif name == 'CommitInstall1':
                if len(args[0]) != 32 or len(args[1]) != 64:
                    raise Refusal('invalid_binding')
                record = self.coordinator.authorize(sender, args[0], args[1])
                details = {'polkit.message': GLib.Variant('s', ('Remove ' + record.plan['requested'] + '? This removes its installed application files.' if record.plan.get('operation') == 'remove' else 'Install ' + record.plan['requested'] + ' and its reviewed dependencies?')),
                           'blossom.plan-sha256': GLib.Variant('s', record.digest)}
                subject = ('system-bus-name', {'name': GLib.Variant('s', sender)})
                self.connection.call('org.freedesktop.PolicyKit1', '/org/freedesktop/PolicyKit1/Authority', 'org.freedesktop.PolicyKit1.Authority',
                    'CheckAuthorization', GLib.Variant('((sa{sv})sa{ss}us)', (subject, ACTION, {k: v.unpack() for k, v in details.items()}, 1, record.identity)),
                    GLib.VariantType.new('((bba{ss}))'), Gio.DBusCallFlags.NONE, 120000, None,
                    self.authenticated, (invocation, record))
            elif name == 'AbortInstall1':
                self.coordinator.abort(sender, args[0]); invocation.return_value(GLib.Variant('()', ()))
            elif name == 'ReadInstallState1':
                if len(args[0]) != 32:
                    raise Refusal('invalid_binding')
                result = self.coordinator.last.get((sender, args[0]), {'status':'unknown'})
                self.reply(invocation, result)
            else:
                raise Refusal('unknown_method')
        except Exception as error:
            self.reply(invocation, error=error)

    def authenticated(self, connection, result, pair):
        invocation, record = pair
        try:
            allowed, _challenge, _details = connection.call_finish(result).unpack()[0]
        except Exception:
            allowed = False
        self.work(invocation, lambda: self.coordinator.finish_authorization(record, allowed))

if __name__ == '__main__':
    if os.geteuid() != 0:
        raise SystemExit('root service only')
    loop = GLib.MainLoop()
    services = []
    def acquired(connection, _name):
        services.append(Service(connection))
    owner = Gio.bus_own_name(Gio.BusType.SYSTEM, BUS, Gio.BusNameOwnerFlags.NONE, acquired, None, lambda *_: loop.quit())
    loop.run()
    Gio.bus_unown_name(owner)
