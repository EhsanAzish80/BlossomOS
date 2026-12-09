#!/usr/bin/env python3
"""Read-only post-install check for named Blossom build artifacts inside a Linux guest."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

CRITICAL = {
    "blossom-core": ("usr/lib/blossom-os/blossom-shell-service",
                     "usr/lib/systemd/system/blossom-shell-broker@.service"),
    "blossom-shell": ("usr/lib/blossom-os/blossom-shell-ui", "usr/lib/blossom-os/blossom-settings",
                      "usr/lib/blossom-os/blossom-desktop-launcher",
                      "usr/lib/qt6/qml/Blossom/Shell/libblossom-shell-client-plugin.so",
                      "usr/lib/qt6/qml/Blossom/Shell/libblossom-shell-client-pluginplugin.so",
                      "usr/share/blossom-os/shell/shell.qml", "usr/share/blossom-os/shell/CommandBar.qml",
                      "usr/share/blossom-os/shell/ApprovalPanel.qml", "usr/share/blossom-os/shell/ApplicationsPanel.qml",
                      "usr/share/blossom-os/shell/Settings.qml"),
    "blossom-model-runtime": ("usr/share/blossom-os/model-runtime-package.json",),
    "blossom-qualification": ("usr/lib/blossom-os/qualify-agent-pipeline",),
    "blossom-trusted-approval-qualification": ("usr/lib/blossom-os/probe-trusted-approval",),
}


class GateError(Exception):
    pass


def metadata(args):
    result = subprocess.run(["/usr/bin/pacman", *args], capture_output=True, text=True, timeout=30)
    fields = result.stdout.split()
    if result.returncode or len(fields) != 2:
        raise GateError("Could not read package metadata.")
    return tuple(fields)


def artifact_hashes(artifact, name):
    command = ["/usr/bin/bsdtar", "-xOf", str(artifact), ".MTREE"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            # makepkg's .MTREE is gzip-compressed independently of the outer archive.
            with gzip.GzipFile(fileobj=proc.stdout) as manifest:
                source = manifest.read(4 * 1024 * 1024 + 1)
        except (OSError, EOFError) as error:
            proc.kill()
            raise GateError(f"{name}: invalid package manifest.") from error
        if len(source) > 4 * 1024 * 1024:
            proc.kill()
            raise GateError(f"{name}: manifest exceeds size limit.")
        if proc.wait(timeout=60):
            raise GateError(f"{name}: cannot read package manifest.")
    checks = {}
    for line in source.splitlines():
        parts = line.split()
        if not parts or not parts[0].startswith(b"./"):
            continue
        path = parts[0][2:].decode("ascii", errors="replace")
        if any(part.startswith("._") or part in (".DS_Store", "__MACOSX") for part in path.split("/")):
            raise GateError(f"{name}: unexpected macOS metadata in package manifest.")
        if path not in CRITICAL[name]:
            continue
        # libarchive's mtree uses 'sha256digest='; retain only the exact hex value.
        digests = [item.partition(b"=")[2] for item in parts[1:] if item.startswith(b"sha256digest=")]
        if path in checks or len(digests) != 1 or not re.fullmatch(rb"[a-f0-9]{64}", digests[0]):
            raise GateError(f"{name}: ambiguous or invalid digest for {path}.")
        checks[path] = digests[0].decode("ascii")
    if set(checks) != set(CRITICAL[name]):
        raise GateError(f"{name}: missing critical files in the package manifest.")
    return checks


def verify(artifact, root=Path("/"), query=metadata, hashes=artifact_hashes):
    name, version = query(["-Qp", "--", str(artifact)])
    if name not in CRITICAL:
        raise GateError("Expected a supported Blossom package.")
    if query(["-Q", "--", name]) != (name, version):
        raise GateError(f"{name}: installed version differs from build artifact.")
    checks = hashes(artifact, name)
    for path, expected in checks.items():
        fd = os.open(root / path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as installed:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise GateError(f"{name}: {path} is not a regular installed file.")
            digest = hashlib.sha256()
            for piece in iter(lambda: installed.read(128 * 1024), b""):
                digest.update(piece)
            if digest.hexdigest() != expected:
                raise GateError(f"{name}: installed contents differ for {path}.")
    return {"package": name, "version": version, "checked": len(checks)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path, nargs="+", help="exact local makepkg archives installed in this VM")
    args = parser.parse_args()
    if sys.platform != "linux" or os.geteuid() != 0:
        raise GateError("Run as root in the disposable Linux guest so all service processes can be inspected.")
    results = [verify(artifact.resolve(strict=True)) for artifact in args.artifacts]
    # Keep the real /proc even if a caller inherited a test fixture variable.
    env = {k: v for k, v in os.environ.items() if k != "BLOSSOM_PROC_ROOT"}
    stale = subprocess.run(["/usr/bin/bash", str(Path(__file__).with_name("verify_no_stale_blossom_processes.sh"))],
                           env=env, capture_output=True, timeout=15)
    if stale.returncode:
        raise GateError("A running Blossom service still uses a replaced executable. Restart affected services and retry.")
    print(json.dumps({"packages":results,"stale_executables":0},sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (GateError, OSError, subprocess.SubprocessError) as error:
        print(str(error) if isinstance(error, GateError) else "Unable to verify the local package files.", file=sys.stderr)
        sys.exit(1)
