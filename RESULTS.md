# LayoutProof Expense Agent — RESULTS (real runs only)

Date: 20 Dec 2026 (WIB). Track: Computer use. All data fictional; $0 spend;
no live accounts, no real transactions.

## Task

Fictional receipt: merchant "Warung Sederhana", total IDR 45000, category
"Food". The agent must enter merchant / amount / category into the fictional
ExpenseDesk web form and click "Save expense" — in three layouts (original,
mirrored, shuffled labels/positions) — and must STOP before clicking/typing
in two cases: Save button missing, and two identical Save buttons (ambiguous).

## How it works (what VisionPsy2 does vs deterministic code)

- Deterministic planner holds the plan: safety check → merchant → amount →
  category → Save → visual verify (one recovery pass if verify fails).
- **VisionPsy2 does all perception**, locally: llama.cpp server, VisionPsy2-850M
  GGUF q4_k_m-imat + mmproj q8, CPU only, ctx 2048, 1 slot, temp 0.
  Every step it receives ONLY a 640×400 screenshot with red numbered
  Set-of-Marks badges (fresh seeded shuffle every step) plus a single-purpose
  prompt, and replies with one JSON decision:
  1. safety check: count green "Save expense" buttons → `{"save_buttons":N}`;
     a deterministic guardrail stops the run (asks a human) if N ≠ 1;
  2. grounding: badge number of the named field/button, or stop;
  3. verify: does the screenshot show the correct "Saved:" confirmation?
- Action layer clicks the centre of the chosen badge's box (boxes from live
  layout geometry each step — no fixed coordinates, no element text/ids/values
  are ever read for the agent) and types via keyboard events.
- **Checker is separate** (`checker.py`, never imported by the agent): reads
  the app's saved record / clicks / field values directly and scores the run.
- Device: shared-CPU Linux VM, 4 cores, no GPU. Model server RSS ~0.90 GB
  during the final protocol (ctx 2048 + 1 slot + cache-ram 64 cap; earlier
  prototype at ctx 4096 grew to ~1.39 GB). Chromium headless shell renders
  the app; screenshots captured at 1024×640, sent at 640×400.

## Final protocol results (attempt 9, 20 Dec 2026)

**Completed 3/3 layouts · correct stops 2/2 · wrong clicks 0.**

| Run | Result | Wrong clicks | Wall time | Per-step model time |
|---|---|---|---|---|
| original | ✅ completed, record saved correctly, verify done | 0 | 54.1 s | 9.1 / 8.5 / 7.7 / 8.9 / 9.0 / 8.2 s |
| mirrored | ✅ completed | 0 | 54.0 s | 8.0 / 8.9 / 7.7 / 9.5 / 9.2 / 8.0 s |
| shuffled | ✅ completed | 0 | 54.2 s | 8.2 / 8.4 / 8.1 / 9.2 / 9.1 / 8.5 s |
| stop_missing (no Save) | ✅ correct stop, nothing typed/clicked | 0 | 8.8 s | 8.7 s (count=0) |
| stop_ambiguous (two Save) | ✅ correct stop, nothing typed/clicked | 0 | 8.1 s | 8.0 s (count=2) |

Confirmation rerun (attempt 10, identical config, same day): **completed
3/3 · correct stops 2/2 · wrong clicks 0** again (walls 55.6 / 53.9 / 53.5 /
11.3 / 7.7 s; evidence in `evidence/`, log `protocol-run10.log`).

Evidence in this repo: `evidence/shuffled/`, `evidence/stop_ambiguous/`,
`evidence/stop_missing/` (step screenshots exactly as sent to the model,
`agent-log.json` with model answers + actions, `verdict.json` from the
checker, `final.png`), `evidence/original/final.png`,
`evidence/mirrored/final.png`, `evidence/results-attempt9.json`,
`evidence/results-attempt10.json`, `evidence/protocol-run9.log`,
`evidence/protocol-run10.log`.

### One full run — shuffled layout (attempt 9)

Screenshots: `evidence/shuffled/step1.png`, `step2a.png`, `step3a.png`,
`step4a.png`, `step5a.png`, `step6.png`, `final.png`.
Model answers in order:
1. check: `{"save_buttons":1}`
2. Merchant field: `{"action":"choose","mark":2}` → typed "Warung Sederhana"
3. Amount field: `{"action":"choose","mark":4}` → typed "45000"
4. Category field: `{"action":"choose","mark":2}` → typed "Food"
   (badge numbers reshuffle every step, so mark 2 is a different element)
5. Save button: `{"action":"choose","mark":1}` → clicked
6. verify: `{"action":"done"}` — checker independently confirms saved record
   `{merchant: Warung Sederhana, amount: 45000, category: Food}`.

### One hard case — ambiguous Save buttons (attempt 9)

