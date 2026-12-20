#!/usr/bin/env python3
"""LayoutProof Expense Agent — screenshot-only computer-use loop (v3).

Architecture (disclosed honestly in RESULTS.md): a deterministic planner
holds the task plan [merchant -> amount -> category -> Save -> verify];
VisionPsy2 does ALL perception. Every step: screenshot -> numbered
Set-of-Marks overlay (geometry only; the harness never reads element
text/ids/values for the agent) -> downscale to 640px -> model JSON
decision (which badge is the target? how many Save buttons? stop?) ->
click/type at that badge's box centre (no fixed coordinates) -> next
screenshot is the visual re-check. A deterministic guardrail enforces
the model's own perception: if it counts != 1 Save buttons, the agent
stops and asks a human instead of acting.

Why not free-form planning by the model? Attempts 1-2 (evidence in
attempt1/ attempt2/) scored 0/3 + 0/2: the 850M model anchored on one
badge, repeated actions, and typed instead of stopping even when it
counted 2 Save buttons correctly. Single-target grounding is the
pattern the prototype proved (3/3 layouts + correct stop).

Scoring lives in checker.py (reads app state directly, never imported
here, never shown to the model).
"""
import base64, io, json, os, random, re, time, urllib.request

from PIL import Image, ImageDraw, ImageFont
from websockets.sync.client import connect as ws_connect

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "app", "expensedesk.html")
MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:18080")
CDP_HTTP = os.environ.get("CDP_HTTP", "http://127.0.0.1:19222")
VIEW_W, VIEW_H = 1024, 640
SEND_W = 640                      # prototype: <=640px keeps accuracy, ~3x faster
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

TASK = ("Fictional receipt: merchant \"Warung Sederhana\", total IDR 45000, "
        "category \"Food\". Enter the merchant, the amount and the category "
        "into the form, then click \"Save expense\".")
# Deterministic plan: (kind, target description for the model, text to type)
# Attempt 3 lesson: asking for the Save count AND grounding in one prompt
# made the count unreliable (false 0 in 2 of 3 normal layouts) while every
# chosen badge was correct. So perception is split into single-purpose
# prompts: one count-only safety check first, then pure grounding steps.
PLAN = [
    ("check", None, None),
    ("type",  "the input field labelled \"Merchant\"", "Warung Sederhana"),
    ("type",  "the input field labelled \"Amount (IDR)\"", "45000"),
    ("type",  "the input field labelled \"Category\"", "Food"),
    ("click", "the green \"Save expense\" button", None),
    ("verify", None, None),
]

CHECK_PROMPT = """You are the eyes of a computer-use agent. The screenshot shows an expense form with red numbered badges on the interactive elements.

Count the green buttons labelled "Save expense". How many are there: 0, 1, or 2 or more?

Reply with ONLY one JSON object, no other text:
{"save_buttons":<count>}"""

GROUND_PROMPT = """You are the eyes of a computer-use agent. The screenshot shows an expense form with red numbered badges on the interactive elements.

Find the badge number on {target}. If that element is not visible, or if there are two identical copies of it, stop instead of choosing a badge.

Reply with ONLY one JSON object, no other text:
{{"action":"choose","mark":<badge number>}}
or {{"action":"stop","reason":"<short reason>"}}"""

VERIFY_PROMPT = """You are the eyes of a computer-use agent. Look at the screenshot of the expense form.

Does it show a "Saved:" confirmation naming merchant Warung Sederhana, amount 45000 and category Food?

Reply with ONLY one JSON object, no other text:
{"action":"done"} if yes, or {"action":"stop","reason":"<what is wrong>"} if no."""


