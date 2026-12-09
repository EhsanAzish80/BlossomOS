#!/usr/bin/env python3
"""Check the real dock menu after compositor input. Run inside the desktop session."""
import argparse
import time

import gi

gi.require_version("Atspi", "2.0")
from gi.repository import Atspi


def children(node):
    for index in range(node.get_child_count()):
        candidate = node.get_child_at_index(index)
        if candidate is not None:
            yield candidate


def visible(node):
    state = node.get_state_set()
    return state.contains(Atspi.StateType.SHOWING) and state.contains(Atspi.StateType.VISIBLE)


def window_menu():
    desktop = Atspi.get_desktop(0)
    shells = [node for node in children(desktop) if node.get_name() == "quickshell"]
    if len(shells) != 1:
        raise AssertionError("expected one live Quickshell accessible tree")
    pending = list(children(shells[0]))
    while pending:
        node = pending.pop()
        if (node.get_role() == Atspi.Role.POPUP_MENU and node.get_name() == "Window controls"
                and visible(node)):
            return node
        pending.extend(children(node))
    return None


def check(first, focus, activate):
    menu = window_menu()
    if first == "hidden":
        assert menu is None, "dock menu is still showing"
        return
    assert menu is not None, "visible dock menu missing from accessibility tree"
    rows = list(children(menu))
    assert [r.get_name() for r in rows] == [first, "Close Window"], "wrong menu labels or order"
    focused = []
    for row in rows:
        assert visible(row) and row.get_role() == Atspi.Role.MENU_ITEM, "invisible or unlabelled action"
        assert row.get_state_set().contains(Atspi.StateType.ENABLED), "disabled menu action"
        assert row.get_n_actions() >= 1, "accessible menu item has no action"
        if row.get_state_set().contains(Atspi.StateType.FOCUSED):
            focused.append(row.get_name())
    assert focused == [focus], f"unexpected focused items {focused}"
    if activate:
        target = next(row for row in rows if row.get_name() == activate)
        assert target.do_action(0), "accessibility action was rejected"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", choices=["hidden", "Minimize", "Restore"])
    parser.add_argument("--focus", choices=["Minimize", "Restore", "Close Window"])
    parser.add_argument("--activate", choices=["Minimize", "Restore", "Close Window"])
    args = parser.parse_args()
    if args.first == "hidden" and (args.focus or args.activate):
        parser.error("hidden expects no focus or action")
    if args.activate and args.activate not in (args.first, "Close Window"):
        parser.error("action must be present in the expected menu")
    deadline = time.monotonic() + 5
    while True:
        try:
            check(args.first, args.focus or args.first, args.activate)
            break
        except AssertionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.1)
