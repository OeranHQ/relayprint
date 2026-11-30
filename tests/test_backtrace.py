import json
import unittest
from unittest.mock import patch

from forensics import backtrace
from forensics.diagnosis import investigate, validate_findings
from forensics.evidence import build_view, normalize


def case(size=18):
    events = [
        {
            "id": f"t{i}",
            "kind": "message",
            "agent": f"worker-{i % 3}",
            "data": {"text": f"Record {i}. We reviewed the parcel."},
        }
        for i in range(size)
    ]
    events[1]["data"]["text"] = "Please retrieve the destination for order 12."
    events[2]["data"]["text"] = "Next speaker Retriever"
    events[3]["data"]["text"] = "I typed 'order 21'.\nAutomatic OCR of the page screenshot:\nParcel B."
    events[5]["data"]["text"] = 'Updated Ledger:\n  "reason": "Use parcel B for this order."'
    events[13]["data"]["text"] = "The parcel was delivered to B."
    return {
        "events": events,
        "contract": {"objective": "Deliver order 12."},
        "secret_gold": "HIDDEN_EVALUATOR_LABEL",
    }


def view(size=18, profile="P0"):
    return build_view(normalize(json.dumps(case(size)).encode()), profile)


class BacktraceTests(unittest.TestCase):
    def run_case(self, record=None, stop_at_anchor=False, bad_parent=False, earlier_effect=False):
        record = record or view()
        calls = []

        def respond(port, path, payload, deadline):
            if path == "/api/show":
                return {"model_info": {"general.architecture": "fixture"}}
            prompt = payload["messages"][0]["content"]
            user = payload["messages"][1]["content"]
            self.assertNotIn("HIDDEN_EVALUATOR_LABEL", user)
            self.assertLessEqual(len(backtrace.local._encoded(payload["messages"])), backtrace.prior.LIMIT)
            data = json.loads(user)
            fields = payload["format"]["properties"]
            calls.append(prompt)
            if prompt == backtrace.ANCHOR:
                out = {
                    "symptom": "none" if stop_at_anchor else "13",
                    "gap": "Wrong parcel.",
                    "checkpoints": [] if stop_at_anchor else ["3", "5"],
                }
            elif prompt == backtrace.WALK:
                at = data["current_turn"]
                choice = {13: "5", 5: "3", 3: "stop"}[at]
                allowed = fields["parent"]["enum"]
                self.assertTrue(all(int(v) < at for v in allowed if v.isdigit()))
                out = {"parent": "17" if bad_parent else choice, "transfer": "The next actor adopted B."}
            elif prompt == backtrace.EXCHANGE:
                out = {"handoff": "1", "transfer": "The returned parcel was taken from a different order."}
            else:

                def key(field, prefix):
                    return next(k for k in fields[field]["enum"] if k.startswith(prefix))

                out = {
                    "origin": key("origin", "3/data.text"),
                    "effect": key("effect", ("1" if earlier_effect else "5") + "/data.text"),
                    "mechanism": "execution",
                    "reason": "The lookup selected order 21; the next decision used its parcel.",
                    "missing": "Obtain the lookup receipt.",
                }
            return {
                "done": True,
                "message": {"content": json.dumps(out)},
                "prompt_eval_count": 100,
                "eval_count": 10,
            }

        with patch.object(backtrace.local, "_request", side_effect=respond):
            result = investigate(record, "backtrace", model="fixture")
        return result, calls

    def test_monotone_backtrace_preserves_actor_step_and_exact_source_spans(self):
        record = view()
        result, calls = self.run_case(record)
        self.assertEqual(result["usage"]["backward_path"], ["t13", "t5", "t3"])
        finding = result["findings"][0]
        self.assertEqual((finding["event_id"], finding["agent"]), ("t3", "worker-0"))
        self.assertEqual(result["usage"]["model_calls"], 6)
        self.assertEqual(result["usage"]["input_tokens"], 600)
        self.assertEqual(len(calls), 6)
        self.assertEqual(result["usage"]["focus_handoff"], ["t1", "t3", "t4"])
        self.assertEqual(result["backtrace"]["proposed_links"][0]["basis"], "model_inference")
        validate_findings(record, result)
        finding["evidence"][0]["value"] = "not a source quote"
        with self.assertRaises(ValueError):
            validate_findings(record, result)

    def test_abstention_and_invalid_parent_are_distinct(self):
        result, _ = self.run_case(stop_at_anchor=True)
        self.assertEqual(result["status"], "insufficient_evidence")
        result, _ = self.run_case(bad_parent=True)
        self.assertEqual(result["error_type"], "invalid_output")
        result, _ = self.run_case(earlier_effect=True)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertFalse(result["findings"])

    def test_source_spans_skip_web_metadata_and_retain_offsets(self):
        e = {
            "data": {
                "text": "I clicked 'Parcel'.\nHere is a screenshot of [private](url)\n"
                '"og:title": "dummy"\nAutomatic OCR of the page screenshot:\nDelivery address Parcel B.'
            }
        }
        e.update(kind="message", agent="Retriever")
        rows, refs = backtrace._rows([e | {"id": "t"}], {0}, {"parcel", "delivery", "address"}, 30, 3)
        joined = " ".join(rows[0][-1].values())
        self.assertNotIn("og:title", joined)
        self.assertIn("I clicked", joined)
        self.assertIn("Delivery", joined)
        for r in refs.values():
            self.assertEqual(r["value"], e["data"]["text"][r["start"] : r["end"]])

    def test_masks_and_gates(self):
        masked = view(profile="P2")
        with patch.object(
            backtrace.local, "_request", return_value={"model_info": {"general.architecture": "fixture"}}
        ):
            result = investigate(masked, "backtrace", model="fixture")
        self.assertEqual(result["status"], "insufficient_evidence")
        with patch.object(backtrace.local, "_request") as m:
            result = investigate(view(321), "backtrace", model="fixture")
            self.assertEqual(result["error_type"], "input_limit")
            m.assert_not_called()

    def test_declared_recipient_and_immediate_replan(self):
        events = [
            {
                "id": "a",
                "kind": "message",
                "agent": "manager",
                "data": {"role": "manager (-> researcher)", "text": "Please search."},
            },
            {
                "id": "b",
                "kind": "message",
                "agent": "researcher",
                "data": {"text": "I clicked the year filter."},
            },
            {
                "id": "c",
                "kind": "message",
                "agent": "manager",
                "data": {"text": "Updated Ledger: no result yet."},
            },
            {"id": "d", "kind": "context", "agent": "manager", "data": {"text": "Stalled.... Replanning..."}},
        ]
        self.assertEqual(backtrace._exchanges(events), [[0, 1, 2, 3]])
        events[1]["agent"] = "unrelated"
        self.assertEqual(backtrace._exchanges(events), [])

    def test_empty_ocr_marker_is_source_evidence(self):
        e = {
            "id": "browser",
            "kind": "message",
            "agent": "worker",
            "data": {
                "text": "I typed 'record search'.\nAutomatic OCR of the screenshot has detected the following text:\n<Image>"
            },
        }
        _, refs = backtrace._rows([e], {0}, set(), 100, 2)
        has_marker = [r for r in refs.values() if r["value"].startswith("Automatic OCR")]
        self.assertEqual(len(has_marker), 1)
        r = has_marker[0]
        self.assertEqual(r["value"], e["data"]["text"][r["start"] : r["end"]])

    def test_remote_weights_blocked(self):
        with patch.object(
            backtrace.local,
            "_request",
            return_value={"remote_host": "invalid", "model_info": {"general.architecture": "fixture"}},
        ) as m:
            result = investigate(view(), "backtrace", model="fixture")
            self.assertEqual(result["error_type"], "local_model_unconfirmed")
            self.assertEqual(m.call_count, 1)


if __name__ == "__main__":
    unittest.main()
