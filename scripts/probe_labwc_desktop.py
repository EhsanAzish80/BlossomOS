#!/usr/bin/env python3
"""Probe the installed labwc desktop from the graphical user's systemd manager."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import time


def command(*args):
    return subprocess.check_output(args, timeout=8, env={**os.environ, "LC_ALL": "C"})


@contextmanager
def display_peer(runtime, display, expected_uid):
    if not re.fullmatch(r"wayland-[0-9]{1,10}", display):
        raise ValueError("missing or invalid user-manager WAYLAND_DISPLAY")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(3)
        client.connect(str(runtime / display))
        credentials = client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid, uid, _ = struct.unpack("3i", credentials)
        if uid != expected_uid or pid <= 0:
            raise ValueError("unexpected display peer UID or PID")
        def start_time():
            return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19])
        start = start_time()
        if start <= 0:
            raise ValueError("invalid display peer start time")
        yield pid, uid, start
        if start_time() != start:
            raise ValueError("display peer changed during qualification")


def current_output(report):
    # wlr-randr emits one unindented output heading followed by its fields.
    for block in re.split(r"\n(?=\S)", report):
        lines = block.splitlines()
        if not lines or not re.search(r"^\s+Enabled: yes$", block, re.M):
            continue
        mode = re.search(r"^\s+(\d+)x(\d+) px,[^\n]*\([^)]*\bcurrent\b[^)]*\)", block, re.M)
        scale = re.search(r"^\s+Scale: ([\d.]+)$", block, re.M)
        if mode and scale:
            width, height = map(int, mode.groups())
            ratio = float(scale[1])
            if width >= 1024 and height >= 720 and 0.75 <= ratio <= 4:
                return lines[0].split()[0], f"{width}x{height}@{ratio:g}"
    raise ValueError("no enabled output meets the required mode and scale")


def read_frame(name):
    frame = command("grim", "-o", name, "-s", "0.5", "-t", "ppm", "-")
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", frame)
    if not header:
        raise ValueError("compositor capture did not return a PPM")
    width, height = map(int, header.groups())
    pixels = memoryview(frame)[header.end():]
    if width < 128 or height < 128 or len(pixels) != width * height * 3:
        raise ValueError("compositor capture has inconsistent geometry")
    return width, height, pixels


def check_regions(shown, stopped):
    width, height, before = shown
    if stopped[:2] != (width, height):
        raise ValueError("display geometry changed during the shell probe")
    after = stopped[2]
    # Coordinates are in half-scale logical pixels (grim -s 0.5). The top
    # bar is 52 logical px high; the 72 px dock has a 14 px bottom margin.
    regions = [
        ("top-bar", 0, 0, min(width, 120), 26, True),
        ("dock", width // 2 - 80, height - 43, width // 2 + 80, height - 7, True),
        ("background", 0, height // 3, width // 12, height * 2 // 3, False),
    ]
    for name, left, top, right, bottom, controls in regions:
        colors = set()
        for y in range(top, bottom):
            for x in range(left, right):
                offset = 3 * (y * width + x)
                rgb = bytes(before[offset:offset + 3])
                if rgb != after[offset:offset + 3]:
                    colors.add(rgb)
        # Text and glyphs generate many levels. Background may be dimmed by
        # the welcome layer, but must still show a different shaded surface.
        if len(colors) < (16 if controls else 2):
            raise ValueError(f"insufficient shell-owned pixel detail in {name}")


def check_shell_rendering(name):
    service = "blossom-desktop-shell.service"
    command("systemctl", "--user", "is-active", "--quiet", service)
    shown = read_frame(name)
    try:
        command("systemctl", "--user", "stop", service)
        time.sleep(0.4)
        stopped = read_frame(name)
        check_regions(shown, stopped)
    finally:
        command("systemctl", "--user", "start", service)
    # Type=exec only proves that Quickshell started. Require the same regions
    # to render again after restart; compare against the stopped compositor.
    for attempt in range(10):
        try:
            check_regions(read_frame(name), stopped)
            return
        except ValueError:
            if attempt == 9:
                raise
            time.sleep(0.3)


def render():
    uid = os.getuid()
    if uid != 1000:
        raise ValueError("desktop capture must run as the graphical test user")
    display = os.environ.get("WAYLAND_DISPLAY", "")
    with display_peer(Path(os.environ["XDG_RUNTIME_DIR"]), display, uid) as identity:
        interfaces = set(re.findall(r"interface:\s*'([^']+)'", command("wayland-info").decode()))
        if not {"zwlr_layer_shell_v1", "zwlr_output_manager_v1"} <= interfaces:
            raise ValueError("required compositor protocol missing")
        name, mode = current_output(command("wlr-randr").decode())
        check_shell_rendering(name)
    print(json.dumps({"display": display, "peer": identity, "mode": mode}))


def verify_render(record, graphical_session, session_process_identity):
    if os.geteuid() != 0:
        raise ValueError("root qualification service required to verify the display")
    uid = 1000
    if (not isinstance(record, dict) or set(record) != {"display", "peer", "mode"}
            or not isinstance(record["peer"], list) or len(record["peer"]) != 3
            or not all(type(field) is int for field in record["peer"])
            or not re.fullmatch(r"[0-9]{1,5}x[0-9]{1,5}@[0-9]{1,2}(?:\.[0-9]{1,8})?", record["mode"])):
        raise ValueError("invalid desktop renderer record")
    with display_peer(Path("/run/user/1000"), record["display"], uid) as identity:
        pid, _, start = identity
        if list(identity) != record["peer"]:
            raise ValueError("desktop renderer peer does not match independently connected socket")
        session_id, leader = graphical_session(uid)
        if session_process_identity(Path("/proc"), uid, session_id, leader) != (pid, start):
            raise ValueError("desktop peer is outside the verified graphical session")
        executable = Path(f"/proc/{pid}/exe")
        if os.readlink(executable) != "/usr/bin/labwc" or not executable.samefile("/usr/bin/labwc"):
            raise ValueError("display peer is not the installed labwc executable")
    print(f"BLOSSOM_ARM64_DESKTOP_PEER pid={pid} uid={uid} start={start}")
    print(f"BLOSSOM_ARM64_DESKTOP_READY compositor=labwc display={record['mode']} "
          "top_bar=pixel_delta dock=pixel_delta background=pixel_delta")


if __name__ == "__main__":
    if sys.argv[1:] == ["--verify-render"]:
        from qualify_trusted_approval_pam import graphical_session, session_process_identity

        data = sys.stdin.buffer.read(1025)
        if len(data) > 1024:
            raise ValueError("desktop renderer record exceeds limit")
        verify_render(json.loads(data), graphical_session, session_process_identity)
    elif len(sys.argv) == 1:
        render()
    else:
        raise SystemExit("unexpected desktop probe argument")
