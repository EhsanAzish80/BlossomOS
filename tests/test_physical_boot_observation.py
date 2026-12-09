import copy
import io
import subprocess
import sys
from contextlib import redirect_stdout, redirect_stderr
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from scripts.distribution import installation_identity as ident
from scripts.distribution import physical_boot_observation as boot
from test_installation_identity import fixture, record_from_inventory


def efivar(value):
    return (6).to_bytes(4,"little") + (value + "\0").encode("utf-16le")


class PhysicalBootObservationTests(unittest.TestCase):
    def setUp(self):
        disk,paths,self.inventory=fixture()
        self.record=record_from_inventory(self.inventory,disk,paths)
        self.nodes=self.inventory["blockdevices"][0]["children"]

    def evidence(self, slot="a"):
        index={"a":1,"b":2}[slot]
        nodes=self.nodes
        mounts=b"\n".join(f"{n+1} 0 {node['maj:min']} / {path} rw - {fs} /dev/observed rw".encode()
                           for n,(node,path,fs) in enumerate(((nodes[index],"/","ext4"),(nodes[3],"/state","ext4"),(nodes[0],"/efi","vfat"))))
        return dict(inventory=json.dumps(self.inventory).encode(),
                    cmdline=f"root=UUID={nodes[index]['uuid']} rw blossom.slot={slot.upper()} systemd.show_status=yes\n".encode(),
                    mountinfo=mounts, selected_entry=efivar(f"blossom-{slot}.conf"),
                    loader_partition=efivar(nodes[0]["partuuid"]))

    def test_both_slots_resolve_but_health_and_release_trust_remain_unmeasured(self):
        for slot in ("a","b"):
            answer=boot.assess(self.record,**self.evidence(slot))
            self.assertEqual(answer.slot,slot)
            self.assertEqual(answer.entry,f"blossom-{slot}.conf")
            self.assertEqual(answer.deployment_health,"unmeasured")
            self.assertEqual(answer.deployment_signature,"unverified")

    def test_injected_duplicate_kernel_tokens_escape_and_ambiguous_overmounts_refused(self):
        e=self.evidence()
        for bad in (dict(cmdline=e["cmdline"]+b" root=UUID=wrong"),dict(cmdline=e["cmdline"].replace(b"slot=A",b"slot=B")),
                    dict(cmdline=e["cmdline"].replace(b" rw ",b" rootflags=subvol=other ")),
                    dict(mountinfo=e["mountinfo"]+b"\n"+e["mountinfo"].splitlines()[0]),
                    dict(mountinfo=e["mountinfo"].replace(b" / / ", b" /alternate / ")),
                    dict(mountinfo=e["mountinfo"].replace(b" /state ",b" /fake ")),
                    dict(mountinfo=e["mountinfo"].replace(b" /efi rw - vfat",b" /efi rw - ext4")),
                    dict(mountinfo=e["mountinfo"].replace(self.nodes[1]["maj:min"].encode(),self.nodes[2]["maj:min"].encode()))):
            with self.subTest(change=bad), self.assertRaises(boot.BootObservationError):
                boot.assess(self.record,**(e|bad))

    def test_wrong_or_counted_efi_entry_foreign_esp_and_invalid_variables_fail_closed(self):
        e=self.evidence()
        for change in (dict(selected_entry=efivar("blossom-b.conf")),dict(selected_entry=efivar("blossom-a+2.conf")),
                       dict(selected_entry=b""), dict(selected_entry=b"\0\0\0\0"+e["selected_entry"][4:]),
                       dict(selected_entry=e["selected_entry"][:-2]),dict(loader_partition=efivar(self.nodes[1]["partuuid"]))):
            with self.subTest(change=change),self.assertRaises(boot.BootObservationError):
                boot.assess(self.record,**(e|change))

    def test_inventory_rejects_clones_ambiguity_invalid_nodes_wrong_parents_and_bounds(self):
        base=self.inventory["blockdevices"][0]
        for inv in ({"blockdevices":[base,copy.deepcopy(base)]},{"blockdevices":[base,copy.deepcopy(self.nodes[2])]},
                    {"blockdevices":[dict(base,children=[{"unrecognized":True}])]},
                    {"blockdevices":[dict(self.nodes[2],children=[base])]},
                    {"blockdevices":[base,dict(self.nodes[0],uuid=["invalid"])]}):
            with self.subTest(inventory=inv),self.assertRaises(boot.BootObservationError):
                boot.assess(self.record,**(self.evidence()|{"inventory":json.dumps(inv).encode()}))
        with self.assertRaises(boot.BootObservationError):
            boot.assess(self.record,**(self.evidence()|{"inventory":b"x"*(boot.MAX_INVENTORY_BYTES+1)}))

        duplicate = self.evidence()["inventory"].replace(b'"type":', b'"type":"invalid","type":',1)
        with self.assertRaises(boot.BootObservationError):
            boot.assess(self.record,**(self.evidence()|{"inventory":duplicate}))

    def test_read_only_reader_uses_opened_state_proc_and_efi_roots_and_detects_drift(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as res:
            root=Path(temp)
            for name in ("state","proc", "efi"):
                (root/name).mkdir()
            (root/"proc"/str(os.getpid())).mkdir()
            state_device=(root/"state").stat().st_dev
            self.nodes[3]["maj:min"]=f"{os.major(state_device)}:{os.minor(state_device)}"
            data=self.evidence()
            (root/"proc/cmdline").write_bytes(data["cmdline"])
            mountinfo=root/"proc"/str(os.getpid())/"mountinfo"
            mountinfo.write_bytes(data["mountinfo"])
            (root/"efi"/boot.ENTRY_VARIABLE).write_bytes(data["selected_entry"])
            (root/"efi"/boot.ESP_VARIABLE).write_bytes(data["loader_partition"])
            fds=[os.open(root/name,os.O_RDONLY|os.O_DIRECTORY) for name in ("state","proc","efi")]
            for fd in fds: res.callback(os.close,fd)
            ident.publish(fds[0],self.record)
            self.assertEqual(boot.inspect(*fds,lambda:data["inventory"]).slot,"a")
            observations = iter((data["inventory"], b'{"blockdevices":[]}'))
            with self.assertRaisesRegex(boot.BootObservationError,"changed"):
                boot.inspect(*fds,lambda:next(observations))
            read=ident.read_record
            def change_after_sample(fd):
                marker=read(fd); mountinfo.write_bytes(data["mountinfo"]+b"\n"); return marker
            with patch.object(ident,"read_record",change_after_sample),self.assertRaisesRegex(boot.BootObservationError,"changed"):
                boot.inspect(*fds,lambda:data["inventory"])
            (root/"efi"/boot.ENTRY_VARIABLE).unlink()
            (root/"efi"/boot.ENTRY_VARIABLE).symlink_to(root/"untrusted")
            with self.assertRaises(OSError): boot.inspect(*fds,lambda:data["inventory"])

    def test_status_command_rejects_arguments_and_never_prints_disk_identifiers(self):
        answer = boot.assess(self.record, **self.evidence())
        output = io.StringIO()
        with patch.object(sys, "argv", ["blossom-boot-observe"]), redirect_stdout(output):
            with patch.object(boot, "observe_system", return_value=answer):
                self.assertEqual(boot.main(), 0)
            with patch.object(boot, "observe_system", side_effect=OSError("secret disk identifier")):
                self.assertEqual(boot.main(), 1)
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(rows[0], {"status": "observed", "slot": "a",
                                  "deployment_signature": "unverified", "deployment_health": "unmeasured"})
        self.assertEqual(rows[1], {"status": "unverified", "reason": "boot_identity_unavailable"})
        with patch.object(sys, "argv", ["blossom-boot-observe", "change"]), redirect_stderr(io.StringIO()):
            self.assertEqual(boot.main(), 2)

    def test_system_inventory_limits_output_and_handles_reader_failure(self):
        spawn = subprocess.Popen
        def launch(script):
            return lambda argv, **kwargs: spawn([sys.executable, "-c", script], **kwargs)
        for producer, expected in (("print('{}')", b"{}\n"), ("raise SystemExit(1)", None),
                                   ("import sys;sys.stdout.buffer.write(b'x'*1048577)", None)):
            with self.subTest(producer=producer), patch.object(boot.subprocess, "Popen", launch(producer)):
                if expected is None:
                    with self.assertRaises(boot.BootObservationError):
                        boot._system_inventory()
                else:
                    self.assertEqual(boot._system_inventory(), expected)
