import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forensics import evaluation


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "examples" / "evaluation" / "manifest.json"


class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = evaluation.evaluate(MANIFEST)
        cls.conditions = {(c["profile"], c["method"]): c for c in cls.report["conditions"]}

    def test_reproducibility_and_full_accounting(self):
        self.assertEqual(self.report, evaluation.evaluate(MANIFEST))
        self.assertEqual(self.report["case_count"], 7)
        self.assertEqual(self.report["original_task_groups"], 5)
        self.assertEqual(self.report["condition_evaluations"], 147)
        for c in self.conditions.values():
            self.assertEqual(c["attribution"]["cases"] + c["controls"]["cases"], 7)
            self.assertEqual(c["operational_failures"], 0)
            self.assertEqual(c["usage"]["model_calls"]["observed_sum"], 0)

    def test_positive_controls_and_abstention_denominators(self):
        rich = self.conditions["P0", "constraints"]
        self.assertEqual(rich["attribution"]["exact"], 4)
        self.assertEqual(rich["controls"], {"cases": 3, "status_matches": 3, "origin_claims": 0})
        sparse = self.conditions["P1", "constraints"]["attribution"]
        self.assertEqual(sparse["cases"], 4)
        self.assertEqual(sparse["coverage"], 0.0)
        self.assertIsNone(sparse["selective_error"])
        self.assertEqual(sparse["exact_agent_and_step_all_cases"], 0.0)

    def test_masked_and_pseudonymous_source_mapping(self):
        hidden = self.conditions["opaque_lookup", "constraints"]["hidden_origin_attribution"]
        self.assertEqual(hidden["cases"], 2)
        self.assertEqual(hidden["exact"], 0)
        p5 = self.conditions["P5", "constraints"]["attribution"]
        self.assertEqual(p5["exact"], 4)
        pair = self.report["comparisons"][0]["all_cases"]
        self.assertEqual((pair["cases"], pair["groups"]), (4, 3))
        self.assertEqual(len(pair["cluster_bootstrap_95"]), 2)

    def write_manifest(self, folder, cases=None):
        manifest = json.loads(MANIFEST.read_bytes())
        if cases is None:
            case = manifest["cases"][0]
            case["path"] = str((MANIFEST.parent / case["path"]).resolve())
            cases = [case]
        manifest.update(cases=cases, methods=["constraints"], profiles=["P0"], comparisons=[])
        destination = Path(folder) / "manifest.json"
        destination.write_text(json.dumps(manifest), encoding="utf-8")
        return destination

    def test_corrupted_pin_and_invalid_gold_fail_before_scoring(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.write_manifest(folder)
            spec = json.loads(path.read_text())
            spec["cases"][0]["gold"]["event_id"] = "nonexistent"
            path.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError, "Unresolved gold"):
                evaluation.evaluate(path)
            spec["cases"][0]["sha256"] = "0" * 64
            path.write_text(json.dumps(spec))
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                evaluation.evaluate(path)

    def test_unparseable_inputs_and_failed_investigators_count_as_misses(self):
        with tempfile.TemporaryDirectory() as folder:
            raw = b'{"broken'
            (Path(folder) / "source.json").write_bytes(raw)
            case = {"id": "broken", "path": "source.json", "sha256": hashlib.sha256(raw).hexdigest(),
                    "group": "unit", "gold": {"agent": "executor", "event_id": "e5"}}
            report = evaluation.evaluate(self.write_manifest(folder, [case]))
            self.assertTrue(report["results"][0]["failure_type"].startswith("input_rejection/"))
            self.assertEqual(report["conditions"][0]["attribution"]["exact_agent_and_step_all_cases"], 0)
            with patch.object(evaluation.diagnosis, "investigate", side_effect=TimeoutError):
                report = evaluation.evaluate(self.write_manifest(folder))
            self.assertEqual(report["conditions"][0]["operational_failures"], 1)
            self.assertEqual(report["conditions"][0]["attribution"]["cases"], 1)

    def test_gold_not_passed_to_investigator(self):
        seen = []
        real_investigate = evaluation.diagnosis.investigate

        def audited(view, **options):
            seen.append(view)
            self.assertEqual(options, {"method": "constraints"})
            for key in ("gold", "mistake_agent", "mistake_step", "expected_status", "group", "path"):
                self.assertNotIn(key, view)
            return real_investigate(view, **options)

        with tempfile.TemporaryDirectory() as folder, patch.object(evaluation.diagnosis, "investigate", side_effect=audited):
            report = evaluation.evaluate(self.write_manifest(folder))
        self.assertEqual(len(seen), 1)
        self.assertEqual(report["conditions"][0]["operational_failures"], 0)

    def test_who_when_single_call_uses_visible_history_and_independent_gold(self):
        from forensics import model

        trace = {"question": "Which delivery note was filed?", "history": [
            {"role": "user", "name": "user", "content": "Check the delivery note."},
            {"role": "assistant", "name": "planner", "content": "I selected note B."}],
            "mistake_agent": "SEALED_ANNOTATOR_NOTE", "mistake_step": 1, "ground_truth": "SEALED_TASK_ANSWER"}
        raw = json.dumps(trace).encode()
        captured = []
        mock_response = {"decision": "origin", "primary": "2.data.text", "also": [],
                         "title": "The handoff names B", "detail": "The planner recorded the selected note.",
                         "alternative": "", "request": ""}

        def local_replies(port, path, payload, deadline):
            if path == "/api/show":
                return {"model_info": {"general.architecture": "fixture"}}
            self.assertEqual((port, path), (11434, "/api/chat"))
            captured.append(payload["messages"][-1]["content"])
            return {"message": {"content": json.dumps(mock_response)}, "done": True, "model": "fixture:local",
                    "prompt_eval_count": 100, "eval_count": 20}

        with tempfile.TemporaryDirectory() as folder, patch.object(model, "_request", side_effect=local_replies):
            (Path(folder) / "history.json").write_bytes(raw)
            case = {"id": "history", "group": "task", "path": "history.json", "format": "who_when",
                    "sha256": hashlib.sha256(raw).hexdigest(), "gold": {"agent": "planner", "event_id": "turn-1"}}
            path = self.write_manifest(folder, [case])
            manifest = json.loads(path.read_text())
            manifest["methods"] = [{"name": "whole_trace", "method": "single_call", "options": {"model": "fixture:local"}}]
            path.write_text(json.dumps(manifest))
            report = evaluation.evaluate(path)
        self.assertEqual(len(captured), 1)
        self.assertNotIn("SEALED_", captured[0])
        self.assertNotIn("mistake_step", captured[0])
        row = report["results"][0]
        self.assertEqual(row["candidate"], {"event_id": "turn-1", "agent": "planner"})
        self.assertEqual(row["verified_citations"], [{"event_id": "turn-1", "field": "data.text"}])
        self.assertTrue(row["exact_match"])
        self.assertEqual(row["usage"]["input_tokens"], 100)

    def test_bootstrap_resamples_complete_original_groups(self):
        def pair(group, delta):
            return ({"group": group, "exact_match": delta == 1}, {"exact_match": delta == -1})

        # A doubled group with opposite outcomes always contributes a net zero.
        two_groups = [pair("a", 1), pair("a", -1), pair("b", 0)]
        stats = evaluation._paired_scores(two_groups, {"seed": 12, "samples": 200})
        self.assertEqual(stats["cluster_bootstrap_95"], [0, 0])
        self.assertIsNone(evaluation._paired_scores(two_groups[:2], {"seed": 12, "samples": 200})["cluster_bootstrap_95"])


if __name__ == "__main__":
    unittest.main()
