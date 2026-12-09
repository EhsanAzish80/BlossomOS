"""Check the Firefox defaults shipped by blossom-shell using local package data."""
import json
import os
from pathlib import Path
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "system/shell/packaging/firefox-policies.json"
EXPECTED = {
    "DisableTelemetry": True,
    "DisableFirefoxStudies": True,
    "DontCheckDefaultBrowser": True,
    "OverrideFirstRunPage": "",
    "OverridePostUpdatePage": "",
    "SearchSuggestEnabled": False,
    "SearchEngines": {"Default": "DuckDuckGo", "DefaultPrivate": "DuckDuckGo"},
}


class FirefoxPrivacyTests(unittest.TestCase):
    def test_policy_contract_and_packaging(self):
        self.assertEqual(json.loads(POLICY_PATH.read_text()), {"policies": EXPECTED})
        package = (ROOT / "distribution/packages/blossom-shell/PKGBUILD").read_text()
        self.assertRegex(package, r'install -Dm0644 "\$repo_root/system/shell/packaging/firefox-policies\.json"\s*\\\s*"\$pkgdir/usr/lib/firefox/distribution/policies\.json"')
        for target in ("distribution/arm64-dev/packages.aarch64", "distribution/archiso/packages.x86_64"):
            self.assertIn("firefox", (ROOT / target).read_text().splitlines())

    @unittest.skipUnless(os.environ.get("BLOSSOM_FIREFOX_BROWSER_OMNI"),
                         "point BLOSSOM_FIREFOX_BROWSER_OMNI at the installed or unpacked browser/omni.ja")
    def test_policies_have_handlers_and_a_bundled_search_engine(self):
        with ZipFile(os.environ["BLOSSOM_FIREFOX_BROWSER_OMNI"]) as package:
            schema = json.loads(package.read("modules/policies/policies-schema.json"))
            handlers = package.read("modules/policies/Policies.sys.mjs").decode()
            engines = json.loads(package.read("defaults/settings/main/search-config-v2.json"))
        policies = json.loads(POLICY_PATH.read_text())["policies"]
        for policy, value in policies.items():
            definition = schema["properties"][policy]
            self.assertRegex(handlers, rf"(?m)^  {policy}: \{{", f"missing Firefox startup handler for {policy}")
            if isinstance(value, bool):
                self.assertEqual(definition["type"], "boolean")
            if isinstance(value, dict):
                self.assertLessEqual(set(value), set(definition["properties"]))
        engine_names = {item["base"]["name"] for item in engines["data"] if "name" in item.get("base", {})}
        self.assertIn(policies["SearchEngines"]["Default"], engine_names)
        self.assertIn(policies["SearchEngines"]["DefaultPrivate"], engine_names)
