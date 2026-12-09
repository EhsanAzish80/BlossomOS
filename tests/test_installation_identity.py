import copy
import json
import stat
from types import SimpleNamespace
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

from scripts.distribution import installation_identity as identity
from scripts.distribution.physical_install_backend import (
    BackendError, TARGET, _format_partition, _observe_installation_identity,
    _prepare_format_targets, _retain_partitions,
)


def guid(n):
    return f"1049bde1-1234-4abc-8def-{n:012x}"


def fixture():
    # Deliberately mixed separator/number forms: none can be inferred from the disk path.
    disk = dict(path="/dev/nvme0n1", type="disk", pttype="gpt", ptuuid=guid(1),
                partlabel=None, partuuid=None, parttype=None, fstype=None, label=None, uuid=None)
    paths = ("/dev/nvme0n1p4", "/dev/nvme0n1p8", "/dev/nvme0n1p32", "/dev/nvme0n1p63")
    labels = ("BLOSSOM_EFI", "BLOSSOM_ROOT_A", "BLOSSOM_ROOT_B", "BLOSSOM_STATE")
    disk["maj:min"] = "42:0"
    disk["children"] = [
        dict(path=path, type="part", pttype=None, ptuuid=None, partlabel=label,
             partuuid=guid(i+2), parttype=identity.ESP_TYPE if i == 0 else identity.LINUX_TYPE,
             fstype="vfat" if i == 0 else "ext4", label=label, uuid="A02E-BF19" if i == 0 else guid(i+10))
        for i, (path,label) in enumerate(zip(paths, labels))
    ]
    for i,child in enumerate(disk["children"]):
        child["maj:min"] = f"42:{i+1}"
    return disk["path"], dict(zip(labels, paths)), {"blockdevices": [disk]}


def device_ids():
    return {name:os.makedev(42,i+1) for i,name in enumerate(("BLOSSOM_EFI","BLOSSOM_ROOT_A","BLOSSOM_ROOT_B","BLOSSOM_STATE"))}


def record_from_inventory(inv,disk,paths):
    return identity.record_from_inventory(inv,disk,paths,os.makedev(42,0),device_ids())


