#!/usr/bin/env python3
"""Verify AT-SPI exposes the complete maximum exact-effect preview."""

import argparse
import time


TIMEOUT_SECONDS = 10
NAME = "a" * 60 + ".txt"
CONTENT = "Z" * 4096
WORKSPACE = "/home/blossom/Workspace"
DESTINATION = f"{WORKSPACE}/{NAME}"
REQUEST = f"create {NAME} containing {CONTENT}"


def descendants(root):
    yield root
    for index in range(root.get_child_count()):
        child = root.get_child_at_index(index)
        if child is not None:
            yield from descendants(child)


def fixture_application(desktop, pid):
    if pid <= 0:
        raise ValueError("a positive fixture PID is required")
    for index in range(desktop.get_child_count()):
        app = desktop.get_child_at_index(index)
        if app is not None and app.get_process_id() == pid:
            return app
    return None


def wait_for(get_desktop, pid, name):
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        app = fixture_application(get_desktop(0), pid)
        if app is not None:
            for node in descendants(app):
                if node.get_name() == name:
                    return node
        time.sleep(0.1)
    raise AssertionError(f"fixture PID {pid} did not expose accessible object: {name}")


def require_exact(get_desktop, pid, name, expected):
    actual = wait_for(get_desktop, pid, name).get_description()
    if actual != expected:
        raise AssertionError(
            f"{name} was incomplete: expected {len(expected)} characters, got {len(actual)}"
        )
    if "…" in actual or "..." in actual:
        raise AssertionError(f"{name} contained an ellipsis")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pid", type=int, required=True, help="PID of the launched QML fixture")
    pid = parser.parse_args().pid
    if pid <= 0:
        parser.error("--pid must be positive")

    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    wait_for(Atspi.get_desktop, pid, "Approval required")
    for name, expected in (
        ("Original request", REQUEST),
        ("Full destination", DESTINATION),
        ("Destination folder", WORKSPACE),
        ("Content byte length", "4096 UTF-8 bytes"),
        ("Complete proposed content", CONTENT),
        ("Proposal source", "Parsed directly from your request"),
    ):
        require_exact(Atspi.get_desktop, pid, name, expected)


if __name__ == "__main__":
    main()
