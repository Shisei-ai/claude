"""灰の井戸の主人公（灯持ち）を組み立てる：素体 → 服 → 外套（布の模擬）→ 骨と重み → 質感の焼き込み → 動き → GLB
使い方：python hero.py OUT.glb [確かめ用の絵の出力先]
素体と体つきの差分は MakeHuman（CC0）。fetch_mh.py が mh_cache/ に取ってくる。"""
import sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector
import human, fetch_mh, garment as G, skin
from rig import reset, lin

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else None)
RENDER = sys.argv[2] if len(sys.argv) > 2 else None
STAGE = os.environ.get('STAGE', 'all')
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


reset()
H = human.load(fetch_mh.fetch())
human.repose(H)
J = H['J']
S = G.skeleton(J)
log('素体', 'height', round(float(H['V'][:, 2].max()), 3))

# 色（線形にして使う）。灰の冬を旅する、くすんだ色の重ね着
C = {'skin': 0xb48a6c, 'hair': 0x2a201a, 'gam': 0x5e5240, 'trou': 0x2f2b27, 'boot': 0x3b2a1e, 'glove': 0x35281e,
     'leather': 0x4a3626, 'belt': 0x3a2a1d, 'metal': 0x8a8478, 'scarf': 0x6e2420, 'cloak': 0x3b3631, 'hood': 0x35302c}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
