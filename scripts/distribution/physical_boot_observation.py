"""Read-only coherence check for a normal Blossom A/B boot. No write or activation interface."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
import json
import os
import selectors
import subprocess
import sys
import time
import re
import stat

from scripts.distribution import installation_identity as identity

EFI_VENDOR = "4a67b082-0a4c-41cf-b6c7-440b29bb8c4f"
ESP_VARIABLE = "LoaderDevicePartUUID-" + EFI_VENDOR
ENTRY_VARIABLE = "LoaderEntrySelected-" + EFI_VENDOR
MAX_INVENTORY_BYTES = 1024 * 1024
MAX_MOUNTINFO_BYTES = 1024 * 1024
COLUMNS = "PATH,MAJ:MIN,TYPE,PTTYPE,PTUUID,PARTLABEL,PARTUUID,PARTTYPE,FSTYPE,LABEL,UUID"


class BootObservationError(ValueError):
    pass


@dataclass(frozen=True)
class ObservedBoot:
    slot: str
    entry: str
    disk_guid: str
    root_fs_uuid: str
    # A coherent identity does not establish an authorized deployment or service health.
    deployment_signature: str = "unverified"
    deployment_health: str = "unmeasured"


def _fixed_file(directory: int, name: str, limit: int) -> bytes:
    flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=directory), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise BootObservationError("unexpected boot observation type")
        data = f.read(limit + 1)
    if not data or len(data) > limit:
        raise BootObservationError("boot observation outside size bounds")
    return data


def _decode_mount_field(raw: bytes) -> bytes:
    # Kernel mountinfo escapes whitespace and backslash; reject other escapes.
    values = {b"040":b" ", b"011":b"\t", b"012":b"\n", b"134":b"\\"}
    def replace(match):
        try:
            return values[match[1]]
        except KeyError as exc:
            raise BootObservationError("invalid mountinfo escape") from exc
    return re.sub(rb"\\([0-9]{3})", replace, raw)


def _mounts(data: bytes) -> dict[bytes, tuple[str,bytes]]:
    if len(data) > MAX_MOUNTINFO_BYTES:
        raise BootObservationError("oversized mount table")
    wanted = {b"/", b"/state", b"/efi"}
    found = {}
    for line in data.splitlines():
        left, marker, right = line.partition(b" - ")
        before, after = left.split(), right.split()
        if not marker or len(before)<6 or len(after)!=3:
            raise BootObservationError("invalid mount table")
        mount = _decode_mount_field(before[4])
        if mount not in wanted:
            continue
        if mount in found or before[3]!=b"/" or not re.fullmatch(rb"[0-9]{1,7}:[0-9]{1,7}",before[2]):
            raise BootObservationError("ambiguous or aliased required mount")
        found[mount] = (before[2].decode("ascii"), after[0])
    if set(found)!=wanted:
        raise BootObservationError("missing root, state or ESP mount")
    return found


def _efi(data: bytes) -> str:
    if not 8 <= len(data) <= 1024 or len(data)%2 or data[-2:]!=b"\0\0":
        raise BootObservationError("unavailable or malformed bootloader variable")
    attributes = int.from_bytes(data[:4],"little")
    if attributes not in (6,7):
        raise BootObservationError("unexpected EFI variable attributes")
    try:
        value = data[4:-2].decode("utf-16le")
    except UnicodeDecodeError as exc:
        raise BootObservationError("invalid EFI text") from exc
    if not value or not value.isascii() or any(ord(c)<32 for c in value):
        raise BootObservationError("invalid bootloader identity")
    return value


def _kernel_slot(data: bytes) -> tuple[str,str]:
    if not data or len(data)>4096 or b"\0" in data:
        raise BootObservationError("invalid kernel command line")
    # The installer generates this exact fixed token set. A modified cmdline
    # may affect what actually booted, so other profiles require qualification.
    tokens = data.strip().split()
    if len(tokens)!=4 or b"rw" not in tokens or b"systemd.show_status=yes" not in tokens:
        raise BootObservationError("unsupported kernel command line")
    root = [s[10:].decode("ascii",errors="replace") for s in tokens if s.startswith(b"root=UUID=")]
    slots = [s[-1:].decode("ascii").lower() for s in tokens if s in (b"blossom.slot=A",b"blossom.slot=B")]
    if len(root)!=1 or len(slots)!=1:
        raise BootObservationError("ambiguous root or slot")
    return slots[0], root[0]


def _match_inventory(raw: bytes, record: dict) -> dict[str, str]:
    if len(raw)>MAX_INVENTORY_BYTES:
        raise BootObservationError("oversized boot device inventory")
    def unique_object(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise BootObservationError("duplicate field in boot inventory")
        return obj

    try:
        data=json.loads(raw, object_pairs_hook=unique_object)
    except (ValueError,RecursionError) as exc:
        raise BootObservationError("invalid boot inventory") from exc
    if not isinstance(data,dict) or set(data)!={"blockdevices"} or not isinstance(data["blockdevices"],list):
        raise BootObservationError("invalid inventory roots")
    expected = {record["disk_guid"]}
    for part in record["partitions"].values(): expected.update(part.values())
    occurrences = {match:0 for match in expected}
    matched=[]
    pending = list(data["blockdevices"])
    seen=0
    while pending:
        node=pending.pop()
        seen+=1
        if seen>512 or not isinstance(node,dict) or not identity.NODE_FIELDS <= set(node) or set(node)-identity.NODE_FIELDS-{"children"}:
            raise BootObservationError("invalid or oversized inventory topology")
        children=node.get("children",[])
        if not isinstance(children,list):
            raise BootObservationError("invalid inventory children")
        pending.extend(children)
        if any(node[field] is not None and not isinstance(node[field],str) for field in identity.NODE_FIELDS):
            raise BootObservationError("invalid inventory field type")
        if node["type"]=="disk" and node["ptuuid"]==record["disk_guid"]:
            if not any(node is root for root in data["blockdevices"]):
                raise BootObservationError("installation disk is not an inventory root")
            matched.append(node)
        # Some lsblk versions repeat the disk's PTUUID on child rows.
        for field in (("ptuuid","partuuid","uuid") if node["type"]=="disk" else ("partuuid","uuid")):
            value=node[field]
            if value in occurrences: occurrences[value]+=1
    if len(matched)!=1 or any(count!=1 for count in occurrences.values()):
        raise BootObservationError("foreign, cloned or incomplete installation identities")
    disk=matched[0]
    nodes=disk.get("children",[])
    if len(nodes)!=4 or any(n["partlabel"] not in identity.ROLES for n in nodes):
        raise BootObservationError("invalid installed partition topology")
    paths={n["partlabel"]:n["path"] for n in nodes}
    try:
        numbers={n["partlabel"]:identity._parse_rdev(n["maj:min"]) for n in nodes}
        identity.verify_current(record,{"blockdevices":[disk]},disk["path"],paths,
                                identity._parse_rdev(disk["maj:min"]),numbers)
    except (identity.IdentityError,TypeError,KeyError) as exc:
        raise BootObservationError("installed partition inventory mismatch") from exc
    return {identity.ROLES[n["partlabel"]][0]:n["maj:min"] for n in nodes}


def assess(record: dict, inventory: bytes, cmdline: bytes, mountinfo: bytes,
           selected_entry: bytes, loader_partition: bytes) -> ObservedBoot:
    identity.validate_record(record)
    devices=_match_inventory(inventory,record)
    slot, requested_uuid=_kernel_slot(cmdline)
    role="root_"+slot
    root_uuid=record["partitions"][role]["fs_uuid"]
    if requested_uuid!=root_uuid:
        raise BootObservationError("kernel slot and root UUID disagree")
    entry=_efi(selected_entry)
    if entry!=f"blossom-{slot}.conf":
        raise BootObservationError("unsupported or mismatched loader entry")
    if _efi(loader_partition)!=record["partitions"]["esp"]["partuuid"]:
        raise BootObservationError("loader ESP differs from installation")
    mounts=_mounts(mountinfo)
    wanted={b"/":(devices[role],b"ext4"), b"/state":(devices["state"],b"ext4"), b"/efi":(devices["esp"],b"vfat")}
    if mounts!=wanted:
        raise BootObservationError("mounted root, state or ESP differs from installation")
    return ObservedBoot(slot,entry,record["disk_guid"],root_uuid)


def inspect(state_fd: int, proc_fd: int, efivars_fd: int, read_inventory: Callable[[], bytes]) -> ObservedBoot:
    """Caller supplies trusted opened state, /proc, efivarfs directories and a fresh full inventory."""
    def sample():
        # proc/self is the kernel's caller-relative magic link. An explicit PID
        # lets the final open stay no-follow, and uses the caller's mount namespace.
        process = os.open(str(os.getpid()),os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY|os.O_CLOEXEC,dir_fd=proc_fd)
        try:
            return (_fixed_file(proc_fd,"cmdline",4096), _fixed_file(process,"mountinfo",MAX_MOUNTINFO_BYTES),
                    _fixed_file(efivars_fd,ENTRY_VARIABLE,1024), _fixed_file(efivars_fd,ESP_VARIABLE,1024))
        finally:
            os.close(process)
    before=sample()
    inventory = read_inventory()
    marker=identity.read_record(state_fd)
    report=assess(marker,inventory,*before)
    state_number=_mounts(before[1])[b"/state"][0]
    st=os.fstat(state_fd)
    if state_number!=f"{os.major(st.st_dev)}:{os.minor(st.st_dev)}" or before!=sample() or identity.read_record(state_fd)!=marker or inventory!=read_inventory():
        raise BootObservationError("boot observation changed or state descriptor matches another mount")
    return report

def _system_inventory() -> bytes:
    """Read at most the inventory budget, including when lsblk stalls mid-stream."""
    deadline = time.monotonic() + 5
    args = ["/usr/bin/lsblk", "--json", "--bytes", "--tree", "--output", COLUMNS]
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env={"LC_ALL": "C"}) as process:
        try:
            data = bytearray()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while len(data) <= MAX_INVENTORY_BYTES:
                    if not selector.select(max(0, deadline - time.monotonic())):
                        raise BootObservationError("device inventory timed out")
                    chunk = os.read(process.stdout.fileno(), min(65536, MAX_INVENTORY_BYTES + 1 - len(data)))
                    if not chunk:
                        if process.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                            raise BootObservationError("device inventory failed")
                        return bytes(data)
                    data.extend(chunk)
            raise BootObservationError("oversized boot device inventory")
        finally:
            if process.poll() is None:
                process.kill()


def observe_system() -> ObservedBoot:
    with ExitStack() as stack:
        descriptors = []
        for directory in ("/state", "/proc", "/sys/firmware/efi/efivars"):
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            descriptors.append(fd)
        return inspect(*descriptors, _system_inventory)


def main() -> int:
    if len(sys.argv) != 1:
        print("usage: blossom-boot-observe", file=sys.stderr)
        return 2
    try:
        observed = observe_system()
    except (BootObservationError, identity.IdentityError, OSError, subprocess.SubprocessError):
        print(json.dumps({"status": "unverified", "reason": "boot_identity_unavailable"}))
        return 1
    print(json.dumps({"status": "observed", "slot": observed.slot,
                      "deployment_signature": observed.deployment_signature,
                      "deployment_health": observed.deployment_health}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
