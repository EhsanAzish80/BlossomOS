"""Closed, unprivileged package-install intent and preview contract.

The native PackageKit daemon owns authorization and installation. This contract
is not a Blossom workspace approval token and does not grant root authority.
"""
from dataclasses import dataclass
import hashlib
import json
import re
import time

OFFICIAL_REPOSITORIES = frozenset({'core', 'extra', 'multilib'})
MAX_PACKAGES = 64
MAX_QUERY = 96
MAX_DOWNLOAD = 2 * 1024**3
MAX_INSTALLED = 8 * 1024**3
PREVIEW_SECONDS = 60
NAME = re.compile(r'[a-z0-9][a-z0-9@+_.-]{0,63}', re.ASCII)

class Refused(ValueError):
    pass

def package_name(text):
    if not isinstance(text, str) or len(text) > MAX_QUERY:
        raise Refused('Enter one package name, such as chromium.')
    value = text.strip()
    if value.lower() == "install":
        raise Refused("Enter the app package name after install.")
    if value.lower().startswith('install '):
        value = value[8:].strip()
    if not NAME.fullmatch(value):
        raise Refused('Use one exact package name. Commands, options, files and URLs are not accepted.')
    return value

@dataclass(frozen=True, order=True)
class Package:
    name: str
    version: str
    architecture: str
    repository: str

    @classmethod
    def parse(cls, package_id, architecture):
        if not isinstance(package_id, str) or len(package_id) > 512:
            raise Refused('Invalid package identifier.')
        fields = package_id.split(';')
        if len(fields) != 4:
            raise Refused('Invalid package identifier.')
        name, version, arch, repo = fields
        if not NAME.fullmatch(name) or not version or len(version) > 128 or any(ord(c) < 33 or ord(c) > 126 for c in version):
            raise Refused('Invalid package metadata.')
        if arch not in {architecture, 'any'} or repo not in OFFICIAL_REPOSITORIES:
            raise Refused('Only matching-architecture packages from core, extra or multilib are supported.')
        return cls(name, version, arch, repo)

    @property
    def id(self):
        return ';'.join((self.name, self.version, self.architecture, self.repository))

@dataclass(frozen=True)
class Plan:
    requested: str
    packages: tuple
    download_bytes: int
    installed_bytes: int
    created: float

    @classmethod
    def create(cls, requested, packages, download, installed, now=None):
        requested = package_name(requested)
        packages = tuple(sorted(packages))
        if not packages or len(packages) > MAX_PACKAGES:
            raise Refused('The install is empty or too large. At most 64 packages are supported.')
        names = [p.name for p in packages]
        if len(set(names)) != len(names) or requested not in names:
            raise Refused('The package plan is ambiguous or missing the requested app.')
        if type(download) is not int or type(installed) is not int or not 0 <= download <= MAX_DOWNLOAD or not 0 <= installed <= MAX_INSTALLED:
            raise Refused('This install exceeds the size limit or has invalid size metadata.')
        return cls(requested, packages, download, installed, time.monotonic() if now is None else now)

    @property
    def digest(self):
        data = {'schema': 1, 'requested': self.requested, 'packages': [p.id for p in self.packages],
                'download_bytes': self.download_bytes, 'installed_bytes': self.installed_bytes}
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

    def require_current(self, replacement, now=None):
        now = time.monotonic() if now is None else now
        if now < self.created or now - self.created > PREVIEW_SECONDS:
            raise Refused('This preview expired. Review a fresh plan before installing.')
        if self.digest != replacement.digest:
            raise Refused('The package plan changed. Review a fresh plan before installing.')
