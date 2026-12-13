"""獣「灰喰らい」：灰の下を掘り進み、灯の匂いのする所へ顔を出す巨体（DESIGN-beasts.md）。
元の形・骨・動きは Quaternius の牛（CC0。fetch_animal.py が取ってくる）。脚を詰めて体を沈め、細かく割ってから彫り直す。
骨と動き（12 種）は牛のまま使い、尾の先と門歯にだけ骨を足す（ゲームで部位を壊したとき、骨を縮めて形を消す）。

使い方：python ashbeast.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（CLAY=1 で形の絵を撮る）。STAGE=tex 質感まで。既定は書き出しまで

生き物としての考え方
- 体：イノシシの体つき。前が高く（肩のこぶ）、首は太く短く、腰へ低く下がる。脚は短く太い
- 頭：ハダカデバネズミのように、唇の外へ突き出た「掘るための門歯」が上下二本ずつ。鼻先はイノシシの鼻盤。
      目は灰の中の暮らしで小さく退化して白く濁る。代わりに鼻が大きい（灯の匂いを辿る）
- 皮：毛の抜けた、深い皺の寄った灰色の皮。背には灰が固まって板（鱗のような殻）になってこびりつく。
      背筋にだけ、灰で固まった剛毛が残る
- 前足：モグラのように外へ向いた幅広の掘る手と、長い爪五本。後ろ足は小さめの爪四本
- 喉：喉から胸の下へ垂れる灰袋（喉に灰を溜め、吐き出す）。皮が薄く、中の火が透ける
- 尾：太く短い。センザンコウのような重なった鱗に覆われ、振ると棍棒になる
- 先に挑んだ者の跡：背に折れた剣が二本、左肩に槍の穂先
寸法はメートル。彫るときだけ牛の元の単位（背の高さ約 4）で考え、U 倍してメートルに直す"""
import sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import fetch_animal, garment as G, skin, studio
import texture as X
from rig import reset, lin

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else None)
RENDER = (sys.argv[sys.argv.index('--') + 2] if '--' in sys.argv and len(sys.argv) > sys.argv.index('--') + 2 else
          (sys.argv[2] if '--' not in sys.argv and len(sys.argv) > 2 else None))
STAGE = os.environ.get('STAGE', 'all')
SUBD = int(os.environ.get('SUBD', 2))
TRIS = int(os.environ.get('TRIS', 30000))     # 体の三角の数（持ち物は別）
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


U = .72                 # 元の単位 → メートル（鼻先から尾の付け根まで約 5.2m）
sm = lambda e0, e1, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0, 1))
A = lambda *v: np.array(v, np.float64)


def fcurves(act):
    """動きの曲線（新しい Blender は層・帯・袋の中にある）"""
    if hasattr(act, 'fcurves'):
        return list(act.fcurves)
    return [fc for ly in act.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]


# ---------- 読み込み ----------
reset()
bpy.ops.import_scene.gltf(filepath=fetch_animal.fetch('Bull'))
for o in list(bpy.data.objects):
    if o.type == 'MESH' and o.name != 'Cow':
        bpy.data.objects.remove(o)
arm = bpy.data.objects['AnimalArmature']
body = bpy.data.objects['Cow']
arm.name, body.name = 'ash_rig', 'ashbeast'
body.modifiers.clear()

# 角の面を外す（灰喰らいに角は無い）
me = body.data
MN = {m.name: i for i, m in enumerate(me.materials)}
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
eyef = [f for f in bm.faces if f.material_index in (MN['Eye_Black'], MN['Eye_White'])]
EYE = {}
for s, sg in (('L', 1), ('R', -1)):
    vs = {v for f in eyef for v in f.verts if v.co.x * sg > 0}
    c = sum((v.co for v in vs), Vector()) / len(vs)
    EYE[s] = (np.array(c), max((v.co - c).length for v in vs))
horn = [f for f in bm.faces if f.material_index == MN['Horns']]
bmesh.ops.delete(bm, geom=horn + eyef, context='FACES_ONLY')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
# 角を外した穴や、目の穴をふさぐ
edges = [e for e in bm.edges if e.is_boundary]
if edges:
    bmesh.ops.holes_fill(bm, edges=edges, sides=0)
bm.to_mesh(me)
bm.free()
log('読み込み', len(me.vertices), [m.name for m in me.materials], {k: (v[0].round(2), round(v[1], 2)) for k, v in EYE.items()})

# ---------- 体つきの写し（脚を詰めて体を沈める・前を高く）。骨と頂点と動きに同じ写しをかける ----------
ZL0, ZL1 = .25, 2.55          # 脚の詰める範囲（元の単位）。この間を KL 倍に
KL = .66


def zwarp(z):
    z = np.asarray(z, np.float64)
    t = np.clip(z, ZL0, ZL1)
    return z - (t - ZL0) * (1 - KL)


def warp(Q):
    Q = np.array(Q, np.float64)
    Q[..., 2] = zwarp(Q[..., 2])
    return Q


def apply_mesh(o, fn):
    k = len(o.data.vertices)
    Q = np.zeros(k * 3)
    o.data.vertices.foreach_get('co', Q)
    Q = fn(Q.reshape(-1, 3))
    o.data.vertices.foreach_set('co', Q.ravel())
    o.data.update()


apply_mesh(body, warp)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm.data.edit_bones:
    h, t = warp(np.array(eb.head)), warp(np.array(eb.tail))
    eb.head, eb.tail = Vector(h), Vector(t)
bpy.ops.object.mode_set(mode='OBJECT')
for s in EYE:
    EYE[s] = (warp(EYE[s][0]), EYE[s][1])
DZ = (ZL1 - ZL0) * (1 - KL)   # 胴が下がった量（元の単位）
# 動きの位置の曲線：胴（Body）の上下は、休みの形からの差なのでそのまま。IK の的は脚の中にあるので写す
for act in bpy.data.actions:
    for fc in fcurves(act):
        if fc.data_path.endswith('location'):
            pass
log('体つき', 'DZ', round(DZ, 3))
# 尾の骨は組み直すので、牛の尾の動き（垂れた尾を振る回転）は外す。尾の動きはあとで足す
for act in bpy.data.actions:
    for fc in fcurves(act):
        if '"Tail' in fc.data_path:
            fc.mute = True
    for fc in [fc for fc in fcurves(act) if '"Tail' in fc.data_path]:
        try:
            act.fcurves.remove(fc)
        except Exception:
            for ly in act.layers:
                for st in ly.strips:
                    for cb in st.channelbags:
                        if fc in list(cb.fcurves):
                            cb.fcurves.remove(fc)

# ---------- 大きさ：メートルへ ----------
arm.scale = (U, U, U)
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
body.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
for act in bpy.data.actions:
    for fc in fcurves(act):
        if fc.data_path.endswith('location'):
            for kp in fc.keyframe_points:
                kp.co[1] *= U
                kp.handle_left[1] *= U
                kp.handle_right[1] *= U
BN = {b.name: (np.array(b.head_local) / U, np.array(b.tail_local) / U) for b in arm.data.bones}   # 元の単位（写した後）
log('骨', {k: (v[0].round(2), v[1].round(2)) for k, v in BN.items() if k in ('Body', 'Back', 'Torso3', 'Neck3', 'Head', 'Tail1', 'Tail7')})


def pose(act='Idle', f=0):
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = bpy.data.actions[act] if act else None
    if act and hasattr(ad, 'action_slot') and ad.action_slot is None and len(ad.action.slots):
        ad.action_slot = ad.action.slots[0]
    if not act:
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix()
    bpy.context.scene.frame_set(f)
    bpy.context.view_layer.update()


