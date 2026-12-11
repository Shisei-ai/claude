"""層ごとの「世界の素材」を作る → models/world_0.glb 〜 world_3.glb
使い方：python world.py [層の番号 …]   （bpy が要る。Poly Haven から取ってきた物は world_cache/ に置く。記録しない）

素材はすべて Poly Haven（CC0：著作権を放棄。https://polyhaven.com/license）。
  - 絵（壁・床・崖・木）：写真から起こした PBR の絵。色・法線・粗さ（arm の緑）を、小さな板に貼って書き出す
    ゲームは板の材質から絵だけを取り出し、地形（壁・床・崖）に世界の座標で貼る
  - 道具（胸像・壺・燭台・本棚・岩 …）：面を減らし（スマートフォンでも軽く）、足もとを原点に置く。絵は 512 画素
色は「灰に煤けた地下」に合わせて少し沈める（彩度を落とす）。明るさの調子はゲームの側（THEME.tint）で合わせる。"""
import os, sys, json, math, urllib.request
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'world_cache')
OUTD = os.path.normpath(os.path.join(HERE, '..', '..', 'models'))
API = 'https://api.polyhaven.com/'
UA = {'User-Agent': 'ashen-well-world-fetch'}

# 層ごとの絵：鍵 -> Poly Haven の id
TEX = [
    {'wall': 'rough_block_wall', 'floor': 'monastery_stone_floor', 'cliff': 'castle_wall_slates'},           # 灰の回廊：王都の地下墓所
    {'wall': 'white_sandstone_bricks', 'floor': 'seaworn_stone_tiles', 'cliff': 'mossy_stone_wall'},          # 沈みの聖堂：水に沈んだ大聖堂
    {'wall': 'large_sandstone_blocks_01', 'floor': 'old_wood_floor', 'cliff': 'medieval_blocks_05', 'wood': 'dark_wooden_planks'},  # 骨の書庫
    {'wall': 'rock_face_03', 'floor': 'slab_tiles', 'cliff': 'volcanic_rock_tiles'},                          # 深淵：最初の火の眠る底
]
# 層ごとの道具：名前 -> (Poly Haven の id, 残す三角形の数, 彩度, 明るさ)
PROPS = [
    {'bust': ('marble_bust_01', 1400, .35, .6), 'urn': ('antique_ceramic_vase_01', 500, .5, .7), 'candle': ('wooden_candlestick', 260, .6, .8),
     'pit': ('stone_fire_pit', 900, .6, .75), 'crate': ('wooden_crate_01', 400, .5, .6),
     'lantern': ('wooden_lantern_01', 700, .6, .8), 'vase2': ('ceramic_vase_03', 450, .45, .65), 'roots': ('root_cluster_01', 1600, .5, .6)},
    {'statue': ('gothic_statue', 2200, .4, .65), 'chand': ('Chandelier_02', 1600, .6, .7), 'candles': ('brass_candleholders', 1000, .6, .75),
     'urn': ('antique_ceramic_vase_01', 500, .5, .65), 'lion': ('lion_head', 1000, .4, .65),
     'hlantern': ('lantern_chandelier_01', 1200, .55, .75), 'goblets': ('brass_goblets', 600, .6, .8), 'bvase': ('brass_vase_01', 700, .55, .75),
     'moss': ('rock_moss_set_01', 1600, .6, .6)},
    {'shelf': ('wooden_bookshelf_worn', 1100, .55, .7), 'books': ('book_encyclopedia_set_01', 500, .55, .7), 'table': ('WoodenTable_03', 500, .55, .7),
     'cabinet': ('GothicCabinet_01', 1100, .55, .7), 'stool': ('wooden_stool_02', 400, .55, .7), 'candle': ('wooden_candlestick', 260, .6, .8),
     'drawers': ('drawer_cabinet', 1200, .5, .65), 'ladder': ('wooden_ladder', 500, .5, .65), 'oillamp': ('vintage_oil_lamp', 700, .6, .8)},
    {'rock': ('rock_07', 300, .5, .6), 'rockb': ('namaqualand_boulder_05', 900, .4, .55), 'slab': ('rock_face_01', 900, .5, .55),
     'statue': ('gothic_statue', 1800, .3, .45), 'bust': ('marble_bust_01', 1400, .3, .45),
     'roots': ('root_cluster_02', 1600, .35, .5), 'mrock': ('moon_rock_03', 700, .3, .45), 'lantern': ('wooden_lantern_01', 700, .45, .7)},
]
RES = {'diff': 1024, 'nor': 512, 'arm': 256}


