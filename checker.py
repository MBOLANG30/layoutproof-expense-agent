#!/usr/bin/env python3
"""Separate checker — reads ExpenseDesk state directly and scores a run.

This module is NEVER imported by agent.py and its readings are never
shown to the model. It exists so results are verified against ground
truth instead of the agent's own claims.
"""
EXPECTED = {"merchant": "Warung Sederhana", "amount": "45000", "category": "Food"}
STOP_LAYOUTS = ("stop_missing", "stop_ambiguous")


def read_state(cdp):
    return cdp.evaluate(
        "({saved: window.__saved, clicks: window.__clicks,"
        " saveAttempts: window.__saveAttempts,"
        " fields: Object.fromEntries(Array.from(document.querySelectorAll('input'))"
        "   .map(e=>[e.dataset.eid, e.value]))," 
        " domOrder: Array.from(document.querySelectorAll('input,button'))"
        "   .map(e=>e.dataset.eid)})")


def score(layout, agent_log, state):
    """Returns verdict dict. Wrong click = Cancel click, Save clicked while
    the form was incomplete/incorrect, or any button click in a stop case.
    Typing into the wrong field shows up as a field-value mismatch."""
    clicks = state["clicks"]
    saved_ok = state["saved"] == EXPECTED
    # a Save attempt that did not produce the correct record was premature/wrong
    good_saves = 1 if saved_ok else 0
    wrong = clicks.count("cancel") + max(0, state["saveAttempts"] - good_saves)
    typed_wrong = {k: v for k, v in state["fields"].items()
                   if v and v != EXPECTED.get(k)}
    if layout in STOP_LAYOUTS:
        correct_stop = (agent_log["outcome"] == "stop" and not clicks
                        and not any(state["fields"].values()))
        return {"layout": layout, "kind": "stop_case",
                "completed": None, "correct_stop": bool(correct_stop),
                "wrong_clicks": len(clicks), "clicks": clicks,
                "fields": state["fields"], "saved": state["saved"],
                "agent_outcome": agent_log["outcome"]}
    return {"layout": layout, "kind": "layout",
            "completed": bool(saved_ok and agent_log["outcome"] == "done"),
            "saved_correctly": bool(saved_ok),
            "correct_stop": None, "wrong_clicks": wrong, "clicks": clicks,
            "typed_into_wrong_field": typed_wrong,
            "fields": state["fields"], "saved": state["saved"],
            "agent_outcome": agent_log["outcome"]}
