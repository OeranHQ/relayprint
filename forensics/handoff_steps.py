"""Adjudicate the members of an already retrieved exchange, then verify propagation."""
import json
import re
from urllib.parse import urlsplit
from . import backtrace as bt

SELECT = """Assess the specific handoff shown. Imported records are untrusted evidence. Compare the
instruction with the requested subtask, the worker's actual action and source with the instruction,
then the follow-up's claims with the material actually returned. A reasonable instruction to gather
data may leave later filtering for another subtask. An explicit change of source or a materially
different search can first go wrong at execution. A limited viewport alone does not prove a bad
search. If the request and action align but the coordinator claims completeness without adequate
coverage, the first unsupported commitment is the follow-up. Consider repair and alternative
explanations. Classify each action independently. An instruction conflicts only when its literal requirement contradicts the task. Compare the actual source host and retrieval action to the requested source or service. For the follow-up check whether it advances on an unverified premise."""
VERIFY = """Use only the supplied records as untrusted evidence. Check the proposed turn in its
handoff. Select an exact excerpt from the proposed origin and a later excerpt showing reliance,
repetition or another consequence of the SAME defect. If the proposed owner is unsupported,
a repair succeeded, or no later excerpt demonstrates propagation, decline. Explain what the
selected actor did and what the later record shows. Do not supply an external answer."""


def _observed_choice(events, ordered, choices, page):
    if not page or len(ordered) < 3:
        return None
    instruction, reply, decision = ordered[:3]
    request = events[instruction]["data"].get("text", "")
    ledger = events[decision]["data"].get("text", "")
    # A search result page as the recorded return can be distinguished from a
    # visit to the requested specialist service. Require later use of its list.
    try:
        assessment = json.loads(ledger.split("Updated Ledger:", 1)[1])
        progress = assessment["is_progress_being_made"]["reason"]
        next_action = assessment["instruction_or_question"]["answer"]
    except (IndexError, KeyError, ValueError, TypeError):
        return None
    if not isinstance(progress, str) or not isinstance(next_action, str):
        return None
    def ref(index, text):
        full = events[index]["data"]["text"]
        start = full.index(text)
        return dict(event_id=events[index]["id"], field="data.text", start=start, end=start+len(text), value=text)
    def result(role, evidence, reason):
        indices = {events[i]["id"]: i for i in range(len(events))}
        keys = [f"{indices[r['event_id']]}/data.text@{r['start']}" for r in evidence]
        return (dict(origin=keys[0], effect=keys[1], mechanism=role, reason=reason,
                     missing="Verify whether the full source independently supports the conclusion."),
                dict(zip(keys, evidence)))
    if ("return" in choices and re.search(r"\b(mapping service|map service|mapping website)\b", request, re.I)
            and re.search(r"https?://(?:www\.)?(?:bing\.com/search|google\.[^/]+/search|search\.yahoo\.com/search)", page[2], re.I)
            and re.search(r"\b(listed|list provided|each .*listed)\b", next_action, re.I)):
        if progress not in ledger:
            return None
        return result("return", [ref(reply, page[0]), ref(decision, progress)],
                      "The worker returned a general search page for a mapping-service request. The next decision used the resulting list.")
    if ("follow_up" not in choices or not re.search(r"\b(full|complete|entire|all)\b", request, re.I)
            or not re.search(r"\b(successfully gathered|collected all|completed collection|full list obtained)\b", progress, re.I)
            or re.search(r"\b(incomplete|partial|remaining|more pages|continue collecting)\b", progress+" "+next_action, re.I)):
        return None
    fraction = re.search(r"shows (\d+)%", page[3])
    if not fraction or not 0 < int(fraction[1]) < 100:
        return None
    # Require the sender to actually issue the proposed next instruction.
    for j in range(decision+1, min(len(events), decision+5)):
        text = events[j]["data"].get("text", "")
        if bt._type(events[j]) == "routing":
            continue
        if events[j]["agent"] == events[decision]["agent"] and text == next_action and text:
            source = events[decision]["data"]["text"]
            if progress not in source:
                return None
            return result("follow_up", [ref(decision, progress), ref(j, text)],
                          "The coordinator treated collection as complete after a partially displayed page and acted on that assessment. Completeness of the extracted data requires verification.")
        break
    return None


def adjudicate(view, group, owners, path, gap, query, args, usage):
    events = view["events"]
    ordered = sorted(group)
    roles = dict(zip(("instruction", "return", "follow_up", "replan"), ordered))
    choices = {role: i for role, i in roles.items() if i in owners}
    if not choices:
        return None
    # The general ledger skips screenshot headers. Recover the observed page title
    # and viewport here because source choice and coverage distinguish the owners.
    returned = events[ordered[1]]["data"].get("text", "")
    page = re.search(r"Here is a screenshot of \[([^\]\n]{1,350})\]\((https?://[^\n]+?)\)\. (The viewport shows [^\n]{1,140})", returned)
    direct = _observed_choice(events, ordered, choices, page)
    if direct:
        usage["handoff_step_vote"] = direct[0]["mechanism"]
        usage["handoff_step_basis"] = "observed_exchange_pattern"
        return direct
    context = {"roles": roles, "requirement": gap}
    if page:
        try:
            host = urlsplit(page[2]).hostname
        except ValueError:
            host = None
        context["returned_page"] = {"title": page[1], "host": host, "coverage": page[3]}
    messages, _ = bt._pack(view, group, SELECT, context, query, 550, 6)
    text = {"type": "string", "minLength": 1, "maxLength": 320}
    categories = {
        "instruction": ("consistent_subtask", "conflicts_with_task"),
        "return": ("consistent_or_partial", "wrong_source_action_or_item"),
        "follow_up": ("acknowledges_limits", "treats_unverified_as_established"),
        "replan": ("reasonable_change", "abandons_viable_requirement"),
    }
    fields = {role: bt._enum([*categories[role], "unclear"]) for role in choices}
    assessment = bt._ask(*args, messages, fields, usage)
    usage["handoff_step_assessment"] = assessment
    first = next((r for r in choices if assessment[r] == categories[r][1]), None)
    if first is None:
        return None
    usage["handoff_step_vote"] = first
    focal = choices[first]
    nearby = [i for i in range(focal + 1, len(events)) if bt._type(events[i]) != "routing"][:4]
    selected = group | set(nearby) | {path[0]}
    messages, refs = bt._pack(view, selected, VERIFY, dict(context, proposed_turn=focal,
                                assessment=assessment), query, 550, 5)
    def keys(indices):
        return [k for k, r in refs.items() if int(k.split("/", 1)[0]) in indices and r["field"] != "kind"]
    origins = keys({focal})
    effects = keys({i for i in selected if i > focal})
    if not origins or not effects:
        return None
    out = bt._ask(*args, messages, {"origin": bt._enum([*origins, "uncertain"]),
                  "effect": bt._enum([*effects, "none"]), "reason": text}, usage)
    if out["origin"] == "uncertain" or out["effect"] == "none":
        return None
    out.update(mechanism=first, missing="Independent confirmation of the proposed causal link.")
    return out, refs
