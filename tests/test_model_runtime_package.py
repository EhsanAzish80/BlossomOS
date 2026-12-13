import subprocess
import sys
import unittest
import importlib.util
import json
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/package_llama_cpp_runtime.py"
REGISTRY_ROOT = ROOT / "system/model-runtime/registry"
RUNTIME_PKGBUILD = ROOT / "distribution/packages/blossom-model-runtime/PKGBUILD"
QUALITY_WORKFLOW = ROOT / ".github/workflows/quality.yml"


class ModelRuntimePackageTests(unittest.TestCase):
    def run_script(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            cwd=ROOT,
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

    def test_embedded_registries_match_split_records(self) -> None:
        for architecture in ("x86_64", "aarch64"):
            verification = self.run_script("--architecture", architecture, "--verify-lock")
            self.assertEqual(verification.returncode, 0, verification.stdout)
            emitted = self.run_script("--architecture", architecture, "--emit-registry")
            self.assertEqual(emitted.returncode, 0, emitted.stdout)
            registry = REGISTRY_ROOT / f"llama-cpp-cpu-{architecture}.profile.json"
            self.assertEqual(emitted.stdout.rstrip("\n").encode(), registry.read_bytes().rstrip(b"\n"))

    def test_self_built_default_binds_official_source_and_output(self) -> None:
        spec = importlib.util.spec_from_file_location("model_packager", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        model = module.load_lock("aarch64")["model"]
        self.assertEqual(model["project"], "Qwen/Qwen3-1.7B")
        self.assertIsNone(model["url"])
        self.assertEqual(model["build"]["quantization"], "Q4_K_M")
        for item in model["build"]["source_files"]:
            self.assertEqual(len(item["sha256"]), 64)
            if item.get("publisher_lfs_sha256"):
                self.assertEqual(item["sha256"], item["publisher_lfs_sha256"])
        profile = json.loads(module.registry_bytes(module.load_lock("aarch64")))
        self.assertEqual(profile["model_files"][0]["sha256"], model["sha256"])
        args = profile["executable_arguments"]
        self.assertEqual(args[args.index("--ctx-size") + 1], "8192")
        self.assertEqual(args[args.index("--parallel") + 1], "1")
        self.assertEqual(args[args.index("--threads") + 1], "4")
        self.assertIn("--jinja", args)
        self.assertEqual(args[args.index("--reasoning-budget") + 1], "0")
        self.assertEqual({p.name for p in REGISTRY_ROOT.glob("*.model.json")}, {"qwen3-1.7b-q4_k_m.model.json"})
        original = module.MODEL_PATH_RECORD.read_text()
        changed = json.loads(original)
        changed["build"]["source_files"][0]["sha256"] = "not-a-digest"
        read_text = Path.read_text
        def altered(path, *args, **kwargs):
            return json.dumps(changed) if path == module.MODEL_PATH_RECORD else read_text(path, *args, **kwargs)
        with patch.object(Path, "read_text", altered), self.assertRaises(SystemExit):
            module.load_lock("aarch64")

    def test_quality_gate_verifies_both_architecture_records(self) -> None:
        workflow = QUALITY_WORKFLOW.read_text(encoding="utf-8")
        for architecture in ("x86_64", "aarch64"):
            self.assertIn(
                "python3 scripts/package_llama_cpp_runtime.py "
                f"--architecture {architecture} --verify-lock",
                workflow,
            )
        self.assertNotIn(
            "python3 scripts/package_llama_cpp_runtime.py --verify-lock",
            workflow,
        )

    def test_receipts_bind_shared_model_and_architecture_runtime(self) -> None:
        specification = importlib.util.spec_from_file_location("llama_packager", SCRIPT)
        module = importlib.util.module_from_spec(specification)
        assert specification.loader is not None
        specification.loader.exec_module(module)
        receipts = {
            architecture: module.receipt(module.load_lock(architecture), "a" * 64)
            for architecture in ("x86_64", "aarch64")
        }
        self.assertEqual(
            receipts["x86_64"]["model_record_sha256"],
            receipts["aarch64"]["model_record_sha256"],
        )
        self.assertNotEqual(
            receipts["x86_64"]["runtime_record_sha256"],
            receipts["aarch64"]["runtime_record_sha256"],
        )
        self.assertEqual(receipts["x86_64"]["architecture"], "x86_64")
        self.assertEqual(receipts["aarch64"]["architecture"], "aarch64")

    def test_builder_requires_the_complete_closed_input_set(self) -> None:
        incomplete = self.run_script("--architecture", "aarch64", "--runtime-archive", "/tmp/not-an-archive")
        self.assertNotEqual(incomplete.returncode, 0)
        self.assertIn("all five closed package paths are required", incomplete.stdout)

    def test_runtime_package_binds_but_does_not_own_core_gateway(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        pkgbuild = RUNTIME_PKGBUILD.read_text(encoding="utf-8")
        self.assertNotIn(
            'copy_exact(gateway, output / "usr/lib/blossom-os/blossom-model-gateway"',
            source,
        )
        self.assertIn("'blossom-core'", pkgbuild)
        self.assertIn("runtime package must not own the blossom-core gateway", source)


if __name__ == "__main__":
    unittest.main()
