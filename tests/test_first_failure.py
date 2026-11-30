import json
import unittest
from unittest.mock import patch

from forensics import first_failure as method
from forensics.diagnosis import investigate, validate_findings
from forensics.evidence import normalize, build_view


def trace(count):
    events = [{"id": "ev-" + str(i), "agent": "actor-" + str(i % 3), "kind": "message",
               "data": {"text": ("lookup reply " if i == 13 else "handoff ") + "界" * 1300}}
              for i in range(count)]
    return build_view(normalize(json.dumps({"contract":{"objective":"Inspect the order."},
                                             "events":events}).encode()))


class FirstFailureTests(unittest.TestCase):
    def test_middle_turn_origin_excerpt_and_resource_bounds(self):
        view = trace(25)
        visited = set()
        def reply(port, path, payload, deadline):
            if path == "/api/show":
                return {"model_info":{"general.architecture":"test"}}
            messages = payload["messages"]
            self.assertLessEqual(len(method.local._encoded(messages)), method.LIMIT)
            data = json.loads(messages[1]["content"])
            props = payload["format"]["properties"]
            self.assertNotIn("source_hash", messages[1]["content"])
            if "turns" in props:
                visited.update(r["turn"] for r in data["records"])
                selection = [13] if 13 in props["turns"]["items"]["enum"] else []
                out = {"turns": selection}
            else:
                primary = next(k for k in props["origin"]["enum"] if k.startswith("13/data.text@"))
                witness = next(k for k in props["witness"]["enum"] if k.startswith("14/data.text"))
                out = {"origin":primary,"witness":witness,"explanation":"Wrong order was passed on.",
                       "open_question":"Obtain the order receipt."}
            return {"done":True,"done_reason":"stop","message":{"content":json.dumps(out)},
                    "prompt_eval_count":10,"eval_count":5}
        with patch.object(method.local,"_request", side_effect=reply):
            result = investigate(view,"first_failure",model="test")
        self.assertEqual(visited,set(range(25)))
        self.assertEqual(result["findings"][0]["event_id"],"ev-13")
        self.assertEqual(result["findings"][0]["agent"],"actor-1")
        self.assertEqual(result["usage"]["model_calls"],4)
        self.assertEqual(result["usage"]["output_tokens"],20)
        ref = result["findings"][0]["evidence"][0]
        ref["end"] += 1
        with self.assertRaises(ValueError):
            validate_findings(view,result)

    def test_gate_and_empty_nominations(self):
        with patch.object(method.local,"_request") as request:
            result = investigate(trace(123),"first_failure",model="test")
            self.assertEqual(result["error_type"],"input_limit")
            request.assert_not_called()
        with patch.object(method.local,"_request", side_effect=[
            {"model_info":{"general.architecture":"test"}},
            *[{"done":True,"message":{"content":'{"turns":[]}'}} for _ in range(2)]
        ]):
            r = investigate(trace(14),"first_failure",model="test")
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertFalse(r["findings"])
        self.assertEqual(r["usage"]["model_calls"],2)

    def test_missing_witness_and_fabricated_selection(self):
        for origin,witness,status in (("1/data.text","1/data.text","insufficient_evidence"),
                                      ("hidden","none","operational_failure"),
                                      ("uncertain","none","insufficient_evidence")):
            view=trace(2)
            for e in view["events"]:
                e["data"]["text"]="Observed turn."
            out={"origin":origin,"witness":witness,"explanation":"A test.","open_question":"Check."}
            with patch.object(method.local,"_request",side_effect=[{"model_info":{"general.architecture":"test"}},
                    {"done":True,"message":{"content":json.dumps(out)}},
                    {"done":True,"message":{"content":json.dumps({"witness":"none","reason":"No independent record."})}}]):
                r=investigate(view,"first_failure",model="test")
            self.assertEqual(r["status"],status)
            self.assertFalse(r["findings"])

    def test_second_pass_requires_independent_visible_corroboration(self):
        view = trace(3)
        for event in view["events"]:
            event["data"]["text"] = "Recorded handoff."
        review = {"origin":"1/data.text", "witness":"1/data.text",
                  "explanation":"The disputed fact was introduced here.", "open_question":"Request the source."}

        def reply(port, path, payload, deadline):
            if path == "/api/show":
                return {"model_info":{"general.architecture":"test"}}
            fields = payload["format"]["properties"]
            if "origin" in fields:
                answer = review
            else:
                self.assertNotIn("1/data.text", fields["witness"]["enum"])
                answer = {"witness":"2/data.text", "reason":"A different actor repeated the same fact."}
            return {"done":True,"message":{"content":json.dumps(answer)}}

        with patch.object(method.local, "_request", side_effect=reply):
            result = investigate(view, "first_failure", model="local:test")
        self.assertEqual(result["usage"]["model_calls"], 2)
        self.assertEqual([r["event_id"] for r in result["findings"][0]["evidence"]], ["ev-1","ev-2"])

    def test_structured_approved_and_repaired_cases_use_recorded_constraints(self):
        from pathlib import Path
        examples = Path(__file__).resolve().parents[1] / "examples"
        for name in ("clean-run", "repaired-lookup", "order-mismatch"):
            view = build_view(normalize((examples / (name + ".json")).read_bytes()))
            expected = investigate(view)["status"]
            with patch.object(method.local, "_request") as request:
                result = investigate(view, "first_failure", model="local:test")
            self.assertEqual(result["status"], expected)
            self.assertEqual(result["usage"]["route"], "structured_constraints")
            request.assert_not_called()

    def test_remote_model_refused_and_disputed_action_ineligible(self):
        with patch.object(method.local,"_request",return_value={"remote_model":"remote","model_info":{
                "general.architecture":"test"}}) as request:
            r=investigate(trace(2),"first_failure",model="test")
            self.assertEqual(r["error_type"],"local_model_unconfirmed")
            self.assertEqual(request.call_count,1)
        v=trace(2)
        for e in v["events"]: e["content_state"]="contradictory"
        with patch.object(method.local,"_request") as request:
            self.assertEqual(investigate(v,"first_failure",model="test")["status"],"insufficient_evidence")
            request.assert_not_called()
