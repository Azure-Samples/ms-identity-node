import copy
import unittest
from unittest.mock import patch

import updater as u


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.meta = {"name": u.PACKAGE, "version": "2.7.0", "engines": {"node": ">=16"}}

    def test_discovers_resolved_direct_version_only(self):
        manifest, lock = u.read(u.MANIFEST), u.read(u.LOCK)
        current = u.discover(manifest, lock)
        self.assertEqual(current, lock["packages"]["node_modules/" + u.PACKAGE]["version"])
        changed = copy.deepcopy(manifest)
        changed["dependencies"][u.PACKAGE] = "*"
        with self.assertRaises(ValueError):
            u.discover(changed, lock)

    def test_ready_current_and_overlap(self):
        self.assertEqual(u.decision("2.6.2", self.meta, False), "ready")
        self.assertEqual(u.decision("2.7.0", self.meta, False), "skip")
        self.assertEqual(u.decision("2.6.2", self.meta, True), "skip")

    def test_renamed_manifest_overlaps(self):
        with patch.object(u, "cmd", side_effect=['[[{"number":42}]]',
                '[[{"filename":"other","previous_filename":"App/package.json"}]]']):
            self.assertTrue(u.overlap("owner/repo"))

    def test_blocks_invalid_or_incompatible_candidate(self):
        for field, value in (("engines", {"node": ">=20"}), ("engines", {}),
                             ("version", "3.0.0-beta.1"), ("version", "1.0.0"), ("name", "other")):
            with self.subTest(value=value), self.assertRaises((ValueError, KeyError)):
                u.decision("2.6.2", {**self.meta, field: value}, False)

    def test_candidate_rejects_unrelated_lock_edit(self):
        manifest, lock = u.read(u.MANIFEST), u.read(u.LOCK)
        originals = [copy.deepcopy(manifest), copy.deepcopy(lock)]
        current = u.discover(manifest, lock)
        latest = ".".join(map(str, (*u.stable(current)[:2], u.stable(current)[2] + 1)))
        manifest["dependencies"][u.PACKAGE] = "^" + latest
        lock["packages"][""]["dependencies"] = manifest["dependencies"]
        package = lock["packages"]["node_modules/" + u.PACKAGE]
        package["version"] = latest
        plan = dict(status="ready", current=current, latest=latest, integrity=package["integrity"])
        def verify():
            with patch.object(u, "read", side_effect=[manifest, lock]), patch.object(u, "cmd", side_effect=[
                    "\n".join(u.FILES), *(u.json.dumps(original) for original in originals)]):
                u.validate(plan)
        verify()
        lock["packages"]["node_modules/express"]["version"] = latest
        with self.assertRaisesRegex(ValueError, "unrelated lock change"):
            verify()

    def test_release_must_document_all_supported_targets(self):
        u.check_support_table("2.7.0", "| 2.x.x | Active development | 16, 18, 20 |")
        for policy in ("missing", "| 2.x.x | Active | 18, 20 |", "| 2.x.x | Active | >=16 |"):
            with self.assertRaises(ValueError):
                u.check_support_table("2.7.0", policy)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PlannerTests)
    if not suite.countTestCases():
        raise SystemExit("Required planner tests missing")
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
