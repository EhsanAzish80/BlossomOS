#!/usr/bin/env python3
"""Keep the desktop launcher a fixed, session-local allowlist."""

from pathlib import Path
import configparser

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "system" / "desktop-launcher"
BUS_NAME = "org.blossomos.Desktop1"
OBJECT = "/org/blossomos/Desktop1"
BINARY = "/usr/lib/blossom-os/blossom-desktop-launcher"
UNIT = "blossom-desktop-launcher.service"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    expected = {"CMakeLists.txt", "main.cpp", UNIT, f"{BUS_NAME}.service"}
    require({path.name for path in LAUNCHER.iterdir()} == expected,
            "unexpected desktop launcher surface")

    activation = configparser.ConfigParser()
    activation.optionxform = str
    activation.read(LAUNCHER / f"{BUS_NAME}.service")
    section = activation["D-BUS Service"]
    require(section.get("Name") == BUS_NAME, "desktop activation bus name drift")
    require(section.get("Exec") == BINARY, "desktop activation executable drift")
    require(section.get("SystemdService") == UNIT, "desktop activation unit drift")

    unit = (LAUNCHER / UNIT).read_text()
    for value in [
        "PartOf=graphical-session.target",
        "Type=dbus",
        f"BusName={BUS_NAME}",
        f"ExecStart={BINARY}",
        "NoNewPrivileges=yes",
        "ProtectSystem=strict",
        "ProtectHome=read-only",
        "StateDirectory=blossom-os",
        "StateDirectoryMode=0700",
        "UMask=0077",
        "RestrictSUIDSGID=yes",
        "RestrictAddressFamilies=AF_UNIX",
    ]:
        require(value in unit, f"missing desktop launcher boundary: {value}")
    require("[Install]" not in unit, "desktop launcher must remain D-Bus activated")

    source = (LAUNCHER / "main.cpp").read_text()
    for value in [
        f'"{BUS_NAME}"',
        f'"{OBJECT}"',
        "bool Launch1(const QString &action)",
        "QByteArray QuickStatus1() const",
        "QByteArray QuickStatus2() const",
        "bool SetOutputVolume1(int percent)",
        "if (percent < 0 || percent > 100) return false;",
        "bool OnboardingRequired1() const",
        "bool CompleteOnboarding1()",
        'QStringLiteral("/onboarding-complete")',
        'marker.write("schema=1\\n")',
        "const QFileInfo executable(targetProgram)",
        "executable.isFile()",
        "executable.isExecutable()",
        'QStringLiteral("/usr/bin/systemd-run")',
        'QStringLiteral("--user")',
        'QStringLiteral("--collect")',
        'QStringLiteral("--wait")',
        'QStringLiteral("--unit=blossom-installer")',
        'QStringLiteral("/usr/bin/nmcli")',
        'QStringLiteral("/usr/bin/wpctl")',
        'QStringLiteral("/usr/bin/bluetoothctl")',
        'output.size() > 16 * 1024',
    ]:
        require(value in source, f"missing fixed desktop launcher binding: {value}")
    actions = ["terminal", "files", "browser", "editor", "settings", "network", "audio",
               "bluetooth", "audio-mute", "audio-down", "audio-up", "notifications", "lock",
               "logout", "installer", "restart", "poweroff"]
    launch_source = source[source.index("bool Launch1("):]
    for action in actions:
        require(launch_source.count(f'action == QStringLiteral("{action}")') == 1,
                f"desktop action drift: {action}")
    for value in ('QStringLiteral("--property=Type=exec")', "launchJob.start(program, launchArguments)",
                  "launchJob.waitForFinished(4000)", "launchJob.exitCode() == 0"):
        require(value in source, f"desktop launcher must observe the user manager's result: {value}")
    for value in ('QStringLiteral("/usr/bin/gnome-session-quit")',
                  'QStringLiteral("--logout")',
                  'QStringLiteral("/usr/bin/loginctl"), QStringLiteral("lock-session")'):
        require(value in source, f"native GNOME session action missing: {value}")
    for value in ["m_installerProcess", "waitForStarted(2000)", "waitForFinished(1500)",
                  "Blossom installer exited during startup"]:
        require(value in source, f"installer launch observation is incomplete: {value}")
    require(source.count("QProcess process;") == 1 and
            "process.waitForStarted(500)" in source and "process.waitForFinished(1000)" in source,
            "desktop status probes must use one bounded process boundary")
    require("else return false;" in source,
            "unknown desktop actions must fail closed")
    require(source.count("STATE_DIRECTORY") == 3 and "/clock-preferences.json" in source,
            "clock and onboarding state must use only the systemd-owned state directory")
    for value in ["system(", "popen(", "/bin/sh", "sh -c", "bash -c", "QDBusMessage"]:
        require(value not in source, f"forbidden desktop launcher authority: {value}")


if __name__ == "__main__":
    main()
