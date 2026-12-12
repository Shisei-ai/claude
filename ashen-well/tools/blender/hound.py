"""屍犬（しけん）：井戸に落ちた番犬の、灰に呑まれたなれの果てを組み立てる。
元の形・骨・動きは Quaternius の狼（CC0。fetch_animal.py が取ってくる）。形を細かく割ってから彫り直し、
首輪と歯と残り火を足し、質感を描いて GLB にする。骨と動き（12 種）は狼のまま使う。

使い方：python hound.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（CLAY=1 で形の絵を撮る）。STAGE=tex 質感まで。既定は書き出しまで

形の考え方（DESIGN-enemies.md「屍犬」）
- 体：餓えて死んだ犬。胸は深いまま腹は巻き上がり、肋骨が一本ずつ浮く。背骨の棘と腰骨・坐骨が尖り、
      脇腹と背の筋肉は落ちてくぼむ。脚は骨と腱だけで、肘と飛節がこぶになる。尾は毛の抜けた縄のよう
- 頭：目は落ちくぼんだ穴で、奥に白濁した目と残り火。唇がめくれ上がって、黄ばんだ歯と歯茎がむき出し。
      耳は右が先から千切れ、左は縁が裂けている
- 毛：首まわりと背筋と腿にだけ、灰で固まった房が残る。肋のあたりは毛が抜けて皮が見える
- 首輪：錆びた鉄の首輪に棘。喉の環から、千切れた鎖が三つ垂れる
- 光：目の奥と口の奥、それに左の脇腹の裂け目から、残り火が透ける
寸法はメートル。彫るときだけ狼の元の単位（肩の高さ 1.85）で考え、U 倍してメートルに直す"""
import sys, os, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
import fetch_animal, garment as G, skin
import texture as X
from rig import reset, lin

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else None)
RENDER = (sys.argv[sys.argv.index('--') + 2] if '--' in sys.argv and len(sys.argv) > sys.argv.index('--') + 2 else
          (sys.argv[2] if '--' not in sys.argv and len(sys.argv) > 2 else None))
STAGE = os.environ.get('STAGE', 'all')
SUBD = int(os.environ.get('SUBD', 3))
TRIS = int(os.environ.get('TRIS', 19000))     # 体の三角の数（持ち物は別）
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


U = .8 / 1.85          # 元の単位 → メートル（肩の高さを 0.8m に）
sm = lambda e0, e1, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, np.float64) - e0) / (e1 - e0), 0, 1))
A = lambda *v: np.array(v, np.float64)

# ---------- 読み込み：狼を 0.8m の犬の大きさに（骨・形・動きの位置ごと縮める）----------
reset()
bpy.ops.import_scene.gltf(filepath=fetch_animal.fetch('Wolf'))
for o in list(bpy.data.objects):
    if o.type == 'MESH' and o.name != 'Wolf':
        bpy.data.objects.remove(o)
arm = bpy.data.objects['AnimalArmature']
body = bpy.data.objects['Wolf']
arm.name, body.name = 'hound_rig', 'hound'
body.modifiers.clear()
arm.scale = (U, U, U)
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
body.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
def fcurves(act):
    """動きの曲線（新しい Blender は層・帯・袋の中にある）"""
    if hasattr(act, 'fcurves'):
        return list(act.fcurves)
    return [fc for ly in act.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]


for act in bpy.data.actions:          # 骨の「動く量」も同じ倍率に
    for fc in fcurves(act):
        if fc.data_path.endswith('location'):
            for kp in fc.keyframe_points:
                kp.co[1] *= U
                kp.handle_left[1] *= U
                kp.handle_right[1] *= U
BN = {b.name: (np.array(b.head_local) / U, np.array(b.tail_local) / U) for b in arm.data.bones}   # 元の単位
log('読み込み', len(body.data.vertices), [a.name for a in bpy.data.actions])

# ---------- 下ごしらえ：割れた頂点をつなぐ。目の面は外して、あとで眼球を入れる ----------
me = body.data
MN = {m.name: i for i, m in enumerate(me.materials)}
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
eyef = [f for f in bm.faces if f.material_index == MN['Eyes_Black']]
EYE = {}
for s, sg in (('L', 1), ('R', -1)):
    vs = {v for f in eyef for v in f.verts if v.co.x * sg > 0}
    c = sum((v.co for v in vs), Vector()) / len(vs)
    EYE[s] = (np.array(c) / U, max((v.co - c).length for v in vs) / U)
bmesh.ops.delete(bm, geom=eyef, context='FACES_ONLY')
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bm.to_mesh(me)
bm.free()
# 素材：毛（暗）・毛（明るい腹と胸）・鼻。名前を付け直す
for m, nm in zip(list(me.materials), ['hide', 'nose', 'hide2', 'eyeX']):
    m.name = nm
log('目の位置', {k: (v[0].round(3), round(v[1], 3)) for k, v in EYE.items()})

