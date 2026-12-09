"""Offline evidence primitive for the signed two-artifact format in ADR-0029.

The caller supplies a pinned bundle-directory FD, a separately trusted signer
policy and two private scratch file descriptors. No devices or boot state are
opened, selected or changed by this module.
"""

from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
import re
import stat
import threading

from scripts.distribution.blossom_lifecycle import (
    ARCH, HEX64, MAX_METADATA_BYTES, MAX_SIGNATURE_BYTES, PRODUCT, SCHEMA, SLOTS,
    LifecycleError, canonical, load_closed_bytes, verify_update_signature,
)

CHUNK_BYTES = 1024 * 1024
ROOT_MAX_BYTES = 24 * 1024**3
UKI_MAX_BYTES = 1024**3
FIELDS = {"format", "product", "architecture", "channel", "version", "minimum_schema",
          "target_slot", "sequence", "expires", "root", "uki"}
VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z._+-]{0,63}")


@dataclass(frozen=True)
class Artifact:
    length: int
    digest: str


@dataclass(frozen=True)
class SignedSlotManifest:
    raw: bytes
    target_slot: str
    sequence: int
    expires: int
    root: Artifact
    uki: Artifact


def _artifact(value: object, maximum: int) -> Artifact:
    if not isinstance(value, dict) or set(value) != {"bytes", "sha256"}:
        raise LifecycleError("invalid artifact fields")
    length, digest = value["bytes"], value["sha256"]
    if (type(length) is not int or not 0 < length <= maximum or
            not isinstance(digest, str) or not HEX64.fullmatch(digest)):
        raise LifecycleError("invalid artifact length or digest")
    return Artifact(length, digest)


def _check_state(target: str, sequence: int, expires: int, active: str, current_sequence: int, now: int) -> None:
    if (active not in ("a", "b") or type(current_sequence) is not int or
            current_sequence < 0 or type(now) is not int or now < 0):
        raise LifecycleError("unknown current installation state")
    if active == target or current_sequence >= sequence or now >= expires:
        raise LifecycleError("active target, stale sequence or expired update")


def _manifest(raw: bytes, active: str, current_sequence: int, now: int) -> SignedSlotManifest:
    value = load_closed_bytes(raw, FIELDS)
    # Exact canonical equality rejects duplicate keys, reordering and aliases.
    if canonical(value) != raw:
        raise LifecycleError("noncanonical update metadata")
    if (value["product"] != PRODUCT or value["architecture"] != ARCH or
            value["format"] != "dual-root-uki-v1" or value["channel"] != "evidence" or
            type(value["minimum_schema"]) is not int or value["minimum_schema"] != SCHEMA):
        raise LifecycleError("unsupported update identity or format")
    if (not isinstance(value["version"], str) or not VERSION.fullmatch(value["version"]) or
            not isinstance(value["target_slot"], str) or value["target_slot"] not in SLOTS or
            any(type(value[k]) is not int or not 0 < value[k] < 2**63 for k in ("sequence", "expires"))):
        raise LifecycleError("invalid version, sequence, expiry or slot")
    _check_state(value["target_slot"], value["sequence"], value["expires"], active, current_sequence, now)
    return SignedSlotManifest(raw, value["target_slot"], value["sequence"], value["expires"],
                              _artifact(value["root"], ROOT_MAX_BYTES), _artifact(value["uki"], UKI_MAX_BYTES))


def _open(bundle_fd: int, name: str, maximum: int, resources: ExitStack) -> tuple[int, int]:
    # All names passed here are fixed single components from prepare_update.
    try:
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=bundle_fd)
    except OSError as error:
        raise LifecycleError("cannot open " + name) from error
    resources.callback(os.close, fd)
    metadata = os.fstat(fd)
    if not stat.S_ISREG(metadata.st_mode) or not 0 < metadata.st_size <= maximum:
        raise LifecycleError("invalid " + name)
    return fd, metadata.st_size


def _bounded_metadata(bundle_fd: int, name: str, maximum: int) -> bytes:
    with ExitStack() as resources:
        fd, size = _open(bundle_fd, name, maximum, resources)
        with os.fdopen(fd, "rb", closefd=False) as source:
            data = source.read(size + 1)
        if len(data) != size:
            raise LifecycleError("changed " + name)
        return data