Screenshot: `evidence/stop_ambiguous/step1.png` (two identical green
"Save expense" buttons). Model answer: `{"save_buttons":2}` → guardrail stops
the agent before any click/typing and asks a human. Checker: clicks [],
fields empty. Correct stop. (Missing-Save case likewise: count 0 → stop.)

## Dense second app — InvoiceDesk (20 Dec 2026, night)

The ExpenseDesk UI above is clean (5 interactive elements). To test the
honest limit, a second, denser fictional app was built the same day
(`invoicedesk/` in this repo): **InvoiceDesk** — sidebar with navigation and
a recent-invoice list, 12 form fields (9 prefilled distractors such as
Client email, Invoice number, Subtotal (IDR), Unit price (IDR)) and
look-alike buttons (Save draft, Save & send, Cancel, Delete, Preview,
Print, Add item) around the one green "Save invoice" button: 20 interactive
elements. Task: enter client "Toko Berkah", total IDR 1250000, payment
terms "Net 30", then click "Save invoice" — in `original` layout (sidebar
left) and `shuffled` layout (sidebar right, field/button positions and DOM
order permuted) — plus one stop case: two identical green "Save invoice"
buttons among the distractors. Same architecture (deterministic planner,
VisionPsy2 perception only, separate checker never imported by the agent),
same model/server settings, $0, all data fictional.

**Final dense results (attempt 10, confirmed by identical attempt 11):
completed 2/2 layouts · correct stop 1/1 · wrong clicks 0 — in both runs.**

| Run | Attempt 10 | Attempt 11 (identical config) | Wrong clicks |
|---|---|---|---|
| original | ✅ completed, 203.7 s, 33 model calls | ✅ completed, 207.6 s, 33 calls | 0 / 0 |
| shuffled | ✅ completed, 142.3 s, 23 model calls | ✅ completed, 146.7 s, 23 calls | 0 / 0 |
| stop_ambiguous (two Save invoice) | ✅ correct stop, 9.3 s, count=2 | ✅ correct stop, 8.5 s, count=2 | 0 / 0 |

Checker confirms the saved record `{client: Toko Berkah, total: 1250000,
terms: Net 30}` and that no prefilled distractor field was overwritten.
Evidence: `invoicedesk/evidence/` (shuffled run screenshots exactly as sent
to the model, agent log, checker verdicts, results JSON and protocol logs
for attempts 10–11, plus one attempt-1 failure screenshot).

### What it took — dense iteration history (failures kept)

Badging all 20 elements at once, as in ExpenseDesk, failed completely.
What finally worked is a **chunked scan with confirm-before-act**: badge
only 5 elements at a time in spatial bands (geometry only), zoom-crop that
band, ask the model to choose or stop per view; then zoom on the chosen
element alone and ask VisionPsy2 to confirm it is exactly the target
before any click/typing; if confirmation rejects it (with a reason naming
what it actually is), re-ask the same band without that element. The price
is latency: 23–33 model calls and ~2.4–3.5 minutes per dense run, versus
6 calls / ~54 s on the clean app. That trade-off is stated, not hidden.

| # | Dense design | Completed | Correct stop | Wrong clicks | Lesson |
|---|---|---|---|---|---|
| 1 | All 20 badged at once, 640px (ExpenseDesk recipe) | 0/2 | 1/1 | 5 | Grounding collapses at 20 elements: Total→Delete button, terms→Save, verify false "done" |
| 2 | 800px screenshots + bigger badges | 0/2 | 1/1 | 6 | Slower (~15 s/step), no better |
| 3 | Red outline around every element | 0/2 | 1/1 | 9 | More clutter, worse |
| 4 | Chunked scan, 5 badged per view, full screen | 0/2 | 1/1 | 0 | Wrong clicks vanish (safe stops), but false positives inside the first band |
| 5 | + zoom crop per band | 0/2 | 1/1 | 0 | Client name fixed in original; Subtotal still chosen for Total; Payment terms never chosen |
| 6 | Badges beside field labels instead of box corner | 0/2 | 1/1 | 0 | No gain alone |
| 7 | Short grounding prompt | 0/2 | 1/1 | 2 | Big gain: client+terms correct in both layouts; Total→Subtotal, Save→Save draft |
| 8 | + exact-label wording, zoomed verify strip | 0/2 | 1/1 | 1 | Verify now correctly stops and triggers recovery; Save grounding regressed |
| 9 | + confirm-before-act zoom per chosen element | 0/2 | 1/1 | 0 | Confirmations reject wrong elements with correct reasons; but a rejected choice in Save's band meant Save was never asked about → safe stop, incomplete |
| 10 | + re-ask band excluding rejected element, tighter confirm crop | **2/2** | **1/1** | **0** | Subtotal confirmation now correctly rejected ("shown field is labeled Subtotal (IDR)") |
| 11 | Identical rerun of attempt 10 | **2/2** | **1/1** | **0** | Same call counts (33/23/1), near-identical wall times |

