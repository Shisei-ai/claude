"""武器と腰の灯を、写真から起こした古道具（Poly Haven の 3D モデル、CC0）で作る → models/gear.glb
使い方：python gear.py ../../models/gear.glb [確かめ用の絵の出力先]

やること（一つの道具ごとに）
1. 取ってくる（fetch_gear.py）
2. 要らない部品（短剣の鞘など）を捨て、面を減らす（スマートフォンで軽く。凹凸は法線の絵が受け持つ）
3. 握りの位置と向きをゲームの決まりに合わせる：
     刃の向き ＝ ゲームの +Z（Blender では -Y）、刃の平たい面の向き ＝ ゲームの +Y（Blender では +Z）
     鍔（つば）の高さ ＝ 0.15 m（その下 0.2 m が握り。手の中心は 0.05 m）
     灯は、提げ手の上端を原点に置き、下へ吊るす
4. 絵を小さくし（512 画素）、色を「灰に煤けた世界」に合わせて沈める（彩度を落とし、暗く）
道具の作者と出典は README に書く。"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
import fetch_gear

OUT = sys.argv[1] if len(sys.argv) > 1 else '../../models/gear.glb'
RENDER = sys.argv[2] if len(sys.argv) > 2 else None
RES = 512

# 名前 -> 素材の id、残す部品、全長（m）、面を残す割合、色の沈め方（彩度を残す割合, 明るさ）
ITEMS = {
    'sword': dict(pid='antique_estoc', keep=('antique_estoc',), length=1.32, ratio=.32, tint=(.55, .8), kind='blade'),
    'dagger': dict(pid='ornate_medieval_dagger', keep=('ornate_medieval_dagger',), length=.5, ratio=.45, tint=(.55, .8), kind='blade', guard=.12),
    'lantern': dict(pid='wooden_lantern_01', keep=None, length=.27, ratio=.35, tint=(.4, .32), kind='lamp'),
}


def log(*a):
    print('[gear]', *a, flush=True)


def tint_image(img, sat, val):
    """彩度を sat 倍、明るさを val 倍に（色の絵だけ）。写真の傷や錆の模様はそのまま残る"""
    px = np.array(img.pixels[:], np.float32).reshape(-1, 4)
    lum = px[:, :3] @ np.array([.2126, .7152, .0722], np.float32)
    px[:, :3] = (lum[:, None] + (px[:, :3] - lum[:, None]) * sat) * val
    img.pixels[:] = np.clip(px, 0, 1).ravel()


def build_item(name, spec, paths):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=paths[spec['pid']])
    obs = [o for o in bpy.data.objects if o.type == 'MESH']
    if spec['keep']:
        for o in obs:
            if o.name not in spec['keep']:
                bpy.data.objects.remove(o)
        obs = [o for o in bpy.data.objects if o.type == 'MESH']
    # 形を世界の位置に焼き込み、一つにまとめる
    for o in obs:
        o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world = Matrix()
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    for o in [o for o in bpy.data.objects if o != ob]:
        bpy.data.objects.remove(o)
    me = ob.data
    t0 = sum(len(p.vertices) - 2 for p in me.polygons)
    # 面を減らす（UV と材質の境目は保つ）
    dm = ob.modifiers.new('dec', 'DECIMATE')
    dm.ratio = spec['ratio']
    dm.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier='dec')
    co = np.array([v.co for v in me.vertices])
    if spec['kind'] == 'blade':
        # 刃は Blender の +Z に伸びている。鍔＝横に一番張り出したところ
        zr = co[:, 2].max() - co[:, 2].min()
        wide = co[np.argsort(-np.abs(co[:, 0]))[:20]]
        gz = float(np.median(wide[:, 2]))
        s = spec['length'] / zr
        M = Matrix.Rotation(math.radians(90), 4, 'X') @ Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation((0, 0, -gz))
        me.transform(M)
        me.transform(Matrix.Translation((0, -spec.get('guard', .15), 0)))     # 鍔をゲームの z=0.15（Blender の y=-0.15）に
        log(name, '鍔の高さ（元）', round(gz, 3), '倍率', round(s, 3))
    else:
        zr = co[:, 2].max() - co[:, 2].min()
        s = spec['length'] / zr
        me.transform(Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation((-co[:, 0].mean(), -co[:, 1].mean(), -co[:, 2].max())))
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    t1 = sum(len(p.vertices) - 2 for p in me.polygons)
    log(name, '面', t0, '→', t1)
    # 絵を小さくし、色を沈める
    for m in me.materials:
        m.name = f'{name}:{m.name}'
        for n in m.node_tree.nodes:
            if n.type != 'TEX_IMAGE' or not n.image:
                continue
            img = n.image
            r = RES // 2 if '_arm' in img.name else RES     # 粗さ・金属・陰の絵は細かさが要らない
            img.scale(r, r)
            is_color = any(l.to_socket.name == 'Base Color' for l in n.outputs['Color'].links)
            if is_color and 'glass' not in m.name:
                tint_image(img, *spec['tint'])
            img.name = f'{name}_{img.name}'
    ob.name = name
    ob.data.name = name
    return ob


def main():
    paths = fetch_gear.fetch([v['pid'] for v in ITEMS.values()])
    tmp = []
    for name, spec in ITEMS.items():
        build_item(name, spec, paths)
        p = os.path.join(fetch_gear.CACHE, f'_{name}.blend')
        bpy.ops.wm.save_as_mainfile(filepath=p)
        tmp.append(p)
    # 一つの場面にまとめて書き出す
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for p, name in zip(tmp, ITEMS):
        with bpy.data.libraries.load(p) as (src, dst):
            dst.objects = [name]
        for o in dst.objects:
            bpy.context.scene.collection.objects.link(o)
    for i in bpy.data.images:
        i.pack()
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', export_yup=True, export_apply=True,
                              export_image_format='WEBP', export_image_quality=72, export_materials='EXPORT', export_tangents=False)
    log('書き出し', OUT, os.path.getsize(OUT) // 1024, 'KB')
    if RENDER:
        import studio
        os.makedirs(RENDER, exist_ok=True)
        fs = []
        sc, cam = studio.stage(samples=24, res=(400, 600))
        bpy.data.objects['floor'].hide_render = True
        for i, o in enumerate(bpy.data.objects[n] for n in ITEMS):
            for oo in ITEMS:
                bpy.data.objects[oo].hide_render = oo != o.name
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            c = sum(bb, Vector()) / 8
            sz = max((b - c).length for b in bb) * 2
            cam.data.lens = 50
            cam.location = c + Vector((sz * .5, -sz * .6, sz * 1.5))
            cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
            p = os.path.join(RENDER, f'gear_{o.name}.png')
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            fs.append(p)
        studio.sheet(fs, len(fs), os.path.join(RENDER, 'gear.png'))


main()