class InstallationIdentityTests(unittest.TestCase):
    def test_installer_observation_uses_real_tree_paths_and_binds_both_identities(self):
        disk, paths, inv = fixture()
        commands = []
        def run(args, **kwargs):
            commands.append(args)
            self.assertEqual(kwargs["timeout"], 5)
            kwargs["stdout"].write(json.dumps(inv).encode("utf-8"))
        result = _observe_installation_identity(run, "/dev/disk/by-id/stable", disk, paths, os.makedev(42,0), device_ids())
        self.assertEqual(commands[0][-1], "/dev/disk/by-id/stable")
        self.assertIn("--tree", commands[0])
        self.assertEqual(result["partitions"]["root_b"], {"partuuid":guid(4),"fs_uuid":guid(12)})
        self.assertEqual(result["partitions"]["esp"]["fs_uuid"], "A02E-BF19")
        self.assertEqual(result["disk_guid"], guid(1))
        raw = identity.encode_record(result)
        self.assertNotIn(b"/dev/", raw)
        self.assertEqual(identity.decode_record(raw), result)
        inv["blockdevices"][0]["children"].reverse()
        self.assertEqual(record_from_inventory(inv, disk, paths), result)

    def test_observer_rejects_oversized_inventory_and_regular_file_devices_without_block_access(self):
        disk, paths, _ = fixture()
        def too_large(_args, **kwargs):
            kwargs["stdout"].write(b"x"*65537)
        with self.assertRaisesRegex(BackendError,"oversized"):
            _observe_installation_identity(too_large,disk,disk,paths,os.makedev(42,0),device_ids())
        with tempfile.NamedTemporaryFile() as fake, ExitStack() as resources:
            with self.assertRaisesRegex(BackendError,"block device"):
                target = identity.PartitionTarget(fake.name,os.makedev(42,1),guid(3))
                _retain_partitions({"BLOSSOM_EFI":target}, resources)

    def test_all_four_format_targets_must_be_direct_unmounted_leaves_of_the_held_parent(self):
        disk, paths, inv = fixture()
        parent = inv["blockdevices"][0]
        for i,node in enumerate([parent,*parent["children"]]):
            for key in ("label","uuid","fstype"):
                node.pop(key)
            node["size"] = [100,1,24,24,50][i]*1024**3
            node["mountpoints"] = [None]
        guid_before, targets = identity.format_targets(inv,disk,os.makedev(42,0))
        self.assertEqual(guid_before,guid(1))
        self.assertEqual({k:t.path for k,t in targets.items()},paths)
        self.assertEqual({k:t.rdev for k,t in targets.items()},device_ids())
        for mutate in (
            lambda d,k:d.update({"maj:min":"42:9"}), lambda d,k:d.update(mountpoints=["/"]),
            lambda d,k:k[0].update({"maj:min":d["maj:min"]}),lambda d,k:k[1].update({"maj:min":k[2]["maj:min"]}),
            lambda d,k:k[2].update(type="disk"), lambda d,k:k[2].update(size=42),
            lambda d,k:k[1].update(mountpoints=["/in-use"]),lambda d,k:k[2].update(children=[{"type":"part"}]),
            lambda d,k:k[2].update(partuuid=k[1]["partuuid"]),lambda d,k:k[2].update(parttype=identity.ESP_TYPE),
            lambda d,k:k[3].update(path="/dev/../disk"),lambda d,k:k[3].update(partlabel=k[0]["partlabel"]),
        ):
            broken=copy.deepcopy(inv); node=broken["blockdevices"][0]
            mutate(node,node["children"])
            with self.subTest(case=mutate),self.assertRaises(identity.IdentityError):
                identity.format_targets(broken,disk,os.makedev(42,0))

    def test_first_format_is_blocked_if_any_retained_device_or_second_topology_differs(self):
        disk,_,inv=fixture()
        parent=inv["blockdevices"][0]
        for i,node in enumerate([parent,*parent["children"]]):
            for key in ("label","uuid","fstype"):
                node.pop(key)
            node.update(size=[100,1,24,24,50][i]*1024**3,mountpoints=[None])
        parent["path"]=TARGET["path"]
        changed=copy.deepcopy(inv); changed["blockdevices"][0]["children"][3]["partuuid"]=guid(99)
        run=Mock()
        with ExitStack() as res, patch("scripts.distribution.physical_install_backend._recheck_disk_identity"),              patch("scripts.distribution.physical_install_backend._partition_inventory",side_effect=[inv,changed]),              patch("scripts.distribution.physical_install_backend._retain_partitions",return_value={}):
            with self.assertRaisesRegex(BackendError,"before first"):
                _prepare_format_targets(run,90,disk,os.makedev(42,0),res)
        run.assert_not_called()
        targets=identity.format_targets(inv,TARGET["path"],os.makedev(42,0))[1]
        retained=list(targets.values())
        # Make the last selected node open as the wrong dev_t, so no part can be formatted.
        infos=[SimpleNamespace(st_mode=stat.S_IFBLK,st_rdev=t.rdev) for t in retained]
        infos[-1]=SimpleNamespace(st_mode=stat.S_IFBLK,st_rdev=os.makedev(42,77))
        with patch("os.open",side_effect=[70,71,72,73]),patch("os.fstat",side_effect=infos),patch("os.close") as close:
            with ExitStack() as res,self.assertRaisesRegex(BackendError,"held disk"):
                _retain_partitions(targets,res)
            self.assertEqual(close.call_count,4)

    def test_format_child_receives_only_the_retained_partition(self):
        for label in identity.ROLES:
            run=Mock()
            _format_partition(run,label,72)
            args,kwargs=run.call_args
            self.assertEqual(kwargs["pass_fds"],(72,))
            self.assertEqual(args[0][-2:],[label,"/proc/self/fd/72"])

    def test_incomplete_ambiguous_or_foreign_inventory_is_rejected(self):
        for mutate in (
            lambda d,k: k.pop(), lambda d,k: k.append(dict(k[0])),
            lambda d,k: k[1].update(partuuid=k[0]["partuuid"]), lambda d,k: k[2].update(uuid=k[1]["uuid"]),
            lambda d,k: k[0].update(path=k[1]["path"]), lambda d,k: k[1].update(path="/dev/alien"),
            lambda d,k: k[0].update(uuid="0000-0000"), lambda d,k: k[0].update(parttype=identity.LINUX_TYPE),
            lambda d,k: k[1].update(uuid="00000000-0000-0000-0000-000000000000"),
            lambda d,k: k[1].update(children=[{}]),lambda d,k: k[1].update(fstype="btrfs"),
            lambda d,k: k[1].update(partuuid="not-guid"),lambda d,k: k[0].update(label="unrelated"),
            lambda d,k: d.update({"maj:min":"8:1"}), lambda d,k: k[2].update({"maj:min":"8:8"}),
            lambda d,k: d.update(pttype="dos"),lambda d,k: d.update(path="/dev/wrong"),
            lambda d,k: d.update(ptuuid=k[2]["partuuid"]), lambda d,k:k[1].update(extra="unexpected"),
        ):
            disk, paths, inv = fixture()
            parent=inv["blockdevices"][0]
            mutate(parent,parent["children"])
            with self.subTest(case=mutate), self.assertRaises(identity.IdentityError):
                record_from_inventory(inv, disk, paths)

    def test_duplicate_keys_wrong_filesystem_and_unknown_fields_rejected_on_disk(self):
        disk, paths, inv=fixture()
        record=record_from_inventory(inv,disk,paths)
        raw=identity.encode_record(record)
        for data in (raw+b" ", raw.replace(b'"schema":1',b'"schema":1,"schema":1'),
                     raw.replace(b'"schema":1',b'"schema":true'),raw.replace(b'"schema":1',b'"other":1'),
                     raw.replace(b'"A02E-BF19"',b'"1234"'),raw.replace(guid(3).encode(),guid(4).encode()),
                     b"x"*(identity.MAX_MARKER_BYTES+1)):
            with self.subTest(data=data[:30]), self.assertRaises(identity.IdentityError): identity.decode_record(data)

    def test_readback_compared_with_fresh_inventory_and_cannot_be_overwritten(self):
        disk, paths, inv=fixture()
        record=record_from_inventory(inv,disk,paths)
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)
            with ExitStack() as resources:
                fd=os.open(state,os.O_DIRECTORY|os.O_RDONLY)
                resources.callback(os.close,fd)
                identity.publish(fd,record)
                self.assertEqual(identity.read_record(fd),record)
                self.assertEqual((state/identity.MARKER).stat().st_mode & 0o777,0o600)
                identity.verify_current(identity.read_record(fd),inv,disk,paths,os.makedev(42,0),device_ids())
                changed=copy.deepcopy(inv); changed["blockdevices"][0]["children"][2]["partuuid"]=guid(99)
                with self.assertRaisesRegex(identity.IdentityError,"mismatch"):
                    identity.verify_current(record,changed,disk,paths,os.makedev(42,0),device_ids())
                with self.assertRaises((FileExistsError,identity.IdentityError)): identity.publish(fd,record)
                (state/identity.MARKER).unlink()
                (state/identity.MARKER).symlink_to("/unrelated")
                with self.assertRaises((OSError,identity.IdentityError)): identity.read_record(fd)
                with self.assertRaises((OSError,identity.IdentityError)): identity.publish(fd,record)

    def test_persistence_failure_does_not_publish_partial_record(self):
        disk,paths,inv=fixture()
        record=record_from_inventory(inv,disk,paths)
        with tempfile.TemporaryDirectory() as tmp:
            fd=os.open(tmp,os.O_DIRECTORY|os.O_RDONLY)
            try:
                with patch.object(identity.os, "fsync", side_effect=OSError("test failure")), self.assertRaises(OSError):
                    identity.publish(fd,record)
                self.assertEqual(os.listdir(tmp),[])
            finally: os.close(fd)
