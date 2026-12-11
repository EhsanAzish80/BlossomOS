"""Unprivileged client for root-held, one-use package transactions."""
from dataclasses import dataclass
import json
import time
from gi.repository import Gio, GLib
from install_plan import Package, Refused, package_name

BUS = 'org.blossomos.AppInstall1'
PATH = '/org/blossomos/AppInstall1'
MESSAGES = {
    'package_not_found': 'No official package matched that exact name.',
    'protected_package': 'This is a protected system component. Blossom will not remove it.',
    'not_desktop_app': 'App removal supports desktop applications only, not system libraries or command-line packages.',
    'required_by_other_packages': 'Another installed package needs this app. Nothing was removed.',
    'not_installed': 'This app is not installed.',
    'already_installed': 'This app is already installed.',
    'package_manager_busy': 'The package manager is busy. Close the other preview or try again shortly.',
    'upgrades_not_supported': 'This app needs changes to existing packages. Update the system separately first.',
    'removals_not_supported': 'This installation would remove existing packages. Blossom refused it.',
    'authorization_denied': 'Administrator authorization was not completed. Nothing was changed.',
    'expired_or_inactive': 'This approval expired or the desktop locked. Review a fresh request.',
    'desktop_not_active': 'Unlock your local desktop before reviewing an installation.',
    'rate_limited': 'Too many installation previews. Wait one minute and try again.',
    'repository_changed': 'The repository changed. Review a fresh installation preview.',
    'configuration_changed': 'The package configuration changed. Review a fresh preview.',
    'system_state_changed': 'Installed software changed. Review a fresh preview.',
    'download_sandbox_unavailable': 'The package download sandbox is unavailable. Nothing was installed.',
    'audit_unavailable': 'The installation journal is unavailable. Nothing was started.',
    'unknown_approval': 'This approval is no longer available. Review a fresh request.',
}

class BackendError(RuntimeError):
    def __init__(self, code, started=True):
        self.code = code
        self.started = started
        super().__init__(MESSAGES.get(code, 'Linux could not complete the reviewed installation.'))


def call(connection, method, args, signature, reply='(s)', cancellable=None, timeout=15000):
    try:
        result = connection.call_sync(BUS, PATH, BUS, method, GLib.Variant(signature, args),
            GLib.VariantType.new(reply), Gio.DBusCallFlags.NONE, timeout, cancellable).unpack()
        if not result:
            return None
        wire = result[0]
        if len(wire.encode()) > 65536:
            raise BackendError('invalid_response')
        return json.loads(wire)
    except GLib.Error as error:
        # Display only client-owned messages, never arbitrary provider text.
        code = error.message.rsplit(': ', 1)[-1]
        refused = Gio.DBusError.get_remote_error(error) == BUS + '.Error.Refused'
        bounded = isinstance(code, str) and 0 < len(code) <= 64 and all(c.islower() or c == '_' for c in code)
        raise BackendError(code if refused and bounded else 'service_unavailable', not refused) from None

@dataclass(frozen=True)
class Prepared:
    connection: object
    identity: str
    digest: str
    requested: str
    packages: tuple
    download_bytes: int
    installed_bytes: int
    deadline: float
    operation: str = "install"

    def require_current(self, other):
        if time.monotonic() >= self.deadline or self.digest != other.digest or self.identity != other.identity:
            raise Refused('This preview expired. Review a fresh installation before approving.')

    def abort(self):
        try:
            call(self.connection, 'AbortInstall1', (self.identity,), '(s)', reply='()', timeout=3000)
        except Exception:
            pass

class Backend:
    def __init__(self, cancellable=None, progress=None):
        self.connection = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.cancellable = cancellable

    def prepare(self, name, operation="install"):
        name = package_name(name)
        if operation not in {'install','remove'}: raise BackendError('invalid_operation')
        response = call(self.connection, 'PrepareRemove1' if operation == 'remove' else 'PrepareInstall1', (name,), '(s)', timeout=30000, cancellable=self.cancellable)
        plan = response['plan']
        if plan.get('operation','install') != operation or plan['requested'] != name or not 0 < response['expires_in_seconds'] <= 120:
            raise BackendError('invalid_response')
        packages = tuple(Package.parse(';'.join((p[k] if k != 'repository' or operation != 'remove' else 'extra') for k in ['name','version','architecture','repository']), __import__('os').uname().machine) for p in plan['packages'])
        if operation == 'remove':
            packages = tuple(Package(p.name,p.version,p.architecture,'installed') for p in packages)
        return Prepared(self.connection, response['id'], response['digest'], name, packages,
                        plan['download_bytes'], plan['installed_bytes'], time.monotonic() + response['expires_in_seconds'], operation)

    def install(self, approved):
        approved.require_current(approved)
        result = call(approved.connection, 'CommitInstall1', (approved.identity, approved.digest), '(ss)', timeout=1020000, cancellable=self.cancellable)
        if result.get('status') != 'verified' or result.get('digest') != approved.digest:
            raise BackendError(result.get('reason','verification_failed'), result.get('started', True))
        return result