# ---------- 撮影（大きな体のために、台と灯りを広げる）----------
def big_stage(res):
    import studio
    sc, cam = studio.stage(res=res)
    if not bpy.data.objects['floor'].get('big'):
        fl = bpy.data.objects['floor']
        fl.scale = (3.2, 3.2, 1)
        fl['big'] = 1
        for nm in ('key', 'rim', 'fill'):
            lo = bpy.data.objects[nm]
            lo.location = Vector(lo.location) * 2.4
            lo.data.energy *= 5.5
            lo.data.size *= 2.2
            lo.rotation_euler = (Vector((0, 0, 1.4)) - lo.location).to_track_quat('-Z', 'Y').to_euler()
    return sc, cam


def cam_shot(path, pos, tgt, lens=50, res=(640, 640)):
    sc, cam = big_stage(res)
    cam.data.lens = lens
    cam.location = pos
    cam.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def orbit(path, ang, dist, h, tgt, lens=50, res=(640, 640)):
    a = math.radians(ang)
    tg = Vector(tgt)
    return cam_shot(path, tg + Vector((math.sin(a) * dist, -math.cos(a) * dist, h - tg.z)), tg, lens, res)


def scale_man():
    """大きさの比べ：身長 1.8m の人の影（主人公くらい）を、獣の前に立たせる"""
    if 'man' in bpy.data.objects:
        return
    b_ = bmesh.new()
    for c, r in (((0, 0, 1.68), (.11, .12, .13)), ((0, 0, 1.25), (.21, .13, .3)), ((0, 0, .95), (.17, .12, .14)),
                 ((.1, 0, .48), (.08, .08, .46)), ((-.1, 0, .48), (.08, .08, .46)), ((.27, 0, 1.12), (.055, .055, .36)),
                 ((-.27, 0, 1.12), (.055, .055, .36))):
        tmp = bmesh.new()
        bmesh.ops.create_uvsphere(tmp, u_segments=16, v_segments=8, radius=1)
        vm = {v: b_.verts.new(Vector(A(*v.co) * A(*r) + A(*c))) for v in tmp.verts}
        for f in tmp.faces:
            b_.faces.new([vm[v] for v in f.verts])
        tmp.free()
    m_ = bpy.data.meshes.new('man')
    b_.to_mesh(m_)
    o = bpy.data.objects.new('man', m_)
    bpy.context.scene.collection.objects.link(o)
    o.location = (3.0, -.8, 0)
    o.rotation_euler = (0, 0, math.radians(60))
    G.setmat(o, G.mat('man', lin(0x2a2622), .8))


def turntable(tag):
    """回転台の絵：斜め前・横・斜め後ろ・下から見上げる・頭・背。人の影を添える"""
    scale_man()
    fs = [orbit(os.path.join(RENDER, f'{tag}_{a:03d}.png'), a, 14, 3.2, (0, .2, 1.6)) for a in (35, 90, 160)]
    fs.append(cam_shot(os.path.join(RENDER, f'{tag}_low.png'), (-1.7, -7.6, .45), (0, -3.4, 2.0), 38))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_head.png'), 30, 4.6, 1.6, (0, -3.5, 1.6)))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_back.png'), 120, 6.0, 5.8, (0, -.6, 2.1)))
    studio.sheet(fs, 3, os.path.join(RENDER, f'{tag}.png'))


if STAGE == 'raw' and RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    G.setmat(body, G.mat('clay', lin(0x8a8078), .7))
    pose('Idle', 0)
    fs = [orbit(os.path.join(RENDER, f'raw_{a:03d}.png'), a, 9.5, 2.4, (0, .3, 1.2)) for a in (30, 90, 160, 270)]
    studio.sheet(fs, 4, os.path.join(RENDER, 'raw.png'))
    log('絵（元）')
    sys.exit(0)


# ---------- 大きな形（細かく割る前の粗い形で）：肩のこぶ・腰へ下がる背・長く低い頭・喉の灰袋・掘る前足 ----------
me = body.data
n = len(me.vertices)
P = np.zeros(n * 3)
me.vertices.foreach_get('co', P)
P = P.reshape(-1, 3) / U
VG = [g.name for g in body.vertex_groups]
Wt = np.zeros((n, len(VG)), np.float32)
for v in me.vertices:
    for g in v.groups:
        Wt[v.index, g.group] = g.weight


def gw(*bones):
    ix = [VG.index(b) for b in bones if b in VG]
    return Wt[:, ix].sum(1) if ix else np.zeros(n, np.float32)


def seg(Pp, a, b):
    ab = b - a
    t = np.clip(((Pp - a) @ ab) / (ab @ ab), 0, 1)
    return a + t[:, None] * ab, t


x, y, z = P[:, 0], P[:, 1], P[:, 2]
D = np.zeros((n, 3))
legw = np.clip(gw(*[f'{b}.{s}' for b in ('FrontUpperLeg', 'FrontLowerLeg', 'BackLeg', 'BackUpperLeg', 'BackLowerLeg', 'IKBackLeg', 'FFB', 'IKFrontLeg', 'FF')
                   for s in 'LR']), 0, 1)
trunk = 1 - legw
headw = np.clip(gw('Head') + .6 * gw('Neck3'), 0, 1)
# 肩のこぶ（背の上だけ）と、腰へ下がる背
top = sm(2.7, 3.4, z) * trunk * (1 - headw)
D[:, 2] += .62 * np.exp(-((y + 1.65) / .95) ** 2) * top
D[:, 2] -= .32 * sm(.3, 2.5, y) * top
# 胸を広く深く、腰は細く。腹は少し垂れる
D[:, 0] += x * (.14 * sm(-.2, -1.2, y) - .07 * sm(.6, 2.0, y)) * trunk
D[:, 2] -= .14 * np.exp(-((y + .4) / 1.1) ** 2) * sm(2.2, 1.6, z) * trunk
# 首を太く
nk = np.clip(gw('Neck1', 'Neck2', 'Neck3'), 0, 1) * (1 - gw('Head'))
D[:, 0] += x * .38 * nk
D[:, 2] += .12 * nk * sm(2.6, 3.3, z)
# 喉の灰袋：首の下から胸へ垂れる袋
sac = np.exp(-((y + 2.55) / .55) ** 2 - (x / .62) ** 2) * sm(2.6, 2.0, z) * (1 - legw)
D[:, 2] -= .62 * sac
D[:, 0] += x * .25 * sac
# 前脚は太く（掘る腕）、後ろ脚も少し
for s_ in 'LR':
    for bn, K in (('FrontUpperLeg', .3), ('FrontLowerLeg', .4), ('BackUpperLeg', .2), ('BackLowerLeg', .26), ('BackLeg', .24)):
        k = f'{bn}.{s_}'
        if k not in BN:
            continue
        a, b = BN[k]
        q, t = seg(P, a, b)
        d = P - q
        dl = np.linalg.norm(d, axis=1) + 1e-6
        D[:] += d / dl[:, None] * (K * gw(k))[:, None]
# 前足：幅の広い掘る手（外へ向く）。後ろ足も少し広く
for s_, sg in (('L', 1), ('R', -1)):
    for ks, kx, ky, out in ((('FF', 'IKFrontLeg'), 2.0, 1.55, .2), (('FFB', 'IKBackLeg'), 1.3, 1.25, .05)):
        w = np.clip(gw(*[f'{k}.{s_}' for k in ks]), 0, 1) * sm(.7, .25, z)
        sel = w > .5
        c_ = P[sel].mean(0)
        D[:, 0] += ((x - c_[0]) * (kx - 1) + sg * out) * w
        D[:, 1] += (y - c_[1]) * (ky - 1) * w - .12 * w * (ks[0] == 'FF')
        D[:, 2] -= z * .25 * w * sm(.3, 0, z)