G.subdiv(body, SUBD)
me = body.data
n = len(me.vertices)
log('細分', n, len(me.polygons))
P = np.zeros(n * 3)
me.vertices.foreach_get('co', P)
P = P.reshape(-1, 3) / U
NRM = np.zeros(n * 3)
me.vertices.foreach_get('normal', NRM)
NRM = NRM.reshape(-1, 3)
VG = [g.name for g in body.vertex_groups]
Wt = np.zeros((n, len(VG)), np.float32)
for v in me.vertices:
    for g in v.groups:
        Wt[v.index, g.group] = g.weight


def gw(*bones):
    ix = [VG.index(b) for b in bones if b in VG]
    return Wt[:, ix].sum(1) if ix else np.zeros(n, np.float32)


x, y, z = P[:, 0], P[:, 1], P[:, 2]
nx, ny, nz = NRM[:, 0], NRM[:, 1], NRM[:, 2]
D = np.zeros((n, 3))          # 動かす量（元の単位）


def seg(Pp, a, b):
    ab = b - a
    t = np.clip(((Pp - a) @ ab) / (ab @ ab), 0, 1)
    return a + t[:, None] * ab, t


BONE = np.zeros(n)            # 骨の浮いたところの印（質感で白っぽく描く）


def bump(c, r, amp, mask=1.0):
    """c を中心とする半径 r のこぶ（amp<0 でくぼみ）。面の向きへ"""
    d2 = ((P - c) ** 2).sum(1) / (r * r)
    D[:] += NRM * (amp * np.exp(-d2) * mask)[:, None]
    if amp > 0:
        BONE[:] += np.exp(-d2) * mask


def ridge(a, b, r, amp, mask=1.0):
    q, _ = seg(P, a, b)
    d2 = ((P - q) ** 2).sum(1) / (r * r)
    D[:] += NRM * (amp * np.exp(-d2) * mask)[:, None]
    if amp > 0:
        BONE[:] += np.exp(-d2) * mask


def nz3(Q, f, seed):
    return X.fbm(Q.astype(np.float32), f, 3, seed).astype(np.float64)


# 背骨の線（骨の通り道）。体の芯の高さ
YB = A(-1.14, -.85, -.26, .13, .64, .81)
ZB = A(1.867, 1.824, 1.862, 1.883, 1.984, 1.868)
zax = np.interp(y, YB, ZB)
w_tor = np.clip(gw('Body', 'Back', 'Torso', 'Torso2', 'Torso3'), 0, 1)

# 1) 腹を巻き上げ、胴を細く：胸は深いまま、胸の後ろから腰の手前へ急に浅く
low = z < zax
kd = 1 - .4 * sm(-.5, -.15, y) * (1 - sm(.4, .7, y))          # 深さの倍率
kx = 1 - .1 * sm(-1.25, -.9, y) - .17 * sm(-.5, -.1, y) * (1 - sm(.35, .7, y)) + .06 * sm(.35, .7, y)
wt2 = w_tor ** 1.5
D[:, 2] += np.where(low, (zax - z) * (1 - kd), 0) * wt2
D[:, 0] += x * (kx - 1) * wt2
# 胸を深く：肋の籠の下へ竜骨のように張り出す（細い腰との落差で、痩せた猟犬の輪郭に）
keel = sm(-1.2, -1.0, y) * (1 - sm(-.55, -.25, y)) * sm(.22, .5, zax - z) * w_tor
D[:, 2] -= .1 * keel
D[:, 0] -= x * .14 * keel

# 2) 手足：骨の線へ寄せて細く。関節（肘・膝・飛節）と足先は細くしない
LEG = {'FrontUpperLeg': .32, 'FrontLowerLeg': .38, 'BackLeg': .22, 'BackUpperLeg': .3, 'BackLowerLeg': .36}
for s in ('L', 'R'):
    for bn, K in LEG.items():
        k = f'{bn}.{s}'
        w = gw(k)
        if not w.any():
            continue
        a, b = BN[k]
        q, t = seg(P, a, b)
        mid = sm(0, .22, t) * sm(1, .78, t)
        f = K * (.2 + .8 * mid) * w * sm(.12, .3, z)
        D[:] += (q - P) * f[:, None]
# 足先を小さく：太い手袋のように見えないよう、足首から下を足の芯へ寄せる
for s in ('L', 'R'):
    for k in ('FrontLowerLeg', 'BackLowerLeg'):
        w = gw(f'{k}.{s}') * sm(.32, .14, z)
        sel = w > .5
        if not sel.any():
            continue
        c_ = P[sel & (z < .15)].mean(0)
        D[:, 0] += (c_[0] - x) * .24 * w
        D[:, 1] += (c_[1] - y) * .2 * w
        D[:, 2] -= z * .1 * w
# 首を細く（あとで房毛が戻る）、尾を縄のように
for k, K in (('Neck1', .14), ('Neck2', .16), ('Neck3', .1)):
    a, b = BN[k]
    q, t = seg(P, a, b)
    D[:] += (q - P) * (K * gw(k))[:, None]
