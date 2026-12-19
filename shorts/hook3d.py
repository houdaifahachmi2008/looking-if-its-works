"""3D hook renderer (Blender/Cycles, CPU). Run with the Python 3.11 env that has `bpy`:

  ~/bpyenv/bin/python shorts/hook3d.py '<json spec>' <out_dir>

Renders a 3-second clip (90 frames @30fps, 720x1280) as PNG frames in a blue grid "test room".
Spec keys (all optional):
  scene:      "impact" (projectile hits target, default) | "melt" (ice cube + thermometer + heat lamp)
  script:     path to a .py file that defines build() and makes its own scene with the helpers here
              (mat, plane, key, show_from, hide_from, cam_path, light, key_light, key_mat_emission,
              floor_obj, rnd, HIT, NF, SLOW). Use this so the 3D hook shows THE VIDEO'S OWN METAPHOR.
  projectile: "bullet" | "rocket" | "ball" | "dart" | "none"
  target:     "watermelon" | "egg" | "glass" | "balloon" | "cube" | "piggybank" | "none"
  target_mode: "hang" (on a rope) | "stand" (on the floor)
  impact_frame: frame where the projectile hits (default 48)
  slowmo: slow-motion factor for debris after impact (default 0.35)
  samples: Cycles samples (default 24)
  frames: number of frames (default 90)
  seed: random seed
Mood is set by the label the engine draws on top (e.g. "OVERTHINKING"), not here.
"""
import json, math, os, random, sys
import bpy
from mathutils import Vector

spec = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
OUT = sys.argv[2] if len(sys.argv) > 2 else "/tmp/hook3d"
os.makedirs(OUT, exist_ok=True)
PROJ = spec.get("projectile", "bullet")
TGT = spec.get("target", "watermelon")
MODE = spec.get("target_mode", "hang")
NF = int(spec.get("frames", 90))
HIT = int(spec.get("impact_frame", 48))
SLOW = float(spec.get("slowmo", 0.35))
rnd = random.Random(spec.get("seed", 3))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = int(spec.get("samples", 10))
sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 2
sc.cycles.transmission_bounces = 4; sc.cycles.use_adaptive_sampling = True
sc.render.use_persistent_data = True
sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = 540, 960
sc.render.fps = 30
sc.frame_start, sc.frame_end = 1, NF
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = os.path.join(OUT, "f_")
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "Medium High Contrast"

# ---------------------------------------------------------------- materials
def mat(name, color, metal=0.0, rough=0.5, emit=None, emit_strength=0.0, trans=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if trans: b.inputs["Transmission Weight"].default_value = trans
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_strength
    return m

def grid_mat(scale):
    m = bpy.data.materials.new("grid"); m.use_nodes = True
    nt = m.node_tree; n = nt.nodes; l = nt.links
    b = n["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.6
    tc = n.new("ShaderNodeTexCoord"); br = n.new("ShaderNodeTexBrick")
    br.offset = 0.0; br.squash = 1.0
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.03
    br.inputs["Mortar Smooth"].default_value = 0.0
    br.inputs["Brick Width"].default_value = 1.0
    br.inputs["Row Height"].default_value = 0.5
    br.inputs["Color1"].default_value = (0.02, 0.16, 0.62, 1)
    br.inputs["Color2"].default_value = (0.025, 0.19, 0.7, 1)
    br.inputs["Mortar"].default_value = (0.8, 0.92, 1.0, 1)
    l.new(tc.outputs["Object"], br.inputs["Vector"])
    l.new(br.outputs["Color"], b.inputs["Base Color"])
    # mortar lines glow a little
    mul = n.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 0.6
    l.new(br.outputs["Fac"], mul.inputs[0]); l.new(mul.outputs[0], b.inputs["Emission Strength"])
    b.inputs["Emission Color"].default_value = (0.7, 0.9, 1.0, 1)
    return m

def stripes_mat():
    """watermelon: wobbly dark stripes running pole to pole"""
    m = bpy.data.materials.new("melon"); m.use_nodes = True
    nt = m.node_tree; n = nt.nodes; l = nt.links
    b = n["Principled BSDF"]; b.inputs["Roughness"].default_value = 0.35
    tc = n.new("ShaderNodeTexCoord"); sep = n.new("ShaderNodeSeparateXYZ")
    at = n.new("ShaderNodeMath"); at.operation = "ARCTAN2"
    l.new(tc.outputs["Object"], sep.inputs[0]); l.new(sep.outputs["Y"], at.inputs[0]); l.new(sep.outputs["X"], at.inputs[1])
    noise = n.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 2.5
    l.new(tc.outputs["Object"], noise.inputs["Vector"])
    nm = n.new("ShaderNodeMath"); nm.operation = "MULTIPLY"; nm.inputs[1].default_value = 0.35
    l.new(noise.outputs["Fac"], nm.inputs[0])
    add = n.new("ShaderNodeMath"); add.operation = "ADD"
    l.new(at.outputs[0], add.inputs[0]); l.new(nm.outputs[0], add.inputs[1])
    mul = n.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = 10.0
    l.new(add.outputs[0], mul.inputs[0])
    sn = n.new("ShaderNodeMath"); sn.operation = "SINE"; l.new(mul.outputs[0], sn.inputs[0])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.02, 0.16, 0.03, 1)
    ramp.color_ramp.elements[1].color = (0.32, 0.7, 0.25, 1)
    ramp.color_ramp.elements[0].position = 0.35; ramp.color_ramp.elements[1].position = 0.55
    l.new(sn.outputs[0], ramp.inputs["Fac"]); l.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return m

# ---------------------------------------------------------------- room
def plane(name, loc, rot, size, m):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc, rotation=rot)
    o = bpy.context.object; o.name = name; o.data.materials.append(m); return o