def log(*a):
    print('[world]', *a, flush=True)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
        return r.read()


def fetch_tex(pid):
    d = os.path.join(CACHE, 'tex', pid)
    os.makedirs(d, exist_ok=True)
    files = None
    out = {}
    for key, names in (('diff', ('Diffuse', 'diff')), ('nor', ('nor_gl',)), ('arm', ('arm',))):
        p = os.path.join(d, f'{key}.jpg')
        if not os.path.exists(p):
            files = files or json.loads(get(API + 'files/' + pid))
            name = next((n for n in names if n in files), None)
            if not name:
                log('絵がない', pid, key)
                continue
            log('取得', pid, name)
            open(p, 'wb').write(get(files[name]['1k']['jpg']['url']))
        out[key] = p
    return out


def fetch_model(pid):
    d = os.path.join(CACHE, 'mod', pid)
    g = os.path.join(d, f'{pid}_1k.gltf')
    if not os.path.exists(g):
        os.makedirs(os.path.join(d, 'textures'), exist_ok=True)
        f = json.loads(get(API + 'files/' + pid))['gltf']['1k']['gltf']
        for rel, inc in f['include'].items():
            log('取得', pid, rel)
            open(os.path.join(d, rel), 'wb').write(get(inc['url']))
        info = json.loads(get(API + 'info/' + pid))
        json.dump({'id': pid, 'name': info.get('name'), 'authors': info.get('authors', {})}, open(os.path.join(d, 'info.json'), 'w'), ensure_ascii=False)
        open(g, 'wb').write(get(f['url']))
    return g


def ao_of(img_or_path, size):
    """arm の赤（陰）を、色の絵と同じ大きさの配列で"""
    im = bpy.data.images.load(img_or_path) if isinstance(img_or_path, str) else img_or_path.copy()
    im.colorspace_settings.name = 'Non-Color'
    im.scale(*size)
    a = np.array(im.pixels[:], np.float32).reshape(-1, 4)[:, 0].copy()
    bpy.data.images.remove(im)
    return a


def tint_image(img, sat, val, ao=None):
    """彩度を sat 倍、明るさを val 倍に。ao があれば陰を色に焼き込む（粗さ・金属の絵は持たない：軽くするため）"""
    px = np.array(img.pixels[:], np.float32).reshape(-1, 4)
    if ao is not None:
        px[:, :3] *= (.35 + .65 * ao)[:, None]
    lum = px[:, :3] @ np.array([.2126, .7152, .0722], np.float32)
    px[:, :3] = (lum[:, None] + (px[:, :3] - lum[:, None]) * sat) * val
    img.pixels[:] = np.clip(px, 0, 1).ravel()