for i in range(1, 9):
    k = f'Tail{i}'
    a, b = BN[k]
    q, t = seg(P, a, b)
    D[:] += (q - P) * ((.3 if i == 1 else .62) * gw(k) * (1 if i < 8 else .7))[:, None]
P += D
D[:] = 0
x, y, z = P[:, 0], P[:, 1], P[:, 2]
log('痩せさせた')


def renormal():
    global NRM, nx, ny, nz
    flat = (P * U).ravel()
    me.vertices.foreach_set('co', flat)
    me.update()
    me.vertices.foreach_get('normal', NRM.ravel())
    NRM = NRM.reshape(-1, 3)
    nx, ny, nz = NRM[:, 0], NRM[:, 1], NRM[:, 2]


NRM = np.ascontiguousarray(NRM)
renormal()

# 3) 骨を浮かせる：肋骨・背骨・腰骨・坐骨・肩甲骨・肘・飛節。脇腹と背の両脇はくぼむ
side = np.abs(nx)
rib_m = (sm(-1.08, -.95, y) * (1 - sm(-.3, -.12, y)) * sm(.15, .3, side) * w_tor *
         sm(zax - .65, zax - .5, z) * (1 - sm(zax - .06, zax + .02, z)))
s_rib = y - .3 * (zax - z)                     # 肋は背から腹へ、後ろへ斜めに流れる
ph = np.cos(2 * np.pi * (s_rib + .02) / .1)
rib = ((.5 + .5 * ph) ** 4 - .2) * .046
D[:] += NRM * (rib * rib_m)[:, None]
BONE += np.clip(rib / .03, 0, 1) * rib_m
flank = sm(-.2, 0, y) * (1 - sm(.35, .55, y)) * sm(.2, .4, side) * w_tor * (1 - sm(zax - .05, zax + .05, z))
D[:] += NRM * (-.035 * flank)[:, None]
top = sm(.35, .7, nz) * sm(-1.25, -1.05, y) * (1 - sm(.75, .95, y))
spine = np.exp(-(x / .045) ** 2) * (.02 + .014 * (.5 + .5 * np.cos(2 * np.pi * y / .085)) ** 2)
D[:] += NRM * (spine * top)[:, None]
BONE += spine / .03 * top
D[:] += NRM * (-.028 * top * sm(.05, .1, np.abs(x)) * (1 - sm(.18, .26, np.abs(x))))[:, None]
for sg in (1, -1):
    bump(A(.25 * sg, .5, 2.12), .1, .06)                       # 腰骨（寛結節）
    bump(A(.18 * sg, .95, 1.86), .08, .045)                    # 坐骨
    ridge(A(.33 * sg, -.8, 2.12), A(.42 * sg, -.98, 1.62), .045, .032)   # 肩甲骨の棘
    bump(A(.2 * sg, -.9, 2.2), .07, .03)                        # 肩甲骨の上の角
    e = BN['FrontUpperLeg.' + ('L' if sg > 0 else 'R')][1]
    bump(e + A(0, .06, 0), .055, .03)                           # 肘
    h = BN['BackUpperLeg.' + ('L' if sg > 0 else 'R')][1]
    bump(h + A(0, .07, .02), .05, .035)                         # 飛節
    k_ = BN['BackUpperLeg.' + ('L' if sg > 0 else 'R')][0]
    bump(k_ + A(0, -.05, 0), .06, .02)                          # 膝
# 胸骨の先（前胸の下）
bump(A(0, -1.05, 1.42), .08, .03)

# 4) 頭：目の穴を深く、頬骨と眉の骨、こめかみはこける。上の唇がめくれ、口の線に溝を掘る
for s, sg in (('L', 1), ('R', -1)):
    c, r = EYE[s]
    d = np.linalg.norm(P - c, axis=1)
    D[:] += NRM * (-.06 * sm(r * 2.3, r * .7, d))[:, None]
    ridge(c + A(.01 * sg, .02, -.07), c + A(.02 * sg, .17, -.05), .03, .025)   # 頬骨
    ridge(c + A(0, -.02, .07), c + A(.01 * sg, .08, .08), .03, .02)             # 眉
    bump(c + A(-.03 * sg, .17, .09), .07, -.03)                                    # こめかみ
ridge(A(0, -2.02, 2.33), A(0, -1.86, 2.3), .03, .025)                              # 頭頂の稜
D[:, 0] -= x * .13 * gw('Head') * sm(2.17, 2.32, z) * sm(-2.22, -2.08, y)          # 頭蓋を細く（犬の頭が丸く見えないように）

# 口の線：口角（後ろ）から鼻先の下へ。少し上向きに反る
YM0, YM1 = -2.12, -2.5


def zm(yy):
    t = np.clip((yy - YM0) / (YM1 - YM0), 0, 1)
    return 1.915 + .03 * t


