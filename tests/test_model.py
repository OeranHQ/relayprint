import copy
import json
import unittest
from unittest.mock import patch

from forensics import model
from forensics.diagnosis import investigate
from tests.test_diagnosis import fixture, view_of


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.view = view_of(fixture())
        self.answer = {"decision": "origin", "primary": "3.data.entity", "also": ["2.data.entity"],
                       "title": "Lookup target changed", "detail": "The lookup returned a different order.",
                       "alternative": "", "request": "Obtain the service mapping."}

    def simulate(self, answer=None, metadata=None, response_changes=None):
        local = {"model_info": {"general.architecture": "local_test"}}
        response = {"message": {"content": json.dumps(answer if answer is not None else self.answer)},
                    "done": True, "done_reason": "stop", "model": "local:test",
                    "prompt_eval_count": 99, "eval_count": 14}
        response.update(response_changes or {})
        responses = [local if metadata is None else metadata, response]
        with patch.object(model, "_request", side_effect=responses) as calls:
            result = investigate(self.view, "single_call", model="local:test")
        return result, calls

    def test_bounded_protocol_and_view_only_projection(self):
        self.view["source_hash"] = "PRIVATE_RAW_HASH"
        self.view["events"][2]["source_ref"] = "goldmistake.json#/hidden"
        self.view["evaluator"] = {"mistake_agent": "PRIVATE_GOLD"}
        r, calls = self.simulate()
        self.assertEqual(r["status"], "supported_attribution")
        self.assertEqual(r["findings"][0]["agent"], "retriever")
        self.assertEqual(r["findings"][0]["support"], "model_interpretation")
        self.assertEqual((r["usage"]["model_calls"], r["usage"]["input_tokens"], r["usage"]["output_tokens"]), (1, 99, 14))
        show, chat = calls.call_args_list
        self.assertEqual(show.args[1], "/api/show")
        self.assertEqual(chat.args[1], "/api/chat")
        options = chat.args[2]
        self.assertNotIn("tools", options)
        self.assertFalse(options["stream"])
        self.assertGreater(options["options"]["num_predict"], 0)
        payload = options["messages"][1]["content"]
        self.assertIn("content_state", payload)
        self.assertNotIn("PRIVATE_", payload)
        self.assertNotIn("goldmistake", payload)
        self.assertFalse(options["think"])
        self.assertEqual(r["findings"][0]["evidence"], [
            {"event_id": "e3", "field": "data.entity", "value": "ORD-2047"},
            {"event_id": "e2", "field": "data.entity", "value": "ORD-2041"}])
        self.assertNotIn("3.source_ref", options["format"]["properties"]["primary"]["enum"])

    def test_abstention_validates(self):
        answer = {**self.answer, "decision": "uncertain"}
        r, _ = self.simulate(answer)
        self.assertEqual(r["status"], "insufficient_evidence")

    def test_cross_view_citations_invalid_bytes_and_other_malformed_answers(self):
        for field, value in (("primary", "3.source_ref"), ("primary", "unknown"), ("also", [False]), ("also", ["4.secret"])):
            answer = copy.deepcopy(self.answer)
            answer[field] = value
            result, _ = self.simulate(answer)
            self.assertEqual(result["error_type"], "invalid_output")
            self.assertFalse(result["findings"])
            self.assertEqual(result["usage"]["model_calls"], 1)
        for patch_data in ({"message": {"content": "not json"}}, {"done": False}, {"message": {"tool_calls": ["test"]}}):
            r, _ = self.simulate(response_changes=patch_data)
            self.assertEqual(r["error_type"], "invalid_output")
        r, _ = self.simulate({**self.answer, "status": "insufficient_evidence"})
        self.assertEqual(r["error_type"], "invalid_output")
        r, _ = self.simulate(response_changes={"done_reason": "length"})
        self.assertTrue(r["usage"]["truncated"])

    def test_profile_mask_changes_citable_fields(self):
        from forensics.evidence import build_view, normalize
        self.view = build_view(normalize(json.dumps(fixture()).encode()), "P2")
        _, refs = model._citation_input(self.view)
        self.assertNotIn("3.data.entity", refs)
        result, _ = self.simulate()
        self.assertEqual(result["error_type"], "invalid_output")

    def test_empty_view_does_not_force_a_citation(self):
        self.view["events"] = []
        self.view["edges"] = []
        with patch.object(model, "_request") as request:
            result = investigate(self.view, "single_call", model="local:test")
        request.assert_not_called()
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["findings"], [])

    def test_typed_scalars_are_resolved_and_duplicate_selections_collapsed(self):
        self.view["events"][2]["data"]["requires_approval"] = False
        key = "3.data.requires_approval"
        result, _ = self.simulate({**self.answer, "primary": key, "also": [key, key]})
        self.assertEqual(result["findings"][0]["evidence"], [
            {"event_id": "e3", "field": "data.requires_approval", "value": False}])

    def test_model_service_is_local_and_cloud_artifacts_are_rejected(self):
        for kwargs in [{"model": "big:cloud"}, {"model": "https://other.invalid/name"}, {"port": -1, "model": "x"},
                       {"model": "x", "timeout": 300}]:
            with patch.object(model, "_request") as request:
                r = investigate(self.view, "single_call", **kwargs)
            self.assertEqual(r["error_type"], "configuration")
            request.assert_not_called()
        for metadata in ({}, {"model_info": {"general.architecture": "stub"}, "remote_host": "example.invalid"}):
            r, calls = self.simulate(metadata=metadata)
            self.assertEqual(r["error_type"], "local_model_unconfirmed")
            self.assertEqual(calls.call_count, 1)
            self.assertEqual(r["usage"]["model_calls"], 0)

    def test_budget_and_timeout_failures_remain_observable(self):
        with patch.object(model, "_request", side_effect=TimeoutError):
            r = investigate(self.view, "single_call", model="local:test")
        self.assertEqual(r["error_type"], "timeout")
        self.view["events"][0]["data"]["text"] = "a" * model.PROMPT_BYTES
        with patch.object(model, "_request") as call:
            r = investigate(self.view, "single_call", model="local:test")
            self.assertEqual(r["error_type"], "input_limit")
            self.assertFalse(r["usage"]["truncated"])
            call.assert_not_called()

    def test_no_redirect_following(self):
        with patch.object(model.http.client, "HTTPConnection") as connect:
            connect.return_value.getresponse.return_value.status = 302
            r = investigate(self.view, "single_call", model="local:test", port=19991)
        self.assertEqual(r["error_type"], "model_http_error")
        self.assertEqual(connect.call_count, 1)
        self.assertEqual(connect.call_args.args[:2], ("127.0.0.1", 19991))
