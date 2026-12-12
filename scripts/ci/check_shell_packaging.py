#!/usr/bin/env python3
"""Fail closed if the broker, desktop UI, or recovery package boundary drifts."""

from pathlib import Path
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / "system" / "shell"
PACKAGE = SHELL / "packaging"
BUS_NAME = "org.blossomos.Shell1"
BINARY = "/usr/lib/blossom-os/blossom-shell-service"
UNIT = "blossom-shell-broker@.service"
POLICY = "org.blossomos.shell.policy"
MODEL_EFFECT_ACTION = "org.blossomos.shell.approve-model-effect"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)






def check_unit() -> None:
    text = (PACKAGE / UNIT).read_text()
    required = ["BindsTo=user@%i.service", "After=user@%i.service", "RequiresMountsFor=/run/user/%i", "Type=simple", "ExecCondition=/usr/bin/test %i = 1000", "User=%i", "Group=%i", "SupplementaryGroups=blossom-ai", "Environment=HOME=/home/blossom", "Environment=XDG_RUNTIME_DIR=/run/user/%i", "Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/%i/bus", f"ExecStart={BINARY}", "Restart=no", "NoNewPrivileges=yes", "CapabilityBoundingSet=\n", "AmbientCapabilities=\n", "PrivateDevices=yes", "ProtectSystem=strict", "ProtectHome=tmpfs", "RestrictAddressFamilies=AF_UNIX AF_NETLINK", "MemoryDenyWriteExecute=yes", "IPAddressDeny=any"]
    for value in required:
        require(value in text, f"missing shell unit boundary: {value.strip()}")
    exposure = [line.strip() for line in text.splitlines()
                if line.strip().startswith(("BindPaths=", "BindReadOnlyPaths=", "ReadWritePaths=", "ReadOnlyPaths=", "ProtectHome="))]
    import re
    source = (ROOT / "core/blossom-core/src/folder_tools.rs").read_text()
    constant = re.search(r"pub const ROOT_NAMES:.*?= \[(.*?)\];", source, re.S)
    require(constant is not None, "one canonical folder-root list is required")
    roots = re.findall(r'"([A-Za-z]+)"', constant.group(1))
    expected = ["ProtectHome=tmpfs", "BindReadOnlyPaths=/run/user/%i/bus"] + [f"BindPaths=-/home/blossom/{root}" for root in roots] + ["BindPaths=/home/blossom/.local/share/Trash", "BindPaths=/home/blossom/.local/state/blossom/plan-journal"]
    require(exposure == expected, "broker must expose exactly the seven root binds and code-owned Trash/journal, never the whole home")
    reader = (PACKAGE / "blossom-application-reader@.service").read_text()
    socket = (PACKAGE / "blossom-application-reader.socket").read_text()
    for setting in ("User=blossom", "ProtectHome=read-only", "ProtectSystem=strict",
                    "NoNewPrivileges=yes", "CapabilityBoundingSet=", "RestrictAddressFamilies=AF_UNIX"):
        require(setting in reader.splitlines(), f"application reader sandbox drift: {setting}")
    for setting in ("ListenStream=/run/blossom-applications/reader.sock", "SocketMode=0600",
                    "SocketUser=blossom", "DirectoryMode=0755", "Accept=yes", "MaxConnections=8"):
        require(setting in socket.splitlines(), f"application reader socket drift: {setting}")
    require("[Install]" not in text, "checkpoint must not be enableable")
    families = [line.strip() for line in text.splitlines()
                if line.strip().startswith("RestrictAddressFamilies=")]
    require(families == ["RestrictAddressFamilies=AF_UNIX AF_NETLINK"],
            "shell service address-family boundary drift")
    require("RestrictSUIDSGID=" not in text,
            "RestrictSUIDSGID blocks Bubblewrap's required openat2 syscall")
    for value in ["User=root", "User=blossom-model-gateway", "sudo", "pkexec", "/bin/sh", "sh -c", "bash", "systemctl", "RestrictNamespaces=", "PrivateUsers="]:
        require(value not in text, f"forbidden shell package surface: {value}")














def check_polkit_helper_preset() -> None:
    preset = (PACKAGE / "50-blossom-core.preset").read_text()
    require(preset == "enable polkit-agent-helper.socket\n",
            "PolicyKit helper socket preset must remain exact and enabled")
    core_package = (ROOT / "distribution/packages/blossom-core/PKGBUILD").read_text()
    require("$pkgdir/usr/lib/systemd/system-preset/50-blossom-core.preset" in core_package,
            "blossom-core must ship the PolicyKit helper socket preset")
    shell_package = (ROOT / "distribution/packages/blossom-shell/PKGBUILD").read_text()
    require("'gnome-shell'" in shell_package and "'polkit'" in shell_package,
            "GNOME native PolicyKit agent must remain available")
    require("hyprpolkitagent" not in shell_package,
            "the crashing Hyprtoolkit PolicyKit agent must not return")
    for retired in ("ttf-ibm-plex","IBM-Plex-OFL.txt"):
        require(retired not in shell_package, "retired desktop design asset must not ship: "+retired)


