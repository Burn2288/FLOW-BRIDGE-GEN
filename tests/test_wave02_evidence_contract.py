"""Independent evidence integration boundary; stdlib, no DB or real Telegram calls."""
import copy
import hashlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from verification.r1_wave02_evidence import main, validate_result

ROOT = Path(__file__).resolve().parents[1]
HEAD = "271fbfbc6fb312fac245b3fd4c859096b86cd0c2"
TREE = "8fd82be40a9de7651467cc097ddaebb1f2ad0270"
PACKAGE = ROOT / "docs/implementation/r1-implementation-01"


def pending():
    return {"results": [{
        "case": f"LX{i:02}", "status": "NOT_RUN", "classification": "NATIVE",
        "runtime_head": HEAD, "runtime_tree": TREE, "launch_mode": "none",
        "actors": [], "client": "UNRECORDED", "os": "UNRECORDED", "clicks": 0,
        "checks": [], "native_observed": False, "evidence_sha256": None,
    } for i in range(1, 13)]}


def reply_user_claim():
    doc = pending()
    doc["results"][0].update(
        status="PASS", launch_mode="reply", actors=["C", "D"],
        client="Telegram Desktop 7.4.7.0 SDK 9.6", os="Windows 10.0.19045",
        clicks=1, checks=["signed_user", "own_data", "user_scope"],
        native_observed=True, evidence_sha256="a" * 64,
    )
    return doc


class EvidenceContractTests(unittest.TestCase):
    def check(self, doc):
        return validate_result(doc, runtime_head=HEAD, runtime_tree=TREE)

    def test_explicit_unrun_matrix_is_reviewable_without_acceptance(self):
        self.assertEqual(self.check(pending()), [])

    def test_complete_native_claim_is_only_structurally_valid(self):
        self.assertEqual(self.check(reply_user_claim()), [])

    def test_non_native_classes_cannot_close_native_case(self):
        for kind in ("SYNTHETIC", "ISOLATED", "CI", "HTTP"):
            with self.subTest(kind=kind):
                doc = reply_user_claim()
                doc["results"][0]["classification"] = kind
                self.assertTrue(self.check(doc))

    def test_inline_and_extra_action_do_not_close_reply(self):
        for field, value in (("launch_mode", "inline"), ("clicks", 2), ("clicks", True)):
            with self.subTest(field=field, value=value):
                doc = reply_user_claim()
                doc["results"][0][field] = value
                self.assertTrue(self.check(doc))

    def test_lx07_rejects_only_post_consumption_proof(self):
        doc = pending()
        doc["results"][6].update(
            status="PASS", launch_mode="native-negative", actors=["C", "D"],
            client="Telegram Desktop 7.4.7.0", os="Windows 10", native_observed=True,
            evidence_sha256="b" * 64, checks=["copy_after_consumption_denied"],
        )
        self.assertIn("LX07: required checks missing", self.check(doc))
        doc["results"][6]["checks"].append("copy_before_consumption_denied")
        self.assertEqual(self.check(doc), [])

    def test_head_tree_coverage_and_artifact_are_required(self):
        for field, value in (("runtime_head", "1" * 40), ("runtime_tree", "2" * 40),
                             ("evidence_sha256", None), ("native_observed", False),
                             ("client", "Telegram"), ("os", "Windows"),
                             ("actors", ["A"]), ("checks", ["signed_user"])):
            with self.subTest(field=field):
                doc = reply_user_claim()
                doc["results"][0][field] = value
                self.assertTrue(self.check(doc))

    def test_missing_duplicate_unknown_cases_and_envelope_fail_closed(self):
        for change in (lambda d: d["results"].pop(),
                       lambda d: d["results"].__setitem__(1, copy.deepcopy(d["results"][0])),
                       lambda d: d["results"][0].update(case="LX99"),
                       lambda d: d.update(ready_for_final_audit=True)):
            doc = pending()
            change(doc)
            self.assertTrue(self.check(doc))

    def test_private_fields_urls_and_untyped_values_are_rejected(self):
        for field, value in (("initData", "private-proof"), ("url", "https://example.invalid/?token=private"),
                             ("actors", [123456789]), ("client", "https://private.invalid"),
                             ("checks", ["private-note"]), ("checks", None),
                             ("native_observed", 1), ("classification", []),
                             ("evidence_sha256", "https://private.invalid/artifact")):
            with self.subTest(field=field):
                doc = reply_user_claim()
                doc["results"][0][field] = value
                errors = self.check(doc)
                self.assertTrue(errors)
                self.assertNotIn("private", " ".join(errors))

    def test_real_controls_remain_observations_not_reply_pass(self):
        path = PACKAGE / "vds/evidence/native-closure/native-controls-20261203.json"
        original = path.read_bytes()
        controls = json.loads(original)
        # Published events establish both standard inline sessions A, and missing
        # signed initData on both research reply controls. No proof/IDs printed.
        sessions = [e for e in controls["events"] if e["event"] == "native_owner_session_created"]
        self.assertEqual({e["scope"] for e in sessions}, {"user", "admin"})
        self.assertTrue(all(e["session_created"] and e["standard_signature_and_replay_checks"] for e in sessions))
        reply = [e for e in controls["events"] if e["event"] == "native_launch_probe"]
        self.assertEqual({e["scope"] for e in reply}, {"user", "admin"})
        self.assertTrue(all(not e["session_created"] and not e["signature_valid"] for e in reply))
        doc = pending()
        for i, scope in enumerate(("user", "admin")):
            doc["results"][i].update(
                status="OBSERVED", launch_mode="inline", actors=["A"],
                client="Telegram Desktop 7.4.7.0 SDK 9.6", os="Windows 10.0.19045",
                clicks=1, native_observed=True, evidence_sha256=hashlib.sha256(original).hexdigest(),
            )
        self.assertEqual(self.check(doc), [])
        for record in doc["results"][:2]:
            record["status"] = "PASS"
        self.assertTrue(self.check(doc))
        self.assertEqual(path.read_bytes(), original)

    def test_cli_rejects_private_extra_field_without_echo_or_write(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            doc = pending()
            doc["results"][0]["initData"] = "DO_NOT_ECHO_PRIVATE"
            path.write_text(json.dumps(doc))
            original = path.read_bytes()
            result = subprocess.run(
                [sys.executable, str(ROOT / "verification/r1_wave02_evidence.py"),
                 str(path), "--runtime-head", HEAD, "--runtime-tree", TREE],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("DO_NOT_ECHO_PRIVATE", result.stdout + result.stderr)
            self.assertEqual(path.read_bytes(), original)

    def test_cli_explicitly_does_not_grant_acceptance(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"
            path.write_text(json.dumps(pending()))
            output = io.StringIO()
            with redirect_stdout(output):
                code = main([str(path), "--runtime-head", HEAD, "--runtime-tree", TREE])
            self.assertEqual(code, 0)
            self.assertIn("acceptance unchanged", output.getvalue())


if __name__ == "__main__":
    unittest.main()