head = gw('Head')
tmouth = np.clip((y - YM0) / (YM1 - YM0), 0, 1)
in_m = sm(YM0 + .03, YM0 - .03, y) * head
hw = .026 + .03 * tmouth
dz = z - zm(y)
groove = np.exp(-(dz / hw) ** 2) * in_m * sm(-.3, .2, -nz)
D[:] += NRM * (-.075 * groove)[:, None]
lift = sm(0, hw * 1.3, dz) * (1 - sm(hw * 2.5, hw * 6, dz)) * in_m          # 上の唇をめくり上げる
D[:, 2] += (.02 + .03 * tmouth) * lift
drop = sm(0, hw * 1.3, -dz) * (1 - sm(hw * 2, hw * 5, -dz)) * in_m          # 下の唇を引き下げる
D[:, 2] -= .018 * drop
MOUTH = np.clip(groove * 1.4, 0, 1) * .8 + .2 * np.clip(lift + drop, 0, 1) * np.exp(-(dz / (hw * 2.2)) ** 2)
# 鼻すじの皺（唸り）
wr = (.5 + .5 * np.cos(2 * np.pi * (y + .5 * (z - 2.05)) / .045)) ** 2
D[:] += NRM * (.012 * wr * head * sm(-2.15, -2.25, y) * (1 - sm(-2.42, -2.5, y)) * sm(1.98, 2.05, z) * (1 - sm(2.18, 2.22, z)))[:, None]

# 5) 耳：右は先が千切れ、左は後ろの縁が裂ける
for s in ('L', 'R'):
    a, b = BN[f'Ear1.{s}'][0], BN[f'Ear4.{s}'][1]
    ax = b - a
    L = np.linalg.norm(ax)
    ax = ax / L
    w = gw(*[f'Ear{i}.{s}' for i in range(1, 5)])
    u = ((P - a) @ ax) / L
    lat = P - a - np.outer((P - a) @ ax, ax)
    if s == 'R':
        cut = .52 + .07 * np.sin(lat[:, 1] * 60) + .05 * np.sin(lat[:, 0] * 90 + 1)
        over = np.maximum(u - cut, 0)
        D[:] -= np.outer(over * .85 * L, ax) * w[:, None]
    else:
        back = lat[:, 1] > .0
        notch = np.exp(-((u - .58) / .09) ** 2) * back * sm(.0, .05, lat[:, 1])
        D[:] -= lat * (notch * .75 * w)[:, None]

P += D
D[:] = 0
renormal()
x, y, z = P[:, 0], P[:, 1], P[:, 2]
log('骨と顔')

# 6) 毛：灰で固まった房。首まわり・背筋・腿・尾の先にだけ残り、肋と腹は抜けている
neck_w = np.clip(gw('Neck1', 'Neck2', 'Neck3') + gw('Head') * sm(-2.0, -1.88, y), 0, 1)
fur = np.clip(neck_w * 1.0 + sm(.5, .8, nz) * w_tor * .18 + gw('BackLeg.L', 'BackLeg.R') * .6 +
              gw('Tail8') * 1.0 + gw('Torso3') * .5, 0, 1)
fur *= 1 - .85 * rib_m
fur *= sm(.25, .55, nz3(P, 2.2, 41))          # ところどころ禿げる
# 質感の毛（形の房より広い：背・肩・腿・尾は薄く毛が残る。肋と腹は抜ける）
fur_t = np.clip(fur + .5 * sm(.15, .65, nz) * w_tor + .45 * gw('BackLeg.L', 'BackLeg.R', 'BackUpperLeg.L', 'BackUpperLeg.R')
                + .35 * gw('FrontUpperLeg.L', 'FrontUpperLeg.R', 'Tail1', 'Tail2'), 0, 1)
fur_t *= (1 - .75 * rib_m) * sm(.2, .5, nz3(P, 2.2, 41)) * sm(.25, .45, nz3(P, 7, 45))
cl = np.clip(nz3(P * A(1, 1, .4), 10, 42) - .42, 0, 1) * 2.2      # 房（縦に長い）
clh = np.clip(nz3(P * A(1, 1, .5), 22, 43) - .5, 0, 1) * 2
shag = (.035 * cl + .008 * clh) * fur
hang = sm(.1, .6, -nz) * neck_w * cl * .045                        # 喉と胸の下に垂れる房
D[:] += NRM * shag[:, None]
D[:, 2] -= hang
D[:] += NRM * (.006 * (nz3(P, 60, 44) - .5))[:, None]           # 細かいむら（全身）
P += D
D[:] = 0
renormal()
# 印を頂点の色に残す（面を減らしても補間されて残る。質感を描くときに焼いて使う）
ca = me.color_attributes.new('mk', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.c_[np.clip(np.maximum(fur, fur_t), 0, 1), np.clip(BONE, 0, 1), MOUTH, np.ones(n)].astype(np.float32).ravel())
log('毛')

# 7) 面を減らす（彫った形は残る）
for p in me.polygons:
    p.use_smooth = True
ntri = sum(len(p.vertices) - 2 for p in me.polygons)
G.decimate(body, TRIS / ntri)
me = body.data
log('減らした', ntri, '→', sum(len(p.vertices) - 2 for p in me.polygons))