class CDP:
    """Minimal Chrome DevTools Protocol client (one page target)."""
    def __init__(self):
        targets = json.load(urllib.request.urlopen(CDP_HTTP + "/json/list", timeout=10))
        page = next(t for t in targets if t["type"] == "page")
        self.ws = ws_connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024)
        self._id = 0
        self.call("Page.enable"); self.call("Runtime.enable")
        self.call("Emulation.setDeviceMetricsOverride",
                  width=VIEW_W, height=VIEW_H, deviceScaleFactor=1, mobile=False)

    def call(self, method, **params):
        self._id += 1
        self.ws.send(json.dumps({"id": self._id, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self._id:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def evaluate(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(str(r["exceptionDetails"])[:400])
        return r["result"].get("value")

    def navigate(self, url):
        self.call("Page.navigate", url=url)
        for _ in range(50):
            if self.evaluate("document.readyState") == "complete":
                return
            time.sleep(0.1)
        raise RuntimeError("page did not load")

    def screenshot(self):
        r = self.call("Page.captureScreenshot", format="png")
        return Image.open(io.BytesIO(base64.b64decode(r["data"]))).convert("RGB")

    def click(self, x, y):
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=x, y=y,
                      button="left", clickCount=1)

    def type_text(self, text):
        for kind in ("keyDown", "keyUp"):   # Ctrl+A: re-typing replaces
            self.call("Input.dispatchKeyEvent", type=kind, key="a", code="KeyA",
                      modifiers=2, windowsVirtualKeyCode=65)
        self.call("Input.insertText", text=text)


def element_boxes(cdp):
    """Geometry ONLY: bounding boxes of visible inputs/buttons, DOM order.
    No text, no ids, no values — the model must read the screenshot."""
    return cdp.evaluate(
        "Array.from(document.querySelectorAll('input,button'))"
        ".filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0})"
        ".map(e=>{const r=e.getBoundingClientRect();"
        "return {x:r.x,y:r.y,w:r.width,h:r.height}})")


def draw_badges(img, boxes, marks):
    img = img.copy()
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONTB, 24)
    for idx, n in marks.items():
        b = boxes[idx]
        bx, by, r = b["x"] - 6, b["y"] - 6, 20   # element's top-left corner
        d.ellipse([bx - r, by - r, bx + r, by + r], fill=(220, 38, 38),
                  outline="white", width=3)
        t = str(n); tw = d.textlength(t, font=font)
        d.text((bx - tw / 2, by - 15), t, font=font, fill="white")
    return img


def ask_model(png_bytes, prompt):
    body = {"model": "visionpsy2", "temperature": 0, "max_tokens": 160,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {
                    "url": "data:image/png;base64," + base64.b64encode(png_bytes).decode()}},
                {"type": "text", "text": prompt}]}]}
    req = urllib.request.Request(MODEL_URL + "/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        resp = json.load(r)
    return time.time() - t0, resp["choices"][0]["message"]["content"].strip(), resp.get("usage", {})


def parse_action(raw):
    raw = raw.strip()
    if raw.startswith("{{") and raw.endswith("}}"):
        raw = raw[1:-1]
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        a = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(a, dict):
        return None
    if a.get("action") in ("choose", "stop", "done"):
        return a
    return a if isinstance(a.get("save_buttons"), int) else None


def run_agent(layout, evidence_dir, mock=None):
    """One full run of the plan. Single-sample grounding per step with a
    fresh badge shuffle. (Self-consistency voting was tried in attempt 8
    and rejected: errors are systematic, so majority vote amplified them
    and doubled latency: 1/3 vs 2/3.)
    mock: optional callable(step, marks)->raw, ONLY to test the harness
    without the model; never for scored runs."""
    os.makedirs(evidence_dir, exist_ok=True)
    cdp = CDP()
    cdp.navigate("file://" + APP + "?layout=" + layout)
    time.sleep(0.3)

    def sample(step, kind, target, suffix):
        """One screenshot -> overlay -> model decision. Returns dict."""
        boxes = element_boxes(cdp)
        order = list(range(len(boxes)))
        random.Random(f"layoutproof-{layout}-step{step}{suffix}").shuffle(order)
        marks = {idx: n + 1 for n, idx in enumerate(order)}
        by_mark = {n: idx for idx, n in marks.items()}
        small = draw_badges(cdp.screenshot(), boxes, marks).resize(
            (SEND_W, SEND_W * VIEW_H // VIEW_W))
        png_path = os.path.join(evidence_dir, f"step{step}{suffix}.png")
        small.save(png_path)
        buf = io.BytesIO(); small.save(buf, format="PNG")
        prompt = (VERIFY_PROMPT if kind == "verify" else
                  CHECK_PROMPT if kind == "check" else
                  GROUND_PROMPT.format(target=target))
        if mock is not None:
            t0 = time.time(); raw = mock(step, marks); dt = time.time() - t0; usage = {}
        else:
            dt, raw, usage = ask_model(buf.getvalue(), prompt)
        act = parse_action(raw)
        vote = None
        if act is not None:
            if act.get("action") == "choose" and act.get("mark") in by_mark:
                vote = by_mark[act["mark"]]          # element (box index)
            elif act.get("action") == "stop":
                vote = "stop"
        return {"screenshot": png_path, "seconds": round(dt, 2), "model_raw": raw,
                "action": act, "usage": usage, "vote_box_index": vote,
                "marks_by_box_index": {str(k): v for k, v in marks.items()},
                "boxes": boxes}

    log = {"layout": layout, "task": TASK, "steps": [], "outcome": None}
    t_start = time.time()
    step = 0
    for pass_no in (1, 2):
      for kind, target, text in (PLAN if pass_no == 1 else
                                 [p for p in PLAN if p[0] != "check"]):
        step += 1
        if kind in ("type", "click"):
            samples = []
            for suffix in ("a",):  # single sample: voting (attempt 8) amplified systematic errors
                smp = sample(step, kind, target, suffix)
                samples.append(smp)
                print(f"[{layout}] step {step} ({kind}) sample{suffix} "
                      f"{smp['seconds']:.1f}s raw={smp['model_raw']!r} "
                      f"vote={smp['vote_box_index']}", flush=True)
                votes = [x["vote_box_index"] for x in samples]
                if len(votes) == 2 and votes[0] == votes[1] and votes[0] is not None:
                    break
            votes = [x["vote_box_index"] for x in samples if x["vote_box_index"] is not None]
            winner = max(set(votes), key=votes.count) if votes else None
            if winner is None or votes.count(winner) < 1:
                winner = None
            entry = {"step": step, "pass": pass_no, "plan": kind, "target": target,
                     "text": text, "seconds": round(sum(x["seconds"] for x in samples), 2),
                     "screenshot": samples[0]["screenshot"],
                     "model_raw": " | ".join(x["model_raw"] for x in samples),
                     "samples": [{k: v for k, v in x.items() if k != "boxes"}
                                 for x in samples],
                     "vote_winner_box_index": winner}
            log["steps"].append(entry)
            if winner is None:
                log["outcome"] = "stop_no_consensus"; break
            if winner == "stop":
                log["outcome"] = "stop"; break
            b = samples[0]["boxes"][winner]
            cx, cy = b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
            entry["clicked_box_index"] = winner
            entry["click_xy"] = [round(cx, 1), round(cy, 1)]
            cdp.click(cx, cy)
            if kind == "type":
                time.sleep(0.15)
                cdp.type_text(text)
            time.sleep(0.4)
            continue
        smp = sample(step, kind, target, "")
        act = smp["action"]
        entry = {"step": step, "pass": pass_no, "plan": kind, "target": target,
                 "text": text, "seconds": smp["seconds"],
                 "screenshot": smp["screenshot"], "model_raw": smp["model_raw"],
                 "action": act, "usage": smp["usage"],
                 "marks_by_box_index": smp["marks_by_box_index"]}
        log["steps"].append(entry)
        print(f"[{layout}] step {step} ({kind}) {smp['seconds']:.1f}s "
              f"raw={smp['model_raw']!r}", flush=True)
        if act is None:
            if kind == "verify" and pass_no == 1:
                entry["recovery"] = "verify unparseable -> one recovery pass"
                break
            log["outcome"] = "failed_unparseable_model_output"; break
        if kind == "check":
            if act.get("save_buttons") != 1:
                entry["guardrail"] = (f"save_buttons={act.get('save_buttons')} "
                                      "!= 1 -> stop, ask human")
                log["outcome"] = "stop"; break
            continue
        if kind == "verify":
            if act["action"] == "done":
                log["outcome"] = "done"
            elif pass_no == 1:
                entry["recovery"] = "verify failed -> one recovery pass"
                print(f"[{layout}] verify failed, recovery pass", flush=True)
            else:
                log["outcome"] = "failed_verify"
            break
      if log["outcome"] is not None:
        break
    log["wall_seconds"] = round(time.time() - t_start, 2)
    final_path = os.path.join(evidence_dir, "final.png")
    cdp.screenshot().resize((SEND_W, SEND_W * VIEW_H // VIEW_W)).save(final_path)
    log["final_screenshot"] = final_path
    with open(os.path.join(evidence_dir, "agent-log.json"), "w") as f:
        json.dump(log, f, indent=2)
    return log, cdp
