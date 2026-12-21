# Daily Shorts playbook (for the scheduled Claude session)

Goal of one run: learn from the channel's numbers, then make **one** new English YouTube Short (**25–35 s**, 1080x1920) in the house style and
upload it **publicly** to the connected channel. Quality over speed.

## Retention first (the #1 reason for low views, measured 2026-12-21)
Viewers watched only 42–52% of our 56-second videos. Shorts only get pushed past ~1000 views when most
viewers watch to the end (and rewatch). So every video must be built for watch-through:
- **Length 25–35 s.** Cut everything that is not the hook, the metaphor, the one study number and the
  payoff. One idea per video. Fewer, shorter voice lines (aim for ~70–90 words total).
- **Second 0 already says something:** the voice starts on frame 0 with the hook line and the big label is
  on screen from frame 0. No silent build-up, no logo, no slow zoom. The 3D hook is at most ~2.5 s.
- **Open a loop in the first line, close it in the last seconds** ("…then this happened" → payoff at the end),
  and a mid-video re-hook around 40–60% ("but here's the weird part").
- **Seamless loop:** the last line should lead back into the first frame (end on the same object/shot as the
  hook, or a sentence that the opening line completes), so viewers rewatch.
- Change something on screen at least every ~1.5 s (new word, object motion, zoom, colour flash).
- **Titles:** vary the pattern (not every title "Why …"): a surprising claim, a number, a "you" question,
  "Stop doing X", etc. Max ~50 characters. Title must match the hook.
- Judge videos by `watched %` (tools/stats.py, YouTube Analytics, ~2 days delay) as well as views/h.
  Target: watched % above 70%. Record what pushes it up in LEARNINGS.md.

## House style (copy `videos/icecube.py`, but shorter)
- Black background, floating dust, glowing thin line art, white stick figure, floor line at `FLOOR`.
- Small lowercase "lead" line + big UPPERCASE caption revealed word by word (white / YEL / RED),
  red scribble circle on key words (5th field of a caption = True).
- ONE strong visual metaphor carried through the whole video (ice cube + thermometer, spring, battery,
  seed under ground, bamboo, compound-interest snowball, rubber band, iceberg, dominoes, ...).
- A real study with author, institution and year, shown as numbers/bars, with `source(d, ...)` at the bottom.
- Ends with a "Comment <WORD>" call to action and a bouncing arrow.
- **First ~2–2.5 seconds = a 3D hook clip that shows THE VIDEO'S OWN METAPHOR** (Blender, `HOOK_3D`, see
  `hook3d.py` and `videos/icecube3d.py`). The hook is the opening of the same story, not a random
  explosion: ice-cube video → a real ice cube next to a rising thermometer that suddenly melts; trampoline
  video → a rocket launched from a net that stretches; overthinking video → a bullet that "can't decide".
  Show the metaphor object in a blue grid "test room", let something strange happen to it, and name it
  with a big label + the voice ("THIS ICE CUBE DID NOTHING FOR 31°. THEN THIS HAPPENED."). The body must
  then explain exactly that object. Never use a 3D object the body doesn't talk about.
  - Built-in scenes: `{"scene": "melt"}` (ice cube + thermometer + heat lamp), `{"scene": "impact", ...}`
    (projectile hits target: only when the metaphor IS about an impact).
  - For any other metaphor write the scene yourself: `HOOK_3D = {"script": "videos/<slug>_hook3d.py"}` with a
    `build()` that uses the helpers in hook3d.py (mat, cam_path, key, show_from, light, key_light, ...).
    Test a few frames first with `{"only_frames": [5, 40, 70]}` and look at them: object fully in frame,
    readable, nothing cut off, the key moment clearly visible.
  - Time the impact (`impact_frame`, `HOOK_HITS`) to the word in HOOK_LINE where the twist happens.
