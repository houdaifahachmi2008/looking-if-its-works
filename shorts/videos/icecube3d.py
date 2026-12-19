"""Demo: the ice cube video with a 3D Blender hook instead of the line-art hook."""
from icecube import *          # captions, voice lines, body visuals, META
import icecube as _base

STYLE = dict(_base.STYLE, hook="3D: bullet hits ice cube in blue grid room", test="3D hook vs line-art hook")
HOOK_3D = {"projectile": "bullet", "target": "cube", "target_mode": "hang", "impact_frame": 48}
HOOK_HITS = [(48 / 30, 1.0)]

def hook(d, t):
    hook_label(d, t, 0.25, "THIS ICE CUBE", y=1250, col=WHITE, size=96)
    hook_label(d, t, 0.9, "WILL CHANGE", y=1360, col=WHITE, size=80)
    hook_label(d, t, 1.5, "YOUR LIFE.", y=1480, col=RED, size=120)
