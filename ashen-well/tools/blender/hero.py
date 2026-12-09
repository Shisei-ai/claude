"""灰の井戸の主人公（灯持ち）を組み立てる：素体 → 服 → 外套（布の模擬）→ 骨と重み → 質感の焼き込み → 動き → GLB
使い方：python hero.py OUT.glb [確かめ用の絵の出力先]
素体と体つきの差分は MakeHuman（CC0）。fetch_mh.py が mh_cache/ に取ってくる。"""
import sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector
import math, human, fetch_mh, garment as G, skin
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

# 色（線形にして使う）。灰に煤けた狩人の装い：長い外套（灰緑の厚い毛織）、焦げ茶の胴着、黒革の長靴と長手袋、覆面
C = {'skin': 0xb48a6c, 'vest': 0x3b2b22, 'trou': 0x393835, 'boot': 0x2a2019, 'glove': 0x2b211a,
     'leather': 0x46342a, 'belt': 0x33251a, 'metal': 0x8a8478, 'mask': 0x2f2d2a, 'coat': 0x4a4d43, 'hood': 0x44463e}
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
TORSO = ('pelvis', 'spine', 'chest', 'neck')
up = lambda v: max(0.0, min(1.0, v))

# ---------- 体：頭と首だけを見せる（ほかは服の下）----------
body = human.make(H, 'body', {'body'})
G.setmat(body, M['skin'])
# 鼻先（覆面がここから垂れる）
nose = min((v.co for v in body.data.vertices if abs(v.co.x) < .01 and eye.z - .06 < v.co.z < eye.z - .01), key=lambda c: c.y).copy()

# ---------- 胴着（ベスト）：外套の前の開きから見える ----------
vest = human.make(H, 'vest', {'helper-tights'}, G.region(S, {'pelvis': (.35, 1), 'spine': (0, 1), 'chest': (0, .92), 'clav.*': (0, .45)}))
G.smooth(vest, 8, .6)
G.inflate(vest, .012)
G.push_from(vest, body, .01)
G.solidify(vest, .004)
G.setmat(vest, M['vest'])
# 腰の革帯（胴着の上）
bt = human.make(H, 'belt', {'helper-tights'}, lambda p: abs(p.z - (waist - .045)) < .024 and G.classify(S, p)[0] in ('pelvis', 'spine'))
G.smooth(bt, 2, .5)
G.inflate(bt, .02)
G.push_from(bt, vest, .005)
G.solidify(bt, .007)
G.setmat(bt, M['belt'])
fy = min(v.co.y for v in bt.data.vertices if abs(v.co.x) < .02)
bk = G.box('buckle', Vector((0, fy - .004, waist - .045)), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)), .022, .004, .02)
G.setmat(bk, M['metal'], False)
log('胴着')