g = grid_mat(0.6)
plane("floor", (0, 0, 0), (0, 0, 0), 60, g)
plane("back", (0, 14, 15), (math.pi / 2, 0, 0), 60, g)
plane("left", (-12, 0, 15), (0, math.pi / 2, 0), 60, g)
plane("right", (12, 0, 15), (0, math.pi / 2, 0), 60, g)

w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.6, 0.75, 1.0, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
bpy.ops.object.light_add(type="AREA", location=(0, -2, 14)); L = bpy.context.object
L.data.energy = 1800; L.data.size = 10
bpy.ops.object.light_add(type="SUN", location=(5, -5, 10), rotation=(0.7, 0.3, 0.6)); bpy.context.object.data.energy = 3.0

# ---------------------------------------------------------------- objects
TPOS = Vector((1.2, 4.0, 5.2 if MODE == "hang" else 0))

def key(o, f, loc=None, rot=None, scale=None):
    if loc is not None: o.location = loc; o.keyframe_insert("location", frame=f)
    if rot is not None: o.rotation_euler = rot; o.keyframe_insert("rotation_euler", frame=f)
    if scale is not None: o.scale = scale; o.keyframe_insert("scale", frame=f)

def hide_from(o, f):
    o.hide_render = False; o.keyframe_insert("hide_render", frame=f - 1)
    o.hide_render = True; o.keyframe_insert("hide_render", frame=f)

def show_from(o, f):
    o.hide_render = True; o.keyframe_insert("hide_render", frame=1); o.keyframe_insert("hide_render", frame=f - 1)
    o.hide_render = False; o.keyframe_insert("hide_render", frame=f)