# ---------- 足すもの：眼球・残り火・歯・首輪と鎖・脇腹の裂け目 ----------
C = {'eye': 0x8f9a96, 'tooth': 0xb8a888, 'gum': 0x4a1c18, 'iron': 0x4a4440}
MAT = {k: G.mat(k, lin(v), .5 if k == 'eye' else .8) for k, v in C.items()}
GLOW = bpy.data.materials.new('glow')
GLOW.use_nodes = True
_b = GLOW.node_tree.nodes['Principled BSDF']
_b.inputs['Base Color'].default_value = (1, .3, .08, 1)
_b.inputs['Emission Color'].default_value = (1, .3, .06, 1)
_b.inputs['Emission Strength'].default_value = 6
dg = bpy.context.evaluated_depsgraph_get()
tree = BVHTree.FromObject(body, dg)


def mk(name, bm_):
    m_ = bpy.data.meshes.new(name)
    bm_.to_mesh(m_)
    bm_.free()
    o = bpy.data.objects.new(name, m_)
    bpy.context.scene.collection.objects.link(o)
    return o


def sphere(name, c, r, seg=12, sq=(1, 1, 1)):
    b_ = bmesh.new()
    bmesh.ops.create_uvsphere(b_, u_segments=seg, v_segments=seg // 2 + 2, radius=r)
    for v in b_.verts:
        v.co = Vector((v.co.x * sq[0], v.co.y * sq[1], v.co.z * sq[2])) + Vector(c)
    return mk(name, b_)


def cone(b_, base, tip, r, seg=6):
    d = (tip - base).normalized()
    a1 = d.orthogonal().normalized()
    a2 = d.cross(a1)
    ring = [b_.verts.new(base + (a1 * math.cos(k / seg * math.tau) + a2 * math.sin(k / seg * math.tau)) * r) for k in range(seg)]
    t = b_.verts.new(tip)
    for k in range(seg):
        b_.faces.new((ring[k], ring[(k + 1) % seg], t))
    b_.faces.new(ring[::-1])


def torus(b_, c, axis, R, r, arc=1.0, seg=14, rs=6, sq=1.0):
    """輪（鎖の環）。arc<1 で切れた輪。sq で長円に"""
    axis = axis.normalized()
    a1 = axis.orthogonal().normalized()
    a2 = axis.cross(a1)
    rings = []
    N_ = seg + (0 if arc >= 1 else 1)
    for i in range(N_):
        t = i / seg * math.tau * arc
        d = a1 * math.cos(t) * sq + a2 * math.sin(t)
        cc = c + d * R
        dn = d.normalized()
        rings.append([b_.verts.new(cc + (dn * math.cos(k / rs * math.tau) + axis * math.sin(k / rs * math.tau)) * r) for k in range(rs)])
    for i in range(len(rings) - (0 if arc >= 1 else 1)):
        A_, B_ = rings[i], rings[(i + 1) % len(rings)]
        for k in range(rs):
            b_.faces.new((A_[k], A_[(k + 1) % rs], B_[(k + 1) % rs], B_[k]))
    if arc < 1:
        b_.faces.new(rings[0][::-1])
        b_.faces.new(rings[-1])


# 眼球（白く濁る）と、その奥の残り火
eyes, embers = [], []
for s, sg in (('L', 1), ('R', -1)):
    c, r = EYE[s]
    out = (Vector(c * U) - Vector((0, c[1] * U + .02, c[2] * U - .01))).normalized()
    cc = Vector(c * U) - out * r * U * .75
    o = sphere('eye' + s, cc, r * U * .56, 14)
    G.setmat(o, MAT['eye'])
    eyes.append(o)
    # 外へ向く方向（目の面の法線のかわりに、頭の中心から目へ）
    e = sphere('ember' + s, cc + out * r * U * .45, r * U * .18, 8)
    G.setmat(e, GLOW)
    embers.append(e)
eyes = G.join(eyes, 'eyes')

# 歯：口の溝の上下に並ぶ。犬歯は長く、奥歯は低く。黄ばんで欠けたものも
teeth = bmesh.new()
gums = bmesh.new()
rng = np.random.default_rng(7)
for sg in (1, -1):
    for i, yy in enumerate(np.linspace(YM0 - .02, YM1 + .02, 10)):
        t = (yy - YM0) / (YM1 - YM0)
        zz = zm(yy)
        o_ = Vector((sg * 1.0, 0, 0)) * U
        hit = tree.ray_cast(Vector((sg * .6, yy, zz)) * U, Vector((-sg, 0, 0)), 1.0)
        if hit[0] is None:
            continue
        p = hit[0] + Vector((sg * .004, 0, 0))
        canine = i in (7, 8)
        ln = (.095 if canine else .035 + .02 * t) * U
        if rng.random() < .2 and not canine:
            ln *= .5                       # 欠けた歯
        rr = (.02 if canine else .014) * U
        cone(teeth, p + Vector((0, 0, .012 * U)), p + Vector((sg * .004 * U, 0, .012 * U - ln)), rr)      # 上の歯（下向き）
        if i % 2 == 0 or canine:
            ln2 = (.075 if canine else .03 + .015 * t) * U
            cone(teeth, p - Vector((0, 0, .012 * U)), p + Vector((sg * .004 * U, -.004 * U, -.012 * U + ln2)), rr * .9)
    # 歯茎：口の溝の奥の暗い帯（溝の面の内側）
# 前歯：鼻先の下を左右へ
for k in range(-2, 3):
    xx = k * .022
    hit = tree.ray_cast(Vector((xx, -2.8, zm(YM1) + .01)) * U, Vector((0, 1, 0)), 1.0)
    if hit[0] is None:
        continue
    p = hit[0] + Vector((0, .008, 0))
    cone(teeth, p + Vector((0, 0, .012 * U)), p + Vector((0, -.003, -.03 * U)), .011 * U)
    cone(teeth, p - Vector((0, 0, .014 * U)), p + Vector((0, -.003, .012 * U)), .01 * U)
teeth = mk('teeth', teeth)
G.setmat(teeth, MAT['tooth'])

# 口の奥の残り火：溝に沿った細い帯（歯の後ろ）
mg = bmesh.new()
for sg in (1, -1):
    row = []
    for yy in np.linspace(YM0 + .01, YM1, 9):
        hit = tree.ray_cast(Vector((sg * .6, yy, zm(yy))) * U, Vector((-sg, 0, 0)), 1.0)
        if hit[0] is None:
            continue
        p = hit[0] - Vector((sg * .004, 0, 0))
        row.append((mg.verts.new(p + Vector((0, 0, .004 * U))), mg.verts.new(p - Vector((0, 0, .004 * U)))))
    for (a1, b1), (a2, b2) in zip(row, row[1:]):
        mg.faces.new((a1, a2, b2, b1) if sg > 0 else (a1, b1, b2, a2))
mglow = mk('mouthglow', mg)
G.setmat(mglow, GLOW)
embers.append(mglow)

# 首輪：首を一周する鉄の帯。上半分に棘、喉に環、環から千切れた鎖
na, nb = Vector(BN['Neck1'][0]), Vector(BN['Neck3'][0])
axn = (nb - na).normalized()
cN = na.lerp(nb, .55) * U
a1 = Vector((1, 0, 0))
a2 = axn.cross(a1).normalized()
NC = 40
inner = []
for i in range(NC):
    t = i / NC * math.tau
    d = a1 * math.cos(t) + a2 * math.sin(t)
    hit = tree.ray_cast(cN + d * .5, -d, .5)
    inner.append(hit[0] + d * .006 if hit[0] is not None else cN + d * .08)
# 毛の房で凸凹するので、輪を少しならして円に近づける
cen = sum(inner, Vector()) / NC
rad = [(p - cen) for p in inner]
rr_ = [max((rad[(i + k) % NC]).length for k in (-2, -1, 0, 1, 2)) for i in range(NC)]
inner = [cen + rad[i].normalized() * rr_[i] for i in range(NC)]
bw, th = .045, .012
cb = bmesh.new()
rows = []
for off, dr in ((-bw / 2, 0), (-bw / 2, th), (bw / 2, th), (bw / 2, 0)):
    rows.append([cb.verts.new(p + axn * off + (p - cen).normalized() * dr) for p in inner])
for r in range(4):
    A_, B_ = rows[r], rows[(r + 1) % 4]
    for i in range(NC):
        j = (i + 1) % NC
        cb.faces.new((A_[i], A_[j], B_[j], B_[i]))
up_ = a2 if a2.z > 0 else -a2
for i in range(NC):
    p = inner[i]
    d = (p - cen).normalized()
    if d.dot(up_) > -.15 and i % 3 == 0:          # 上と横に棘
        base = p + d * th
        cone(cb, base, base + d * .032 + axn * .004, .0075, 5)
    if i % 4 == 2:                                 # 鋲
        bmesh.ops.create_icosphere(cb, subdivisions=1, radius=.004,
                                   matrix=Matrix.Translation(p + d * (th + .001) + axn * (bw * .3)))
        bmesh.ops.create_icosphere(cb, subdivisions=1, radius=.004,
                                   matrix=Matrix.Translation(p + d * (th + .001) - axn * (bw * .3)))
# 喉の環と鎖：環は首輪の真下、鎖は三つ垂れて最後の輪は割れている
down = -up_
ib = min(range(NC), key=lambda i: (inner[i] - cen).normalized().dot(down) * -1)
pr = inner[ib] + (inner[ib] - cen).normalized() * (th + .016)
torus(cb, pr, axn.cross(down), .016, .004, 1.0, 12, 5)
cp = pr + down * .016
LK = .046
for k in range(3):
    ax_ = axn if k % 2 == 0 else axn.cross(down).normalized()
    sway = Vector((0, -.006 * k, 0))
    c_ = cp + down * (LK * .5 + k * LK * .78) + sway
    torus(cb, c_, ax_, .016, .0042, .72 if k == 2 else 1.0, 12, 5)
collar = mk('collar', cb)
G.setmat(collar, MAT['iron'])

# 脇腹の裂け目：左の肋の間に、皮が裂けて残り火が透けるところ（細い光の筋を肋のあいだに）
rg = bmesh.new()
RIFT = []                       # 筋の上の点（メートル）。まわりの焦げを描くのに使う
for (ss, zz, ln) in ((-.67, 1.56, .26), (-.57, 1.6, .2), (-.77, 1.53, .16)):     # 肋のすき間（s_rib = -.02 + k*.1 の間）
    pts = []
    for k in range(9):
        t = k / 8
        z_ = zz + ln * (t - .5)
        y_ = ss + .3 * (float(np.interp(ss, YB, ZB)) - z_) + .006 * math.sin(k * 2.3)
        hit = tree.ray_cast(Vector((.8, y_, z_)) * U, Vector((-1, 0, 0)), 1.0)
        if hit[0] is not None:
            pts.append((hit[0] + hit[1] * .002, hit[1]))
            RIFT.append(tuple(hit[0]))
    vs_ = []
    for k, (p, nn) in enumerate(pts):
        w_ = .0045 * math.sin(math.pi * (k + .5) / len(pts)) ** .7 + .0012
        tg = Vector((0, .3, 1)).normalized()
        sd = nn.cross(tg).normalized()
        vs_.append((rg.verts.new(p + sd * w_), rg.verts.new(p - sd * w_)))
    for (a_, b_), (c_, d_) in zip(vs_, vs_[1:]):
        rg.faces.new((a_, c_, d_, b_))
rift = mk('rift', rg)
G.setmat(rift, GLOW)
embers.append(rift)
log('持ち物')

# ---------- 頭の釣り合い：頭蓋を一回り小さく、鼻先を長く細く（丸い頭・短い鼻だと子犬や豚に見える）----------
# 体の頭の頂点（頭と耳の重みの分だけ）・頭の持ち物・耳の骨を、同じ写しで動かす
HP = np.array(BN['Head'][0])            # 頭の骨の付け根（元の単位）
YE = -2.13                              # ここより前（鼻先側）を伸ばす：目のすぐ前


def head_warp(Q):
    q = HP + .9 * (Q - HP)
    t = np.maximum(YE - q[:, 1], 0)
    q[:, 1] -= .28 * t
    q[:, 0] *= 1 - .16 * sm(0, .3, t)
    q[:, 2] -= .05 * sm(0, .3, t) * np.clip((q[:, 2] - 1.9) / .25, -1, 1)      # 鼻先は上下にも少し細く
    return q


def warp_obj(o, m=None):
    k = len(o.data.vertices)
    Q = np.zeros(k * 3)
    o.data.vertices.foreach_get('co', Q)
    Q = Q.reshape(-1, 3) / U
    Q2 = head_warp(Q)
    if m is not None:
        Q2 = Q + (Q2 - Q) * m[:, None]
    o.data.vertices.foreach_set('co', (Q2 * U).ravel())
    o.data.update()


VGb = {g.name: g.index for g in body.vertex_groups}
hm = np.zeros(len(body.data.vertices))
for v in body.data.vertices:
    for g_ in v.groups:
        nm = body.vertex_groups[g_.group].name
        if nm == 'Head' or nm.startswith('Ear'):
            hm[v.index] += g_.weight
warp_obj(body, np.clip(hm, 0, 1))
for o in [eyes, teeth] + [e for e in embers if e.name != 'rift']:
    warp_obj(o)
for s in ('L', 'R'):
    c, r = EYE[s]
    EYE[s] = (head_warp(c[None])[0], r * .9)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
for eb in arm.data.edit_bones:
    if eb.name == 'Head' or eb.name.startswith('Ear'):
        eb.head = Vector(head_warp(np.array(eb.head)[None] / U)[0] * U)
        eb.tail = Vector(head_warp(np.array(eb.tail)[None] / U)[0] * U)
bpy.ops.object.mode_set(mode='OBJECT')
log('頭の釣り合い')

PROPS = [eyes, teeth, collar]
MESHES = [body] + PROPS + embers
RIGID = {'eyes': 'Head', 'teeth': 'Head', 'emberL': 'Head', 'emberR': 'Head', 'mouthglow': 'Head', 'collar': 'Neck2', 'rift': 'Torso2'}
for o in MESHES:
    o.parent = arm
    if o.name in RIGID:
        skin.rigid(o, RIGID[o.name])
    md = o.modifiers.new('arm', 'ARMATURE')
    md.object = arm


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


pose('Idle', 0)
for o in MESHES:
    for p in o.data.polygons:
        p.use_smooth = o.name not in ('collar',)
tot = 0
for o in MESHES:
    k = sum(len(p.vertices) - 2 for p in o.data.polygons)
    tot += k
    print('TRIS', o.name, k)
print('TRIS total', tot)

# ---------- 撮影 ----------


def cam_shot(path, pos, tgt, lens=50, res=(640, 640)):
    import studio
    sc, cam = studio.stage(res=res)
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


def shoot_set(tag):
    import studio
    fs = [orbit(os.path.join(RENDER, f'{tag}_{a:03d}.png'), a, 2.9, .95, (0, .05, .5)) for a in (30, 90, 150, 210, 270, 330)]
    H_ = Vector(EYE['L'][0] * U) * Vector((0, 1, 1)) + Vector((0, -.04, -.03))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_face.png'), 35, .75, H_.z + .08, H_, 55))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_face2.png'), 95, .7, H_.z + .02, H_, 55))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_ribs.png'), 70, 1.25, .75, (0, -.25, .62), 55))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_back.png'), 160, 1.4, 1.2, (0, .1, .7), 55))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_front.png'), 0, 1.4, .8, (0, -.5, .65), 55))
    fs.append(orbit(os.path.join(RENDER, f'{tag}_collar.png'), 320, .8, .7, (0, -.65, .75), 55))
    studio.sheet(fs, 4, os.path.join(RENDER, f'{tag}.png'))


