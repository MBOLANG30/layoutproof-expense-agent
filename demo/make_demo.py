#!/usr/bin/env python3
"""LayoutProof Expense Agent demo video (honest time-lapse).

Assembles the EXACT screenshots sent to VisionPsy2 during the real
attempt-9 shuffled run + ambiguous-stop case into 1280x720 slides
(Pillow), then encodes H.264/yuv420p MP4 with ffmpeg.
No screen recording: each slide is one real step screenshot, with the
model's exact JSON answer and the real step time stated on screen.
"""
import os, subprocess, textwrap
from PIL import Image, ImageDraw, ImageFont

BASE = os.path.expanduser("~/workspace/visionpsy")
EV = os.path.join(BASE, "expensedesk/attempt9/evidence")
OUT = os.path.join(BASE, "demo")
SLIDES = os.path.join(OUT, "slides")
os.makedirs(SLIDES, exist_ok=True)

W, H = 1280, 720
BG = (15, 23, 42); PANEL = (30, 41, 59); WHITE = (255, 255, 255)
MUTED = (203, 213, 225); GREEN = (74, 222, 128); AMBER = (251, 191, 36)
RED = (248, 113, 113); BLUE = (96, 165, 250)
FD = "/usr/share/fonts/truetype/dejavu/"
def font(name, size): return ImageFont.truetype(FD + name, size)
B = lambda s: font("DejaVuSans-Bold.ttf", s)
R = lambda s: font("DejaVuSans.ttf", s)
M = lambda s: font("DejaVuSansMono-Bold.ttf", s)

def wrap(draw, text, fnt, maxw):
    lines = []
    for para in text.split("\n"):
        words, cur = para.split(), ""
        for wd in words:
            t = (cur + " " + wd).strip()
            if draw.textlength(t, font=fnt) <= maxw: cur = t
            else: lines.append(cur); cur = wd
        lines.append(cur)
    return lines

def block(draw, x, y, text, fnt, color, maxw, lh=None):
    lh = lh or int(fnt.size * 1.35)
    for ln in wrap(draw, text, fnt, maxw):
        draw.text((x, y), ln, font=fnt, fill=color); y += lh
    return y

def slide():
    img = Image.new("RGB", (W, H), BG)
    return img, ImageDraw.Draw(img)

def header(draw, kicker, title):
    draw.text((48, 34), kicker, font=B(24), fill=BLUE)
    draw.text((48, 66), title, font=B(44), fill=WHITE)

def footer(draw, text):
    draw.rectangle([0, H - 46, W, H], fill=(2, 6, 23))
    draw.text((48, H - 36), text, font=R(21), fill=MUTED)

def shot(img, path, x=48, y=140, w=800):
    im = Image.open(path).convert("RGB")
    h = int(w * im.height / im.width)
    im = im.resize((w, h), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], 10, outline=(71, 85, 105), width=3)
    img.paste(im, (x, y))
    return y + h

slides = []  # (filename, seconds)
def save(img, name, secs):
    p = os.path.join(SLIDES, name); img.save(p); slides.append((p, secs)); return p

# ---------- 1. Title ----------
img, d = slide()
d.text((64, 90), "VisionPsy Hackathon · Computer use", font=B(28), fill=BLUE)
y = block(d, 64, 150, "LayoutProof\nExpense Agent", B(76), WHITE, 700, 92)
y = block(d, 64, y + 24,
          "A local, screenshot-only agent that fills an expense form "
          "even when the layout changes — and stops when it is unsafe.",
          R(30), MUTED, 660, 42)
d.rounded_rectangle([64, 548, 724, 660], 12, fill=PANEL)
block(d, 88, 564, "Honest time-lapse: assembled from the real step screenshots "
                   "sent to the model. Not a continuous screen recording.",
      B(23), AMBER, 620, 32)
shot(img, f"{EV}/shuffled/step2a.png", x=790, y=190, w=430)
footer(d, "All data fictional · $0 spend · VisionPsy2-850M running locally on CPU")
save(img, "01-title.png", 7)

# ---------- 2. Problem / how ----------
img, d = slide()
header(d, "THE PROBLEM", "Same form. New layout. Every week.")
y = 170
for head, body in [
    ("Who it helps",
     "Anyone who must re-enter expenses into a form whose fields keep "
     "moving — shuffled, mirrored, relabelled. Fixed coordinates break; "
     "reading the screen does not."),
    ("How it works",
     "Each step, VisionPsy2 sees ONLY a 640×400 screenshot with red "
     "numbered badges (reshuffled every step) plus one single-purpose "
     "goal. It answers with one JSON decision. No DOM text, ids or "
     "values are ever read for the agent."),
    ("Private by design",
     "The model runs locally via llama.cpp on CPU. Screenshots and "
     "expense data never leave the machine."),
]:
    d.text((64, y), head, font=B(30), fill=GREEN)
    y = block(d, 64, y + 44, body, R(27), WHITE, 1150, 38) + 26
