"""Launch the saved owner VM, offline by default."""
import json
import os
from pathlib import Path
import sys
from arm64_overlay import prepare
from qemu_desktop import desktop_command

ROOT = Path(__file__).resolve().parents[1]
DISK = ROOT / "daily.qcow2"


def main():
    try:
        command = desktop_command(sys.argv[1:])
    except ValueError as error:
        sys.exit(str(error))
    if not (ROOT / "evidence/package-verification.json").is_file() or not DISK.is_file():
        sys.exit("This local desktop is still being prepared.")
    record = json.loads((ROOT / "evidence/package-verification.json").read_bytes())
    if record.get("stage") != "verified" or record.get("base_sha256") != "df4db6c2c4e5de40cfb36993960d157114ee1dc91c3d217b08615aaa453938e3":
        sys.exit("The saved package evidence is incomplete.")
    ready = {
        "blossom-core-0.9.0-7-aarch64.pkg.tar.xz": "d0d788b754669a89b015f3c6cb74f18efad6abe01de22faccfa275baa1f7310c",
        "blossom-shell-0.9.0-18-aarch64.pkg.tar.xz": "7a4787edea9a39417041b1d5ee30868711887d9d5e9939870aa5caa6085d2cec",
        "blossom-model-runtime-b10775-1-aarch64.pkg.tar.zst": "5d3d9b12b7c4b541b5fcaed0ce1aab93fcb2e3eea138dd41cf707744a7b0ad0d",
    }
    if record.get("packages_sha256") != ready or record.get("core_source") != "54b67fa83428ff7f28eac1063e976e6bddcf1e3d":
        sys.exit("The saved package receipt differs from the verified installation.")
    if record.get("shell_source") != "983c01bee551b6d75b759588d136d3f99878d7be" or not (ROOT / "evidence/disposable-enrollment.json").is_file():
        sys.exit("The installed desktop and its first-login verification are still being prepared.")
    greeter_files = {
        "50-blossom-sessions.conf": "b8750a508a5a8f59d9fbcea5aea5b5a640e72306a78b565d7183f39f7861bebf",
        "blossom.desktop": "dda563df4956754db4005962ed870788531b59bf771ea4c5cf75ff06f362fd0e",
    }
    test = json.loads((ROOT / "evidence/disposable-enrollment.json").read_bytes())
    if (record.get("greeter_files_sha256") != greeter_files or test.get("greeter_files_sha256") != greeter_files
            or record.get("greeter_source") != "0c9cf2b0fe3035e5d79da09b48148a46901b7063"
            or test.get("packages_sha256") != ready or test.get("shell_source") != record["shell_source"]
            or test.get("painted_shell") is not True or test.get("result") != "passed" or test.get("compositor") != "labwc"
            or test.get("greeter_default") != "Blossom OS" or test.get("desktop_shell") != "active"
            or test.get("failed_system_units") != 0):
        sys.exit("The first-run desktop has not yet passed its local qualification.")
    try:
        base = Path((ROOT / "support/base-image.path").read_text().rstrip("\n"))
        if not base.is_absolute():
            sys.exit("The saved desktop needs the absolute path to its original base image.")
        info = base.stat()
    except (OSError, ValueError) as error:
        sys.exit(f"Could not locate the original base image: {error}")
    if (info.st_size, info.st_mtime_ns) != (record["base_bytes"], record["base_mtime_ns"]):
        sys.exit("The original base image has changed. Your saved desktop has been preserved.")
    os.environ["PATH"] = "/opt/homebrew/bin:/usr/bin:/bin"
    prepare(base, DISK)
    os.chdir(ROOT)
    os.execvp(command[0], command)

if __name__ == "__main__":
    main()