# ---------- 外套の胴と袖：厚い毛織。胸の下から前が開く ----------
coat = human.make(H, 'coat', {'helper-tights'}, G.region(S, {'pelvis': (.5, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                           'uarm.*': (0, 1), 'farm.*': (0, .8), 'neck': (0, .12)}))
G.smooth(coat, 10, .6)
G.inflate_steps(coat, lambda p: .028 if G.classify(S, p)[0] in TORSO + ('clav.L', 'clav.R') else .023)   # 厚みは区切りで急に変えない（段がしわになる）
G.push_from(coat, body, .022)
# 胴着からは押し出さない（胴着の上の縁で外套がしわくちゃになる）。厚みの差で十分に離れている
G.push_from(coat, bt, .007)
G.smooth(coat, 1, .3)
ycut = J['spine-1'].y - .03
zo_top, zo_bot = J['spine-1'].z + .05, waist - .06


def open_w(z):   # 前の開きの半分の幅：胸の中ほど（V の頂点）から下へまっすぐ広がる
    if z > zo_top:
        return -1
    return .075 * (zo_top - z) / (zo_top - zo_bot)


def cut_open(ob):
    """前の開き：面を消してから、開きの縁の頂点だけを V の線の上へ寄せる（縁をまっすぐにする）"""
    G.delete_faces(ob, lambda c: c.y < ycut and abs(c.x) < open_w(c.z))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if not e.is_boundary:
            continue
        for v in e.verts:
            c = v.co
            if c.y < ycut + .01 and c.z < zo_top + .015 and abs(c.x) < max(open_w(c.z), 0) + .035:
                c.x = math.copysign(max(open_w(c.z), 0.0), c.x)
    bm.to_mesh(ob.data)
    bm.free()


cut_open(coat)


def edge_pts(ob, step=.003):
    """布の縁（穴の縁も）に沿って点を並べる。質感を描くとき「縁からの距離」を測るのに使う（縁の擦れ・縁の縫い目）"""
    out = []
    mw = ob.matrix_world
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if e.is_boundary:
            a, b = mw @ e.verts[0].co, mw @ e.verts[1].co
            n = max(1, int((b - a).length / step))
            out += [tuple(a.lerp(b, i / n)) for i in range(n)]
    bm.free()
    return out


EDGES = {'coat': edge_pts(coat)}
G.solidify(coat, .013)   # 革は硬いので、表面にでこぼこは足さない（粘土の塊のように見える）
G.setmat(coat, M['coat'])
coat_bot = min(v.co.z for v in coat.data.vertices if abs(v.co.x) < .2)
log('外套（胴）', round(coat_bot, 3))

# ---------- ズボン（長靴に裾を入れる）・長靴（膝下まで。折り返しと三本の留め帯）----------
tr = human.make(H, 'trousers', {'helper-tights'}, G.region(S, {'thigh.*': (0, 1), 'shin.*': (0, .55), 'pelvis': (0, .5)}))
G.smooth(tr, 3, .5)
G.inflate(tr, .009)
G.push_from(tr, body, .007)
G.setmat(tr, M['trou'])
bo = human.make(H, 'boots', {'helper-tights'}, G.region(S, {'shin.*': (.07, 1), 'foot.*': (0, 1)}))
G.smooth(bo, 6, .5)
G.inflate_fn(bo, lambda p: .017 if p.z > .12 else .012)
G.push_from(bo, body, .013)
G.push_from(bo, tr, .004)
top = max(v.co.z for v in bo.data.vertices)
for v in bo.data.vertices:
    if v.co.z < .022:  # 靴底：平らにし、少し張り出す
        v.co.z = max(0.0, v.co.z - .01)
G.solidify(bo, .006)
G.setmat(bo, M['boot'])
# 履き口の折り返し：上へ開いた短い筒
cf = human.make(H, 'bootcuff', {'helper-tights'}, G.region(S, {'shin.*': (.05, .2)}))
G.smooth(cf, 4, .5)
G.inflate(cf, .021)
G.push_from(cf, bo, .005)
for v in cf.data.vertices:
    kx = J['l-knee'] if v.co.x > 0 else J['r-knee']
    c = Vector((kx.x, kx.y, v.co.z))
    k = up((v.co.z - (top - .09)) / .09)
    v.co += (v.co - c).normalized() * .012 * k
G.solidify(cf, .006)
G.setmat(cf, M['boot'])
straps = []
for s, L in (('l', 'L'), ('r', 'R')):
    kn, an = J[f'{s}-knee'], J[f'{s}-ankle']
    for t in (.42, .6, .78):
        cc = kn.lerp(an, t)
        rb = G.ring_band(f'bstrap{L}{t}', bo, cc, kn - an, .022, lift=.003)
        G.solidify(rb, .004)
        G.setmat(rb, M['belt'])
        straps.append(rb)
        # 留め金：外側
        sx = 1 if s == 'l' else -1
        out = Vector((sx, -.35, 0)).normalized()
        from mathutils.bvhtree import BVHTree
        tb = BVHTree.FromObject(bo, bpy.context.evaluated_depsgraph_get())
        h = tb.ray_cast(cc + out * .12, -out, .12)
        p = (h[0] if h[0] is not None else cc + out * .06) + out * .008
        ax_ = (kn - an).normalized()
        bb = G.box(f'bbuckle{L}{t}', p, out.cross(ax_).normalized(), out, ax_, .011, .003, .013)
        G.setmat(bb, M['metal'], False)
        straps.append(bb)
log('脚')

# ---------- 長手袋：手首から前腕の半ばまで、口が広がる ----------
gl = human.make(H, 'gloves', {'body'}, G.region(S, {'hand.*': (0, 1), 'farm.*': (.92, 1)}))
G.inflate(gl, .0025)
G.setmat(gl, M['glove'])
gc = human.make(H, 'gauntlet', {'helper-tights'}, G.region(S, {'farm.*': (.42, .97)}))
G.smooth(gc, 4, .5)
G.inflate_fn(gc, lambda p: .011 + .03 * (1 - up((G.classify(S, p)[1] - .42) / .55)) ** 1.5)
G.push_from(gc, coat, .005)
G.solidify(gc, .005)
G.setmat(gc, M['glove'])
wr = []
for s, L in (('l', 'L'), ('r', 'R')):
    e_, h_ = J[f'{s}-elbow'], J[f'{s}-hand']
    rb = G.ring_band(f'wstrap{L}', gc, e_.lerp(h_, .8), h_ - e_, .016, R=.09, lift=.003)
    G.solidify(rb, .004)
    G.setmat(rb, M['belt'])
    wr.append(rb)
log('手')

# ---------- 外套の裾：腰から膝の下まで。前は開き、後ろに切れ込み。布の模擬で垂らす ----------
from mathutils.bvhtree import BVHTree
dg = bpy.context.evaluated_depsgraph_get()
legcol = human.make(H, 'legcol', {'body'}, G.region(S, {'pelvis': (0, 1), 'thigh.*': (0, 1), 'shin.*': (0, 1), 'foot.*': (0, 1)}), uv=False)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
trees = [BVHTree.FromObject(o, dg) for o in (vest, bt, legcol)]
NS, NR = 64, 40
topz, botz = coat_bot + .04, .40
yc0 = J['pelvis'].y + .01


def r_in(z, a):
    d = Vector((math.sin(a), -math.cos(a), 0))
    c = Vector((0, yc0, z))
    best = 0
    for t in trees:
        h = t.ray_cast(c + d * .6, -d, .6)
        if h[0] is not None:
            best = max(best, (h[0] - c).length)
    return best or .12


# 腰の輪から下へ輪を重ねる。各輪は上の輪より狭くしない＝尻と腿から布がまっすぐ落ちる。
# 下へ行くほど少し広がり、縦のひだ（ゆるい波）が深くなる。前は開き、後ろの中央に切れ込み
import random
rnd = random.Random(11)
ph = [rnd.uniform(0, 6.3) for _ in range(3)]
rad = []
for r in range(NR):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
    gap = math.radians(2 * math.degrees(math.atan2(open_w(min(z, zo_bot)) + .012, .17)) + 14 * t)
    row = []
    for i in range(NS):
        a = gap / 2 + (2 * math.pi - gap) * i / (NS - 1)
        b0 = r_in(z, a) + .022
        if rad:
            b0 = max(b0, rad[-1][i][1])
        row.append([a, b0])
    for _ in range(2):
        rr = [q[1] for q in row]
        for i in range(1, NS - 1):
            row[i][1] = (rr[i - 1] + 2 * rr[i] + rr[i + 1]) / 4
    rad.append(row)
bm = bmesh.new()
V_ = []
for r, row in enumerate(rad):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
    ring = []
    for a, b0 in row:
        back = max(0.0, -math.cos(a))
        fold = (.5 * math.sin(a * 9 + ph[0] + .8 * math.sin(a * 3 + ph[1])) + .5 * math.sin(a * 5 + ph[2])) * (.03 + .012 * back)
        rr = b0 + .06 * t ** 1.4 + fold * min(1.0, t / .45) ** 1.2
        zz = z
        if r == NR - 1:   # 裾：ゆるい波と、すり切れ
            zz += .012 * math.sin(a * 4 + ph[1]) + rnd.uniform(0, .014)
        ring.append(bm.verts.new((math.sin(a) * rr, -math.cos(a) * rr + yc0, zz)))
    V_.append(ring)
vent_z = J['pelvis'].z - .26
for r in range(NR - 1):
    zr = topz - (topz - botz) * (r + 1) / (NR - 1)
    for i in range(NS - 1):
        if i == (NS - 1) // 2 and zr < vent_z:   # 後ろの切れ込み（歩くと左右に分かれる）
            continue
        bm.faces.new((V_[r][i], V_[r][i + 1], V_[r + 1][i + 1], V_[r + 1][i]))
me = bpy.data.meshes.new('skirt')
bm.to_mesh(me)
bm.free()
sk = bpy.data.objects.new('skirt', me)
bpy.context.scene.collection.objects.link(sk)
bpy.data.objects.remove(legcol)
scn = bpy.context.scene
CHAINS = skin.cloak_chains(arm, sk, NR, NS, rows=(.06, .38, .68, 1.0), parent='hips')
G.decimate(sk, .45)
EDGES['coat'] += edge_pts(sk)
G.solidify(sk, .014)
G.setmat(sk, M['coat'])
log('外套（裾）')

# ---------- 覆面：鼻の上から顎・首までを覆う布。鼻先から垂れる ----------
# 頭巾と同じ作り方：鼻筋の高さから首まで輪を重ね、各輪は上の輪より狭くしない（鼻先から布がまっすぐ落ちる）
mk = G.hood_mantle('mask', J, [body], eye.z - .021, neckz - .055, NZ=22, NA=56, cap=False, off_head=.007, off_back=.006, off_low=.006,
                   center=Vector((0, J['head'].y + .01, 0)), drape=.985)
# 縁（鼻筋の上）は少しだけ平らに、裾に小さな乱れ
G.smooth(mk, 2, .4)
G.solidify(mk, .004)
G.setmat(mk, M['mask'])
# 首に巻いた布（覆面の下の端）
sc = human.make(H, 'scarf', {'helper-tights'}, G.region(S, {'neck': (0, .75), 'chest': (.88, 1), 'clav.*': (0, .3)}))
G.delete_faces(sc, lambda c: c.z < neckz - .06)
G.smooth(sc, 6, .6)
G.inflate(sc, .04)
G.noise_push(sc, .01, 18, 2)
G.push_from(sc, mk, .004)
G.push_from(sc, coat, .004)
G.solidify(sc, .008)
G.setmat(sc, M['mask'])
log('覆面')

# ---------- 斜めの吊り帯：右肩から左腰へ（外套の上。灯を提げる）----------
pa, pb_ = J['r-clavicle'] * .3 + J['r-shoulder'] * .7 + Vector((0, 0, .05)), J['l-upper-leg'] + Vector((.06, 0, .05))
nrm = (pb_ - pa).cross(Vector((0, 1, 0))).normalized()
sp = G.ribbon('strap', [coat, vest], (pa + pb_) / 2, nrm, .045, lift=.008, bridge=4)
G.solidify(sp, .005)
G.setmat(sp, M['leather'])
log('帯')

# ---------- 目深な頭巾と短い肩掛け（一枚の布）----------
headtop = max(v.co.z for v in body.data.vertices)
# 長く深く、ぼろぼろに：肩掛けは上腕の半ばまで。縁は前へ大きくせり出して額へ垂れ、裾は長さの違う帯に裂け、虫食いの穴がある
hm = G.hood_mantle('hood', J, [body, mk, sc, coat, vest, sp], headtop + .045, neckz - .3, NZ=56, NA=72,
                   open_top=eye.z + .05, open_bot=J['jaw'].z - .045, open_half=44, mantle_gap=12, off_head=.04, off_back=.035,
                   brim=.04, brim_droop=.035, brim_pow=.3, brim_fall=.13, brim_side=.3, folds=.016, off_low=.022, tatter=.13, tatter_zone=.12, slits=16, holes=9, seed=13,
                   ridge=.065, ridge_w=.11, ridge_from=eye.z + .02, peak=.06, hug=.85, bridge=3)
G.decimate(hm, .4)
# 稜線（頭頂の縫い目）の辺を「角」にする：なめらかな陰で丸く見えないように
_bm = bmesh.new()
_bm.from_mesh(hm.data)
for e in _bm.edges:
    if (not e.is_boundary and all(abs(v.co.x) < .006 for v in e.verts) and min(v.co.z for v in e.verts) > eye.z + .04
            and e.calc_face_angle(0) > math.radians(14)):
        e.smooth = False
_bm.to_mesh(hm.data)
_bm.free()
EDGES['hood'] = edge_pts(hm)
G.solidify(hm, .007)          # 厚手の布：縁に厚みが見え、内側は別の面になる（顔のまわりの内側を黒く塗れる）
G.setmat(hm, M['hood'])
log('頭巾')

# ---------- 目 ----------
G.decimate(gl, .32)
G.decimate(bo, .5)
eyes = human.make(H, 'eyes', {'helper-l-eye', 'helper-r-eye'})
G.setmat(eyes, G.mat('eyew', lin(0xd8d0c4), .2))
G.delete_faces(body, lambda c: G.classify(S, c)[0] not in ('head', 'neck') or (G.classify(S, c)[0] == 'neck' and c.z < neckz - .01))
G.decimate(body, .4)

# ---------- 重み ----------
skin.copy(wsrc, body)
skin.copy(wsrc, vest, smooth=1)
skin.copy(wsrc, coat, smooth=1)
skin.copy(wsrc, tr)
skin.copy(wsrc, bo)
skin.copy(wsrc, cf, allow={'shin.L', 'shin.R'})
for o in straps:
    skin.copy(wsrc, o, allow={'shin.L', 'shin.R'})
skin.copy(wsrc, gl)
skin.copy(wsrc, gc, allow={'forearm.L', 'forearm.R', 'hand.L', 'hand.R'}, smooth=1)
for o in wr:
    skin.copy(wsrc, o, allow={'forearm.L', 'forearm.R'})
for o in (bt, bk):
    skin.rigid(o, 'hips')
skin.copy(wsrc, sp, allow={'chest', 'spine', 'hips', 'shoulder.L', 'shoulder.R'}, smooth=2)
skin.copy(wsrc, mk, allow={'head', 'neck'}, smooth=1)
skin.copy(wsrc, sc, allow={'neck', 'chest', 'head', 'shoulder.L', 'shoulder.R'}, smooth=2, scale=lambda co, ws: {b: w * (.3 if b == 'head' else 1) for b, w in ws.items()})
# 肩掛け：体の近い所の重みを写すと、上腕の近くだけ腕に引っ張られ、胸の近くは胸に残って、境目で布がちぎれたように動く。
# 肩掛けは胸と鎖骨について行き、腕の上に乗った部分だけ腕について行く（最大 8 割。少ないと、腕を下ろしたとき布が翼のように取り残されて浮く）


def hood_w(co, ws):
    if co.z > neckz - .02:
        return ws
    a = math.atan2(co.x, -(co.y - J['spine-1'].y))
    side = abs(math.sin(a)) ** 1.5                        # 腕の真上ほど 1（前後へもゆるく広がる）
    low = up((J['l-shoulder'].z - .02 - co.z) / .12)      # 肩より下ほど
    out = {}
    for b, w in ws.items():
        if b.startswith('upper_arm'):
            w *= .6 * side * low
        elif b in ('head', 'neck'):
            w *= .3
        out[b] = w
    return out


skin.copy(wsrc, hm, allow={'head', 'neck', 'chest', 'shoulder.L', 'shoulder.R', 'upper_arm.L', 'upper_arm.R'}, smooth=6, scale=hood_w)
# 肩掛けの揺れ：肩の高さから裾まで、ぐるりと 9 本の鎖の骨。腕の上の鎖は鎖骨につける（腕との当たりはゲームが押し出して解く）
MANTLE = skin.mantle_chains(arm, hm, J['spine-1'].y + .02,
                            [(40, 'chest'), (80, 'shoulder.L'), (112, 'shoulder.L'), (145, 'chest'), (180, 'chest'),
                             (215, 'chest'), (248, 'shoulder.R'), (280, 'shoulder.R'), (320, 'chest')],
                            J['l-shoulder'].z - .01, neckz - .3)
log('肩掛けの鎖', len(MANTLE))
# 裾の前の方：腿についてくる（歩くと脚が布を突き抜けないように）。後ろは鎖の骨だけ（ゲームの中でばねで揺れる）
skin.blend_copy(wsrc, sk, lambda co: .7 * up((yc0 - .02 - co.y) / .1) * up((topz - .08 - co.z) / .2),
                {'hips', 'thigh.L', 'thigh.R'})
skin.blend_copy(wsrc, sk, lambda co: .35 * up((abs(co.x) - .1) / .08) * up((.08 - abs(co.y - yc0)) / .08) * up((topz - .08 - co.z) / .2),
                {'hips', 'thigh.L', 'thigh.R'})
skin.rigid(eyes, 'head')
MESHES = [body, vest, bt, bk, coat, tr, bo, cf] + straps + [gl, gc] + wr + [sk, mk, sc, hm, sp, eyes]
for o in MESHES:
    skin.finish(o)
    nw = sum(1 for v in o.data.vertices if sum(g.weight for g in v.groups) < .5)
    if nw:
        log('重みのない頂点', o.name, nw)   # あると、動いたとき元の場所に取り残されて棘になる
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
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face2.png'), 75, dist=1.5, h=1.62, tgt=1.6, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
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
DENS = {'body': 1.3, 'eyes': 3.0}                      # 顔は頭巾の奥で暗いので、細かさは控えめ
HOW = {'body': 'keep', 'eyes': 'keep'}   # 覆面・頭巾は厚みのある閉じた形なので、継ぎ目なしでは開けない（smart で開く）
for o in MESHES:
    X.unwrap(o, HOW.get(o.name, 'smart'))
    if HOW.get(o.name) != 'keep':
        X.absorb_slivers(o)
    X.set_density(o, DENS.get(o.name, 1.0))
    for p in o.data.polygons:
        p.use_smooth = True
hero = X.join(MESHES, 'hero')
X.pack(hero)
log('UV')
R = X.bake_maps(hero, TEX)
R['cov'] = R['M'] >= 0
names = [s.material.name for s in hero.material_slots]
import fetch_tex
col_, hgt, rough, metal = hero_paint.paint(R, names, {**{k: list(v) for k, v in J.items()}, 'coat-bot': [0, 0, coat_bot], 'skirt-c': [0, yc0, topz]}, tex=fetch_tex.fetch(), edges=EDGES)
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
if os.environ.get('SAVEBIND'):      # 試作用：骨に結んだ状態を保存（動きだけを何度も作り直して撮るため）
    bpy.ops.wm.save_as_mainfile(filepath=os.environ['SAVEBIND'])
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = hero_anim.build(arm, SOL)
arm['loco'] = __import__('json').dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in hero_anim.LOCO.items()})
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
    for nm_, u, ang in (('idle', 0, 0), ('idle', 0, 45), ('idle', 0, 90), ('idle', 0, 180), ('walk', .25, 40), ('run', .3, 70), ('slash1', .39, 30)):
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        fs.append(studio.shoot(os.path.join(RENDER, f'fin_{nm_}_{ang}.png'), ang, dist=4.4, h=1.25, tgt=.95))
    arm.animation_data.action = acts['idle']
    scn.frame_set(0)
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 15, dist=1.0, h=1.66, tgt=1.64, lens=70))
    # 質感を見る寄りの絵（大きめ）：背中の斜め後ろ、胸から腰、頭巾の横顔
    for nm_, ang, d_, h_, t_ in (('detail_back', 150, 1.7, 1.2, 1.0), ('detail_front', 25, 1.5, 1.25, 1.1), ('detail_hood', 80, 1.1, 1.7, 1.62)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm_}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    log('絵')
