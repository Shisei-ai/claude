"""確かめ用の絵を描く（Cycles・CPU）。ゲームには入らない小道具（剣・灯）もここで足す"""
import bpy, math, os
from mathutils import Vector
from rig import prim, paint, lin, set_mat, mat_glow, mat_vcol


def _props(arm):
    m = mat_vcol('prop', .5)
    sw = prim('box', 'sword', loc=(0, .68, 0), scale=(.07, 1.05, .018))
    gd = prim('box', 'guard', loc=(0, .16, 0), scale=(.3, .04, .05))
    hl = prim('cyl', 'hilt', loc=(0, .03, 0), rot=(90, 0, 0), r1=.022, h=.2, seg=6)
    for o, c in ((sw, 0xc9c4bb), (gd, 0x6f6a5f), (hl, 0x3a2a1e)):
        paint(o, lambda cc, p, c=c: lin(c))
        set_mat(o, m)
    bpy.ops.object.select_all(action='DESELECT')
    for o in (sw, gd, hl):
        o.select_set(True)
    bpy.context.view_layer.objects.active = sw
    bpy.ops.object.join()
    b = arm.data.bones['grip.R']
    sw.parent = arm
    sw.parent_type = 'BONE'
    sw.parent_bone = 'grip.R'
    sw.location = (0, -b.length, 0)
    lp = prim('cyl', 'lampprop', loc=(0, 0, 0), r1=.05, h=.16, seg=8)
    set_mat(lp, mat_glow('lampglow', 0xffc27a, 12))
    lb = arm.data.bones['lamp']
    lp.parent = arm
    lp.parent_type = 'BONE'
    lp.parent_bone = 'lamp'
    lp.location = (0, -lb.length - .16, 0)


def _stage():
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 40
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 420, 560
    sc.render.film_transparent = False
    w = bpy.data.worlds.new('w')
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (.035, .03, .028, 1)
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.0
    sc.world = w
    fl = prim('cyl', 'floor', loc=(0, 0, -.01), r1=3, h=.02, seg=24)
    set_mat(fl, mat_vcol('floorm', .9))
    paint(fl, lambda c, p: lin(0x2a2622))
    for name, loc, en, col, size in (('key', (-2.2, -2.6, 3.2), 420, (1, .85, .7), 2.5), ('rim', (2.4, 2.8, 2.6), 380, (.7, .8, 1), 2), ('fill', (2.8, -2, 1.2), 90, (1, .9, .8), 3)):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy, ld.color, ld.size = en, col, size
        lo = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(lo)
        lo.location = loc
        d = Vector((0, 0, 1)) - Vector(loc)
        lo.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cd = bpy.data.cameras.new('cam')
    cd.lens = 55
    cam = bpy.data.objects.new('cam', cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def _aim(cam, ang, dist=4.3, h=1.25, tgt=.92):
    x, y = math.sin(math.radians(ang)) * dist, -math.cos(math.radians(ang)) * dist
    cam.location = (x, y, h)
    cam.rotation_euler = (Vector((0, 0, tgt)) - Vector((x, y, h))).to_track_quat('-Z', 'Y').to_euler()


def turntable_and_poses(arm, body, outdir, tag, poses=()):
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    _props(arm)
    sc, cam = _stage()
    for o in sc.objects:  # 置いた物の大きさ（おかしな物が紛れていないかの確認）
        if o.type == 'MESH':
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            print('OBJ', o.name, [round(min(v[i] for v in bb), 2) for i in range(3)], [round(max(v[i] for v in bb), 2) for i in range(3)])
    if os.environ.get('DRY'):  # 絵を描かずに終える
        return
    shots = []
    arm.animation_data.action = bpy.data.actions['idle']
    sc.frame_set(0)
    for a in (0, 45, 90, 180, 270, 315):
        _aim(cam, a)
        f = os.path.join(outdir, f'{tag}_turn_{a:03d}.png')
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)
        shots.append(f)
    pshots = []
    for name, t in poses:
        act = bpy.data.actions[name]
        arm.animation_data.action = act
        fr = act.frame_range
        sc.frame_set(round(fr[0] + (fr[1] - fr[0]) * t))
        _aim(cam, 30, 4.6, 1.35)
        f = os.path.join(outdir, f'{tag}_pose_{name}_{int(t*100):03d}.png')
        sc.render.filepath = f
        bpy.ops.render.render(write_still=True)
        pshots.append((f, f'{name} {t:.2f}'))

    def sheet(files, cols, out):
        ims = [Image.open(f) for f in files]
        w, h = ims[0].size
        rows = (len(ims) + cols - 1) // cols
        S = Image.new('RGB', (w * cols, h * rows), (8, 7, 6))
        for i, im in enumerate(ims):
            S.paste(im, ((i % cols) * w, (i // cols) * h))
        S.save(out)
    sheet(shots, 3, os.path.join(outdir, f'{tag}_turntable.png'))
    if pshots:
        sheet([f for f, _ in pshots], 3, os.path.join(outdir, f'{tag}_poses.png'))
    print('RENDERED', outdir)