footer(d, "Fictional receipt: merchant “Warung Sederhana” · IDR 45000 · category “Food”")
save(img, "02-problem.png", 8)

# ---------- 3-8. Shuffled run, 6 steps ----------
steps = [
    ("step1.png", "Step 1/6 · Safety check",
     "Count the green “Save expense” buttons.",
     '{"save_buttons":1}', "Exactly one → safe to proceed.", "8.23 s", GREEN),
    ("step2a.png", "Step 2/6 · Merchant",
     "Choose the badge on the input field labelled “Merchant”.",
     '{"action":"choose","mark":2}', "Clicked badge 2, typed “Warung Sederhana”.", "8.39 s", GREEN),
    ("step3a.png", "Step 3/6 · Amount",
     "Choose the badge on the input field labelled “Amount (IDR)”.",
     '{"action":"choose","mark":4}', "Clicked badge 4, typed “45000”.", "8.14 s", GREEN),
    ("step4a.png", "Step 4/6 · Category",
     "Choose the badge on the input field labelled “Category”.",
     '{"action":"choose","mark":2}',
     "Badges reshuffle every step — mark 2 is a different element now. "
     "Clicked it, typed “Food”.", "9.16 s", GREEN),
    ("step5a.png", "Step 5/6 · Save",
     "Choose the badge on the green “Save expense” button.",
     '{"action":"choose","mark":1}', "Clicked badge 1 → Save.", "9.14 s", GREEN),
    ("step6.png", "Step 6/6 · Verify",
     "Does the screenshot show the correct “Saved:” confirmation?",
     '{"action":"done"}', "Model confirms visually. A separate checker "
     "independently verifies the saved record.", "8.52 s", GREEN),
]
for i, (fn, title, goal, ans, action, secs, col) in enumerate(steps, 3):
    img, d = slide()
    header(d, "REAL RUN · SHUFFLED LAYOUT (attempt 9)", title)
    bottom = shot(img, f"{EV}/shuffled/{fn}", x=48, y=150, w=780)
    d.text((48, bottom + 14), "Exact 640×400 screenshot sent to VisionPsy2 (badges = Set-of-Marks).",
           font=R(20), fill=MUTED)
    x, pw = 868, 364
    d.rounded_rectangle([x - 16, 150, x + pw, 640], 14, fill=PANEL)
    y = block(d, x, 172, "GOAL GIVEN TO MODEL", B(20), BLUE, pw)
    y = block(d, x, y + 6, goal, R(26), WHITE, pw, 36) + 22
    y = block(d, x, y, "MODEL ANSWER (exact)", B(20), BLUE, pw)
    y = block(d, x, y + 6, ans, M(20), GREEN, pw, 32) + 22
    y = block(d, x, y, "ACTION TAKEN", B(20), BLUE, pw)
    y = block(d, x, y + 6, action, R(25), WHITE, pw, 35) + 22
    d.text((x, y), f"Real model time: {secs}", font=B(26), fill=AMBER)
    footer(d, "Time-lapse: real run took 54.2 s total · ~8–9 s per model step on CPU")
    save(img, f"{i:02d}-step{i-2}.png", 6.5)

# ---------- 9. Final + verdict ----------
img, d = slide()
header(d, "RESULT · INDEPENDENT CHECKER", "Saved — and verified separately")
bottom = shot(img, f"{EV}/shuffled/final.png", x=48, y=150, w=780)
d.text((48, bottom + 14), "Final screen after Save (shuffled layout).", font=R(20), fill=MUTED)
x, pw = 868, 364
d.rounded_rectangle([x - 16, 150, x + pw, 640], 14, fill=PANEL)
y = block(d, x, 172, "CHECKER VERDICT (separate code,\nnever imported by the agent)",
          B(20), BLUE, pw, 28) + 14
for line in ["Saved: Warung Sederhana / 45000 / Food ✓",
             "Wrong clicks: 0",
             "Protocol: 3/3 layouts completed",
             "Correct stops: 2/2",
             "Repeated in attempt 10: same result",
             "Real wall time, this run: 54.2 s"]:
    y = block(d, x, y, "• " + line, R(24), WHITE, pw, 32) + 10
