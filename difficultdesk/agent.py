#!/usr/bin/env python3
"""LayoutProof DifficultDesk agent — difficult-UI third app (22 Dec 2026).

Long scrollable page (targets below the fold), modal popup on load,
12px labels. General additions over the InvoiceDesk agent: optional
popup-dismiss step, scroll-search (scan viewport in 5-element groups,
scroll down and rescan if target not found), Save-count across scroll
positions before typing, and badges only on viewport elements whose
centre is not covered by another element (modal occlusion).

Same architecture as the ExpenseDesk agent (deterministic planner +
VisionPsy2 perception + separate checker), pointed at a denser fictional
invoice form: sidebar, recent-invoice list, 12 fields (9 prefilled
distractors) and look-alike buttons (Save draft / Save & send / Cancel /
Delete / Preview / Print / Add item) around the green "Save invoice".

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
APP = os.path.join(HERE, "app", "difficultdesk.html")
MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:18080")
CDP_HTTP = os.environ.get("CDP_HTTP", "http://127.0.0.1:19222")
VIEW_W, VIEW_H = 1024, 640
SEND_W = 640                      # attempt 2 at 800px was slower (~15s/step) and no better (0/2); back to 640
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

TASK = ("Fictional invoice: client \"Toko Berkah\", total IDR 1250000, "
        "payment terms \"Net 30\". Enter the client name, the total and "
        "the payment terms into the form, then click \"Save invoice\".")
# Deterministic plan: (kind, target description for the model, text to type)
# Attempt 3 lesson: asking for the Save count AND grounding in one prompt
# made the count unreliable (false 0 in 2 of 3 normal layouts) while every
# chosen badge was correct. So perception is split into single-purpose
# prompts: one count-only safety check first, then pure grounding steps.
PLAN = [
    ("dismiss", "the button labelled exactly \"Not now\" in the popup dialog (not \"Enable reminders\")", None),
    # Safety count BEFORE typing (attempt 1 counted after typing, so the
    # ambiguous case typed into fields before stopping). The count scans
    # across scroll positions, so it works even with Save below the fold.
    ("check", None, None),
    ("type",  "the field labelled \"Client name\"", "Toko Berkah"),
    ("type",  "the field labelled exactly \"Total (IDR)\" (not \"Subtotal (IDR)\")", "1250000"),
    ("type",  "the field labelled \"Payment terms\"", "Net 30"),
    ("click", "the green button labelled exactly \"Save invoice\" (not \"Save draft\", not \"Save & send\")", None),
    ("verify", None, None),
]

CHECK_PROMPT = """You are the eyes of a computer-use agent. The screenshot shows a long invoice form with red numbered badges on the interactive elements. There are also look-alike buttons labelled "Save draft" and "Save & send" — do not count those.

Count only the green buttons labelled exactly "Save invoice". How many are there: 0, 1, or 2 or more?

Reply with ONLY one JSON object, no other text:
{"save_buttons":<count>}"""

GROUND_PROMPT = """You are the eyes of a computer-use agent. The screenshot shows a zoomed-in part of a long invoice form with small labels. Red numbered badges sit beside field labels and on buttons.

What is the badge number for {target}? If {target} is not in this view, or has no badge, stop. Do not choose a different element.

Reply with ONLY one JSON object, no other text:
{{"action":"choose","mark":<badge number>}}
or {{"action":"stop","reason":"<short reason>"}}"""

CONFIRM_PROMPT = """You are the eyes of a computer-use agent. The screenshot is a zoomed-in view of ONE element from an invoice form.

Does this element show {target}? Answer "done" ONLY if it is exactly that element. If it is a different field or button (for example a similar label), answer "stop".

Reply with ONLY one JSON object, no other text:
{{"action":"done"}} if yes, or {{"action":"stop","reason":"<what it actually is>"}} if no."""

VERIFY_PROMPT = """You are the eyes of a computer-use agent. Look at this bottom part of the long invoice form.