def join_selected(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.join()
    o = bpy.context.object; o.name = name; return o

def make_target():
    if TGT == "none": return None, []
    parts = []
    if TGT == "watermelon":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.4)
        t = bpy.context.object; t.scale = (1, 1, 1.25); t.data.materials.append(stripes_mat())
        chunk_cols = [(0.85, 0.04, 0.08), (0.1, 0.45, 0.12), (0.95, 0.12, 0.18), (0.85, 0.04, 0.08)]
    elif TGT == "egg":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.1)
        t = bpy.context.object; t.scale = (1, 1, 1.35); t.data.materials.append(mat("egg", (0.95, 0.9, 0.82), rough=0.4))
        chunk_cols = [(0.95, 0.9, 0.82), (1.0, 0.75, 0.1)]
    elif TGT == "glass":
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.9, depth=2.6)
        t = bpy.context.object; t.data.materials.append(mat("glass", (0.9, 0.97, 1.0), rough=0.02, trans=1.0))
        chunk_cols = [(0.85, 0.95, 1.0)]
    elif TGT == "balloon":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.4)
        t = bpy.context.object; t.scale = (1, 1, 1.2); t.data.materials.append(mat("bal", (0.95, 0.12, 0.15), rough=0.15))
        chunk_cols = [(0.95, 0.12, 0.15)]
    elif TGT == "piggybank":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.3)
        t = bpy.context.object; t.scale = (1.3, 1, 1); t.data.materials.append(mat("pig", (1.0, 0.55, 0.65), rough=0.3))
        chunk_cols = [(1.0, 0.55, 0.65), (1.0, 0.8, 0.2)]  # pink shards + gold coins
    else:  # cube
        bpy.ops.mesh.primitive_cube_add(size=2.2)
        t = bpy.context.object; t.data.materials.append(mat("cube", (0.8, 0.93, 1.0), rough=0.08, trans=0.85))
        chunk_cols = [(0.75, 0.9, 1.0)]
    if TGT in ("cube",):
        bv = t.modifiers.new("bevel", "BEVEL"); bv.width = 0.12; bv.segments = 4
    else:
        bpy.ops.object.shade_smooth()
    t.location = TPOS if MODE == "hang" else TPOS + Vector((0, 0, t.dimensions.z / 2))
    if MODE == "hang":
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.05, depth=12, location=(TPOS.x, TPOS.y, TPOS.z + 7.5))
        rope = bpy.context.object; rope.data.materials.append(mat("rope", (0.85, 0.8, 0.7), rough=0.9))
    # idle sway before the hit
    for f in range(1, HIT + 1, 6):
        key(t, f, rot=(0.05 * math.sin(f / 9), 0.04 * math.cos(f / 7), f * 0.01))
    hide_from(t, HIT + 1)
    # debris
    center = t.location.copy()
    for i in range(70):
        col = chunk_cols[i % len(chunk_cols)]
        if TGT == "piggybank" and i % 2:
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.18, depth=0.05)
            c = bpy.context.object; c.data.materials.append(mat(f"coin{i}", col, metal=1.0, rough=0.25))
        else:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rnd.uniform(0.12, 0.38))
            c = bpy.context.object
            c.data.materials.append(mat(f"d{i}", col, rough=0.3 if TGT != "glass" else 0.02,
                                        trans=1.0 if TGT == "glass" else 0.0))
            c.scale = (rnd.uniform(0.6, 1.4), rnd.uniform(0.6, 1.4), rnd.uniform(0.4, 1.2))
        show_from(c, HIT + 1)
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-0.6, 1), rnd.uniform(-0.4, 1))).normalized()
        sp = rnd.uniform(4, 11)
        for f in range(HIT + 1, NF + 1, 3):
            tt = (f - HIT) / 30 * SLOW
            p = center + d * sp * tt + Vector((0, 0, -9.8 * tt * tt / 2))
            p.z = max(0.15, p.z)
            key(c, f, loc=p, rot=(tt * 9 * d.x, tt * 7 * d.y, tt * 5))
    return t, parts

def make_projectile():
    if PROJ == "none": return None
    if PROJ in ("bullet", "rocket", "dart"):
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.32, depth=1.3)
        body = bpy.context.object
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.32, location=(0, 0, 0.65))
        tip = bpy.context.object; tip.scale = (1, 1, 2.0 if PROJ != "dart" else 3.0)
        p = join_selected([body, tip], "proj")
        if PROJ == "bullet": p.data.materials.append(mat("brass", (0.95, 0.55, 0.28), metal=1.0, rough=0.28))
        elif PROJ == "rocket": p.data.materials.append(mat("rocket", (0.95, 0.95, 0.97), metal=0.3, rough=0.3))
        else: p.data.materials.append(mat("dart", (0.95, 0.2, 0.2), metal=0.2, rough=0.3))
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.5)
        p = bpy.context.object; p.data.materials.append(mat("ball", (0.95, 0.35, 0.1), rough=0.4))
    bpy.ops.object.shade_smooth()
    start = Vector((-1.2, -1.0, 0.65)); aim = (TPOS + Vector((0, 0, 0 if MODE == "hang" else 1.0))) if TGT != "none" else Vector((2, 9, 6))
    dirv = (aim - start).normalized()
    up = Vector((0, 0, 1)); rot_q = up.rotation_difference(dirv); rot = rot_q.to_euler()
    # standing still, wobbling ("thinking"), then launching
    launch = max(4, HIT - 14)
    for f in range(1, launch, 4):
        key(p, f, loc=start, rot=(0.12 * math.sin(f / 4), 0.12 * math.cos(f / 5), f * 0.08))
    key(p, launch, loc=start, rot=rot)
    key(p, HIT, loc=aim, rot=rot)
    for fc in p.animation_data.action.fcurves if p.animation_data and hasattr(p.animation_data.action, "fcurves") else []:
        for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
    hide_from(p, HIT + 1)
    if PROJ == "rocket":
        bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.3, depth=1.2)
        fl = bpy.context.object; fl.data.materials.append(mat("flame", (1, 0.5, 0.1), emit=(1, 0.55, 0.1), emit_strength=30))
        fl.parent = p; fl.location = (0, 0, -1.2); fl.rotation_euler = (math.pi, 0, 0)
    return p

