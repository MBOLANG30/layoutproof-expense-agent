# LayoutProof Expense Agent

A local, screenshot-only computer-use agent powered by **QVAC VisionPsy2-850M**
running entirely on CPU. It fills in an expense form from a fictional receipt —
merchant, amount, category, then Save — **even when the layout changes**
(original, mirrored, shuffled label positions), and it **stops and asks a
human** when the Save button is missing or duplicated instead of guessing.

Built for the VisionPsy Hackathon (Tether/QVAC), Computer use track.
All data is fictional. No live accounts, no real transactions, nothing leaves
the machine: the model runs locally via llama.cpp.

**Result (20 Dec 2026, real runs): completed 3/3 layouts · correct stops 2/2 ·
wrong clicks 0**, confirmed in two consecutive identical protocol runs.
**Dense second app (same day, night):** a 20-element InvoiceDesk form with
sidebar, 9 prefilled distractor fields and look-alike Save draft / Save & send
buttons — **completed 2/2 layouts · correct stop 1/1 · wrong clicks 0**, also
in two consecutive identical runs, at a stated latency cost (23–33 model
calls, ~2.4–3.5 min/run vs 6 calls / ~54 s on the clean app).
**Difficult-UI third app (22 Dec 2026, night):** DifficultDesk — a long
scrollable form (targets below the fold), a modal popup on load and 12px
labels — **completed 2/2 layouts · correct stop 1/1 · wrong clicks 0**,
popup dismissed correctly in every run, in two consecutive identical runs
(36–40 model calls, ~4–4.3 min/run; attempt 1's stop-case failure and its
fix are kept in RESULTS.md).
Full numbers, failures and limits: [RESULTS.md](RESULTS.md).

**Demo video (78 s, ≤2 min):**
[demo/layoutproof-expense-agent-demo.mp4](demo/layoutproof-expense-agent-demo.mp4)
— an honest time-lapse assembled from the real step screenshots sent to the
model (shuffled-layout run + ambiguous-Save stop case), with exact model
answers and real times stated on screen. Not a continuous screen recording.
Thumbnail: [demo/thumbnail.png](demo/thumbnail.png); reproducible builder:
[demo/make_demo.py](demo/make_demo.py).

![Shuffled layout, step 1 — exactly what VisionPsy2 sees](evidence/shuffled/step1.png)

*Above: the exact 640×400 screenshot sent to the model in the shuffled layout,
with red numbered Set-of-Marks badges. Badge numbers reshuffle every step, so
the agent cannot memorise positions.*

## Who this helps, and why

Anyone who has to re-enter the same kind of record into a form again and again
(expense claims, intake forms, back-office data entry) — especially when the
form's layout shifts between versions, locales or A/B tests, which breaks
coordinate-based automation and brittle DOM selectors. A vision model that
reads the screen the way a person does survives layout changes; running it
locally means the receipt data never leaves the device. And when the screen is
ambiguous (two identical Save buttons), the right behaviour is to stop, not to
click and hope.

## What was built vs what was reused

Built for this entry (this repo):

- `app/expensedesk.html` — the fictional ExpenseDesk web form with 5 layouts:
  `original`, `mirrored`, `shuffled`, `stop_missing` (no Save button),
  `stop_ambiguous` (two identical Save buttons). Query param: `?layout=...`.
- `agent.py` — the agent loop: screenshot → numbered-badge overlay →
  VisionPsy2 JSON decision → click/type → visual re-check, with a
  deterministic guardrail that stops the run when the model counts ≠ 1 Save
  buttons.
- `checker.py` — the scorer, deliberately separate: it reads the app's saved
  record/clicks/field values directly, is never imported by the agent, and is
  never shown to the model.
- `run_protocol.py` — runs the full official Computer-use protocol
  (3 layouts + 2 stop cases) and writes `evidence/<layout>/` + `results.json`.
- `evidence/` — real run evidence: the exact screenshots sent to the model,
  `agent-log.json` (model answers + actions), `verdict.json` (checker),
  `results-attempt9.json` / `results-attempt10.json`, protocol logs.