- (old 2D hook) **First 3 seconds = crazy hook animation** (something falls/explodes/shatters/launches/transforms, with
  `HOOK_HITS` for flash + shake + boom) and a clickbait-y but honest line, e.g. "THIS SPRING / EXPLAINS / YOUR LIFE."

## Rules for content
- Topics: psychology, money, mindset, habits, motivation. Check `python3 tools/channel_titles.py` first and
  do not repeat a topic, metaphor or study already on the channel.
- Facts must be real and correctly cited. Only use studies you are confident about (well-known, replicated or
  widely reported) with the correct numbers. Never invent a statistic, author, university or year.
- Captions on screen must match what the voice says. Keep the voice lines short and punchy.
- Spell numbers out in LINES ("twenty-five degrees") so the voice reads them well.

## Learning loop (every run)
- `python3 tools/stats.py` shows every video on the channel with views, views per hour since publishing,
  like % and comment %, joined with each engine video's `STYLE` tags (topic, metaphor, hook, hook_text,
  study, cta). Videos younger than ~24 h are too early to judge; compare videos at similar age.
- `LEARNINGS.md` is the channel's memory. Read it before choosing what to make. After looking at the
  stats, update it: refresh the scoreboard (top and bottom performers with numbers), and write down
  concrete, evidence-based conclusions ("falling-object hooks beat slow intros: 3 videos, ~2x views/h").
  Don't conclude from one video; mark ideas as hypotheses until several videos back them up.
- Choose the next video with explore/exploit: most runs (about 3 in 5) build on patterns that are winning
  (similar topic family, hook type, title style); the rest test one new idea at a time (a new topic family,
  hook type, title format or length) so the channel keeps learning. Write which hypothesis this video tests
  in its `STYLE["test"]`.
- Every video module must have a `STYLE` dict (see `videos/icecube.py`) so its performance can be tracked.
- Title and first 2 seconds matter most for Shorts: learn which title patterns and hook lines win.

## Steps
1. Setup (once per container):
   `pip install -q kokoro-onnx soundfile` and, if `$TTS_DIR` (default `<repo>/../tts`) lacks them, download
   `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx` and
   `.../voices-v1.0.bin` into it.
   3D hooks need Blender's Python module in a Python 3.11 env next to the repo:
   `pip install -q uv && uv venv -q -p 3.11 <repo>/../bpyenv && VIRTUAL_ENV=<repo>/../bpyenv uv pip install -q bpy==5.0.1 numpy`
   (or set `BPY_PYTHON`). The hook clip renders in ~8–10 minutes on CPU; run the final render in the
   background if a command would exceed 10 minutes.
2. Learn: `python3 tools/stats.py`, read and update `LEARNINGS.md` (see Learning loop), then pick a fresh
   topic + metaphor + study that is not on the channel yet.
3. Write `videos/<slug>.py` (slug = short snake_case). Same interface as `videos/icecube.py`
   (CAPS, TOTAL, HOOK_LINE, LINES, META, draw_scene, hook, HOOK_HITS, optional SFX_TICKS / SFX_SHIMMER).
   Reuse engine helpers: figure, iso_box, sign, bars, source, arrow_down, pointer, shockwave, shatter, hook_title.
4. `python3 engine.py <slug> --sheet` and LOOK at `out/<slug>_sheet.png`. Fix text that is cut off or
   overlaps the drawing, empty frames, and anything below y≈1600 that matters. Repeat until clean.
5. `python3 engine.py <slug>` → `out/<slug>.mp4` + `out/<slug>.meta.json`.
   META title ≤ 100 chars and ends with `#shorts`; description includes the source and 4–5 hashtags.
6. Upload exactly once: `python3 tools/upload_youtube.py out/<slug>.mp4 out/<slug>.meta.json`.
   If the result is unclear, run `tools/channel_titles.py` to check before ever retrying (a retry posts a duplicate).
7. Commit `videos/<slug>.py` and `LEARNINGS.md` (never the mp4/out folder) and push to the working branch.
8. Finish with one line: title + https://youtube.com/shorts/<id>.