P += D
D[:] = 0

# ---------- 頭は作り直す ----------
# 牛の頭（頭の骨に付いた頂点）と尾を外し、形の塊（頭蓋・鼻づら・顎・頬の筋・鼻盤・喉の袋・尾）を置いて、
# 全体をボクセルで一枚の皮に溶かす（つなぎ目のない皮になり、塊の重なりの段差も消える）
me.vertices.foreach_set('co', (P * U).ravel())
me.update()
cut = (gw('Head') > .3) | (np.clip(gw(*[f'Tail{i}' for i in range(2, 8)]), 0, 1) > .35)
bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[bm.verts[i] for i in np.nonzero(cut)[0]], context='VERTS')
bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
bm.to_mesh(me)
bm.free()
log('頭と尾を外す', len(me.vertices))

# 尾の骨：垂れ下がる牛の尾を、後ろへ低く伸びる太い尾に組み直す。門歯の骨（Tusk）を頭の子に足す
T0_ = np.array(BN['Tail1'][0])


def tail_curve(s_):
    s_ = np.asarray(s_, np.float64)
    return np.stack([0 * s_, 2.2 + 2.5 * s_, 2.85 - 2.0 * s_ ** 1.2 + .1 * s_ * (1 - s_)], -1)


TJ = [T0_] + [tail_curve(i / 7) for i in range(1, 8)]
TJ[1] = tail_curve(.06)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones
for i in range(1, 8):
    eb = ebs[f'Tail{i}']
    eb.use_connect = False
    eb.head = Vector(TJ[i - 1] * U)
    eb.tail = Vector(TJ[i] * U)
tk = ebs.new('Tusk')
tk.head, tk.tail = Vector(A(0, -5.05, 2.12) * U), Vector(A(0, -5.75, 1.95) * U)
tk.parent = ebs['Head']
tk.use_deform = True
# 顎の骨（Jaw）：口の角の後ろを蝶番に、下顎を開く。吠える・噛む・灰を吐くとき
jw = ebs.new('Jaw')
jw.head, jw.tail = Vector(A(0, -3.85, 2.15) * U), Vector(A(0, -5.05, 1.95) * U)
jw.parent = ebs['Head']
jw.use_deform = True
# 灰袋の骨（Sac）：喉の付け根から下へ。ゲームが大きさを変えて、灰を吸うと膨らみ、吐くと萎む
sb_ = ebs.new('Sac')
sb_.head, sb_.tail = Vector(A(0, -2.6, 2.5) * U), Vector(A(0, -2.75, 1.35) * U)
sb_.parent = ebs['Torso3']
sb_.use_deform = True
bpy.ops.object.mode_set(mode='OBJECT')
BN = {b.name: (np.array(b.head_local) / U, np.array(b.tail_local) / U) for b in arm.data.bones}


def frame(d):
    d = d / np.linalg.norm(d)
    up = A(0, 0, 1) if abs(d[2]) < .9 else A(1, 0, 0)
    sd = np.cross(d, up)
    sd /= np.linalg.norm(sd)
    return sd, np.cross(sd, d)


def mkobj(name, bm_):
    m_ = bpy.data.meshes.new(name)
    bm_.to_mesh(m_)
    bm_.free()
    o = bpy.data.objects.new(name, m_)
    bpy.context.scene.collection.objects.link(o)
    return o


def tube(name, C, rx, rz=None, NR=20, belly=0.0, cap=(True, True)):
    """骨の線のような中心線 C（元の単位）に沿った管。rx：横の太さ、rz：縦の太さ。belly：下側を平らにする割合"""
    C = np.asarray(C, np.float64)
    rz = rx if rz is None else rz
    b_ = bmesh.new()
    rings = []
    sd = None
    for i in range(len(C)):
        tg = C[min(i + 1, len(C) - 1)] - C[max(i - 1, 0)]
        tg = tg / np.linalg.norm(tg)
        if sd is None:
            sd, up2 = frame(tg)
        else:                                   # 前の輪の向きを、曲がりに沿って運ぶ（管がねじれない）
            sd = sd - tg * (sd @ tg)
            sd /= np.linalg.norm(sd)
            up2 = np.cross(sd, tg)
        ring = []
        for k in range(NR):
            a = k / NR * math.tau
            sn = math.sin(a)
            pp = C[i] + sd * math.cos(a) * rx[i] + up2 * sn * rz[i] * (1 - belly * (sn < 0))
            ring.append(b_.verts.new(Vector(pp * U)))
        rings.append(ring)
    uvl = b_.loops.layers.uv.new(X.UV)       # どの管も同じ UV（同じ形の小物は、絵の場所を一つにまとめられる）
    for i in range(len(C) - 1):
        for k in range(NR):
            f = b_.faces.new((rings[i][k], rings[i][(k + 1) % NR], rings[i + 1][(k + 1) % NR], rings[i + 1][k]))
            for l_, (ii, kk) in zip(f.loops, ((i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k))):
                l_[uvl].uv = (kk / NR * .98 + .01, ii / (len(C) - 1) * .98 + .01)
    if cap[0]:
        b_.faces.new(list(reversed(rings[0])))
    if cap[1]:
        b_.faces.new(rings[-1])
    return mkobj(name, b_)


