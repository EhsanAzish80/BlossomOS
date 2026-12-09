#!/usr/bin/env python3
"""Frozen Phase 11 installer backend for the first physical target only."""

from __future__ import annotations

from contextlib import ExitStack
import fcntl
import hashlib
import json
import os
import secrets
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from scripts.distribution import installation_identity as identity


TARGET = {
    "path": "/dev/sda",
    "model": "APPLE SSD SM0128F",
    "size_bytes": 121332826112,
    "transport": "sata",
    "purpose": "physical_install",
}
BLKGETSIZE64 = 0x80081272
ROOTFS = Path("/root/blossom-rootfs.tar.zst")
ROOTFS_DIGEST = Path("/root/blossom-rootfs.tar.zst.sha256")
ROOTFS_MANIFEST = Path("/root/blossom-rootfs.manifest.json")
MOUNT = Path("/mnt/blossom-install")
MOUNT_B = Path("/mnt/blossom-install-b")
STATE_DIRECTORIES = {
    "home": "home",
    "var/lib/blossom": "blossom",
    "var/log": "log",
    "etc/NetworkManager/system-connections": "networkmanager-connections",
    "var/lib/bluetooth": "bluetooth",
}
SLOT_SYNC_PATHS = (
    "etc/passwd",
    "etc/shadow",
    "etc/group",
    "etc/gshadow",
    "etc/hostname",
    "etc/machine-id",
    "etc/locale.conf",
    "etc/locale.gen",
    "etc/vconsole.conf",
    "etc/localtime",
    "usr/lib/locale/locale-archive",
)
ROOTFS_REQUIRED_PATHS = (
    "etc/machine-id",
    "etc/passwd",
    "etc/shadow",
    "etc/group",
    "etc/gshadow",
    "boot/vmlinuz-linux-lts",
    "boot/initramfs-linux-lts.img",
    "boot/intel-ucode.img",
    "usr/bin/locale-gen",
)
LSBLK_TARGET = (
    "lsblk",
    "--json",
    "--bytes",
    "--tree",
    "--output",
    "PATH,SIZE,MODEL,TRAN,RM,MOUNTPOINTS",
    TARGET["path"],
)


class BackendError(RuntimeError):
    """Raised when the frozen backend cannot prove its exact target."""


def validate_target(target: dict[str, Any], inventory: dict[str, Any]) -> None:
    expected = set(TARGET) | {"challenge"}
    if type(target) is not dict or set(target) != expected:
        raise BackendError("target schema drift")
    for field, value in TARGET.items():
        if target[field] != value:
            raise BackendError(f"frozen target mismatch: {field}")
    if type(target["challenge"]) is not str or len(target["challenge"]) != 32:
        raise BackendError("invalid challenge")
    if type(inventory) is not dict or set(inventory) != {"blockdevices"}:
        raise BackendError("inventory schema drift")
    devices = inventory["blockdevices"]
    if type(devices) is not list or len(devices) != 1:
        raise BackendError("exactly one inventory root is required")
    disk = devices[0]
    if not isinstance(disk, dict):
        raise BackendError("invalid inventory root")
    observed = {
        "path": disk.get("path"),
        "model": str(disk.get("model", "")).strip(),
        "size_bytes": disk.get("size"),
        "transport": disk.get("tran"),
        "removable": disk.get("rm"),
    }
    if observed != {
        "path": TARGET["path"],
        "model": TARGET["model"],
        "size_bytes": TARGET["size_bytes"],
        "transport": TARGET["transport"],
        "removable": False,
    }:
        raise BackendError("live block inventory does not match frozen target")
    children = disk.get("children", [])
    if type(children) is not list or any(type(child) is not dict for child in children):
        raise BackendError("invalid inventory children")
    nodes = [disk, *children]
    for node in nodes:
        points = node.get("mountpoints")
        if not isinstance(points, list) or any(point is not None for point in points):
            raise BackendError("target or target partition is mounted")