M['metal'].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .9
M['metal'].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .45
for k in ('boot', 'glove', 'leather', 'belt'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .6

# ---------- 骨組み：素体の関節から。重みの元（素体まるごと）に自動の重みをつける ----------
B, ROLLS = skin.bones(J)
arm = human.armature('hero_rig', B, ROLLS)
wsrc = skin.weight_source(H, arm)
wsrc.hide_render = True
log('骨', len(B))

eye = (J['l-eye'] + J['r-eye']) / 2
neckz = J['neck'].z
waist = J['spine-3'].z - .01

# ---------- 体：頭と首だけを見せる（ほかは服の下）----------
body = human.make(H, 'body', {'body'})
G.setmat(body, M['skin'])

# ---------- 綿入れ（中綿を縫い込んだ上着）：胴は厚く、袖は薄く ----------
gam = human.make(H, 'gambeson', {'helper-tights'}, G.region(S, {'pelvis': (.3, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                                'uarm.*': (0, 1), 'farm.*': (0, .9), 'neck': (0, .2)}))
G.smooth(gam, 10, .6)
G.inflate_fn(gam, lambda p: .026 if G.classify(S, p)[0] in ('pelvis', 'spine', 'chest', 'neck') else .017)
G.push_from(gam, body, .014)
G.setmat(gam, M['gam'])
# 立ち襟
col = human.make(H, 'collar', {'helper-tights'}, G.region(S, {'neck': (0, .5), 'chest': (.9, 1)}))
G.delete_faces(col, lambda c: c.z < neckz - .035)
G.smooth(col, 4, .5)
G.inflate(col, .03)
G.push_from(col, body, .02)
G.solidify(col, .012)
G.setmat(col, M['gam'])
# 裾：腿の中ほどまで。前と後ろに切れ込み（脚が動けるように）
sk = human.make(H, 'skirt', {'helper-skirt'}, lambda p: p.z > .6)
G.delete_faces(sk, lambda c: abs(c.x) < .018 and c.z < waist - .12)
G.inflate(sk, .026)
G.push_from(sk, body, .022)
G.push_from(sk, gam, .004)
G.setmat(sk, M['gam'])
log('綿入れ')

# ---------- ズボン・長靴 ----------
tr = human.make(H, 'trousers', {'helper-tights'}, G.region(S, {'thigh.*': (0, 1), 'shin.*': (0, .62), 'pelvis': (0, .4)}))
G.smooth(tr, 3, .5)
G.inflate(tr, .009)
G.push_from(tr, body, .007)
G.setmat(tr, M['trou'])
bo = human.make(H, 'boots', {'helper-tights'}, G.region(S, {'shin.*': (.38, 1), 'foot.*': (0, 1)}))
G.smooth(bo, 6, .5)
G.inflate_fn(bo, lambda p: .016 if p.z > .12 else .012)
G.push_from(bo, body, .012)
G.push_from(bo, tr, .004)
top = max(v.co.z for v in bo.data.vertices)
for v in bo.data.vertices:
    if v.co.z > top - .035:  # 履き口を少し開く
        k = (v.co.z - (top - .035)) / .035
        c = Vector((J['l-knee'].x if v.co.x > 0 else J['r-knee'].x, J['l-knee'].y, v.co.z))
        v.co += (v.co - c).normalized() * .012 * k
    if v.co.z < .022:  # 靴底：平らにし、少し張り出す
        v.co.z = max(0.0, v.co.z - .01)
G.solidify(bo, .006)
G.setmat(bo, M['boot'])
log('脚')

# ---------- 手袋・籠手 ----------
gl = human.make(H, 'gloves', {'body'}, G.region(S, {'hand.*': (0, 1), 'farm.*': (.92, 1)}))
G.inflate(gl, .0025)
G.setmat(gl, M['glove'])
br = human.make(H, 'bracers', {'helper-tights'}, G.region(S, {'farm.*': (.32, .9)}))
G.smooth(br, 4, .5)
G.inflate(br, .032)
G.push_from(br, gam, .007)
G.solidify(br, .006)
G.setmat(br, M['leather'])
log('手')

# ---------- 革帯・斜めの吊り帯・留め金・物入れ ----------
bt = human.make(H, 'belt', {'helper-tights'}, lambda p: abs(p.z - waist) < .028 and G.classify(S, p)[0] in ('pelvis', 'spine'))
G.smooth(bt, 2, .5)
G.inflate(bt, .036)
G.push_from(bt, gam, .006)
G.push_from(bt, sk, .006)
G.solidify(bt, .008)
G.setmat(bt, M['belt'])
# 吊り帯：右肩から左腰へ（灯を提げる）
pa, pb_ = J['r-clavicle'] * .3 + J['r-shoulder'] * .7 + Vector((0, 0, .05)), J['l-upper-leg'] + Vector((.06, 0, .05))
nrm = (pb_ - pa).cross(Vector((0, 1, 0))).normalized()
sp = G.ribbon('strap', gam, (pa + pb_) / 2, nrm, .05, lift=.007)
G.solidify(sp, .005)
G.setmat(sp, M['belt'])
bk = G.tube('buckle', [Vector((0, 0, 0)) + Vector((0, -.001, 0)), Vector((0, -.012, 0))], (.03, .024), seg=4)
for v in bk.data.vertices:
    v.co += Vector((0, min(v.co.y for v in bt.data.vertices if abs(v.co.x) < .02 and abs(v.co.z - waist) < .02), waist))
bk.rotation_euler = (0, 0, 0)
G.setmat(bk, M['metal'], False)
pu = G.tube('pouch', [Vector((0, 0, -.06)), Vector((0, 0, .06))], (.065, .035), seg=10)
for v in pu.data.vertices:
    v.co = Vector((-.2, -.06, waist - .07)) + v.co
G.setmat(pu, M['leather'])
log('帯')

# ---------- 襟巻き（赤い毛織）----------
sc = human.make(H, 'scarf', {'helper-tights'}, G.region(S, {'neck': (0, .8), 'chest': (.85, 1), 'clav.*': (0, .35)}))
G.delete_faces(sc, lambda c: c.z < neckz - .06)
G.smooth(sc, 6, .6)
G.inflate(sc, .05)
G.noise_push(sc, .012, 18, 2)
G.push_from(sc, col, .006)
G.solidify(sc, .01)
G.setmat(sc, M['scarf'])
log('襟巻き')

# ---------- 外套：胸元で留め、肩にかかり、腕の後ろへ落ちる（布の模擬で垂らす）----------
# 裾は体まわりより布が多いので、垂れると縦のひだになる。始めの形に小さな波を入れて、ひだのきっかけにする
NS, NR = 64, 44
topz, botz = neckz - .045, .26
bm = bmesh.new()
rows = []
for r in range(NR):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
    sh = min(1, t / .14) ** .65
    rx = .135 + .30 * sh + .3 * max(0, t - .14)
    ry = .115 + .15 * sh + .3 * max(0, t - .14)
    gap = math.radians(34 + 170 * min(1, t / .2) ** .8)   # 首元は前で留まり、肩の下から腕の後ろへ開く
    row = []
    for i in range(NS):
        a = gap / 2 + (2 * math.pi - gap) * i / (NS - 1)
        wv = 1 + .06 * min(1, t / .3) * math.sin(i * 2 * math.pi * 7 / (NS - 1))
        row.append(bm.verts.new((math.sin(a) * rx * wv, -math.cos(a) * ry * wv + .035, z)))
    rows.append(row)
for r in range(NR - 1):
    for i in range(NS - 1):
        bm.faces.new((rows[r][i], rows[r][i + 1], rows[r + 1][i + 1], rows[r + 1][i]))
me = bpy.data.meshes.new('cloak')
bm.to_mesh(me)
bm.free()
cl = bpy.data.objects.new('cloak', me)
bpy.context.scene.collection.objects.link(cl)
pin = cl.vertex_groups.new(name='pin')
for v in me.vertices:
    if v.co.z > topz - .03:
        pin.add([v.index], 1.0, 'REPLACE')
colliders = [body, gam, sk]
for o in colliders:
    o.modifiers.new('col', 'COLLISION')
    o.collision.thickness_outer = .012
    o.collision.cloth_friction = 1
cm = cl.modifiers.new('cloth', 'CLOTH')
s = cm.settings
s.quality, s.mass, s.air_damping = 6, .35, 1
s.tension_stiffness, s.compression_stiffness = 40, 4
s.shear_stiffness, s.bending_stiffness = 15, 1
s.vertex_group_mass = 'pin'
cm.collision_settings.distance_min = .008
scn = bpy.context.scene
scn.frame_start, scn.frame_end = 1, 200
cm.point_cache.frame_end = 200
for f in range(1, 131):
    scn.frame_set(f)
G.apply_mods(cl)
for o in colliders:
    o.modifiers.remove(o.modifiers['col'])
scn.frame_set(1)
import random
rnd = random.Random(5)
bm = bmesh.new()
bm.from_mesh(cl.data)
low = min(v.co.z for v in bm.verts)
for v in bm.verts:   # 裾のほつれ
    if v.co.z < low + .025:
        v.co.z += rnd.uniform(0, .04)
bm.to_mesh(cl.data)
bm.free()
CHAINS = skin.cloak_chains(arm, cl, NR, NS)   # 格子のうちに（間引く前に）鎖の骨と重み
G.decimate(cl, .42)
G.solidify(sk, .008)
G.setmat(cl, M['cloak'])
log('外套')

# ---------- 頭巾と肩掛け（一枚の布）----------
headtop = max(v.co.z for v in body.data.vertices)
hm = G.hood_mantle('hood', J, [body, sc, col, cl, gam], headtop + .02, neckz - .19,
                   open_top=eye.z + .085, open_bot=J['jaw'].z - .03, open_half=56, mantle_gap=22, off_head=.038)
G.noise_push(hm, .006, 16, 3)
G.decimate(hm, .3)
G.setmat(hm, M['hood'])
log('頭巾')

# ---------- 目・髪 ----------
# 軽くする（iPhone 16e で一人二万三角形ほどまで）。形の大事なところは残る
G.decimate(gl, .32)
G.decimate(bo, .5)
eyes = human.make(H, 'eyes', {'helper-l-eye', 'helper-r-eye'})
G.setmat(eyes, G.mat('eyew', lin(0xd8d0c4), .2))
G.delete_faces(body, lambda c: G.classify(S, c)[0] not in ('head', 'neck') or (G.classify(S, c)[0] == 'neck' and c.z < neckz - .01))
G.decimate(body, .4)

# ---------- 重み ----------
up = lambda v: max(0.0, min(1.0, v))
skin.copy(wsrc, body)
skin.copy(wsrc, gam, smooth=1)
skin.copy(wsrc, col, allow={'neck', 'chest'}, smooth=2)
skin.copy(wsrc, sk, allow={'hips', 'thigh.L', 'thigh.R'}, smooth=3,
          scale=lambda co, ws: {b: (w * .65 * up((waist - .06 - co.z) / .3) if b.startswith('thigh') else w) for b, w in ws.items()})
skin.copy(wsrc, tr)
skin.copy(wsrc, bo)
skin.copy(wsrc, gl)
skin.copy(wsrc, br, allow={'forearm.L', 'forearm.R', 'hand.L', 'hand.R'}, smooth=1)
for o in (bt, bk, pu):
    skin.rigid(o, 'hips')
skin.copy(wsrc, sp, allow={'chest', 'spine', 'hips', 'shoulder.L', 'shoulder.R'}, smooth=2)
skin.copy(wsrc, sc, allow={'neck', 'chest', 'head'}, smooth=2, scale=lambda co, ws: {b: w * (.3 if b == 'head' else 1) for b, w in ws.items()})
skin.copy(wsrc, hm, allow={'head', 'neck', 'chest', 'shoulder.L', 'shoulder.R', 'upper_arm.L', 'upper_arm.R'}, smooth=3,
          scale=lambda co, ws: {b: w * (.6 if b.startswith('upper_arm') else 1) for b, w in ws.items()})
# 外套の肩：腕を下ろしても上腕が布を突き抜けないよう、肩のあたりは体の重み（肩・上腕）にも従わせる
shz = J['l-shoulder'].z
skin.blend_copy(wsrc, cl, lambda co: up((co.z - (shz - .24)) / .12) * up((abs(co.x) - .08) / .08),
                {'chest', 'shoulder.L', 'shoulder.R', 'upper_arm.L', 'upper_arm.R'},
                scale=lambda ws: {b: w * (.5 if b.startswith('upper_arm') else 1) for b, w in ws.items()})
skin.rigid(eyes, 'head')
MESHES = [body, gam, col, sk, tr, bo, gl, br, bt, bk, pu, sp, sc, cl, hm, eyes]
for o in MESHES:
    skin.finish(o)
bpy.data.objects.remove(wsrc)
bpy.context.view_layer.update()
arm['sockets'] = __import__('json').dumps(skin.sockets_extra(B, ROLLS))
log('重み')

bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}   # 目印の位置（質感で顔を描くのに使う）
if os.environ.get('SAVE'):   # 形の段階を保存（質感づくりの試行を速くするため）
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])

