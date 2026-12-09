"""Fixed identities for the physical dual-root layout. No devices are opened here."""

from __future__ import annotations

from contextlib import ExitStack
import json
import os
import re
import secrets
from dataclasses import dataclass
import stat
from typing import Any

MARKER = "blossom-installation.json"  # Directly under the persistent /state mount.
MAX_MARKER_BYTES = 4096
ESP_TYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
LINUX_TYPE = "0fc63daf-8483-4772-8e79-3d69d8477de4"
GUID = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
FAT_ID = re.compile(r"[A-F0-9]{4}-[A-F0-9]{4}")
ZERO_GUID = "00000000-0000-0000-0000-000000000000"
ROLES = {
    "BLOSSOM_EFI": ("esp", ESP_TYPE, "vfat"),
    "BLOSSOM_ROOT_A": ("root_a", LINUX_TYPE, "ext4"),
    "BLOSSOM_ROOT_B": ("root_b", LINUX_TYPE, "ext4"),
    "BLOSSOM_STATE": ("state", LINUX_TYPE, "ext4"),
}
NODE_FIELDS = {"path", "maj:min", "type", "pttype", "ptuuid", "partlabel", "partuuid", "parttype", "fstype", "label", "uuid"}


class IdentityError(ValueError):
    pass


def _guid(value: object) -> bool:
    return isinstance(value, str) and GUID.fullmatch(value) is not None and value != ZERO_GUID


def _object(value: object, fields: set[str]) -> bool:
    return isinstance(value, dict) and set(value) == fields


def validate_record(record: Any) -> None:
    if (not _object(record, {"schema", "product", "layout", "disk_guid", "partitions"})
            or type(record["schema"]) is not int or record["schema"] != 1
            or record["product"] != "blossom-os" or record["layout"] != "gpt-dual-root-v1"
            or not _guid(record["disk_guid"])):
        raise IdentityError("invalid installation identity")
    expected = {role for role, _, _ in ROLES.values()}
    if not _object(record["partitions"], expected):
        raise IdentityError("incomplete installation partitions")
    identities = {record["disk_guid"]}
    for role, value in record["partitions"].items():
        if not _object(value, {"partuuid", "fs_uuid"}) or not _guid(value["partuuid"]):
            raise IdentityError("invalid partition GUID")
        fs = value["fs_uuid"]
        if role == "esp":
            valid = isinstance(fs, str) and FAT_ID.fullmatch(fs) and fs != "0000-0000"
        else:
            valid = _guid(fs)
        if not valid:
            raise IdentityError("invalid filesystem UUID")
        for identifier in (value["partuuid"], fs):
            if identifier in identities:
                raise IdentityError("duplicate installation identity")
            identities.add(identifier)


def _devnum(value: object, expected: int) -> bool:
    return value == f"{os.major(expected)}:{os.minor(expected)}"


@dataclass(frozen=True)
class PartitionTarget:
    path: str
    rdev: int
    partuuid: str


def _parse_rdev(text: object) -> int:
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{1,7}:[0-9]{1,7}", text):
        raise IdentityError("invalid device number")
    major, minor = map(int, text.split(":"))
    try:
        number = os.makedev(major, minor)
    except (ValueError, OverflowError) as exc:
        raise IdentityError("out-of-range device number") from exc
    if not _devnum(text, number):
        raise IdentityError("noncanonical device number")
    return number


def format_targets(inventory: object, disk_path: str, disk_rdev: int) -> tuple[str, dict[str,PartitionTarget]]:
    """Validate the entire post-partitioning tree before even one filesystem is formatted."""
    fields={"path","type","size","maj:min","partlabel","partuuid","pttype","ptuuid","parttype","mountpoints"}
    if (not _object(inventory, {"blockdevices"}) or type(inventory["blockdevices"]) is not list or
            len(inventory["blockdevices"])!=1):
        raise IdentityError("ambiguous format inventory roots")
    disk=inventory["blockdevices"][0]
    if (not _object(disk,fields|{"children"}) or disk["path"]!=disk_path or disk["type"]!="disk"
            or not _devnum(disk["maj:min"],disk_rdev) or disk["pttype"]!="gpt" or not _guid(disk["ptuuid"])
            or disk["mountpoints"] != [None] or type(disk["size"]) is not int or disk["size"]<=0
            or any(disk[k] is not None for k in ("partlabel","parttype","partuuid"))
            or type(disk["children"]) is not list or len(disk["children"])!=4):
        raise IdentityError("format parent must be the retained unmounted GPT disk")
    targets={}
    guids={disk["ptuuid"]}
    devices={disk_rdev}
    paths={disk_path}
    total_size=0
    for child in disk["children"]:
        if (not _object(child,fields) or child["type"]!="part" or child["mountpoints"]!=[None]
                or not isinstance(child["partlabel"],str) or not isinstance(child["path"],str)
                or not re.fullmatch(r"/dev/[a-zA-Z0-9._+-]{1,255}",child["path"])):
            raise IdentityError("format target must be an unmounted direct partition")
        label=child["partlabel"]
        if label not in ROLES or label in targets or child["parttype"]!=ROLES[label][1]:
            raise IdentityError("wrong format role")
        if not _guid(child["partuuid"]) or child["partuuid"] in guids:
            raise IdentityError("ambiguous format partition GUID")
        rdev=_parse_rdev(child["maj:min"])
        if rdev in devices or child["path"] in paths:
            raise IdentityError("ambiguous format partition device")
        size=child["size"]
        if type(size) is not int:
            raise IdentityError("invalid format partition size")
        if ((label=="BLOSSOM_EFI" and size!=1024**3) or
                (label in ("BLOSSOM_ROOT_A","BLOSSOM_ROOT_B") and size!=24*1024**3) or
                (label=="BLOSSOM_STATE" and size<16*1024**3)):
            raise IdentityError("partition size does not match its layout role")
        guids.add(child["partuuid"])
        devices.add(rdev)
        paths.add(child["path"])
        total_size+=size
        targets[label]=PartitionTarget(child["path"],rdev,child["partuuid"])
    if total_size>=disk["size"]:
        raise IdentityError("partition sizes exceed the held parent disk")
    return disk["ptuuid"], targets


