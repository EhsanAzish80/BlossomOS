from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "system/shell/tests/check_exact_effect_accessibility.py"
spec = spec_from_file_location("exact_effect_accessibility", SOURCE)
checker = module_from_spec(spec)
spec.loader.exec_module(checker)


class Accessible:
    def __init__(self, pid=0, name="", value="", children=()):
        self.pid, self.name, self.value, self.children = pid, name, value, children

    def get_process_id(self):
        return self.pid

    def get_child_count(self):
        return len(self.children)

    def get_child_at_index(self, i):
        return self.children[i]

    def get_name(self):
        return self.name

    def get_description(self):
        return self.value


class TargetTests(unittest.TestCase):
    def test_hidden_host_and_fixture_export_the_same_field(self):
        decoy = Accessible(468, children=[Accessible(name="Original request", value="Fixed system request")])
        real = Accessible(632, children=[Accessible(name="Original request", value=checker.REQUEST)])
        lookup = lambda _: Accessible(children=[decoy, real])
        checker.require_exact(lookup, 632, "Original request", checker.REQUEST)
        with self.assertRaisesRegex(AssertionError, "incomplete"):
            checker.require_exact(lookup, 468, "Original request", checker.REQUEST)

    def test_unrelated_application_cannot_supply_missing_fixture_field(self):
        decoy = Accessible(468, children=[Accessible(name="Full destination", value=checker.DESTINATION)])
        lookup = lambda _: Accessible(children=[decoy, Accessible(632)])
        for pid in (632, 846):
            with patch.object(checker.time, "monotonic", side_effect=[0, 0, 12]), \
                    patch.object(checker.time, "sleep"), self.assertRaisesRegex(AssertionError, str(pid)):
                checker.require_exact(lookup, pid, "Full destination", checker.DESTINATION)

    def test_zero_is_not_a_target_pid(self):
        with self.assertRaises(ValueError):
            checker.fixture_application(Accessible(), 0)