if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, dist=4.4, h=1.25, tgt=1.0) for a in (0, 40, 90, 180, 270)]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.5, h=1.62, tgt=1.6, lens=60))
    studio.sheet(fs, 3, os.path.join(RENDER, 'geo.png'))
    log('絵（形）')

tot = 0
for o in MESHES:
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    tot += n
    print('TRIS', o.name, n)
print('TRIS total', tot)
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：UV を開き、一枚の絵にまとめ、焼いて、描く ----------
import numpy as np
import texture as X, hero_paint
TEX = int(os.environ.get('TEX', 2048))
DENS = {'body': 2.2, 'eyes': 6.0}                      # 顔と目は細かく描く
HOW = {'body': 'keep', 'eyes': 'keep', 'cloak': 'MINIMUM_STRETCH', 'hood': 'MINIMUM_STRETCH'}
for o in MESHES:
    X.unwrap(o, HOW.get(o.name, 'smart'))
    X.set_density(o, DENS.get(o.name, 1.0))
    for p in o.data.polygons:
        p.use_smooth = True
hero = X.join(MESHES, 'hero')
X.pack(hero)
log('UV')
R = X.bake_maps(hero, TEX)
R['cov'] = R['M'] >= 0
names = [s.material.name for s in hero.material_slots]
col_, hgt, rough, metal = hero_paint.paint(R, names, {k: list(v) for k, v in J.items()})
log('描く')
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='hero_tex_')   # 絵は GLB に埋め込むので、ここは作業用
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(down(X.height_to_normal(hgt, texel), 2), os.path.join(TD, 'normal.png'), srgb_=False)
f_orm = X.save(down(np.stack([np.ones_like(rough), rough, metal], -1), 4), os.path.join(TD, 'orm.png'), srgb_=False)
# 一つの素材にまとめる（glTF の標準の形：色・法線・粗さと金属）
for i in range(len(hero.material_slots) - 1, 0, -1):
    hero.active_material_index = i
    bpy.context.view_layer.objects.active = hero
    bpy.ops.object.material_slot_remove()