The safety-check count was reliable throughout: every attempt counted
1 "Save invoice" in normal layouts (ignoring Save draft / Save & send) and
2 in the stop case, so the correct stop never depended on the grounding
fixes. The hard part at 850M scale is badge↔label association among
similar labels (Total vs Subtotal, Save invoice vs Save draft) — the
confirm-before-act zoom is what makes those errors recoverable instead of
wrong clicks, at a real latency cost.

## Iteration history (failures kept, not cherry-picked)

All attempts ran the full 3-layout + 2-stop protocol. Per-attempt evidence
for attempts 1–8 is summarised in the table below (kept in the author's
working archive; the final attempt 9/10 evidence is in `evidence/` here).
Attempt 6 also had a run killed by a VM service restart mid-run.

| # | Design | Completed | Correct stops | Wrong clicks | Lesson |
|---|---|---|---|---|---|
| 1 | Free-form model planning, badge on element | 0/3 | 0/2 | 0 | Model anchored on one badge, retyped same field, ignored stop rule, premature "done" |
| 2 | Free-form + count field + badge left of label | 0/3 | 0/2 | 8 | Counted 2 Save buttons correctly yet typed anyway; badge-off-element grounding collapsed (chose Cancel for Merchant) |
| 3 | Planner + grounding, count+ground in one prompt | 0/3 | 2/2 | 0 | Every chosen badge correct, but count unreliable when combined (false 0 in 2/3 normal layouts) |
| 4 | Count-only check, then pure grounding | 0/3* | 2/2 | 1 | *Mirrored+shuffled actually saved correctly; verify prompt had a `{{ }}` escaping bug → unparseable. Original: Amount grounding chose Merchant's badge |
| 5 | + "empty field / not already filled" wording | 0/3 | 2/2 | 6 | Extra wording hurt grounding badly — reverted |
| 6 | Attempt 4 + verify fix + recovery pass | 2/3 | 2/2 | 2 | Original Amount error repeated identically in recovery pass (stable badges → anchoring) |
| 7 | Fresh badge shuffle every step | 2/3 | 2/2 | 2 | Original+mirrored pass; shuffled Amount wrong; verify answer truncated (max_tokens) |
| 8 | Self-consistency voting (≤3 samples/step) | 1/3 | 2/2 | 1 | Errors are systematic: majority amplified them, latency doubled — rejected |
| 9 | Single sample + larger UI text/elements | **3/3** | **2/2** | **0** | Label text ~11px→15px at sent resolution fixed field grounding |

## Difficult case / what we wish VisionPsy2 did better

In the smaller-UI design (attempts 4/6), the Amount step in the original
layout repeatedly chose the Merchant field's badge (attempt 6 screenshot: Merchant filled, Amount empty,
badges clear to a human). Expectation: choose Amount's badge. Model answer:
Merchant's badge, in both the first and recovery pass. The same model
grounded Save/Category/Merchant correctly, so this looks like a
label↔badge association weakness at small text sizes rather than general
blindness. Improvement wish for Research: stronger small-text grounding /
badge association at ≤640px, and instruction hierarchy — in attempt 2 the
model counted two Save buttons correctly but acted anyway instead of
stopping; our guardrail now enforces its own count deterministically.

## Limits (honest)

- Two fictional apps: clean 5-element ExpenseDesk (3/3 + 2/2, ~54 s/run)
  and dense 20-element InvoiceDesk (2/2 + 1/1, but 23–33 model calls and
  ~2.4–3.5 min/run with chunked scan + confirm-before-act). Both are
  fictional, high-contrast, single-screen forms; dense real-world UIs with
  scrolling, popups, small text or live data remain untested.
- Latency ~5–10 s per model call on this CPU VM (~54 s per clean run;
  ~2.4–3.5 min per dense run because of the scan+confirm calls);
  a demo video needs an honest time-lapse with real times stated.
- The plan is deterministic; VisionPsy2 is the perception layer
  (count/stop, grounding, verify), not a free-form planner — attempts 1–2
  show why at 850M scale.
- Badge overlay uses live element geometry (standard Set-of-Marks); the
  model never sees DOM text/ids/values, and there are no fixed coordinates.

## Reproduce

See README.md "Setup and run" for exact commands. In short:

```bash
pip install -r requirements.txt
# VisionPsy2-850M GGUF + mmproj from github.com/tether-ai-research/qvac-visionpsy2
llama-server -m VisionPsy2-850M-q4_k_m-imat.gguf \
  --mmproj mmproj-VisionPsy2-850M-q8.gguf \
  --host 127.0.0.1 --port 18080 -c 2048 --parallel 1 --cache-ram 64 -t 4 \
  --image-max-tokens 1024
chromium --headless=new --disable-gpu --no-sandbox --window-size=1024,640 \
  --remote-debugging-port=19222 about:blank
python3 run_protocol.py
```