# ---------------------------------------------------------------- camera helpers
bpy.ops.object.camera_add(); cam = bpy.context.object; sc.camera = cam
cam.data.lens = 26

def aim(cam_loc, at):
    d = (at - cam_loc); cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

def cam_path(keys, lens=None):
    """keys: [(frame, (x,y,z) camera position, (x,y,z) look-at point)]"""
    if lens: cam.data.lens = lens
    for f, loc, at in keys:
        loc, at = Vector(loc), Vector(at)
        cam.location = loc; aim(loc, at)
        cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)

def light(loc, color=(1, 1, 1), energy=500, kind="POINT", size=0.5):
    bpy.ops.object.light_add(type=kind, location=loc); o = bpy.context.object
    o.data.color = color; o.data.energy = energy
    if kind in ("POINT", "SPOT"): o.data.shadow_soft_size = size
    return o

def key_light(o, f, energy):
    o.data.energy = energy; o.data.keyframe_insert("energy", frame=f)

def key_mat_emission(m, f, strength):
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Emission Strength"].default_value = strength
    b.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)

def floor_obj(o):
    """put an object's lowest point on the floor (z=0)"""
    bpy.context.view_layer.update()
    zmin = min((o.matrix_world @ Vector(c)).z for c in o.bound_box)
    o.location.z -= zmin

# ---------------------------------------------------------------- scenes
def scene_impact():
    """projectile hits a target (spec: projectile, target, target_mode)"""
    make_target(); make_projectile()
    look = TPOS.copy() if TGT != "none" else Vector((0, 4, 3))
    look_mid = (look + Vector((-1.2, -1, 0.65))) / 2
    cam_path([(1, (-1.4, -6.4, 1.7), (-1.0, -0.5, 1.4)),
              (max(4, HIT - 14), (-1.2, -5.8, 1.9), (-1.0, -0.5, 1.2)),
              (HIT, (0.0, -7.0, 4.0), look_mid),
              (NF, (0.6, -6.0, 4.6), look)])

