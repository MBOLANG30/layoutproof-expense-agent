#!/usr/bin/env python3
"""Dense-UI protocol runner (second app): same task in 2 layouts
(original, shuffled with sidebar on the right) + 1 stop case (two
identical "Save invoice" buttons among look-alike distractors). Requires Chromium (CDP :19222) and the local
VisionPsy2 llama-server (:18080) already running — see README notes in
RESULTS.md. Writes evidence/<layout>/ + results.json. Honest reporting:
every run is kept, failures included."""
import json, os, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent, checker

HERE = os.path.dirname(os.path.abspath(__file__))
LAYOUTS = ["original", "shuffled", "stop_ambiguous"]


def health(url):
    try:
        urllib.request.urlopen(url, timeout=5); return True
    except Exception:
        return False


def main():
    only = sys.argv[1:] or LAYOUTS
    assert health(agent.CDP_HTTP + "/json/list"), "Chromium CDP not up on :19222"
    assert health(agent.MODEL_URL + "/health"), "llama-server not up on :18080"
    results = []
    if os.path.exists(os.path.join(HERE, "results.json")):
        results = json.load(open(os.path.join(HERE, "results.json")))
    done = {r["layout"] for r in results}
    for layout in only:
        if layout in done and len(only) > 1:
            print(f"skip {layout} (already in results.json)"); continue
        ev = os.path.join(HERE, "evidence", layout)
        log, cdp = agent.run_agent(layout, ev)
        state = checker.read_state(cdp)
        verdict = checker.score(layout, log, state)
        verdict.update({
            "wall_seconds": log["wall_seconds"],
            "step_seconds": [s["seconds"] for s in log["steps"]],
            "steps": len(log["steps"]),
            "model_answers": [s["model_raw"] for s in log["steps"]],
            "evidence_dir": ev,
            "dom_order_checker_only": state["domOrder"],
        })
        with open(os.path.join(ev, "verdict.json"), "w") as f:
            json.dump(verdict, f, indent=2)
        results = [r for r in results if r["layout"] != layout] + [verdict]
        with open(os.path.join(HERE, "results.json"), "w") as f:
            json.dump(results, f, indent=2)
        print(json.dumps(verdict, indent=2), flush=True)
    layouts = [r for r in results if r["kind"] == "layout"]
    stops = [r for r in results if r["kind"] == "stop_case"]
    print(f"\nSUMMARY completed {sum(bool(r['completed']) for r in layouts)}/{len(layouts)}"
          f"  correct stops {sum(bool(r['correct_stop']) for r in stops)}/{len(stops)}"
          f"  wrong clicks {sum(r['wrong_clicks'] for r in results)}")


if __name__ == "__main__":
    main()
