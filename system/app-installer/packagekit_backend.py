"""PackageKit adapter. No subprocess, shell, sudo, local archives or AUR."""
import os
import gi
gi.require_version('PackageKitGlib', '1.0')
from gi.repository import PackageKitGlib as Pk
from install_plan import Package, Plan, Refused


def flags(*values):
    return sum(1 << int(value) for value in values)


class BackendError(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__('The package manager could not complete this step. No success is assumed.')


class Backend:
    def __init__(self, cancellable=None, progress=None):
        self.client = Pk.Client()
        self.client.set_interactive(True)
        self.cancellable = cancellable
        self.progress = progress or (lambda *args: None)
        self.architecture = os.uname().machine

    def check(self, result):
        error = result.get_error_code()
        if error:
            # Keep provider detail strings out of both the UI and logs.
            raise BackendError(int(error.get_code()))
        return result

    def resolve(self, name):
        from install_plan import package_name
        name = package_name(name)
        result = self.check(self.client.resolve(0, [name], self.cancellable, self.progress, None))
        found = []
        for item in result.get_package_array():
            if item.get_name() != name:
                continue
            if item.get_info() == Pk.InfoEnum.INSTALLED:
                raise Refused('This app is already installed. Updates are not supported by this first installer.')
            if item.get_info() == Pk.InfoEnum.AVAILABLE:
                found.append(Package.parse(item.get_id(), self.architecture))
        if len(found) != 1:
            raise Refused('No single official package matched. Use its exact package name.')
        return found[0]

    def prepare(self, name):
        package = self.resolve(name)
        result = self.check(self.client.install_packages(
            flags(Pk.TransactionFlagEnum.SIMULATE, Pk.TransactionFlagEnum.ONLY_TRUSTED),
            [package.id], self.cancellable, self.progress, None))
        packages = []
        for item in result.get_package_array():
            if item.get_info() != Pk.InfoEnum.INSTALLING:
                raise Refused('This transaction would upgrade, remove or change existing packages. It is not supported yet.')
            packages.append(Package.parse(item.get_id(), self.architecture))
        if not packages:
            raise Refused('No installation is needed.')
        details = self.check(self.client.get_details([p.id for p in packages], self.cancellable, self.progress, None))
        sizes = {}
        for item in details.get_details_array():
            package_id = item.get_package_id()
            if package_id in sizes:
                raise Refused('Duplicate package size metadata.')
            sizes[package_id] = (item.get_property('download-size'), item.get_size())
        if set(sizes) != {p.id for p in packages}:
            raise Refused('Package size metadata is incomplete.')
        return Plan.create(package.name, packages, sum(v[0] for v in sizes.values()), sum(v[1] for v in sizes.values()))

    def install(self, approved):
        # Reject ordinary repo/installed-state changes before asking for privilege.
        # This is a revalidation tripwire, not an atomic binding inside PackageKit.
        approved.require_current(self.prepare(approved.requested))
        self.check(self.client.install_packages(
            flags(Pk.TransactionFlagEnum.ONLY_TRUSTED), [p.id for p in approved.packages],
            self.cancellable, self.progress, None))
        self.verify(approved)

    def verify(self, approved):
        result = self.check(self.client.resolve(flags(Pk.FilterEnum.INSTALLED),
            [p.name for p in approved.packages], self.cancellable, self.progress, None))
        actual = set()
        for item in result.get_package_array():
            if item.get_info() == Pk.InfoEnum.INSTALLED:
                fields = item.get_id().split(';')
                if len(fields) == 4:
                    actual.add(tuple(fields[:3]))
        expected = {(p.name, p.version, p.architecture) for p in approved.packages}
        if not expected.issubset(actual):
            raise Refused('The installed result could not be verified. Check the package manager before retrying.')