def scene_melt():
    """ice cube under a heat lamp next to a giant thermometer: nothing happens... then it melts at HIT"""
    ice = mat("ice", (0.72, 0.9, 1.0), rough=0.22, trans=0.7, emit=(0.6, 0.85, 1.0), emit_strength=0.15)
    bpy.ops.mesh.primitive_cube_add(size=2.4, location=(-0.6, 2.0, 1.2)); cube = bpy.context.object
    bv = cube.modifiers.new("bevel", "BEVEL"); bv.width = 0.15; bv.segments = 4
    cube.data.materials.append(ice)
    # thermometer
    tx, ty = 1.9, 2.4
    glass = mat("tglass", (0.95, 0.97, 1.0), rough=0.05, trans=0.55)
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.42, depth=6.0, location=(tx, ty, 3.6)); tube = bpy.context.object
    tube.data.materials.append(glass); bpy.ops.object.shade_smooth()
    red = mat("red", (0.9, 0.05, 0.05), rough=0.3, emit=(1, 0.1, 0.05), emit_strength=1.5)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.62, location=(tx, ty, 0.62)); bulb = bpy.context.object
    bulb.data.materials.append(red); bpy.ops.object.shade_smooth()
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.24, depth=1.0, location=(tx, ty, 0.6)); liq = bpy.context.object
    liq.data.materials.append(red)
    # shift the mesh so its origin is at the bottom: scaling z then grows the column upward
    for v in liq.data.vertices: v.co.z += 0.5
    for k in range(10):  # tick marks
        bpy.ops.mesh.primitive_cube_add(size=1, location=(tx - 0.55, ty, 1.4 + k * 0.5)); tk = bpy.context.object
        tk.scale = (0.25, 0.04, 0.03 if k != 8 else 0.06)
        tk.data.materials.append(mat(f"tick{k}", (1, 1, 1) if k != 8 else (1, 0.8, 0.1), emit=(1, 1, 1), emit_strength=0.5))
    # liquid rises in steps (25 -> 31), then jumps to 32 at HIT
    steps = 7
    for k in range(steps):
        f = 1 + int(k * (HIT - 6) / steps)
        h = 0.9 + k * 0.5
        liq.scale = (1, 1, h); liq.keyframe_insert("scale", frame=f)
        liq.scale = (1, 1, h); liq.keyframe_insert("scale", frame=max(1, f + int((HIT - 6) / steps) - 2))
    liq.scale = (1, 1, 0.9 + 3.5 + 0.5); liq.keyframe_insert("scale", frame=HIT)
    key_mat_emission(red, HIT - 1, 1.5); key_mat_emission(red, HIT + 2, 8.0)
    # heat lamp above the cube
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=1.4, radius2=0.5, depth=1.0, location=(-0.6, 2.0, 6.0))
    shade = bpy.context.object; shade.data.materials.append(mat("shade", (0.15, 0.15, 0.17), metal=0.8, rough=0.3))
    bulbm = mat("lampbulb", (1, 0.6, 0.2), emit=(1, 0.5, 0.15), emit_strength=2.0)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.45, location=(-0.6, 2.0, 5.4)); lb = bpy.context.object; lb.data.materials.append(bulbm)
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.04, depth=8, location=(-0.6, 2.0, 11.5)); bpy.context.object.data.materials.append(mat("cord", (0.1, 0.1, 0.1)))
    heat = light((-0.6, 2.0, 4.8), color=(1, 0.55, 0.2), energy=300, size=1.0)
    key_light(heat, 1, 200); key_light(heat, HIT - 2, 700); key_light(heat, HIT + 2, 1400)
    key_mat_emission(bulbm, 1, 2.0); key_mat_emission(bulbm, HIT, 12.0)
    # melt: cube shrinks into a puddle that spreads
    cube.scale = (1, 1, 1); cube.keyframe_insert("scale", frame=HIT); cube.location.z = 1.2; cube.keyframe_insert("location", frame=HIT)
    end = min(NF, HIT + 30)
    for f, zs, xs in [(HIT + 8, 0.55, 1.12), (HIT + 18, 0.22, 1.3), (end, 0.02, 1.45)]:
        cube.scale = (xs, xs, zs); cube.keyframe_insert("scale", frame=f)
        cube.location.z = 1.2 * zs; cube.keyframe_insert("location", frame=f)
    water = mat("water", (0.55, 0.8, 1.0), rough=0.02, trans=0.95)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.0, depth=0.05, location=(-0.6, 2.0, 0.03)); pud = bpy.context.object
    pud.data.materials.append(water)
    pud.scale = (0.01, 0.01, 1); pud.keyframe_insert("scale", frame=HIT)
    pud.scale = (2.2, 1.9, 1); pud.keyframe_insert("scale", frame=HIT + 18)
    pud.scale = (3.4, 2.8, 1); pud.keyframe_insert("scale", frame=end)
    # drops flying off at the moment it gives way
    for i in range(24):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=rnd.uniform(0.06, 0.16)); dr = bpy.context.object
        dr.data.materials.append(water); show_from(dr, HIT + 1)
        d = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0.3, 1))).normalized()
        c0 = Vector((-0.6, 2.0, 1.6))
        for f in range(HIT + 1, NF + 1, 3):
            tt = (f - HIT) / 30 * SLOW * 1.6
            p = c0 + d * 6 * tt + Vector((0, 0, -9.8 * tt * tt / 2)); p.z = max(0.05, p.z)
            dr.location = p; dr.keyframe_insert("location", frame=f)
    cam_path([(1, (0.4, -7.4, 2.6), (0.5, 2.0, 2.6)),
              (HIT - 4, (0.5, -6.6, 2.8), (0.5, 2.0, 2.5)),
              (HIT + 4, (0.5, -7.2, 3.8), (0.4, 2.0, 1.6)),
              (NF, (0.5, -8.0, 4.6), (0.4, 2.0, 1.2))], lens=24)

SCENES = {"impact": scene_impact, "melt": scene_melt}
if spec.get("script"):
    # a video can bring its own scene: a .py file defining build(), using the helpers in this module
    ns = dict(globals()); exec(open(spec["script"]).read(), ns); ns["build"]()
else:
    SCENES[spec.get("scene", "impact")]()

frames = [int(x) for x in spec["only_frames"]] if "only_frames" in spec else None
if frames:
    for f in frames:
        sc.frame_set(f); sc.render.filepath = os.path.join(OUT, f"f_{f:04d}"); bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
print("done", OUT)