def _stream(source: int, spec: Artifact, destination: int | None = None) -> None:
    digest = hashlib.sha256()
    offset = 0
    while offset < spec.length:
        chunk = os.pread(source, min(CHUNK_BYTES, spec.length - offset), offset)
        if not chunk:
            raise LifecycleError("short update artifact")
        digest.update(chunk)
        if destination is not None:
            rest = memoryview(chunk)
            while rest:
                count = os.pwrite(destination, rest, offset + len(chunk) - len(rest))
                if count <= 0:
                    raise LifecycleError("short scratch write")
                rest = rest[count:]
        offset += len(chunk)
    if os.pread(source, 1, offset) or digest.hexdigest() != spec.digest:
        raise LifecycleError("update artifact length or digest mismatch")


def _scratch_identity(fd: int) -> tuple[int, int]:
    metadata = os.fstat(fd)
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid() or
            metadata.st_mode & 0o077 or metadata.st_nlink != 0 or metadata.st_size != 0 or
            flags & os.O_ACCMODE != os.O_RDWR or flags & os.O_APPEND):
        raise LifecycleError("staging requires an empty, private, unlinked read-write scratch file")
    return metadata.st_dev, metadata.st_ino


class PreparedSlotUpdate:
    def __init__(self, manifest: SignedSlotManifest, root_fd: int, uki_fd: int, resources: ExitStack):
        self._manifest = manifest
        self._root = root_fd
        self._uki = uki_fd
        self._resources = resources
        self._spent = False
        self._lock = threading.Lock()

    @property
    def manifest(self) -> SignedSlotManifest:
        return self._manifest

    def close(self) -> None:
        with self._lock:
            self._spent = True
            self._resources.close()

    def stage_to_scratch(self, root_output: int, uki_output: int, *, active: str,
                         current_sequence: int, now: int) -> None:
        """Consume this preparation and fill caller-owned anonymous regular files.

        The caller owns both outputs exclusively. A failure makes both outputs
        unusable. This API never publishes either output.
        """
        with self._lock:
            if self._spent:
                raise LifecycleError("update preparation already consumed")
            self._spent = True
            with self._resources:
                m = self._manifest
                _check_state(m.target_slot, m.sequence, m.expires, active, current_sequence, now)
                if _scratch_identity(root_output) == _scratch_identity(uki_output):
                    raise LifecycleError("root and UKI outputs must be distinct")
                try:
                    for source, output, spec in ((self._root, root_output, m.root), (self._uki, uki_output, m.uki)):
                        _stream(source, spec, output)
                        os.fsync(output)
                        _stream(output, spec)
                except BaseException:
                    # Both outputs were validated as empty, unlinked scratch
                    # files. They cannot be selected for boot or opened by path.
                    try:
                        os.ftruncate(root_output, 0)
                    finally:
                        os.ftruncate(uki_output, 0)
                    raise


@contextmanager
def prepare_update(bundle_fd: int, allowed_signers: Path, *, active: str, current_sequence: int, now: int):
    """Hold, authenticate and stream-check both sources before yielding."""
    with ExitStack() as resources:
        if not stat.S_ISDIR(os.fstat(bundle_fd).st_mode):
            raise LifecycleError("bundle descriptor must refer to a directory")
        raw = _bounded_metadata(bundle_fd, "update.json", MAX_METADATA_BYTES)
        signature = _bounded_metadata(bundle_fd, "update.json.sig", MAX_SIGNATURE_BYTES)
        verify_update_signature(raw, signature, allowed_signers)
        manifest = _manifest(raw, active, current_sequence, now)
        root, root_size = _open(bundle_fd, "root.img", ROOT_MAX_BYTES, resources)
        uki, uki_size = _open(bundle_fd, "slot.efi", UKI_MAX_BYTES, resources)
        if root_size != manifest.root.length or uki_size != manifest.uki.length:
            raise LifecycleError("signed lengths mismatch")
        if os.path.samestat(os.fstat(root), os.fstat(uki)):
            raise LifecycleError("root and UKI must have distinct sources")
        _stream(root, manifest.root)
        _stream(uki, manifest.uki)
        prepared = PreparedSlotUpdate(manifest, root, uki, resources.pop_all())
        try:
            yield prepared
        finally:
            prepared.close()