if RENDER and os.environ.get('CLAY'):
    os.makedirs(RENDER, exist_ok=True)
    shoot_set('geo')
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：体・目・歯・首輪を一枚の絵に（残り火は別の光る素材のまま）----------
import tempfile
import hound_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
pose(None)                      # 焼くのは立ち姿の元の形で
BAKE = [body, eyes, teeth, collar]
for o in BAKE[1:]:
    o.data.color_attributes.new('mk', 'FLOAT_COLOR', 'POINT')
DENS = {'hound': 1.0, 'eyes': 1.6, 'teeth': 1.6, 'collar': 1.3}
for o in BAKE:
    X.unwrap(o, 'smart')
    if o.name == 'collar':
        X.absorb_slivers(o)
    X.set_density(o, DENS[o.name])
hb = X.join(BAKE, 'hound')
X.pack(hb)
log('UV')
R = X.bake_maps(hb, TEX, ao_size=TEX // 2, ao_dist=.12, rest='mk')
R['cov'] = R['M'] >= 0
names = [s_.material.name if s_.material else '' for s_ in hb.material_slots]
EYES_M = [tuple(np.array(EYE[s][0]) * U) for s in ('L', 'R')]
col_, hgt, rough, metal = hound_paint.paint(R, names, tex=fetch_tex.fetch(), eyes=EYES_M, rift=RIFT)
log('描く', names)
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='hound_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX * .6
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
f_orm = X.save(down(np.stack([np.ones_like(rough), rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
for i in range(len(hb.material_slots) - 1, 0, -1):
    hb.active_material_index = i
    bpy.context.view_layer.objects.active = hb
    bpy.ops.object.material_slot_remove()
for p in hb.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('hound')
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
hb.material_slots[0].material = m
hb.data.color_attributes.remove(hb.data.color_attributes['mk'])
body = hb
MESHES = [hb] + embers
log('素材')

if RENDER:
    os.makedirs(RENDER, exist_ok=True)
    pose('Idle', 0)
    shoot_set('fin')
    pose(None)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ---------- 一つにまとめて書き出す。骨と動き（狼の 12 種）はそのまま ----------
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
    o.parent = None
bpy.ops.object.select_all(action='DESELECT')
for o in MESHES:
    o.select_set(True)
bpy.context.view_layer.objects.active = hb
bpy.ops.object.join()
hb = bpy.context.view_layer.objects.active
hb.name = 'hound'
skin.finish(hb)
skin.bind([hb], arm)
log('まとめ', [s_.material.name for s_ in hb.material_slots], sum(len(p.vertices) - 2 for p in hb.data.polygons))
pose('Idle', 0)
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
hb.select_set(True)
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', use_selection=True, export_animations=True,
                          export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=2,
                          export_optimize_animation_size=True, export_skins=True, export_yup=True, export_apply=False,
                          export_def_bones=False, export_texcoords=True, export_normals=True, export_vertex_color='NONE',
                          export_reset_pose_bones=True, export_image_format='WEBP', export_image_quality=80, export_extras=True,
                          export_tangents=False, export_materials='EXPORT')
log('書き出し', OUT, os.path.getsize(OUT) // 1024, 'KB')

if RENDER:
    import studio
    fs = []
    for nm_, u, ang in (('Idle', 0, 60), ('Walk', .3, 90), ('Gallop', .4, 90), ('Gallop_Jump', .45, 90), ('Attack', .45, 50),
                        ('Idle_HitReact1', .4, 60), ('Idle_2_HeadLow', .5, 60), ('Death', 1, 60)):
        a = bpy.data.actions[nm_]
        pose(nm_, int(round(u * a.frame_range[1])))
        fs.append(orbit(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, 2.9, .95, (0, .05, .5)))
    studio.sheet(fs, 4, os.path.join(RENDER, 'anim.png'))
    log('絵（動き）')
