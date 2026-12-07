"""確かめ用の撮影台：床・三灯・カメラ。どの段階の物でも、何方向からでも撮れる"""
import bpy, math, os
from mathutils import Vector


def stage(samples=48, res=(480, 640), bg=(.035, .03, .028)):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.exposure = float(__import__('os').environ.get('EXPO', 0))   # 暗い場所の見え方に近づけるときは負に
    w = bpy.data.worlds.new('w')
    w.use_nodes = True
    bgn = w.node_tree.nodes['Background']
    bgn.inputs['Color'].default_value = (*bg, 1)
    bgn.inputs['Strength'].default_value = 1.0
    sc.world = w
    if 'floor' not in bpy.data.objects:
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=3, depth=.02, location=(0, 0, -.01))
        fl = bpy.context.active_object
        fl.name = 'floor'
        m = bpy.data.materials.new('floorm')
        m.use_nodes = True
        m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.05, .045, .04, 1)
        m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .9
        fl.data.materials.append(m)
    for name, loc, en, col, size in (('key', (-2.4, -2.8, 3.4), 600, (1, .88, .74), 2.2), ('rim', (2.2, 3.0, 2.8), 520, (.72, .8, 1), 1.6),
                                     ('fill', (3.0, -2.2, 1.4), 140, (1, .92, .85), 3)):
        if name in bpy.data.objects:
            continue
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy, ld.color, ld.size = en, col, size
        lo = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    if 'cam' not in bpy.data.objects:
        cd = bpy.data.cameras.new('cam')
        cam = bpy.data.objects.new('cam', cd)
        sc.collection.objects.link(cam)
        sc.camera = cam
    return sc, bpy.data.objects['cam']


def aim(cam, ang, dist=4.4, h=1.2, tgt=.95, lens=55):
    cam.data.lens = lens
    x, y = math.sin(math.radians(ang)) * dist, -math.cos(math.radians(ang)) * dist
    cam.location = (x, y, h)
    cam.rotation_euler = (Vector((0, 0, tgt)) - Vector((x, y, h))).to_track_quat('-Z', 'Y').to_euler()


def shoot(path, ang, res=(480, 640), **k):
    sc, cam = stage(res=res)
    aim(cam, ang, **k)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def sheet(files, cols, out):
    from PIL import Image
    ims = [Image.open(f) for f in files]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    S = Image.new('RGB', (w * cols, h * rows), (8, 7, 6))
    for i, im in enumerate(ims):
        S.paste(im, ((i % cols) * w, (i // cols) * h))
    S.save(out)
    return out