def ell(name, c, r, seg=24):
    """楕円の塊（元の単位）"""
    b_ = bmesh.new()
    bmesh.ops.create_uvsphere(b_, u_segments=seg, v_segments=seg // 2, radius=1)
    for v in b_.verts:
        v.co = Vector((A(*v.co) * A(*r) + A(*c)) * U)
    return mkobj(name, b_)


def lerp(a, b, n):
    t = np.linspace(0, 1, n)[:, None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def edges_of(me_):
    E = np.zeros(len(me_.edges) * 2, np.int64)
    me_.edges.foreach_get('vertices', E)
    return E.reshape(-1, 2)


def taubin(me_, n=6, lam=.5, mu=-.53, mask=None):
    """縮まないならし（λ で寄せ、μ で戻す）。mask：ならす強さ（頂点ごと）"""
    E = edges_of(me_)
    k = len(me_.vertices)
    Q = np.zeros(k * 3)
    me_.vertices.foreach_get('co', Q)
    Q = Q.reshape(-1, 3)
    deg = np.bincount(E.ravel(), minlength=k).astype(np.float64)[:, None] + 1e-9
    m = 1.0 if mask is None else np.asarray(mask)[:, None]
    for _ in range(n):
        for f in (lam, mu):
            S = np.zeros_like(Q)
            np.add.at(S, E[:, 0], Q[E[:, 1]])
            np.add.at(S, E[:, 1], Q[E[:, 0]])
            Q = Q + f * m * (S / deg - Q)
    me_.vertices.foreach_set('co', Q.ravel())
    me_.update()


parts = []
# 首と頭：肩のこぶから鼻先まで一続きの管（つなぎ目を作らない）。
# 上の線は、こぶから首の上を通り、額（盆の窪）から鼻先へまっすぐ下がる楔形（イノシシ）。下の線は胸から顎へほぼ水平
NM = 40
yy = np.linspace(-1.4, -5.2, NM)
ctl_y = [-1.4, -2.2, -3.0, -3.5, -4.25, -5.2]
top = np.interp(-yy, [-v for v in ctl_y], [4.05, 3.85, 3.62, 3.5, 3.15, 2.78])
bot = np.interp(-yy, [-v for v in ctl_y], [1.75, 1.85, 1.95, 1.98, 1.96, 2.1])
rx = np.interp(-yy, [-v for v in ctl_y], [1.2, 1.08, .95, .9, .7, .36])
rx += .1 * np.exp(-((yy + 3.95) / .32) ** 2)               # 頬の咬む筋の張り
k5 = np.ones(5) / 5
sm5 = lambda a_: np.convolve(np.pad(a_, 2, mode='edge'), k5, 'valid')
top, bot, rx = sm5(sm5(top)), sm5(sm5(bot)), sm5(sm5(rx))
hn = tube('headneck', np.stack([0 * yy, yy, (top + bot) / 2], -1), rx, (top - bot) / 2, NR=28)
parts.append(hn)
# 鼻盤：イノシシの平らな鼻先（縁が少し張り出す）
parts.append(ell('nose', (0, -5.06, 2.46), (.32, .2, .26)))        # 鼻先：盤ではなく、皺の寄った鈍い肉の塊（灯の匂いを嗅ぐ）
# 下顎：重く深い（門歯を動かす筋の土台）
parts.append(ell('jaw', (0, -4.35, 2.05), (.54, .82, .3)))
# 力の塊：掘る腕の肩と前腕（モグラやアナグマのように前半身が太い）、深い胸、後ろ脚の腿。頭には眼の上に張り出す眉骨
MUSCLE = ('sac', 'headneck', 'chest')
for sg in (1, -1):
    for nm, c, r in (('shoulder', (.74, -1.9, 2.25), (.46, .8, .9)), ('forearm', (.7, -1.98, .62), (.4, .48, .58)),
                     ('elbow', (.7, -1.82, 1.15), (.36, .5, .38)), ('thigh', (.6, 1.95, 1.85), (.4, .85, .75))):
        parts.append(ell(f'{nm}{sg}', (c[0] * sg, c[1], c[2]), r))
        MUSCLE += (f'{nm}{sg}',)
parts.append(ell('chest', (0, -1.45, 1.62), (.95, 1.05, .62)))
parts.append(ell('brow', (0, -4.38, 3.08), (.6, .3, .16)))           # 額を横切る重い眉骨（目の上に影を落とす）
# 喉の灰袋：首の下から胸へ垂れる
parts.append(ell('sac', (0, -2.75, 1.95), (.78, .9, .62)))
# 尾：付け根は尻の中に埋め、後ろへ低く伸びる。先の手前で少し膨らむ（棍棒）
NS = 28
ts = np.linspace(0, 1, NS)
C_ = tail_curve(ts * .98 + .02)
C_[0] = A(0, 1.55, 2.8)
rad = .46 * (1 - ts) ** 1.2 + .16 + .17 * np.exp(-((ts - .8) / .11) ** 2)
tail = tube('tail', C_, rad * 1.18, rad * (.72 + .08 * ts), NR=18, belly=.3)
# 尾の重み：骨の線に沿って二本の骨に分ける（付け根は背にも少し）
tail.vertex_groups.new(name='Back')
for i in range(1, 8):
    tail.vertex_groups.new(name=f'Tail{i}')
for v in tail.data.vertices:
    q = np.array(v.co) / U
    best = sorted((np.linalg.norm(q - seg(q[None], *BN[f'Tail{i}'])[0][0]), i) for i in range(1, 8))
    (d0, i0), (d1, i1) = best[0], best[1]
    w1 = max(0, 1 - (d1 - d0) / .35) * .5
    tail.vertex_groups[f'Tail{i0}'].add([v.index], 1 - w1, 'REPLACE')
    if w1 > 0:
        tail.vertex_groups[f'Tail{i1}'].add([v.index], w1, 'REPLACE')
    if q[1] < 2.3:
        tail.vertex_groups['Back'].add([v.index], sm(2.3, 1.7, q[1]), 'REPLACE')
# 塊の重み：首と喉の袋は体から写し、前（頭）ほど頭の骨へ移す。鼻盤・顎は頭の骨
for o in parts:
    if o.name in MUSCLE:
        skin.copy(body, o, fallback='Neck1')
        if o.name != 'headneck':
            continue
    hw = {v.index: float(sm(-3.55, -4.0, v.co.y / U)) for v in o.data.vertices}
    for g in o.vertex_groups:
        for v in o.data.vertices:
            try:
                g.add([v.index], g.weight(v.index) * (1 - hw[v.index]), 'REPLACE')
            except RuntimeError:
                pass
    gH = o.vertex_groups.get('Head') or o.vertex_groups.new(name='Head')
    for v in o.data.vertices:
        if hw[v.index] > 0:
            gH.add([v.index], hw[v.index], 'ADD')
parts.append(tail)

# 体の角ばり（元の低い頂点数の平らな面）：粗いうちにならし（大きな面の折れが消える）、細かく割って丸める
nb = len(me.vertices)
Pb = np.zeros(nb * 3)
me.vertices.foreach_get('co', Pb)
Pb = Pb.reshape(-1, 3) / U
Wb = np.zeros((nb, len(body.vertex_groups)), np.float32)
for v in me.vertices:
    for g in v.groups:
        Wb[v.index, g.group] = g.weight
lgw = np.clip(Wb[:, [g.index for g in body.vertex_groups if 'Leg' in g.name or g.name.startswith('FF')]].sum(1), 0, 1)
taubin(me, 6, mask=.8 * (1 - lgw) + .35 * lgw * sm(.6, 1.2, Pb[:, 2]))
G.subdiv(body, 2)
# 重みの元（溶かす前の全部）を残し、ボクセルで一枚に溶かす
for o in parts:
    G.setmat(o, body.data.materials[0])
src = body.copy()
src.data = body.data.copy()
src.name = 'ash_src'
bpy.context.scene.collection.objects.link(src)
src.hide_render = True
bpy.ops.object.select_all(action='DESELECT')
for o in parts:
    o.select_set(True)
body.select_set(True)
bpy.context.view_layer.objects.active = body
bpy.ops.object.join()
src.data = body.data.copy()
VOX = float(os.environ.get('VOX', .03))
rm = body.modifiers.new('vox', 'REMESH')
rm.mode, rm.voxel_size, rm.adaptivity = 'VOXEL', VOX, 0
G.apply_mods(body)
me = body.data
log('溶かす', len(me.vertices), len(me.polygons))


taubin(me, int(os.environ.get('SMOOTH', 8)))
# 塊のつなぎ目（頭と首、首と肩、尾の付け根）は、もっとならして、筋や皮がなめらかに続くように
Q = np.array([v.co for v in me.vertices]) / U
jm = np.maximum.reduce([np.exp(-((Q[:, 1] + 3.35) / .55) ** 2), np.exp(-((Q[:, 1] + 1.5) / .5) ** 2) * sm(2.2, 3.2, Q[:, 2]),
                        np.exp(-((Q[:, 1] - 1.9) / .5) ** 2) * sm(1.8, 2.6, Q[:, 2])])
taubin(me, 30, mask=jm)
for g in list(body.vertex_groups):
    body.vertex_groups.remove(g)
skin.copy(src, body, fallback='Body')


def regroup(o, name, f, take=None):
    """頂点ごとの割合 f を、ほかの骨（take が名なら、その骨だけ）から骨 name へ移す"""
    g = o.vertex_groups.get(name) or o.vertex_groups.new(name=name)
    for v in o.data.vertices:
        if f[v.index] <= 1e-3:
            continue
        moved = 0.0
        for ge in v.groups:
            gn = o.vertex_groups[ge.group].name
            if gn == name or (take and gn not in take):
                continue
            d_ = ge.weight * f[v.index]
            o.vertex_groups[ge.group].add([v.index], ge.weight - d_, 'REPLACE')
            moved += d_
        if moved > 0:
            g.add([v.index], moved, 'ADD')


Q = np.array([v.co for v in me.vertices]) / U
# 下顎：口の線（彫る口の溝と同じ線）より下で、口の角より前。頭の骨の重みだけを移す
zl_ = 2.1 + .14 * sm(-5.05, -4.15, Q[:, 1])
regroup(body, 'Jaw', sm(zl_ + .05, zl_ - .07, Q[:, 2]) * sm(-3.75, -4.1, Q[:, 1]), take=('Head', 'Neck3'))
# 灰袋：楕円の内側の下半分
rr = np.linalg.norm((Q - A(0, -2.75, 1.95)) / A(.78, .9, .62), axis=1)
regroup(body, 'Sac', sm(1.08, .8, rr) * sm(2.45, 2.0, Q[:, 2]))
log('重み', len(body.vertex_groups))
# UV は、細部を彫る前のなめらかな形で開く（殻の板の段差で、細かな島に割れないように）。面を減らしても UV は残る
X.unwrap(body, 'smart', 78)
log('UV（体）')


if STAGE == 'shape' and RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.name not in ('floor', 'ash_src'):
            G.setmat(o, G.mat('clay', lin(0x8a8078), .7))
    body.parent = arm
    md = body.modifiers.new('arm', 'ARMATURE')
    md.object = arm
    pose(os.environ.get('POSE', 'Idle'), int(os.environ.get('FR', 0)))
    fs = [orbit(os.path.join(RENDER, f'shape_{a:03d}.png'), a, 13, 3.0, (0, .6, 1.3)) for a in (30, 90, 160, 270)]
    fs.append(orbit(os.path.join(RENDER, 'shape_head.png'), 40, 4.5, 2.4, (0, -3.4, 1.6)))
    fs.append(orbit(os.path.join(RENDER, 'shape_top.png'), 90, 3, 11, (0, .5, 1.0), 40))
    studio.sheet(fs, 3, os.path.join(RENDER, 'shape.png'))
    log('絵（大きな形）')
    sys.exit(0)


# ---------- 細部：皮の皺・背の灰の殻・鼻盤の鼻孔 ----------
from scipy.spatial import cKDTree
me = body.data
nv = len(me.vertices)


def vecs(me_):
    Q_ = np.zeros(len(me_.vertices) * 3)
    me_.vertices.foreach_get('co', Q_)
    N_ = np.zeros(len(me_.vertices) * 3)
    me_.vertex_normals.foreach_get('vector', N_)
    return Q_.reshape(-1, 3) / U, N_.reshape(-1, 3)


Q, NRM = vecs(me)
VG = [g.name for g in body.vertex_groups]
Wt = np.zeros((nv, len(VG)), np.float32)
for v in me.vertices:
    for g in v.groups:
        Wt[v.index, g.group] = g.weight
n = nv
x, y, z = Q[:, 0], Q[:, 1], Q[:, 2]
legm = np.clip(gw(*[g for g in VG if 'Leg' in g or g.startswith('FF')]), 0, 1)
headm = np.clip(gw('Head'), 0, 1)
tailm = np.clip(gw(*[f'Tail{i}' for i in range(1, 8)]), 0, 1)
up = sm(.1, .55, NRM[:, 2])
D = np.zeros(nv)
nz = lambda f, s, k=1.0: X.vnoise(Q * k, f, s).astype(np.float64)
# 首の深い皺：首をぐるりと回る太い折れ（背の殻の下では浅い）。位置は少し波打つ
neck = np.exp(-((y + 3.0) / .6) ** 2) * (1 - legm) * (1 - up) * sm(.25, .6, nz(1.1, 11))
yw = y + .16 * (nz(.9, 1) - .5) + .1 * x * x
for yk in (-2.55, -2.95, -3.3, -3.6):
    D -= .06 * np.exp(-((yw - yk) / .06) ** 2) * neck
    D += .025 * np.exp(-((yw - yk - .13) / .09) ** 2) * neck
# 脚の付け根と肘・膝の皺（横向きの折れ）
brk = sm(.3, .65, nz(1.6, 12))
for zk, a_ in ((1.75, .04), (1.0, .03)):
    zw = z + .12 * (nz(1.3, 2) - .5) + .15 * (y > 0) * 0
    D -= a_ * np.exp(-((zw - zk) / .05) ** 2) * legm * brk
# 鼻すじの横皺（イノシシの鼻）
snout = headm * sm(-4.3, -4.6, y) * sm(-5.15, -5.0, y) * up
for yk in np.arange(-4.55, -5.1, -.11):
    D -= .03 * np.exp(-((y - yk + .04 * (nz(2, 3) - .5)) / .03) ** 2) * snout
# 鼻盤の鼻孔（二つの深い穴）
for sg in (1, -1):                         # 斜めに裂けた鼻孔
    q_ = Q - A(.14 * sg, -5.12, 2.74)       # 鼻孔は鼻先の上に（灰に潜っても息ができる。前を向いた二つの穴は豚に見える）
    d_ = np.sqrt((q_[:, 0] / .05) ** 2 + (q_[:, 1] / .14) ** 2 + (q_[:, 2] / .1) ** 2)
    D -= .1 * np.exp(-d_ ** 2)
# 深い眼窩（眉骨の下の暗い穴に、小さな濁った目が沈む）と、めくれた口の線（顎の筋で唇が引かれ、歯茎がのぞく）
for sg in (1, -1):
    d_ = np.sqrt((y + 4.3) ** 2 + ((z - 2.98) / .8) ** 2)
    D -= .16 * np.exp(-(d_ / .2) ** 2) * (np.sign(x) == sg) * (np.abs(x) > .3) * headm
zl = 2.1 + .14 * sm(-5.05, -4.15, y)
mouth = headm * sm(-4.05, -4.3, y) * sm(.18, .32, np.abs(x)) * sm(-5.2, -5.05, y)
D -= .11 * np.exp(-((z - zl) / .045) ** 2) * mouth
D += .035 * np.exp(-((z - zl - .1) / .05) ** 2) * mouth            # めくれ上がった上唇
# 背の灰の殻：首の付け根から尻まで、背の上側に、割れた板が重なってこびりつく（細胞ノイズ）
crust = up * (1 - legm) * (1 - tailm) * sm(2.4, 1.6, y) * np.maximum((1 - headm) * sm(-3.2, -2.5, y),
                                                                     headm * sm(-5.0, -4.6, y) * sm(.4, .7, NRM[:, 2]))   # 頭の上も殻で鎧う
crust *= sm(.35, .6, nz(.7, 4) * .6 + .4 * up + .1)
rng = np.random.default_rng(7)
cand = np.nonzero(crust > .05)[0]
seeds = Q[rng.choice(cand, min(len(cand), 420), replace=False)]
dd, ii = cKDTree(seeds).query(Q, k=2)
crack = sm(0, .07, dd[:, 1] - dd[:, 0])                     # 割れ目で 0
tilt = rng.normal(size=(len(seeds), 3)) * A(.5, 1, .2) + A(0, .6, 0)   # 板は少し後ろが浮く（鱗のように重なる）
shingle = np.einsum('ij,ij->i', Q - seeds[ii[:, 0]], tilt[ii[:, 0]])
plate = crust * (.085 * crack + .045 * np.clip(shingle, -.6, .9)) + crust * .025 * nz(6, 5)
D += plate
# 全身の細かなむら
D += .012 * (nz(9, 6) - .5) + .02 * (nz(3, 8) - .5)
Q += NRM * D[:, None]
me.vertices.foreach_set('co', (Q * U).ravel())
me.update()
# 印を頂点の色に残す（質感を描くとき使う）：R 殻、G 殻の割れ目、B 皺の谷、A 鼻盤
ca = me.color_attributes.new('mk', 'FLOAT_COLOR', 'POINT')
fold = np.clip(-np.minimum(D - plate, 0) / .05, 0, 1)
discm = headm * sm(-5.08, -5.2, y)
ca.data.foreach_set('color', np.c_[np.clip(crust * sm(.01, .03, plate), 0, 1), crust * (1 - crack), fold, discm].astype(np.float32).ravel())
log('細部', nv)

# ---------- 持ち物：門歯・目・爪・剛毛・尾の鱗・刺さった武器 ----------
dg = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(body, dg)
PROPS = []


def hit(o_, d_):
    """外から当てて、皮の上の点と法線（元の単位）"""
    r = bvh.ray_cast(Vector(np.asarray(o_) * U), Vector(np.asarray(d_)))
    return (np.array(r[0]) / U, np.array(r[1])) if r[0] is not None else (None, None)


def bez(p0, p1, p2, n_):
    t = np.linspace(0, 1, n_)[:, None]
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2


def oriented_ell(b_, c, r, R_, seg=10):
    """b_ に、向き R_（列：横・前・上）の楕円の塊を足す"""
    tmp = bmesh.new()
    su = tmp.loops.layers.uv.new(X.UV)
    bmesh.ops.create_uvsphere(tmp, u_segments=seg, v_segments=max(seg // 2, 3), radius=1, calc_uvs=True)
    du = b_.loops.layers.uv.get(X.UV) or b_.loops.layers.uv.new(X.UV)
    vm = {}
    for v in tmp.verts:
        vm[v] = b_.verts.new(Vector((R_ @ (A(*v.co) * r) + c) * U))
    for f in tmp.faces:
        nf = b_.faces.new([vm[v] for v in f.verts])
        for l0, l1 in zip(f.loops, nf.loops):
            l1[du].uv = l0[su].uv
    tmp.free()


def addprop(o, mat, how):
    G.setmat(o, G.mat(mat, lin(0x8a8078), .7))
    if isinstance(how, str):
        skin.rigid(o, how)
    else:
        skin.copy(body, o, fallback='Body')
    PROPS.append(o)


def merge(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


# 門歯（上下二本ずつ）：唇の外へ突き出た、のみの刃のような歯。上は短く下へ曲がり、下は長く前へ反り上がる
teeth, ROOTS = [], []
for sg in (1, -1):
    for nm, p0, p1, p2, w0, d0 in (('up', (.1, -4.92, 2.18), (.11, -5.12, 1.8), (.11, -5.06, 1.3), .09, .075),):
        C = bez(A(p0[0] * sg, *p0[1:]), A(p1[0] * sg, *p1[1:]), A(p2[0] * sg, *p2[1:]), 14)
        if sg < 0:                              # 右の歯は先が欠けて短い（掘り続けた歯は左右で減り方が違う）
            C = C[:11]
        ROOTS.append(C[4] * U)
        t = np.linspace(0, 1, len(C))
        wdt = w0 * (1 - .12 * t) * (.7 + .3 * sm(0, .15, t))   # 幅の広い、のみの刃
        dep = d0 * (1 - sm(.78, 1.0, t) * .85)                # 先は薄い刃（のみ）
        teeth.append(tube(f'tooth_{nm}{sg}', C, wdt, dep, NR=10))
tth = merge(teeth, 'teeth')
addprop(tth, 'ash_tooth', 'Tusk')
# 目：小さく白く濁る（灰の中の暮らしで退化した）
eb_ = bmesh.new()
EYES = []
for sg in (1, -1):
    p_, n_ = hit((3 * sg, -4.25, 3.0), (-sg, 0, 0))
    c = p_ - n_ * .02
    EYES.append(c)
    oriented_ell(eb_, p_ - n_ * .035, A(.08, .08, .08), np.eye(3), 12)
eyes = mkobj('eyes', eb_)
addprop(eyes, 'ash_eye', 'Head')
# 爪：前足は五本の長く曲がった掘る爪（モグラ）、後ろ足は四本の短い爪
claws = []
lo_ = Q[:, 2] < .45
for front in (True, False):
    for sg in (1, -1):
        sel = lo_ & (np.sign(Q[:, 0]) == sg) & ((Q[:, 1] < 0) == front)
        Fq = Q[sel]
        c = Fq.mean(0)
        ymin = Fq[:, 1].min()
        w = np.percentile(np.abs(Fq[:, 0] - c[0]), 90)
        k_ = 5 if front else 4
        for i in range(k_):
            u = (i - (k_ - 1) / 2) / ((k_ - 1) / 2)
            L = (.85 if front else .4) * (1 - .25 * abs(u))
            b0 = A(c[0] + u * w * .8, ymin + .16 + .12 * u * u, .3 if front else .22)
            tip = b0 + A(u * .16 * sg * 0 + u * .14, -L, -.24 if front else -.2)
            mid = (b0 + tip) / 2 + A(0, -.05, .16)
            C = bez(b0, mid, tip, 10)
            t = np.linspace(0, 1, 10)
            r = (.1 if front else .07) * (1 - t) ** .8 + .006
            claws.append(tube(f'claw{len(claws)}', C, r * .85, r * 1.1, NR=8))
cl = merge(claws, 'claws')
addprop(cl, 'ash_claw', None)
# 剛毛：背筋にだけ残る、灰で固まった硬い毛の房（首から肩のこぶへ）。後ろへ寝る
br = []
for i, yy_ in enumerate(np.linspace(-3.45, -.2, 48)):
    for j in range(4):
        xo = (j - 1.5) * .17 + np.sign(j - 1.5) * .08 + rng.normal() * .03
        p_, n_ = hit((xo, yy_ + rng.normal() * .03, 7), (0, 0, -1))
        if p_ is None:
            continue
        L = (.4 + .5 * math.sin(math.pi * (i / 47) ** .8)) * rng.uniform(.6, 1.2) * (1 - .25 * abs(j - 1.5) / 1.5)
        d_ = np.array([xo * .6, .75, .55 + .1 * rng.normal()])
        d_ /= np.linalg.norm(d_)
        C = np.stack([p_ - n_ * .04, p_ + d_ * L * .5, p_ + d_ * L + A(0, .06, -.04)])
        br.append(tube(f'br{i}_{j}', C, A(.045, .03, .004), A(.03, .02, .003), NR=5))
bri = merge(br, 'bristle')
addprop(bri, 'ash_bristle', None)
# 尾の鱗：センザンコウのように、後ろへ向いて重なる板。根元ほど大きい
sb = bmesh.new()
for i, s_ in enumerate(np.linspace(.12, .96, 12)):
    c0 = tail_curve(s_ * .98 + .02)
    c1 = tail_curve(min(s_ + .02, 1) * .98 + .02)
    tg = (c1 - c0) / np.linalg.norm(c1 - c0)
    sd, u2 = frame(tg)
    rr = .46 * (1 - s_) ** 1.2 + .16 + .17 * np.exp(-((s_ - .8) / .11) ** 2)
    nk_ = int(np.clip(round(rr * 13), 5, 9))
    for k in range(nk_):
        a = math.radians(-110 + 220 * (k + .5 * (i % 2)) / nk_) + math.pi / 2
        dirn = sd * math.cos(a) + u2 * math.sin(a)
        p_, n_ = hit(c0 + dirn * (rr * 1.18 + .5), -dirn)
        if p_ is None or np.linalg.norm(p_ - c0) > rr * 1.5 or n_ @ dirn < .3:
            continue
        sz = np.clip(rr / .5, .5, 1.05)
        fw = tg - n_ * (tg @ n_)
        fw /= np.linalg.norm(fw)
        sx = np.cross(fw, n_)
        R_ = np.stack([sx, fw, n_], 1)
        pitch = math.radians(14)
        R_ = R_ @ np.array([[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)], [0, math.sin(pitch), math.cos(pitch)]])
        oriented_ell(sb, p_ + n_ * .03 + fw * .06 * sz, A(.2, .24, .045) * sz, R_, 8)
scl = mkobj('scales', sb)
addprop(scl, 'ash_scale', None)
# イノシシの牙（下の犬歯）：口の端から外へ張り出し、上へ反り返る。門歯と同じ骨（壊れると一緒に折れる）
tk_, TROOTS = [], []
for sg in (1, -1):
    C = bez(A(.36 * sg, -4.72, 2.12), A(.86 * sg, -5.12, 2.2), A(.8 * sg, -4.92, 2.95), 16)
    t = np.linspace(0, 1, 16)
    r = .115 * (1 - t) ** .75 + .008
    tk_.append(tube(f'tusk{sg}', C, r, r * .85, NR=10))
    TROOTS.append(C[3] * U)
tsk = merge(tk_, 'tusks')
addprop(tsk, 'ash_tusk', 'Tusk')
# 背の灰の棘：背筋に沿って、固まった灰が割れて逆立った板。肩のこぶで最も高い（輪郭の目印）
spk = []


def spike(name, p_, n_, H, lean, w):
    d_ = n_ * math.cos(lean) + A(0, 1, 0) * math.sin(lean)
    d_ = d_ / np.linalg.norm(d_)
    C = np.stack([p_ - n_ * .15 + d_ * t_ * H for t_ in np.linspace(0, 1, 6)])
    C[1:-1] += rng.normal(size=(4, 3)) * .03
    rr = w * (1 - np.linspace(0, 1, 6)) ** .9 + .004
    return tube(name, C, rr * rng.uniform(.8, 1.2), rr * rng.uniform(.35, .55), NR=5)


for i, yy_ in enumerate(np.linspace(-4.55, 1.7, 27)):
    H = (.3 + .85 * np.exp(-((yy_ + 1.55) / 1.15) ** 2)) * (.45 + .55 * sm(-4.4, -3.3, yy_)) + .06 * rng.normal()
    p_, n_ = hit((0, yy_, 8), (0, 0, -1))
    if p_ is not None:
        spk.append(spike(f'sp{i}', p_, n_, H, math.radians(38), .1 + .1 * H))
    for sg in (1, -1):
        if i % 2 or yy_ < -3.2:
            continue
        p_, n_ = hit((.38 * sg, yy_ + .1, 8), (0, 0, -1))
        if p_ is not None:
            spk.append(spike(f'sp{i}_{sg}', p_, n_ * A(1.6, 1, 1) / np.linalg.norm(n_ * A(1.6, 1, 1)), H * .5, math.radians(30), .08 + .06 * H))
# 尾の先の棍棒にも棘（センザンコウの鱗が尖って伸びたもの）
for j, s_ in enumerate((.74, .82, .9)):
    c0 = tail_curve(s_ * .98 + .02)
    tg = tail_curve(min(s_ + .02, 1) * .98 + .02) - c0
    sd, u2 = frame(tg / np.linalg.norm(tg))
    for k in range(5):
        a = math.radians(-100 + 50 * k + 25 * (j % 2)) + math.pi / 2
        dirn = sd * math.cos(a) + u2 * math.sin(a)
        p_, n_ = hit(c0 + dirn * 1.2, -dirn)
        if p_ is not None and np.linalg.norm(p_ - c0) < .8:
            spk.append(spike(f'ts{j}_{k}', p_, n_, .38 - .06 * j, math.radians(35), .09))
spikes = merge(spk, 'spikes')
addprop(spikes, 'ash_spike', None)
# 先に挑んだ者たちの跡：背に折れた剣が二本、左肩に槍の穂先
wb, wd = bmesh.new(), bmesh.new()


def box(b_, c, r, R_):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=2)
    vm = {v: b_.verts.new(Vector((R_ @ (A(*v.co) * r) + c) * U)) for v in tmp.verts}
    for f in tmp.faces:
        b_.faces.new([vm[v] for v in f.verts])
    tmp.free()


def basis(dirn, side_hint):
    dirn = dirn / np.linalg.norm(dirn)
    sx = side_hint - dirn * (side_hint @ dirn)
    sx /= np.linalg.norm(sx)
    return np.stack([sx, np.cross(dirn, sx), dirn], 1)


for (px, py), dirn, blen, hilt in (((.5, -1.25), A(.25, -.3, 1), .85, True), ((-.55, .45), A(-.35, .45, 1), .55, False)):
    p_, n_ = hit((px, py, 7), (0, 0, -1))
    R_ = basis(dirn, A(1, 0, 0))
    base = p_ - R_[:, 2] * .25                                # 刃の根元は体の中
    box(wb, base + R_[:, 2] * blen / 2, A(.065, .012, blen / 2), R_)
    if hilt:
        top = base + R_[:, 2] * blen
        box(wb, top, A(.22, .03, .03), R_)                    # 鍔
        box(wd, top + R_[:, 2] * .2, A(.035, .035, .17), R_)  # 握り
        box(wb, top + R_[:, 2] * .39, A(.05, .05, .04), R_)   # 柄頭
p_, n_ = hit((3, -1.95, 2.75), (-1, 0, 0))
dirn = n_ + A(0, .15, .35)
R_ = basis(dirn, A(0, 1, 0))
C = np.stack([p_ - R_[:, 2] * .3 + R_[:, 2] * t_ for t_ in np.linspace(0, .7, 8)])
pw = np.array([.01, .1, .14, .12, .08, .055, .05, .05])
wb_sp = tube('spear', C[::-1], pw, pw * .22, NR=6)
shaft = tube('shaft', np.stack([C[-1], C[-1] + R_[:, 2] * .55]), A(.045, .04), A(.045, .04), NR=8)
for b_, nm in ((wb, 'iron'), (wd, 'wood')):
    o = mkobj(f'weap_{nm}', b_)
    if nm == 'iron':
        o = merge([o, wb_sp], 'weap_iron')
    else:
        o = merge([o, shaft], 'weap_wood')
    addprop(o, f'ash_{nm}', None)
log('持ち物', [o.name for o in PROPS])

if STAGE == 'geo' and RENDER:
    os.makedirs(RENDER, exist_ok=True)
    cols = {'ash_tusk': 0xc8b890, 'ash_spike': 0x9a948a, 'ash_tooth': 0xc88a3a, 'ash_eye': 0xd8d4c8, 'ash_claw': 0x3a3430, 'ash_bristle': 0x5a5550,
            'ash_scale': 0x6a6058, 'ash_iron': 0x5a5a60, 'ash_wood': 0x5a4030}
    G.setmat(body, G.mat('clay', lin(0x8a8078), .7))
    for o in PROPS:
        G.setmat(o, G.mat(o.data.materials[0].name if o.data.materials else 'x', lin(cols.get(o.data.materials[0].name, 0x8a8078)), .6))
    for o in [body] + PROPS:
        o.parent = arm
        md = o.modifiers.new('arm', 'ARMATURE')
        md.object = arm
    pose(os.environ.get('POSE', 'Idle'), int(os.environ.get('FR', 0)))
    turntable('geo')
    log('絵（細部）')
    sys.exit(0)


# ---------- 面を減らす（彫った形は残る）----------
for p in me.polygons:
    p.use_smooth = True
ntri = sum(len(p.vertices) - 2 for p in me.polygons)
G.decimate(body, TRIS / ntri)
me = body.data
G.setmat(body, G.mat('ash_skin', lin(0x8a8078), .8))
log('面を減らす', sum(len(p.vertices) - 2 for p in me.polygons), {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in PROPS})

# ---------- 質感：体と持ち物を一枚の絵に ----------
import tempfile
import ashbeast_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
pose(None)                      # 焼くのは元の形で
for o in PROPS:
    o.data.color_attributes.new('mk', 'FLOAT_COLOR', 'POINT')
DENS = {'ashbeast': 1.0, 'teeth': 1.6, 'eyes': 1.5, 'claws': 1.4, 'bristle': 1.0, 'scales': 1.4, 'weap_iron': 1.2, 'weap_wood': 1.0,
        'tusks': 1.5, 'spikes': .9}
BAKE = [body] + PROPS
SHARED = ('teeth', 'eyes', 'claws', 'bristle', 'scales', 'tusks')      # 同じ形が並ぶ小物：一つ分の絵を皆で使う
for o in BAKE:
    X.unwrap(o, 'keep' if (o is body or o.name in SHARED) else 'smart')
    X.set_density(o, DENS[o.name])
    X.offset_uv(o, 40 * BAKE.index(o))      # 物ごとに離して置く（重なりをまとめるのは、同じ物の中だけ）
names_before = [o.name for o in BAKE]
hb = X.join(BAKE, 'ashbeast')
X.pack(hb, merge=True)
log('UV')
BC = os.environ.get('BAKECACHE')        # 絵を描き直すだけのときは、焼いたものを使い回す（UV が同じ＝形を変えていないときだけ）
if BC and os.path.exists(BC):
    R = dict(np.load(BC))
else:
    R = X.bake_maps(hb, TEX, ao_size=TEX // 2, ao_dist=.5, rest='mk')
    if BC:
        np.savez(BC, **{k: v for k, v in R.items() if isinstance(v, np.ndarray)})
R['cov'] = R['M'] >= 0
names = [s_.material.name if s_.material else '' for s_ in hb.material_slots]
SAC = (A(0, -2.75, 1.95) * U, A(.78, .9, .62) * U)
TAILG = (tail_curve(.8) * U, .55 * U)
col_, hgt, rough, metal, glow = ashbeast_paint.paint(R, names, tex=fetch_tex.fetch(), eyes=[e * U for e in EYES], sac=SAC,
                                                     roots=ROOTS, tail=TAILG, U=U, tusk_roots=TROOTS)
log('描く', names)
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='ashbeast_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 5e-3 * 2048 / TEX
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
f_orm = X.save(down(np.stack([np.ones_like(rough), rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
f_glw = X.save(down(glow, 2), os.path.join(TD, 'glow.png'), srgb_=False)
for i in range(len(hb.material_slots) - 1, 0, -1):
    hb.active_material_index = i
    bpy.context.view_layer.objects.active = hb
    bpy.ops.object.material_slot_remove()
for p in hb.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('ashbeast')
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
nm_ = nt.nodes.new('ShaderNodeNormalMap')
nt.links.new(tn.outputs['Color'], nm_.inputs['Color'])
nt.links.new(nm_.outputs['Normal'], bs.inputs['Normal'])
# 光る部位の印（R 喉の袋・G 門歯の根・B 尾の先）。ゲームでは三つを別々に灯す。確かめの絵では火の色にして全部灯す
tg = timg(f_glw, 'Non-Color')
GLOW_PREVIEW = nt.nodes.new('ShaderNodeMix')
GLOW_PREVIEW.data_type = 'RGBA'
sg_ = nt.nodes.new('ShaderNodeSeparateColor')
nt.links.new(tg.outputs['Color'], sg_.inputs[0])
add1 = nt.nodes.new('ShaderNodeMath')
add1.operation = 'ADD'
nt.links.new(sg_.outputs[0], add1.inputs[0])
nt.links.new(sg_.outputs[1], add1.inputs[1])
add2 = nt.nodes.new('ShaderNodeMath')
add2.operation = 'ADD'
nt.links.new(add1.outputs[0], add2.inputs[0])
nt.links.new(sg_.outputs[2], add2.inputs[1])
fire = nt.nodes.new('ShaderNodeMix')
fire.data_type = 'RGBA'
fire.blend_type = 'MULTIPLY'
fire.inputs['Factor'].default_value = 1
fire.inputs[6].default_value = (1, 1, 1, 1)
nt.links.new(add2.outputs[0], fire.inputs[6])
fire.inputs[7].default_value = (1.0, .32, .06, 1)
nt.links.new(fire.outputs[2], bs.inputs['Emission Color'])
bs.inputs['Emission Strength'].default_value = float(os.environ.get('GLOW', 4))
hb.material_slots[0].material = m
hb.data.color_attributes.remove(hb.data.color_attributes['mk'])
body = hb
log('素材')

if STAGE == 'tex' and RENDER:
    os.makedirs(RENDER, exist_ok=True)
    body.parent = arm
    md = body.modifiers.new('arm', 'ARMATURE')
    md.object = arm
    pose(os.environ.get('POSE', 'Idle'), int(os.environ.get('FR', 0)))
    if os.environ.get('ANIMS'):                 # 動きの中の形（重みの確かめ）："Gallop:5,Attack_Headbutt:12"
        fs = []
        for it in os.environ['ANIMS'].split(','):
            an, fr = it.split(':')
            pose(an, int(fr))
            fs.append(orbit(os.path.join(RENDER, f'anim_{an}_{fr}.png'), 70, 13, 3.0, (0, .6, 1.3)))
        studio.sheet(fs, 3, os.path.join(RENDER, 'anims.png'))
        sys.exit(0)
    if os.environ.get('HEADS'):                 # 頭だけを、横・斜め・正面から
        fs = [orbit(os.path.join(RENDER, f'head_{a:03d}.png'), a, 3.4, 2.0, (0, -3.6, 1.5)) for a in (0, 40, 90, 140)]
        studio.sheet(fs, 2, os.path.join(RENDER, 'heads.png'))
        sys.exit(0)
    turntable('tex')
    log('絵（質感）')
    sys.exit(0)

# ---------- 骨に結び、動きを作って書き出す ----------
skin.finish(hb)
skin.bind([hb], arm)
# 書き出す素材：光る印（R 喉の袋・G 門歯の根・B 尾の先）は glTF の「自ら光る絵」に直接入れる。色と強さはゲームが部位ごとに付ける
for lk in list(bs.inputs['Emission Color'].links):
    nt.links.remove(lk)
nt.links.new(tg.outputs['Color'], bs.inputs['Emission Color'])
bs.inputs['Emission Strength'].default_value = 1.0
if os.environ.get('SAVE'):                       # 動きだけ作り直すときの保存（ashbeast_anim.py が開く）
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])
import ashbeast_anim
ashbeast_anim.run(arm, hb, OUT, RENDER, log)
