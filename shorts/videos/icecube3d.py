"""Demo: the ice cube video with a 3D hook that shows the video's OWN metaphor
(ice cube + rising thermometer + heat lamp: nothing happens... then it melts)."""
from icecube import *          # captions, voice lines, body visuals, META
import icecube as _base

STYLE = dict(_base.STYLE, hook="3D: same metaphor (ice cube melts at 32°) in blue grid room",
             hook_text="THIS ICE CUBE DID NOTHING FOR 31°. THEN THIS HAPPENED.", test="3D metaphor hook vs 2D hook")
HOOK_LINE = "This ice cube did nothing for thirty-one degrees. Then... this happened."
IMPACT = 2.7
HOOK_3D = {"scene": "melt", "impact_frame": int(IMPACT * 30)}
HOOK_HITS = [(IMPACT, 0.7)]

def hook(d, t):
    hook_label(d, t, 0.15, "THIS ICE CUBE", y=330, col=WHITE, size=100)
    hook_label(d, t, 0.9, "DID NOTHING FOR 31°", y=450, col=WHITE, size=78)
    hook_label(d, t, IMPACT - 0.2, "THEN THIS HAPPENED.", y=1560, col=RED, size=96)
