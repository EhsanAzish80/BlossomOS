#!/usr/bin/env python3
"""Probe the installed labwc desktop from the graphical user's systemd manager."""

import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import time


def command(*args):
    return subprocess.check_output(args, timeout=8, env={**os.environ, "LC_ALL": "C"})


def check_socket(runtime, display):
    if not re.fullmatch(r"wayland-[0-9]+", display):
        raise ValueError("missing or invalid user-manager WAYLAND_DISPLAY")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(3)
        client.connect(str(runtime / display))
        credentials = client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        pid, uid, _ = struct.unpack("3i", credentials)
        if uid != os.getuid() or os.readlink(f"/proc/{pid}/exe") != "/usr/bin/labwc":
            raise ValueError("display socket peer is not the current user's installed labwc")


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


def main():
    check_socket(Path(os.environ["XDG_RUNTIME_DIR"]), os.environ.get("WAYLAND_DISPLAY", ""))
    interfaces = set(re.findall(r"interface:\s*'([^']+)'", command("wayland-info").decode()))
    if not {"zwlr_layer_shell_v1", "zwlr_output_manager_v1"} <= interfaces:
        raise ValueError("required compositor protocol missing")
    name, mode = current_output(command("wlr-randr").decode())
    check_shell_rendering(name)
    print(f"compositor=labwc display={mode} top_bar=pixel_delta dock=pixel_delta background=pixel_delta")


if __name__ == "__main__":
    main()