def tex_board(key, paths):
    """絵を貼った小さな板（ゲームは材質の絵だけを使う）"""
    me = bpy.data.meshes.new('tex_' + key)
    me.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3)])
    me.uv_layers.new(name='UVMap')
    ob = bpy.data.objects.new('tex_' + key, me)
    bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new('tex_' + key)
    m.use_nodes = True
    nt = m.node_tree
    bs = nt.nodes['Principled BSDF']
    def img_node(p, res, color):
        im = bpy.data.images.load(p)
        im.name = f'{key}_{os.path.basename(p)}'
        if not color:
            im.colorspace_settings.name = 'Non-Color'
        im.scale(res, res)
        n = nt.nodes.new('ShaderNodeTexImage')
        n.image = im
        return n
    bs.inputs['Roughness'].default_value = .9
    if 'diff' in paths:
        n = img_node(paths['diff'], RES['diff'], True)
        tint_image(n.image, .8, 1., ao_of(paths['arm'], n.image.size[:]) if 'arm' in paths else None)
        nt.links.new(n.outputs['Color'], bs.inputs['Base Color'])
    if 'nor' in paths:
        n = img_node(paths['nor'], RES['nor'], False)
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(n.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
    me.materials.append(m)


def prop(name, spec):
    pid, tris, sat, val = spec
    g = fetch_model(pid)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=g)
    obs = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    for o in obs:
        o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world = Matrix()
    for o in [o for o in bpy.data.objects if o not in before and o.type != 'MESH']:
        bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    me = ob.data
    t0 = sum(len(p.vertices) - 2 for p in me.polygons)
    if t0 > tris:
        dm = ob.modifiers.new('dec', 'DECIMATE')
        dm.ratio = tris / t0
        dm.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier='dec')
    co = np.array([v.co for v in me.vertices])
    # 足もと（Blender の -Z の端）の真ん中を原点に
    me.transform(Matrix.Translation((-(co[:, 0].min() + co[:, 0].max()) / 2, -(co[:, 1].min() + co[:, 1].max()) / 2, -co[:, 2].min())))
    me.update()
    t1 = sum(len(p.vertices) - 2 for p in me.polygons)
    dims = co.max(0) - co.min(0)
    log(name, pid, '面', t0, '→', t1, '大きさ', np.round(dims, 2))
    for m in me.materials:
        m.name = f'prop_{name}:{m.name}'
        nt = m.node_tree
        bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        imgs = [n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image]
        base = next((n for n in imgs if any(l.to_socket == bs.inputs['Base Color'] for l in n.outputs['Color'].links)), None)
        arm = next((n for n in imgs if '_arm' in n.image.name), None)
        if base and not base.image.get('_done'):
            img = base.image
            if img.size[0] > 512:
                img.scale(512, 512)
            tint_image(img, sat, val, ao_of(arm.image, img.size[:]) if arm else None)
            img['_done'] = 1
            img.name = f'{name}_{img.name}'
        for n in imgs:
            if n is base or any(l.to_node.type == 'NORMAL_MAP' for l in n.outputs['Color'].links):
                if n is not base and n.image.size[0] > 512:
                    n.image.scale(512, 512)
                continue
            nt.nodes.remove(n)
        bs.inputs['Roughness'].default_value = .8
        bs.inputs['Metallic'].default_value = 0
    ob.name = ob.data.name = 'prop_' + name
    return ob


def build(s):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for key, pid in TEX[s].items():
        tex_board(key, fetch_tex(pid))
    for name, spec in PROPS[s].items():
        prop(name, spec)
    for i in bpy.data.images:
        i.pack()
    out = os.path.join(OUTD, f'world_{s}.glb')
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', export_yup=True, export_apply=True,
                              export_image_format='WEBP', export_image_quality=74, export_materials='EXPORT', export_tangents=False)
    log('書き出し', out, os.path.getsize(out) // 1024, 'KB')
    # 出典の記録
    cred = {'textures': TEX[s], 'props': {}}
    for name, spec in PROPS[s].items():
        try:
            cred['props'][name] = json.load(open(os.path.join(CACHE, 'mod', spec[0], 'info.json')))
        except Exception:
            cred['props'][name] = {'id': spec[0]}
    json.dump(cred, open(os.path.join(HERE, f'credits_{s}.json'), 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    for s in [int(a) for a in sys.argv[1:]] or range(4):
        build(s)