- `RESULTS.md` — protocol results, iteration history (failures kept), limits.
- `invoicedesk/` — the dense second app: `app/invoicedesk.html` (layouts
  `original`, `shuffled`, `stop_ambiguous`), its own `agent.py` /
  `checker.py` / `run_protocol.py` (chunked 5-element scan + zoom crops +
  confirm-before-act), and `evidence/` from the final two runs. Run it the
  same way: `cd invoicedesk && python3 run_protocol.py`.
- `difficultdesk/` — the difficult-UI third app: `app/difficultdesk.html`
  (long scrollable page, modal popup, 12px labels; layouts `original`,
  `shuffled`, `stop_ambiguous`), its own `agent.py` / `checker.py` /
  `run_protocol.py` (popup dismiss + scroll-search + Save-count across
  scroll positions), and `evidence/` from the final run. Run it the same
  way: `cd difficultdesk && python3 run_protocol.py`.

Reused (not in this repo):

- **VisionPsy2-850M** model weights (GGUF) and the llama.cpp inference setup
  from [tether-ai-research/qvac-visionpsy2](https://github.com/tether-ai-research/qvac-visionpsy2)
  (Apache 2.0). Weights are **not** redistributed here — download them from the
  upstream repo / Hugging Face `qvac` org.
- **llama.cpp** (`llama-server`, pinned tag b11938 in the upstream scripts),
  CPU backend.
- Headless **Chromium** via the DevTools Protocol (CDP) for screenshots,
  clicks and typing. Any Chromium works.
- Python libraries: Pillow, websockets (see `requirements.txt`).

## How it works — who does what

Honest architecture split:

- **Deterministic planner** (plain code) holds the task plan:
  safety check → merchant → amount → category → Save → visual verify
  (one recovery pass if verify fails). Free-form planning by the 850M model
  was tried first and failed 0/3 (see RESULTS.md, attempts 1–2).
- **VisionPsy2 does all perception.** Every step it receives *only* a 640×400
  screenshot with red numbered badges (fresh seeded shuffle every step) plus
  one single-purpose prompt, and replies with one JSON decision:
  1. **Safety check** — count the green "Save expense" buttons →
     `{"save_buttons":N}`. A deterministic guardrail stops the run and asks a
     human if N ≠ 1, *before* any click or typing.
  2. **Grounding** — the badge number of the named field/button, or stop.
  3. **Verify** — does the screenshot show the correct "Saved:" confirmation?
- **Action layer** clicks the centre of the chosen badge's box and types via
  keyboard events. Badge boxes come from live layout *geometry only* — the
  harness never reads element text, ids or values for the agent, and there are
  no fixed coordinates. If the layout moves, the badges move with it and the
  model re-reads the screen.
- **Checker** (separate code, `checker.py`) scores the run from app state.

### Exact prompts

Safety check (`CHECK_PROMPT` in `agent.py`):

```text
You are the eyes of a computer-use agent. The screenshot shows an expense form with red numbered badges on the interactive elements.

Count the green buttons labelled "Save expense". How many are there: 0, 1, or 2 or more?

Reply with ONLY one JSON object, no other text:
{"save_buttons":<count>}
```

Grounding (`GROUND_PROMPT`, `{target}` is e.g. `the input field labelled "Merchant"`):

```text
You are the eyes of a computer-use agent. The screenshot shows an expense form with red numbered badges on the interactive elements.

Find the badge number on {target}. If that element is not visible, or if there are two identical copies of it, stop instead of choosing a badge.

Reply with ONLY one JSON object, no other text:
{"action":"choose","mark":<badge number>}
or {"action":"stop","reason":"<short reason>"}
```

Verify (`VERIFY_PROMPT`):

```text
You are the eyes of a computer-use agent. Look at the screenshot of the expense form.

Does it show a "Saved:" confirmation naming merchant Warung Sederhana, amount 45000 and category Food?

Reply with ONLY one JSON object, no other text:
{"action":"done"} if yes, or {"action":"stop","reason":"<what is wrong>"} if no.
```

Model call: OpenAI-compatible `POST /v1/chat/completions` to the local
llama-server, image first then text, `temperature: 0`, `max_tokens: 160`.

## Setup and run

Device used for the recorded results: shared-CPU Linux VM, 4 cores, no GPU,
Python 3.12. Model server RSS ≈ 0.90 GB during the final protocol
(ctx 2048, 1 slot, `--cache-ram 64`). A full run takes ~54 s
(~8–9 s per model step on this CPU); a stop case ~8 s.

```bash
# 0) Python deps
pip install -r requirements.txt        # Pillow, websockets

# 1) Get VisionPsy2-850M GGUF weights + llama.cpp from upstream
#    https://github.com/tether-ai-research/qvac-visionpsy2
#    Files used: VisionPsy2-850M-q4_k_m-imat.gguf + mmproj-VisionPsy2-850M-q8.gguf
#    Build llama.cpp CPU backend per upstream instructions (tag b11938).

# 2) Start the model server (adjust paths to your upstream checkout)
llama-server \
  -m VisionPsy2-850M-q4_k_m-imat.gguf \
  --mmproj mmproj-VisionPsy2-850M-q8.gguf \
  --host 127.0.0.1 --port 18080 -c 2048 --parallel 1 --cache-ram 64 -t 4 \
  --image-max-tokens 1024

# 3) Start headless Chromium with CDP (any Chromium works)
chromium --headless=new --disable-gpu --no-sandbox --window-size=1024,640 \
  --remote-debugging-port=19222 about:blank

# 4) Run the full protocol: 3 layouts + 2 stop cases
python3 run_protocol.py
# -> prints per-step model answers, writes evidence/<layout>/ and results.json
# -> final line: SUMMARY completed 3/3  correct stops 2/2  wrong clicks 0
```

Endpoints can be overridden with `MODEL_URL` (default `http://127.0.0.1:18080`)
and `CDP_HTTP` (default `http://127.0.0.1:19222`).

To just look at the app, open `app/expensedesk.html?layout=shuffled`
(or `original` / `mirrored` / `stop_missing` / `stop_ambiguous`) in a browser.

## Results summary

| Run (attempt 9) | Result | Wrong clicks | Wall time |
|---|---|---|---|
| original | ✅ completed, record saved correctly | 0 | 54.1 s |
| mirrored | ✅ completed | 0 | 54.0 s |
| shuffled | ✅ completed | 0 | 54.2 s |
| stop_missing (no Save) | ✅ correct stop, nothing typed/clicked | 0 | 8.8 s |
| stop_ambiguous (two Save) | ✅ correct stop, nothing typed/clicked | 0 | 8.1 s |

Confirmation rerun (attempt 10, identical config): 3/3 · 2/2 · 0 again.
Evidence in `evidence/`; full table, per-step times, one full run, one hard
case, iteration history and limits in [RESULTS.md](RESULTS.md).

![Ambiguous case — two identical Save buttons](evidence/stop_ambiguous/step1.png)

*The hard case: two identical green "Save expense" buttons. VisionPsy2 answers
`{"save_buttons":2}` and the guardrail stops the agent before any click.*

## Honest limits

- Three fictional apps: clean 5-element ExpenseDesk, dense 20-element
  InvoiceDesk (2/2 + 1/1, ~2.4–3.5 min/run) and DifficultDesk with
  scrolling, a modal popup and 12px labels (2/2 + 1/1, ~4–4.3 min/run).
  All are fictional, high-contrast forms built for this entry; real-world
  UIs with live data, animations or lower contrast remain untested.
  Badging all 20 dense elements at once scored 0/2 — the chunked scan +
  confirm-before-act (plus scroll-search in `difficultdesk/agent.py`) is
  what makes the dense/difficult cases work, at a latency cost.
- The plan is deterministic; VisionPsy2 is the perception layer
  (count/stop, grounding, verify), not a free-form planner — attempts 1–2 in
  RESULTS.md show why at 850M scale.
- Latency ~5–10 s/model call on this CPU VM. The demo video is an honest time-lapse
  of real step screenshots with real times stated.

## Attribution and licence

- VisionPsy2 model + upstream inference code:
  [tether-ai-research/qvac-visionpsy2](https://github.com/tether-ai-research/qvac-visionpsy2),
  Tether AI Research / QVAC, Apache 2.0. Model: VisionPsy2-850M,
  `VisionPsy2-850M-q4_k_m-imat.gguf` + `mmproj-VisionPsy2-850M-q8.gguf`.
- llama.cpp: ggml-org, MIT.
- This repo's own code: MIT (see `LICENSE`). All receipt data is fictional.