def check_real_pam_qualification() -> None:
    driver = (ROOT / "scripts/qualify_trusted_approval_pam.py").read_text()
    orchestrator = (ROOT / "scripts/run_trusted_approval_pam_gate.py").read_text()
    for value in [
        'f"{self.compositor[0]},{self.compositor[1]}"',
        '"--notify-fd={ready_write}"',
        "pty.fork()",
        "os.O_APPEND",
        "os.fsync(descriptor)",
        '"prompt_count"',
        '"authentication_rate_limited"',
        '"cooldown_reset"',
        '"missing_agent"',
    ]:
        require(value in driver, f"real-PAM driver is missing: {value}")
    for value in [
        "secrets.token_urlsafe(32)",
        '["chpasswd"]',
        "pass_fds=(read_fd,)",
        '["passwd", "--lock", USER]',
        '"faillock", "--user", USER, "--reset"',
    ]:
        require(value in orchestrator, f"real-PAM orchestrator is missing: {value}")
    for forbidden in ["blossom:blossom", "PASSWORD=", "shell=True"]:
        require(forbidden not in driver + orchestrator,
                f"real-PAM qualification contains forbidden secret handling: {forbidden}")
    for path in [
        "scripts/qualify_trusted_approval_pam.py",
        "scripts/run_trusted_approval_pam_gate.py",
    ]:
        require((ROOT / path).is_file(),
                f"GNOME overlay qualification script missing: {path}")
    production_packages = (
        ROOT / "distribution/packages/blossom-core/PKGBUILD"
    ).read_text() + (ROOT / "distribution/packages/blossom-shell/PKGBUILD").read_text()
    require("qualify-trusted-approval-pam" not in production_packages,
            "real-PAM qualification driver must not ship in production packages")


def check_policy() -> None:
    root = ET.parse(PACKAGE / POLICY).getroot()
    actions = root.findall("action")
    require(len(actions) == 1, "shell policy action set must remain closed")
    action = actions[0]
    require(action.get("id") == MODEL_EFFECT_ACTION, "shell policy action drift")
    defaults = action.find("defaults")
    require(defaults is not None, "shell policy defaults missing")
    require(defaults.findtext("allow_any") == "no", "shell policy must deny remote callers")
    require(defaults.findtext("allow_inactive") == "no", "shell policy must deny inactive callers")
    require(defaults.findtext("allow_active") == "auth_self", "each active approval must authenticate")
    require(
        "auth_self_keep" not in (PACKAGE / POLICY).read_text(),
        "shell approval authentication must never be cached",
    )


def check_native_gnome_lock() -> None:
    # Native GNOME locking replaces the retired standalone backend.
    root = ROOT / "system/gnome/lock-policy"
    unit = (root/"blossom-gnome-lock-policy.service").read_text()
    for setting in ("Before=display-manager.service","NoNewPrivileges=yes","ProtectSystem=strict",
                    "ProtectHome=yes","CapabilityBoundingSet=","RestrictAddressFamilies=AF_UNIX"):
        require(setting in unit, "native policy helper boundary missing: "+setting)
    require("lock-enabled=true" in (root/"00-lock").read_text(), "system-wide lock default missing")
    require("Requires=blossom-gnome-lock-policy.service" in (root/"60-blossom-lock-policy.conf").read_text(),
            "GDM must require explicit policy setup")
    guard = (ROOT/"system/gnome/gnome-broker.conf").read_text()
    require("BindsTo=blossom-gnome-approval-guard.service" in guard and
            "ExecCondition=/usr/bin/test -f /run/blossom-gnome-approval/unlocked" in guard,
            "unlocked-session authority boundary missing")
    import sys
    sys.path.insert(0,str(ROOT))
    from tests.test_gnome_lock_policy import LockPolicy
    test=LockPolicy()
    test.test_short_faillock_is_explicit_bounded_and_idempotent()
    test.test_conflicting_admin_policy_is_not_overwritten()
    test.test_dconf_system_default_keeps_user_and_admin_priority()


def main() -> None:
    expected = {
        "README.md", UNIT, "blossom-application-reader.socket", "blossom-application-reader@.service",
        "firefox-policies.json", "50-blossom-core.preset", POLICY,
    }
    require(expected <= {path.name for path in PACKAGE.iterdir()}, "missing GNOME/broker package input")
    package = (ROOT/"distribution/packages/blossom-shell/PKGBUILD").read_text()
    require('cp -a "$repo_root/system/shell/packaging/' not in package,
            "unshipped historical units must not enter the package through a directory copy")
    check_unit()
    from check_gnome_security import main as native_security
    native_security()
    check_native_gnome_lock()
    check_polkit_helper_preset()
    check_real_pam_qualification()
    check_policy()


if __name__ == "__main__":
    main()
