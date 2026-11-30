import unittest
from unittest.mock import patch
from forensics import handoff_steps as steps
from tests.test_backtrace import view


class HandoffStepTests(unittest.TestCase):
    def select(self, role, witness=True):
        record = view()
        usage = {}
        def vote(port, model, timeout, messages, fields, counters):
            if "instruction" in fields:
                return {key: spec["enum"][int(key == role)] for key, spec in fields.items()}
            origin = fields["origin"]["enum"][0]
            effects = fields["effect"]["enum"][:-1]
            self.assertTrue(all(int(k.split("/")[0]) > int(origin.split("/")[0]) for k in effects))
            return {"origin": origin, "effect": effects[0] if witness else "none", "reason": "Recorded transfer."}
        with patch.object(steps.bt, "_ask", side_effect=vote):
            return steps.adjudicate(record, {1,3,5}, {1,3,5}, [13], "Wrong parcel", {"parcel"},
                                    (11434,"fixture",60), usage)

    def test_distinct_owners_and_later_evidence(self):
        for role, expected in [("instruction",1),("return",3),("follow_up",5)]:
            out, refs = self.select(role)
            self.assertEqual(refs[out["origin"]]["event_id"], f"t{expected}")

    def test_uncertain_and_unwitnessed_handoffs(self):
        self.assertIsNone(self.select("uncertain"))
        self.assertIsNone(self.select("return", witness=False))

    def test_exhaustive_collection_requires_actual_next_instruction(self):
        import json
        import re
        items = ["Collect the full list", "partial", "", "Check each supplier."]
        ledger = {"is_progress_being_made": {"reason": "Successfully gathered the list."},
                  "instruction_or_question": {"answer": items[3]}}
        items[2] = "Updated Ledger: " + json.dumps(ledger)
        events = [{"id":f"id{i}", "agent":"manager" if i != 1 else "worker", "kind":"message",
                   "data":{"text":text}} for i,text in enumerate(items)]
        page = re.match(r"(title) (url) (shows 12%)", "title url shows 12%")
        options = {"instruction":0,"return":1,"follow_up":2}
        out,refs = steps._observed_choice(events, [0,1,2], options, page)
        self.assertEqual(refs[out["origin"]]["event_id"], "id2")
        self.assertTrue(out["effect"].startswith("3/"))
        events[3]["data"]["text"] = "Keep collecting."
        self.assertIsNone(steps._observed_choice(events, [0,1,2], options, page))
