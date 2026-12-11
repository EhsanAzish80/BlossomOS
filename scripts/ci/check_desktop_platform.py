#!/usr/bin/env python3
"""Validate the source-only desktop platform integration contract."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)



def gnome_platform_contract():
    package = read("distribution/packages/blossom-shell/PKGBUILD")
    for dependency in ("gnome-shell", "gnome-session", "polkit"):
        require(dependency in package, f"GNOME dependency missing: {dependency}")
    for retired in ("Petal/", "50-blossom-fonts.conf", "IBM-Plex-OFL.txt"):
        require(retired not in package, f"retired global theme still shipped: {retired}")
    integration = read("distribution/packages/blossom-gnome-integration/PKGBUILD")
    for component in ("Appearance", "lock-policy", "blossom-gnome-approval-guard.service"):
        require(component in integration, f"GNOME integration missing: {component}")
    require("lock-enabled=true" in read("system/gnome/lock-policy/00-lock"),
            "GNOME native lock default missing")
    require("AutomaticLoginEnable=False" in read("scripts/distribution/build_gnome_arm64_image.sh"),
            "production GNOME image must not autologin")
    print("GNOME desktop platform source gate verified; physical profile remains pending")

gnome_platform_contract()