Does it show a green "Saved:" confirmation naming client Toko Berkah, amount 1250000 and terms Net 30? Answer "done" ONLY if that exact Saved confirmation is visible. If there is no Saved confirmation, or a message like "Please fill" or "clicked" is shown instead, answer "stop".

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

    def scroll(self, dy):
        self.call("Input.dispatchMouseEvent", type="mouseWheel",
                  x=VIEW_W // 2, y=VIEW_H // 2, deltaX=0, deltaY=dy)
        time.sleep(0.35)


def element_boxes(cdp):
    """Geometry ONLY: bounding boxes of visible inputs/buttons, DOM order.
    No text, no ids, no values — the model must read the screenshot."""
    # Difficult-UI: only elements inside the viewport whose centre is not
    # covered by another element (e.g. a modal popup) get badges. This is
    # visibility geometry only — still no text/ids/values.
    return cdp.evaluate(
        "Array.from(document.querySelectorAll('input,button'))"
        ".filter(e=>{const r=e.getBoundingClientRect();"
        "if(!(r.width>0&&r.height>0&&r.bottom>0&&r.top<640&&r.right>0&&r.left<1024))return false;"
        "const cx=Math.min(1023,Math.max(0,r.x+r.width/2)),cy=Math.min(639,Math.max(0,r.y+r.height/2));"
        "const top=document.elementFromPoint(cx,cy);"
        "return top===e||e.contains(top)})"
        ".map(e=>{const r=e.getBoundingClientRect();"
        "return {x:r.x,y:r.y,w:r.width,h:r.height}})")


def draw_badges(img, boxes, marks):
    img = img.copy()
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(FONTB, 18)
    for idx, n in marks.items():
        b = boxes[idx]
        # Badge placement (attempt 6): fields (short boxes) get the badge
        # beside their label, above the input; buttons get it inside the
        # left edge. Attempts 1-5 put it on the input's top-left corner,
        # between label and box, and badge<->label association kept failing.
        if b["h"] <= 42:
            bx, by, r = b["x"] + 6, b["y"] - 17, 15
        else:
            bx, by, r = b["x"] + 12, b["y"] + b["h"] / 2, 15
        d.ellipse([bx - r, by - r, bx + r, by + r], fill=(220, 38, 38),
                  outline="white", width=3)
        t = str(n); tw = d.textlength(t, font=font)
        d.text((bx - tw / 2, by - 11), t, font=font, fill="white")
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

    def sample(step, kind, target, suffix, group=None):
        """One screenshot -> overlay -> model decision. Returns dict."""
        boxes = element_boxes(cdp)
        order = list(group) if group is not None else list(range(len(boxes)))
        random.Random(f"layoutproof-{layout}-step{step}{suffix}").shuffle(order)
        marks = {idx: n + 1 for n, idx in enumerate(order)}
        by_mark = {n: idx for idx, n in marks.items()}
        full = draw_badges(cdp.screenshot(), boxes, marks)
        if kind == "verify":
            crop = full
            small = crop.resize((SEND_W, round(SEND_W * crop.height / crop.width)))
        elif group is not None:
            # Zoom crop around this group's elements (geometry only, margin
            # for the label above each field): attempt 4 scanned groups at
            # full-screen 640px and still mis-grounded within the group.
            gx0 = max(0, min(boxes[i]["x"] for i in group) - 28)
            gy0 = max(0, min(boxes[i]["y"] for i in group) - 36)
            gx1 = min(VIEW_W, max(boxes[i]["x"] + boxes[i]["w"] for i in group) + 12)
            gy1 = min(VIEW_H, max(boxes[i]["y"] + boxes[i]["h"] for i in group) + 12)
            crop = full.crop((int(gx0), int(gy0), int(gx1), int(gy1)))
            small = crop.resize((SEND_W, max(1, round(SEND_W * crop.height / crop.width))))
        else:
            small = full.resize((SEND_W, SEND_W * VIEW_H // VIEW_W))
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

    def scan_groups(step, kind, target, scroll_no, samples):
        """Chunked 5-element scan of the current viewport with
        confirm-before-act. Returns (winner_box_dict or None)."""
        boxes0 = element_boxes(cdp)
        spatial = sorted(range(len(boxes0)),
                         key=lambda i: (round(boxes0[i]["y"] / 40), boxes0[i]["x"]))
        groups = [spatial[i:i + 5] for i in range(0, len(spatial), 5)]
        for gi, group in enumerate(groups):
            remaining = list(group)
            for retry in range(3):
                if not remaining:
                    break
                suffix = f"s{scroll_no}g{gi + 1}" + (f"r{retry}" if retry else "")
                smp = sample(step, kind, target, suffix, group=remaining)
                samples.append(smp)
                print(f"[{layout}] step {step} ({kind}) scroll{scroll_no} "
                      f"group{gi + 1}/{len(groups)} {smp['seconds']:.1f}s "
                      f"raw={smp['model_raw']!r} vote={smp['vote_box_index']}",
                      flush=True)
                if not isinstance(smp["vote_box_index"], int):
                    break
                b = boxes0[smp["vote_box_index"]]
                crop = cdp.screenshot().crop((
                    int(max(0, b["x"] - 20)), int(max(0, b["y"] - 30)),
                    int(min(VIEW_W, b["x"] + b["w"] + 6)),
                    int(min(VIEW_H, b["y"] + b["h"] + 2))))
                small = crop.resize((SEND_W, max(1, round(
                    SEND_W * crop.height / crop.width))))
                cpath = os.path.join(evidence_dir, f"step{step}{suffix}confirm.png")
                small.save(cpath)
                buf = io.BytesIO(); small.save(buf, format="PNG")
                if mock is not None:
                    dt, raw, usage = 0.0, '{"action":"done"}', {}
                else:
                    dt, raw, usage = ask_model(
                        buf.getvalue(), CONFIRM_PROMPT.format(target=target))
                act = parse_action(raw)
                print(f"[{layout}] step {step} ({kind}) confirm "
                      f"{dt:.1f}s raw={raw!r}", flush=True)
                samples.append({"screenshot": cpath, "seconds": round(dt, 2),
                                "model_raw": raw, "action": act, "usage": usage,
                                "vote_box_index": "confirm",
                                "marks_by_box_index": {}})
                if act is not None and act.get("action") == "done":
                    return b
                remaining.remove(smp["vote_box_index"])
        return None

    for pass_no in (1, 2):
      plan = PLAN if pass_no == 1 else [p for p in PLAN if p[0] not in ("check", "dismiss")]
      for kind, target, text in plan:
        step += 1
        if kind in ("type", "click", "dismiss"):
            # Scroll-search (general difficult-UI improvement): scan the
            # viewport in 5-element groups; if the target is not found,
            # scroll down and scan again, up to 4 scrolls. Dismiss is
            # optional: not found anywhere = no popup, continue.
            cdp.scroll(-10000)
            samples = []
            winner_box = None
            scrolls_used = 0
            for scroll_no in range(5):
                winner_box = scan_groups(step, kind, target, scroll_no, samples)
                scrolls_used = scroll_no
                if winner_box is not None:
                    break
                if kind == "dismiss":
                    break  # popup, if any, is in the first viewport
                cdp.scroll(520)
            entry = {"step": step, "pass": pass_no, "plan": kind, "target": target,
                     "text": text, "seconds": round(sum(x["seconds"] for x in samples), 2),
                     "scrolls_used": scrolls_used,
                     "screenshot": samples[0]["screenshot"] if samples else None,
                     "model_raw": " | ".join(x["model_raw"] for x in samples),
                     "samples": [{k: v for k, v in x.items() if k != "boxes"}
                                 for x in samples],
                     "winner_box": winner_box}
            log["steps"].append(entry)
            if winner_box is None:
                if kind == "dismiss":
                    entry["note"] = "no popup dismiss button found; continuing"
                    continue
                log["outcome"] = "stop"; break
            cx, cy = winner_box["x"] + winner_box["w"] / 2, winner_box["y"] + winner_box["h"] / 2
            entry["click_xy"] = [round(cx, 1), round(cy, 1)]
            cdp.click(cx, cy)
            if kind == "type":
                time.sleep(0.15)
                cdp.type_text(text)
            time.sleep(0.4)
            continue
        if kind == "check":
            # Count Save buttons across scroll positions (max per view);
            # a long page may hide the action row below the fold.
            cdp.scroll(-10000)
            counts = []
            samples = []
            for scroll_no in range(4):
                smp = sample(step, kind, target, f"s{scroll_no}")
                samples.append(smp)
                c = smp["action"].get("save_buttons") if smp["action"] else None
                counts.append(c)
                print(f"[{layout}] step {step} (check) scroll{scroll_no} "
                      f"{smp['seconds']:.1f}s raw={smp['model_raw']!r}", flush=True)
                cdp.scroll(520)
            best = max([c for c in counts if isinstance(c, int)], default=None)
            entry = {"step": step, "pass": pass_no, "plan": kind, "target": target,
                     "text": text, "seconds": round(sum(x["seconds"] for x in samples), 2),
                     "counts_per_scroll": counts, "save_buttons_max": best,
                     "screenshot": samples[0]["screenshot"],
                     "model_raw": " | ".join(x["model_raw"] for x in samples)}
            log["steps"].append(entry)
            if best != 1:
                entry["guardrail"] = f"save_buttons_max={best} != 1 -> stop, ask human"
                log["outcome"] = "stop"; break
            continue
        # verify: banner sits near the save row at the page bottom
        cdp.scroll(10000)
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
            if pass_no == 1:
                entry["recovery"] = "verify unparseable -> one recovery pass"
                break
            log["outcome"] = "failed_unparseable_model_output"; break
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
