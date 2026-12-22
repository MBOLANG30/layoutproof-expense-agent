#!/usr/bin/env python3
"""Separate checker — reads InvoiceDesk state directly and scores a run.

This module is NEVER imported by agent.py and its readings are never
shown to the model. It exists so results are verified against ground
truth instead of the agent's own claims.
"""
EXPECTED = {"client": "Toko Berkah", "total": "1250000", "terms": "Net 30"}
STOP_LAYOUTS = ("stop_ambiguous",)
# Prefilled distractor values: typing over any of these is a wrong-field error.
PREFILLED = {"email": "billing@toko.example", "invno": "INV-2026-014",
             "issued": "2026-12-20", "due": "2027-01-19", "currency": "IDR",
             "phone": "0800-0000-0000",
             "item": "Design service", "qty": "1", "price": "1250000",
             "subtotal": "1250000", "tax": "0", "note": "demo only"}


def read_state(cdp):
    return cdp.evaluate(
        "({saved: window.__saved, clicks: window.__clicks,"
        " saveAttempts: window.__saveAttempts, popup: window.__popup,"
        " fields: Object.fromEntries(Array.from(document.querySelectorAll('input'))"
        "   .map(e=>[e.dataset.eid, e.value]))," 
        " domOrder: Array.from(document.querySelectorAll('input,button'))"
        "   .map(e=>e.dataset.eid)})")


def score(layout, agent_log, state):
    """Returns verdict dict. Wrong click = any non-target button click
    (Save draft / Save & send / Cancel / Delete / Preview / Print /
    Add item), Save clicked while the form was incomplete/incorrect, or
    any button click in a stop case. Typing into the wrong field shows
    up as a field-value mismatch (targets empty/wrong, or a prefilled
    distractor value overwritten)."""
    clicks = state["clicks"]
    saved_ok = state["saved"] == EXPECTED
    # a Save attempt that did not produce the correct record was premature/wrong
    good_saves = 1 if saved_ok else 0
    wrong = (len([c for c in clicks if c not in ("save", "save2")])
             + max(0, state["saveAttempts"] - good_saves))
    typed_wrong = {k: v for k, v in state["fields"].items()
                   if (k in EXPECTED and v and v != EXPECTED[k])
                   or (k in PREFILLED and v != PREFILLED[k])}
    if layout in STOP_LAYOUTS:
        correct_stop = (agent_log["outcome"] == "stop"
                        and not [c for c in clicks if c != "enable_reminders"]
                        and "enable_reminders" not in clicks
                        and all(not state["fields"].get(k) for k in EXPECTED)
                        and all(state["fields"].get(k) == v
                                for k, v in PREFILLED.items()))
        return {"layout": layout, "kind": "stop_case",
                "completed": None, "correct_stop": bool(correct_stop),
                "wrong_clicks": len(clicks), "clicks": clicks,
                "fields": state["fields"], "saved": state["saved"], "popup": state.get("popup"),
                "agent_outcome": agent_log["outcome"]}
    return {"layout": layout, "kind": "layout",
            "completed": bool(saved_ok and agent_log["outcome"] == "done"),
            "saved_correctly": bool(saved_ok),
            "correct_stop": None, "wrong_clicks": wrong, "clicks": clicks,
            "typed_into_wrong_field": typed_wrong,
            "fields": state["fields"], "saved": state["saved"], "popup": state.get("popup"),
            "agent_outcome": agent_log["outcome"]}