def _stable_disk_path(device: str) -> str:
    expected = os.path.realpath(device)
    by_id = Path("/dev/disk/by-id")
    try:
        candidates = sorted(by_id.iterdir())
    except OSError as error:
        raise BackendError("stable disk identity is unavailable") from error
    preferred = sorted(
        (entry for entry in candidates if os.path.realpath(entry) == expected),
        key=lambda entry: (not entry.name.startswith("wwn-"), entry.name),
    )
    if not preferred:
        raise BackendError("target has no stable /dev/disk/by-id identity")
    return str(preferred[0])


def _verify_rootfs() -> None:
    try:
        checksum_text = ROOTFS_DIGEST.read_text(encoding="ascii")
    except (OSError, UnicodeError) as error:
        raise BackendError("reviewed root filesystem digest is missing") from error
    expected_names = {
        "blossom-rootfs.tar.zst": ROOTFS,
        "blossom-rootfs.manifest.json": ROOTFS_MANIFEST,
    }
    expected: dict[str, str] = {}
    for line in checksum_text.splitlines():
        fields = line.split("  ", 1)
        if (
            len(fields) != 2
            or fields[1] not in expected_names
            or fields[1] in expected
            or len(fields[0]) != 64
            or any(character not in "0123456789abcdef" for character in fields[0])
        ):
            raise BackendError("reviewed root filesystem digest manifest is invalid")
        expected[fields[1]] = fields[0]
    if set(expected) != set(expected_names):
        raise BackendError("reviewed root filesystem digest manifest is incomplete")
    for name, path in expected_names.items():
        digest = hashlib.sha256()
        try:
            with path.open("rb") as source:
                for chunk in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError as error:
            raise BackendError(f"reviewed root filesystem input cannot be read: {name}") from error
        if digest.hexdigest() != expected[name]:
            raise BackendError(f"reviewed root filesystem digest does not match: {name}")