def record_from_inventory(inventory: object, disk_path: str, paths: dict[str, str],
                          disk_rdev: int, partition_rdevs: dict[str, int]) -> dict:
    if (not _object(inventory, {"blockdevices"}) or type(inventory["blockdevices"]) is not list
            or len(inventory["blockdevices"]) != 1 or set(paths) != ROLES.keys()
            or set(partition_rdevs) != ROLES.keys() or len(set(paths.values()) | {disk_path}) != 5
            or len(set(partition_rdevs.values()) | {disk_rdev}) != 5):
        raise IdentityError("ambiguous installation disk or partition references")
    disk = inventory["blockdevices"][0]
    if (not _object(disk, NODE_FIELDS | {"children"}) or disk["path"] != disk_path
            or not _devnum(disk["maj:min"], disk_rdev) or disk["type"] != "disk"
            or disk["pttype"] != "gpt" or not _guid(disk["ptuuid"])
            or any(disk[field] is not None for field in ("partlabel","partuuid","parttype","fstype","label","uuid"))
            or type(disk["children"]) is not list or len(disk["children"]) != 4):
        raise IdentityError("foreign or incomplete installation disk")
    partitions = {}
    for child in disk["children"]:
        if not _object(child, NODE_FIELDS) or child["type"] != "part":
            raise IdentityError("unexpected nested device or partition fields")
        label = child["partlabel"]
        if not isinstance(label, str) or label not in ROLES:
            raise IdentityError("unexpected partition label")
        role, kind, fs = ROLES[label]
        if (role in partitions or child["parttype"] != kind or child["fstype"] != fs
                or child["label"] != label or child["path"] != paths[label]
                or not _devnum(child["maj:min"], partition_rdevs[label])):
            raise IdentityError("installation partition identity mismatch")
        partitions[role] = {"partuuid":child["partuuid"], "fs_uuid":child["uuid"]}
    result = {"schema":1,"product":"blossom-os","layout":"gpt-dual-root-v1",
              "disk_guid":disk["ptuuid"],"partitions":partitions}
    validate_record(result)
    return result


def verify_current(record: dict, inventory: object, disk_path: str, paths: dict[str,str],
                   disk_rdev: int, partition_rdevs: dict[str,int]) -> None:
    validate_record(record)
    if record != record_from_inventory(inventory,disk_path,paths,disk_rdev,partition_rdevs):
        raise IdentityError("persisted and observed installation identity mismatch")


def encode_record(record: dict) -> bytes:
    validate_record(record)
    return json.dumps(record, sort_keys=True, separators=(",",":")).encode("ascii")


def decode_record(raw: bytes) -> dict:
    if len(raw) > MAX_MARKER_BYTES:
        raise IdentityError("oversized installation marker")
    try:
        record = json.loads(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise IdentityError("invalid installation marker") from exc
    if encode_record(record) != raw:
        raise IdentityError("noncanonical installation marker")
    return record


def read_record(state_fd: int) -> dict:
    with ExitStack() as resources:
        fd = os.open(MARKER, os.O_RDONLY|os.O_CLOEXEC|os.O_NONBLOCK|os.O_NOFOLLOW, dir_fd=state_fd)
        resources.callback(os.close,fd)
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid() or
                stat.S_IMODE(st.st_mode)!=0o600 or not 0 < st.st_size <= MAX_MARKER_BYTES):
            raise IdentityError("unsafe installation marker")
        with os.fdopen(fd,"rb",closefd=False) as f:
            raw=f.read(MAX_MARKER_BYTES+1)
        return decode_record(raw)


def publish(state_fd: int, record: dict) -> None:
    """Create once on the held state filesystem; never replace an existing record."""
    raw = encode_record(record)
    name = ".blossom-install-"+secrets.token_hex(16)
    flags = os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_WRONLY
    with ExitStack() as resources:
        fd = os.open(name,flags,0o600,dir_fd=state_fd)
        resources.callback(os.unlink,name,dir_fd=state_fd)
        with os.fdopen(fd,"wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.link(name,MARKER,src_dir_fd=state_fd,dst_dir_fd=state_fd,follow_symlinks=False)
    os.fsync(state_fd)
    if read_record(state_fd) != record:
        raise IdentityError("installation marker failed readback")
