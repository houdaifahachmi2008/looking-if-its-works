# Daily Shorts playbook (for the scheduled Claude session)

Goal of one run: make **one** new English YouTube Short (45–60 s, 1080x1920) in the house style and
upload it **publicly** to the connected channel. Quality over speed.

## House style (copy `videos/icecube.py`)
- Black background, floating dust, glowing thin line art, white stick figure, floor line at `FLOOR`.
- Small lowercase "lead" line + big UPPERCASE caption revealed word by word (white / YEL / RED),
  red scribble circle on key words (5th field of a caption = True).
- ONE strong visual metaphor carried through the whole video (ice cube + thermometer, spring, battery,
  seed under ground, bamboo, compound-interest snowball, rubber band, iceberg, dominoes, ...).
- A real study with author, institution and year, shown as numbers/bars, with `source(d, ...)` at the bottom.
- Ends with a "Comment <WORD>" call to action and a bouncing arrow.
- **First 3 seconds = crazy hook animation** (something falls/explodes/shatters/launches/transforms, with
  `HOOK_HITS` for flash + shake + boom) and a clickbait-y but honest line, e.g. "THIS SPRING / EXPLAINS / YOUR LIFE."

## Rules for content
- Topics: psychology, money, mindset, habits, motivation. Check `python3 tools/channel_titles.py` first and
  do not repeat a topic, metaphor or study already on the channel.
- Facts must be real and correctly cited. Only use studies you are confident about (well-known, replicated or
  widely reported) with the correct numbers. Never invent a statistic, author, university or year.
- Captions on screen must match what the voice says. Keep the voice lines short and punchy.
- Spell numbers out in LINES ("twenty-five degrees") so the voice reads them well.

## Steps
1. Setup (once per container):
   `pip install -q kokoro-onnx soundfile` and, if `$TTS_DIR` (default `<repo>/../tts`) lacks them, download
   `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx` and
   `.../voices-v1.0.bin` into it.
2. `python3 tools/channel_titles.py` → pick a fresh topic + metaphor + study.
3. Write `videos/<slug>.py` (slug = short snake_case). Same interface as `videos/icecube.py`
   (CAPS, TOTAL, HOOK_LINE, LINES, META, draw_scene, hook, HOOK_HITS, optional SFX_TICKS / SFX_SHIMMER).
   Reuse engine helpers: figure, iso_box, sign, bars, source, arrow_down, pointer, shockwave, shatter, hook_title.
4. `python3 engine.py <slug> --sheet` and LOOK at `out/<slug>_sheet.png`. Fix text that is cut off or
   overlaps the drawing, empty frames, and anything below y≈1600 that matters. Repeat until clean.
5. `python3 engine.py <slug>` → `out/<slug>.mp4` + `out/<slug>.meta.json`.
   META title ≤ 100 chars and ends with `#shorts`; description includes the source and 4–5 hashtags.
6. Upload exactly once: `python3 tools/upload_youtube.py out/<slug>.mp4 out/<slug>.meta.json`.
   If the result is unclear, run `tools/channel_titles.py` to check before ever retrying (a retry posts a duplicate).
7. Commit `videos/<slug>.py` (never the mp4/out folder) and push to the working branch.
8. Finish with one line: title + https://youtube.com/shorts/<id>.