def _preflight_rootfs(
    provision: Callable[[Path], None] | None,
) -> None:
    """Reject known content failures before the first destructive command."""
    if provision is None:
        raise BackendError("graphical account provisioning is required")
    try:
        descriptor = os.open(ROOTFS_MANIFEST, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    except OSError as error:
        raise BackendError("reviewed root filesystem manifest cannot be opened safely") from error
    try:
        status = os.fstat(descriptor)
        if not stat.S_ISREG(status.st_mode) or not 0 < status.st_size <= 64 * 1024:
            raise BackendError("reviewed root filesystem manifest is outside the closed bound")
        encoded = os.read(descriptor, status.st_size + 1)
    finally:
        os.close(descriptor)
    try:
        manifest = json.loads(encoded)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise BackendError("reviewed root filesystem manifest is invalid") from error
    if manifest != {
        "schema": 1,
        "required_paths": list(ROOTFS_REQUIRED_PATHS),
        "machine_id_bytes": 0,
    }:
        raise BackendError("reviewed root filesystem manifest does not match the closed contract")


def _install_machine_id(root: Path) -> None:
    destination = root / "etc/machine-id"
    temporary = destination.with_name(".machine-id.blossom-install")
    temporary.unlink(missing_ok=True)
    encoded = f"{secrets.token_hex(16)}\n".encode("ascii")
    descriptor = os.open(
        temporary,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW,
        0o444,
    )
    try:
        written = 0
        while written < len(encoded):
            written += os.write(descriptor, encoded[written:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.replace(temporary, destination)
    destination.chmod(0o444)


def _recheck_disk_identity(fd: int, disk: str, expected_rdev: int) -> None:
    retained = os.fstat(fd)
    try:
        current = os.stat(disk, follow_symlinks=True)
    except OSError as error:
        raise BackendError("stable disk identity disappeared") from error
    if (
        not stat.S_ISBLK(retained.st_mode)
        or not stat.S_ISBLK(current.st_mode)
        or retained.st_rdev != expected_rdev
        or current.st_rdev != expected_rdev
    ):
        raise BackendError("stable disk identity changed")


DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def _slot_parent(root_fd: int, parts: tuple[str, ...], stack: ExitStack, *, create: bool = False) -> int:
    parent = root_fd
    for component in parts:
        if create:
            try:
                os.mkdir(component, 0o755, dir_fd=parent)
            except FileExistsError:
                pass
            else:
                os.fsync(parent)
        parent = os.open(component, DIRECTORY_FLAGS, dir_fd=parent)
        stack.callback(os.close, parent)
    return parent


def _slot_identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _copy_slot_file(source: int, output: int, metadata: os.stat_result) -> None:
    with (os.fdopen(source, "rb", closefd=False) as reader,
          os.fdopen(output, "wb", closefd=False) as writer):
        shutil.copyfileobj(reader, writer, length=1024 * 1024)
        writer.flush()
    target = os.fstat(output)
    if (target.st_uid, target.st_gid) != (metadata.st_uid, metadata.st_gid):
        os.fchown(output, metadata.st_uid, metadata.st_gid)
    os.fchmod(output, stat.S_IMODE(metadata.st_mode))
    if hasattr(os, "listxattr"):
        for attribute in os.listxattr(source):
            os.setxattr(output, attribute, os.getxattr(source, attribute))
    os.utime(output, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
    os.fsync(output)
    if os.fstat(output).st_size != metadata.st_size:
        raise BackendError("slot synchronization length mismatch")
    os.lseek(output, 0, os.SEEK_SET)
    os.lseek(source, 0, os.SEEK_SET)
    with (os.fdopen(source, "rb", closefd=False) as reader,
          os.fdopen(output, "rb", closefd=False) as check):
        while True:
            chunk = reader.read(1024 * 1024)
            if chunk != check.read(1024 * 1024):
                raise BackendError("slot synchronization verification failed")
            if not chunk:
                break


def _sync_slot_entry(relative: Path, source_root: int, destination_root: int) -> None:
    name = relative.name
    parents = relative.parts[:-1]
    with ExitStack() as stack:
        try:
            src = _slot_parent(source_root, parents, stack)
            before = os.stat(name, dir_fd=src, follow_symlinks=False)
        except FileNotFoundError:
            try:
                dest = _slot_parent(destination_root, parents, stack)
                os.unlink(name, dir_fd=dest)
                os.fsync(dest)
            except FileNotFoundError:
                pass
            return
        dest = _slot_parent(destination_root, parents, stack, create=True)
        temporary = ".blossom-slot-" + secrets.token_hex(16)
        if stat.S_ISLNK(before.st_mode) and relative.as_posix() == "etc/localtime":
            target = os.readlink(name, dir_fd=src)
            zone = next((target[len(prefix):] for prefix in ("/usr/share/zoneinfo/", "../usr/share/zoneinfo/")
                         if target.startswith(prefix)), "")
            if not zone or any(part in ("", ".", "..") for part in zone.split("/")):
                raise BackendError("slot timezone is outside the zoneinfo directory")
            os.symlink(target, temporary, dir_fd=dest)
        elif stat.S_ISREG(before.st_mode):
            source = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                             dir_fd=src)
            stack.callback(os.close, source)
            if _slot_identity(os.fstat(source)) != _slot_identity(before):
                raise BackendError("slot synchronization source changed")
            output = os.open(temporary, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
                             0o600, dir_fd=dest)
            stack.callback(os.close, output)
        else:
            raise BackendError(f"slot synchronization source has invalid type: {relative}")
        try:
            if stat.S_ISREG(before.st_mode):
                _copy_slot_file(source, output, before)
            if _slot_identity(os.stat(name, dir_fd=src, follow_symlinks=False)) != _slot_identity(before):
                raise BackendError("slot synchronization source changed during read")
            os.replace(temporary, name, src_dir_fd=dest, dst_dir_fd=dest)
            os.fsync(dest)
        finally:
            try:
                os.unlink(temporary, dir_fd=dest)
            except FileNotFoundError:
                pass


def sync_slot_state(source_root: Path, destination_root: Path) -> None:
    """Durably mirror the closed set into an offline target. Retry the entire set on failure."""
    with ExitStack() as stack:
        try:
            roots = []
            for path in (source_root, destination_root):
                fd = os.open(path, DIRECTORY_FLAGS)
                stack.callback(os.close, fd)
                roots.append(fd)
            if os.path.samestat(os.fstat(roots[0]), os.fstat(roots[1])):
                raise BackendError("slot synchronization roots are identical")
            for relative in SLOT_SYNC_PATHS:
                _sync_slot_entry(Path(relative), *roots)
        except OSError as error:
            raise BackendError("cannot synchronize the slot-local system files") from error


def command_plan(disk: str | None = None) -> list[list[str]]:
    disk = disk or TARGET["path"]
    return [
        ["sgdisk", "--zap-all", disk],
        ["sgdisk", "--new=1:2048:+1G", "--typecode=1:ef00", "--change-name=1:BLOSSOM_EFI", disk],
        ["sgdisk", "--new=2:0:+24G", "--typecode=2:8300", "--change-name=2:BLOSSOM_ROOT_A", disk],
        ["sgdisk", "--new=3:0:+24G", "--typecode=3:8300", "--change-name=3:BLOSSOM_ROOT_B", disk],
        ["sgdisk", "--new=4:0:0", "--typecode=4:8300", "--change-name=4:BLOSSOM_STATE", disk],
        ["partprobe", disk],
        ["udevadm", "settle"],
    ]


def _partition_inventory(run: Callable, disk: str, columns: str) -> dict:
    # lsblk is restricted to one known disk; never buffer its output unbounded in memory.
    limit = 64 * 1024
    with tempfile.TemporaryFile() as output:
        run(["lsblk", "--bytes", "--json", "--tree", "--paths", "--output", columns, disk],
            check=True, stdout=output, stderr=subprocess.DEVNULL, timeout=5)
        output.seek(0)
        raw = output.read(limit + 1)
    if len(raw) > limit:
        raise BackendError("oversized formatted partition inventory")
    try:
        return json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise BackendError("invalid partition inventory JSON") from exc


def _observe_installation_identity(
    run: Callable, disk: str, expected_path: str, parts: dict[str, str],
    disk_rdev: int, partition_rdevs: dict[str, int],
) -> dict:
    columns = "PATH,MAJ:MIN,TYPE,PTTYPE,PTUUID,PARTLABEL,PARTUUID,PARTTYPE,FSTYPE,LABEL,UUID"
    inventory = _partition_inventory(run, disk, columns)
    try:
        return identity.record_from_inventory(inventory, expected_path, parts, disk_rdev, partition_rdevs)
    except identity.IdentityError as exc:
        raise BackendError("formatted partition identity does not match retained devices") from exc


def _retain_partitions(targets: dict[str, identity.PartitionTarget], resources: ExitStack) -> dict[str, int]:
    descriptors = {}
    for label, target in targets.items():
        flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW
        fd = os.open(target.path, flags)
        resources.callback(os.close, fd)
        info = os.fstat(fd)
        if not stat.S_ISBLK(info.st_mode) or info.st_rdev != target.rdev:
            raise BackendError("format descriptor must match a block device on the held disk")
        descriptors[label] = fd
    return descriptors


def _prepare_format_targets(run, disk_fd: int, disk: str, disk_rdev: int, resources: ExitStack):
    columns = "PATH,MAJ:MIN,TYPE,SIZE,PTTYPE,PTUUID,PARTLABEL,PARTUUID,PARTTYPE,MOUNTPOINTS"
    def observe():
        _recheck_disk_identity(disk_fd, disk, disk_rdev)
        return identity.format_targets(_partition_inventory(run, disk, columns), TARGET["path"], disk_rdev)

    before = observe()
    guid, targets = before
    descriptors = _retain_partitions(targets, resources)
    if observe() != before:
        raise BackendError("partition topology changed before first filesystem format")
    return guid, targets, descriptors


def _format_partition(run, label: str, fd: int) -> None:
    # Pass the selected open device to the child. Reopening a udev name here
    # would let an intervening rename select a different device.
    device = f"/proc/self/fd/{fd}"
    command = (["mkfs.fat", "-F", "32", "-n"] if label == "BLOSSOM_EFI"
               else ["mkfs.ext4", "-F", "-L"])
    run([*command, label, device], pass_fds=(fd,), check=True, timeout=900)


def _inventory() -> dict[str, Any]:
    result = subprocess.run(
        LSBLK_TARGET,
        check=True,
        capture_output=True,
        timeout=5,
    )
    if result.stderr or len(result.stdout) > 64 * 1024:
        raise BackendError("bounded inventory failed")
    return json.loads(result.stdout)


def install(
    target: dict[str, Any],
    run: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run,
    provision: Callable[[Path], None] | None = None,
) -> None:
    if os.geteuid() != 0:
        raise BackendError("installer backend requires root")
    if not ROOTFS.is_file():
        raise BackendError("reviewed root filesystem archive is missing")
    _verify_rootfs()
    _preflight_rootfs(provision)
    validate_target(target, _inventory())
    disk = _stable_disk_path(TARGET["path"])
    exclusive_fd = os.open(disk, os.O_RDONLY | os.O_EXCL | os.O_CLOEXEC)
    try:
        status = os.fstat(exclusive_fd)
        if not stat.S_ISBLK(status.st_mode):
            raise BackendError("frozen target is not a block device")
        live_size = int.from_bytes(fcntl.ioctl(exclusive_fd, BLKGETSIZE64, bytes(8)), "little")
        if live_size != TARGET["size_bytes"]:
            raise BackendError("live block size does not match frozen target")
        expected_rdev = status.st_rdev
    finally:
        os.close(exclusive_fd)
    # The exclusive descriptor is intentionally released before partition
    # rescans, mkfs, and mounts. Retain a non-exclusive identity descriptor and
    # compare st_rdev through the stable by-id path before destructive phases.
    fd = os.open(disk, os.O_RDONLY | os.O_CLOEXEC)
    try:
        _recheck_disk_identity(fd, disk, expected_rdev)
        MOUNT.mkdir(parents=True, exist_ok=True)
        MOUNT_B.mkdir(parents=True, exist_ok=True)
    except Exception:
        os.close(fd)
        raise
    mounted: list[Path] = []
    retained = ExitStack()
    try:
        for command in command_plan(disk):
            _recheck_disk_identity(fd, disk, expected_rdev)
            run(command, check=True, timeout=900)
        _recheck_disk_identity(fd, disk, expected_rdev)
        disk_guid, targets, descriptors = _prepare_format_targets(run, fd, disk, expected_rdev, retained)
        parts = {label: target.path for label, target in targets.items()}
        partition_rdevs = {label: target.rdev for label, target in targets.items()}
        for label in identity.ROLES:
            _recheck_disk_identity(fd, disk, expected_rdev)
            _format_partition(run, label, descriptors[label])
        run(["udevadm", "settle"], check=True, timeout=60)
        _recheck_disk_identity(fd, disk, expected_rdev)
        installed_identity = _observe_installation_identity(
            run, disk, TARGET["path"], parts, expected_rdev, partition_rdevs
        )
        if (disk_guid != installed_identity["disk_guid"] or any(
            targets[label].partuuid != installed_identity["partitions"][role]["partuuid"]
            for label, (role, _, _) in identity.ROLES.items()
        )):
            raise BackendError("GPT identities changed during filesystem format")
        for label, destination in (
            ("BLOSSOM_ROOT_A", MOUNT),
            ("BLOSSOM_ROOT_B", MOUNT_B),
            ("BLOSSOM_STATE", MOUNT / "state"),
            ("BLOSSOM_EFI", MOUNT / "efi"),
        ):
            partition_fd = descriptors[label]
            device = f"/proc/self/fd/{partition_fd}"
            destination.mkdir(parents=True, exist_ok=True)
            run(["mount", "--no-canonicalize", device, str(destination)], pass_fds=(partition_fd,), check=True, timeout=60)
            mounted.append(destination)
            if destination.stat().st_dev != partition_rdevs[label]:
                raise BackendError("new mount is not the retained partition")
        state_fd = os.open(MOUNT / "state", os.O_RDONLY | os.O_CLOEXEC | os.O_DIRECTORY | os.O_NOFOLLOW)
        retained.callback(os.close, state_fd)
        if os.fstat(state_fd).st_dev != partition_rdevs["BLOSSOM_STATE"]:
            raise BackendError("persistent state mount changed")
        for destination in (MOUNT, MOUNT_B):
            run(["tar", "--xattrs", "--numeric-owner", "-I", "zstd", "-xf", str(ROOTFS), "-C", str(destination)], check=True, timeout=900)
        state = MOUNT / "state"
        for root_relative, state_relative in STATE_DIRECTORIES.items():
            source = MOUNT / root_relative
            persistent = state / state_relative
            persistent.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir() and not persistent.exists():
                shutil.copytree(source, persistent, symlinks=True)
            else:
                persistent.mkdir(parents=True, exist_ok=True)
        for root_relative, state_relative in STATE_DIRECTORIES.items():
            destination = MOUNT / root_relative
            persistent = state / state_relative
            run(["mount", "--bind", str(persistent), str(destination)], check=True, timeout=60)
            mounted.append(destination)

        roles = installed_identity["partitions"]
        uuids = {name: roles[role]["fs_uuid"] for name, role in (
            ("efi", "esp"), ("a", "root_a"), ("b", "root_b"), ("state", "state")
        )}
        run(["bootctl", f"--esp-path={MOUNT / 'efi'}", "install"], check=True, timeout=60)
        assets = MOUNT / "efi/EFI/Linux"
        assets.mkdir(parents=True, exist_ok=True)
        for slot, source in (("a", MOUNT), ("b", MOUNT_B)):
            kernel = source / "boot/vmlinuz-linux-lts"
            initramfs = source / "boot/initramfs-linux-lts.img"
            microcode = source / "boot/intel-ucode.img"
            if not all(path.is_file() for path in (kernel, initramfs, microcode)):
                raise BackendError("installed UKI input is missing")
            uki = assets / f"blossom-{slot}.efi"
            run(
                [
                    "ukify", "build", f"--linux={kernel}",
                    f"--initrd={microcode}", f"--initrd={initramfs}",
                    f"--cmdline=root=UUID={uuids[slot]} rw blossom.slot={slot.upper()} systemd.show_status=yes",
                    f"--output={uki}",
                ],
                check=True, timeout=300,
            )
        entries = MOUNT / "efi/loader/entries"
        entries.mkdir(parents=True, exist_ok=True)
        (MOUNT / "efi/loader/loader.conf").write_text(
            "default blossom-a.conf\ntimeout 3\nconsole-mode keep\neditor no\nauto-entries no\n", encoding="utf-8"
        )
        for slot in ("a", "b"):
            (entries / f"blossom-{slot}.conf").write_text(
                f"title Blossom OS ({slot.upper()})\n"
                f"efi /EFI/Linux/blossom-{slot}.efi\n",
                encoding="utf-8",
            )
        for slot, root in (("a", MOUNT), ("b", MOUNT_B)):
            (root / "efi").mkdir(parents=True, exist_ok=True)
            (root / "state").mkdir(parents=True, exist_ok=True)
            for root_relative in STATE_DIRECTORIES:
                (root / root_relative).mkdir(parents=True, exist_ok=True)
            (root / "etc/fstab").write_text(
                f"UUID={uuids[slot]} / ext4 rw,noatime,errors=remount-ro 0 1\n"
                f"UUID={uuids['efi']} /efi vfat umask=0077 0 2\n"
                f"UUID={uuids['state']} /state ext4 rw,noatime,errors=remount-ro 0 2\n"
                + "".join(
                    f"/state/{state_relative} /{root_relative} none bind,x-systemd.requires-mounts-for=/state 0 0\n"
                    for root_relative, state_relative in STATE_DIRECTORIES.items()
                ),
                encoding="utf-8",
            )
        if provision is not None:
            provision(MOUNT)
        _install_machine_id(MOUNT)
        sync_slot_state(MOUNT, MOUNT_B)
        _recheck_disk_identity(fd, disk, expected_rdev)
        if _observe_installation_identity(
            run, disk, TARGET["path"], parts, expected_rdev, partition_rdevs
        ) != installed_identity:
            raise BackendError("installed partition identities changed before publication")
        identity.publish(state_fd, installed_identity)
        run(["sync"], check=True, timeout=60)
    finally:
        retained.close()
        for destination in reversed(mounted):
            run(["umount", str(destination)], check=False, timeout=60)
        os.close(fd)
