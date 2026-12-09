#!/usr/bin/python3
"""Exercise the installed clock settings service without changing a user's preferences."""
import json
import os
import subprocess


SERVICE = "org.blossomos.Desktop1"
OBJECT = "/org/blossomos/Desktop1"


def call(method, *args):
    result = subprocess.run(["busctl", "--user", "--json=short", "call", SERVICE, OBJECT,
                             SERVICE, method, *args], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)["data"][0]


def read_clock():
    return json.loads(bytes(call("ReadClockPreferences1")))


def main():
    if not os.environ.get("BLOSSOM_DISPOSABLE_OVERLAY"):
        raise SystemExit("Run only in a disposable overlay with BLOSSOM_DISPOSABLE_OVERLAY set.")
    original = read_clock()
    alternative = {"time": "12h" if original["time"] == "24h" else "24h",
                   "date": "iso" if original["date"] != "iso" else "local"}
    try:
        assert call("SetClockPreferences1", "ss", alternative["time"], alternative["date"]) is True
        assert read_clock() == alternative
        for time_format, date_format in [("24:00", "iso"), ("24h", "../outside")]:
            assert call("SetClockPreferences1", "ss", time_format, date_format) is False
            assert read_clock() == alternative
        subprocess.run(["systemctl", "--user", "restart", "blossom-desktop-launcher.service"], check=True)
        assert read_clock() == alternative, "clock settings changed after service restart"
        print(json.dumps({"original":original, "changed":alternative,
                          "service_restart_preserved":True, "invalid_writes_rejected":2}))
    finally:
        assert call("SetClockPreferences1", "ss", original["time"], original["date"]) is True
        assert read_clock() == original


if __name__ == "__main__":
    main()