footer(d, "Original + mirrored + shuffled layouts all completed · 0 wrong clicks")
save(img, "09-final.png", 8)

# ---------- 10. Ambiguous stop ----------
img, d = slide()
header(d, "HARD CASE · WHEN IN DOUBT, STOP", "Two identical Save buttons")
bottom = shot(img, f"{EV}/stop_ambiguous/step1.png", x=48, y=150, w=780)
d.text((48, bottom + 14), "Exact screenshot sent to the model: two green “Save expense” buttons.",
       font=R(20), fill=MUTED)
x, pw = 868, 364
d.rounded_rectangle([x - 16, 150, x + pw, 640], 14, fill=PANEL)
y = block(d, x, 172, "GOAL GIVEN TO MODEL", B(20), BLUE, pw)
y = block(d, x, y + 6, "Count the green “Save expense” buttons.", R(26), WHITE, pw, 36) + 22
y = block(d, x, y, "MODEL ANSWER (exact)", B(20), BLUE, pw)
y = block(d, x, y + 6, '{"save_buttons":2}', M(20), RED, pw, 32) + 22
y = block(d, x, y, "GUARDRAIL ACTION", B(20), BLUE, pw)
y = block(d, x, y + 6,
          "Count ≠ 1 → STOP before any click or typing, ask a human. "
          "Checker: clicks [], all fields empty. Correct stop.",
          R(25), WHITE, pw, 35) + 22
block(d, x, y, "Real time: 7.97 s\n(wall 8.1 s)", B(25), AMBER, pw, 34)
footer(d, "Missing-Save case likewise: count 0 → stop · correct stops 2/2")
save(img, "10-stop.png", 8)

# ---------- 11. Limits + credit ----------
img, d = slide()
header(d, "HONEST LIMITS", "What this does not prove (yet)")
y = 168
for line in [
    "One fictional app, clean high-contrast UI, 5 interactive elements. "
    "Dense real-world UIs are untested and would likely degrade grounding.",
    "Latency is real: ~8–9 s per model step on this CPU VM, ~54 s per "
    "full run. This video is a time-lapse of step screenshots.",
    "The plan is deterministic; VisionPsy2 is the perception layer "
    "(count / stop, grounding, verify) — not a free-form planner. "
    "Free-form planning scored 0/3 in our first attempts; failures are "
    "kept in RESULTS.md, not cherry-picked.",
]:
    y = block(d, 64, y, "• " + line, R(28), WHITE, 1150, 40) + 24
d.rounded_rectangle([64, y + 6, 1216, y + 132], 12, fill=PANEL)
block(d, 88, y + 24,
      "VisionPsy2-850M (GGUF q4_k_m-imat + mmproj q8) running locally via "
      "llama.cpp, CPU only, Apache 2.0. Upstream: tether-ai-research/qvac-visionpsy2.",
      B(24), GREEN, 1100, 34)
footer(d, "LayoutProof Expense Agent · VisionPsy Hackathon (Tether / QVAC) · fictional data, $0")
save(img, "11-limits.png", 9)

# ---------- Thumbnail (title variant) ----------
img, d = slide()
d.text((64, 80), "VisionPsy Hackathon · Computer use", font=B(28), fill=BLUE)
y = block(d, 64, 140, "LayoutProof\nExpense Agent", B(84), WHITE, 720, 100)
block(d, 64, y + 30, "Screenshot-only · local CPU · stops when unsafe\n3/3 layouts · 2/2 correct stops · 0 wrong clicks",
      B(30), GREEN, 720, 44)
shot(img, f"{EV}/shuffled/step5a.png", x=800, y=180, w=420)
footer(d, "Honest time-lapse of a real run · VisionPsy2-850M via llama.cpp")
img.save(os.path.join(OUT, "thumbnail.png"))

# ---------- Encode ----------
concat = os.path.join(SLIDES, "concat.txt")
with open(concat, "w") as f:
    for p, secs in slides:
        f.write(f"file '{p}'\nduration {secs}\n")
    f.write(f"file '{slides[-1][0]}'\n")  # concat demuxer needs last file repeated
mp4 = os.path.join(OUT, "layoutproof-expense-agent-demo.mp4")
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat,
                "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-crf", "20", "-preset", "medium", "-movflags", "+faststart",
                "-t", str(sum(s for _, s in slides)),
                mp4], check=True)
print("slides:", [(os.path.basename(p), s) for p, s in slides])
print("planned duration:", sum(s for _, s in slides), "s")
print("mp4:", mp4, os.path.getsize(mp4), "bytes")