for p in hero.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('hero')
m.use_nodes = True
nt = m.node_tree
bs = nt.nodes['Principled BSDF']


def timg(path, cs):
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = cs
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = im
    return t


ta = timg(f_alb, 'sRGB')
nt.links.new(ta.outputs['Color'], bs.inputs['Base Color'])
to = timg(f_orm, 'Non-Color')
spc = nt.nodes.new('ShaderNodeSeparateColor')
nt.links.new(to.outputs['Color'], spc.inputs[0])
nt.links.new(spc.outputs[1], bs.inputs['Roughness'])
nt.links.new(spc.outputs[2], bs.inputs['Metallic'])
tn = timg(f_nrm, 'Non-Color')
nm = nt.nodes.new('ShaderNodeNormalMap')
nt.links.new(tn.outputs['Color'], nm.inputs['Color'])
nt.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
m.use_backface_culling = False
hero.material_slots[0].material = m
log('素材')

# ---------- 骨に結び、動きを作る ----------
import pose as PZ, hero_anim
skin.bind([hero], arm)
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = hero_anim.build(arm, SOL)
arm.animation_data.action = acts['idle']
log('動き', len(acts))

# ---------- 書き出し ----------
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
hero.select_set(True)
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', use_selection=True, export_animations=True,
                          export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=2,
                          export_optimize_animation_size=True, export_skins=True, export_yup=True, export_apply=False,
                          export_def_bones=False, export_texcoords=True, export_normals=True, export_vertex_color='NONE',
                          export_reset_pose_bones=True, export_image_format='WEBP', export_image_quality=82, export_extras=True,
                          export_tangents=False, export_materials='EXPORT')
log('書き出し', OUT, os.path.getsize(OUT) // 1024, 'KB')

if RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    fs = []
    for nm_, u, ang in (('idle', 0, 20), ('idle', 0, 160), ('walk', .25, 40), ('slash1', .39, 30), ('overhead', .3, 30), ('heal', .5, 20)):
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        fs.append(studio.shoot(os.path.join(RENDER, f'fin_{nm_}_{ang}.png'), ang, dist=4.4, h=1.25, tgt=.95))
    arm.animation_data.action = acts['idle']
    scn.frame_set(0)
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 15, dist=1.0, h=1.66, tgt=1.64, lens=70))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    log('絵')
