"""Select or create a local qcow2 overlay without replacing saved guest data."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


def prepare(image: Path, disk: Path) -> None:
    image = image.resolve(strict=True)
    disk.parent.mkdir(parents=True, exist_ok=True)
    if not image.is_file():
        raise ValueError("The base image must be a regular file.")
    if not os.path.lexists(disk):
        # Publish only a complete image. A concurrent launch can win the link.
        with tempfile.TemporaryDirectory(prefix=".new-overlay-", dir=disk.parent) as temporary:
            new = Path(temporary) / "new.qcow2"
            subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2",
                            "-b", str(image), str(new)], check=True)
            try:
                os.link(new, disk)
            except FileExistsError:
                pass
    if not stat.S_ISREG(disk.lstat().st_mode) or disk.samefile(image):
        raise ValueError("The saved guest disk must be a separate regular overlay.")
    result = subprocess.run(["qemu-img", "info", "-f", "qcow2", "--output=json", str(disk)],
                            check=True, stdout=subprocess.PIPE, timeout=30)
    info = json.loads(result.stdout)
    backing = info.get("full-backing-filename")
    if (info.get("format") != "qcow2" or info.get("backing-filename-format") != "qcow2"
            or not isinstance(backing, str) or Path(backing).resolve(strict=True) != image):
        raise ValueError("The saved overlay belongs to a different base.")
    if image.stat().st_mtime_ns > disk.stat().st_mtime_ns:
        raise ValueError("The base image is newer than the saved overlay.")


if __name__ == "__main__":
    try:
        prepare(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Could not start the saved VM: {error} Restore its original base or "
                 "select a fresh BLOSSOM_ARM64_VM_STATE directory. The saved disk is preserved.")
