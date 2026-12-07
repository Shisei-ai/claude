import os
"""灰の井戸：主人公「灯持ち」を作る

使い方（作業場で）：
  bpyenv/bin/python hero.py <出力の .glb> [描いた絵を置くフォルダ]

形：頭巾を深くかぶった細身の旅人。前の割れた長い外套、赤い襟巻き、革の帯と小袋、
    前腕の革巻き、長靴。顔は闇で、目だけが灯の色に光る。左の腰に灯を吊るす（灯はゲーム側の部品）。
"""
import sys, os, math, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector
from rig import *

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else sys.argv[1]
RENDER = (sys.argv[sys.argv.index('--') + 2] if '--' in sys.argv else (sys.argv[2] if len(sys.argv) > 2 else None))

reset()
C = {k: lin(v) for k, v in dict(
    tunic=0x2e2622, trousers=0x26201c, wrap=0x4a3424, glove=0x3a2a1c, boot=0x33241a, bootcuff=0x3a2a1c,
    face=0x0a0807, cloak=0x3a302a, cloak2=0x30271f, hood=0x302824, hood2=0x2a231f, scarf=0x7a2420, scarf2=0x6a2020,
    belt=0x4a3424, buckle=0x9a8a60, pouch=0x3e2c1e, pauldron=0x4a3a2c, rim=0x6f6a5f).items()}
CLOTH = mat_vcol('cloth', 0.92)
GLOW = mat_glow('glow', 0xffb070, 8)

# ---------- 体 ----------
J = [(0, 0, .95), (0, 0, 1.10), (0, .01, 1.30), (0, 0, 1.47), (0, -.01, 1.62), (0, 0, 1.75),
     (.18, 0, 1.44), (-.18, 0, 1.44), (.33, 0, 1.20), (-.33, 0, 1.20), (.45, -.02, .99), (-.45, -.02, .99),
     (.50, -.03, .90), (-.50, -.03, .90), (.10, 0, .90), (-.10, 0, .90), (.11, -.01, .50), (-.11, -.01, .50),
     (.12, .01, .10), (-.12, .01, .10), (.12, -.12, .035), (-.12, -.12, .035)]
E = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (2, 6), (6, 8), (8, 10), (10, 12), (2, 7), (7, 9), (9, 11), (11, 13),
     (0, 14), (14, 16), (16, 18), (18, 20), (0, 15), (15, 17), (17, 19), (19, 21)]
Rr = [(.15, .11), (.125, .095), (.165, .11), (.06, .06), (.095, .105), (.08, .08),
      .068, .068, .052, .052, .042, .042, .048, .048, .085, .085, .062, .062, .05, .05, .045, .045]
body = skin_body('hero', J, E, Rr, subdiv=1)


def body_col(c, p):
    z, ax = c.z, abs(c.x)
    if z > 1.5:
        return C['face']
    if ax > 0.14 and z > 0.85:  # 腕
        if z < 0.97:
            return C['glove']
        if z < 1.17:
            return vary(C['wrap'], .1)
        return C['tunic']
    if z < 0.16:
        return C['boot']
    if z < 0.36:
        return vary(C['bootcuff'], .06)
    if z < 0.9:
        return C['trousers']
    return C['tunic']


paint(body, body_col)
set_mat(body, CLOTH)

# ---------- 骨 ----------
BONES = humanoid_bones()
arm = make_armature('hero_rig', BONES, extra={
    'lamp': (Vector((0.23, -0.07, 0.93)), Vector((0.23, -0.07, 1.03)), 'hips', False),
})
weight_auto(body, arm)

# ---------- 身につけるもの ----------
parts = []
# 頭巾：前を開けた低い球、後ろに垂れ
hood = prim('sphere', 'hood', loc=(0, .015, 1.66), scale=(1, 1.12, 1.06), r=.165, seg=12, ring=8)
import bmesh
bm = bmesh.new()
bm.from_mesh(hood.data)
dead = [f for f in bm.faces if f.calc_center_median().y < -0.07 and 1.53 < f.calc_center_median().z < 1.78 and abs(f.calc_center_median().x) < 0.11]
bmesh.ops.delete(bm, geom=dead, context='FACES')
bm.to_mesh(hood.data)
bm.free()
solidify(hood, .025)
tail = prim('cyl', 'hoodtail', loc=(0, .17, 1.63), rot=(-62, 0, 0), r1=.09, r2=.01, h=.26, seg=6)
cowl = prim('cyl', 'cowl', loc=(0, .01, 1.47), r1=.25, r2=.15, h=.12, seg=12, caps=False)
solidify(cowl, .02)
for o, c1, c2 in [(hood, C['hood'], C['hood2']), (tail, C['hood2'], C['hood2']), (cowl, C['hood'], C['hood2'])]:
    paint(o, lambda c, p, c1=c1, c2=c2: vary(c1 if p.index % 3 else c2, .06))
    weight_fn(o, lambda co: {'head': 1.0} if co.z > 1.56 else ({'neck': .5, 'head': .5} if co.z > 1.5 else {'chest': .6, 'neck': .4}))
    set_mat(o, CLOTH)
    parts.append(o)
# 闇の顔と目
voidf = prim('cyl', 'void', loc=(0, -.055, 1.655), rot=(90, 0, 0), r1=.105, h=.01, seg=12)
paint(voidf, lambda c, p: C['face'])
rigid(voidf, 'head')
set_mat(voidf, CLOTH)
parts.append(voidf)
for s in (-1, 1):
    e = prim('ico', 'eye', loc=(s * .043, -.068, 1.66), r=.017, sub=1)
    paint(e, lambda c, p: (1, 1, 1, 1))
    rigid(e, 'head')
    set_mat(e, GLOW)
    parts.append(e)

# 外套：肩から足首まで、前が割れ、裾がほつれる
rows = [(1.47, .17, .15, .01), (1.41, .26, .19, .02), (1.30, .27, .19, .03), (1.10, .27, .2, .03),
        (.88, .31, .25, .04), (.6, .38, .31, .05), (.32, .44, .37, .07), (.08, .49, .41, .09)]
cloak = ring_sheet('cloak', rows, 20, lambda r: [70, 80, 66, 58, 74, 92, 110, 124][r], jag=.07)
solidify(cloak, .016)
paint(cloak, lambda c, p: vary(C['cloak'] if (p.index // 2) % 5 else C['cloak2'], .1))


def cloak_w(co):
    z = co.z
    if z > 1.36:
        return {'chest': 1.0}
    if z > 1.18:
        t = (1.36 - z) / .18
        return {'chest': 1 - t * .6, 'spine': t * .6}
    if z > .95:
        t = (1.18 - z) / .23
        return {'spine': .6 - t * .4, 'hips': .4 + t * .4}
    k = min(1, (.95 - z) / .8) * .42
    side = 'thigh.L' if co.x > 0 else 'thigh.R'
    front = co.y < 0
    w = {'hips': 1 - k}
    w[side] = k * (1 if front else .6)
    if not front:
        w['hips'] += k * .4
    return w


weight_fn(cloak, cloak_w)
set_mat(cloak, CLOTH)
parts.append(cloak)

# 肩当て
for s in (-1, 1):
    pa = prim('sphere', 'pauldron', loc=(s * .2, .01, 1.43), rot=(0, s * 28, 0), scale=(1, 1.05, .8), r=.115, seg=8, ring=5)
    paint(pa, lambda c, p: vary(C['pauldron'], .08))
    rigid(pa, 'upper_arm.' + ('L' if s > 0 else 'R'))
    set_mat(pa, CLOTH)
    parts.append(pa)
# 襟巻きと、垂れ
sc = prim('torus', 'scarf', loc=(0, -.01, 1.49), scale=(1, 1.08, 1), R=.125, r=.05, seg=12, seg2=5)
paint(sc, lambda c, p: vary(C['scarf'], .08))
weight_fn(sc, lambda co: {'chest': .6, 'neck': .4})
set_mat(sc, CLOTH)
parts.append(sc)
st = prim('box', 'scarftail', loc=(-.07, -.16, 1.3), rot=(8, 0, 8), scale=(.11, .03, .34))
paint(st, lambda c, p: vary(C['scarf2'], .08))
rigid(st, 'chest')
set_mat(st, CLOTH)
parts.append(st)
# 帯、留め金、小袋、斜めの革紐
bt = prim('torus', 'belt', loc=(0, 0, .98), scale=(1, .8, 1), R=.19, r=.03, seg=14, seg2=4)
paint(bt, lambda c, p: C['belt'])
rigid(bt, 'hips')
bk = prim('box', 'buckle', loc=(0, -.17, .98), scale=(.08, .03, .07))
paint(bk, lambda c, p: C['buckle'])
rigid(bk, 'hips')
pu = prim('box', 'pouch', loc=(-.17, -.1, .9), rot=(0, 0, -30), scale=(.1, .07, .12))
paint(pu, lambda c, p: C['pouch'])
rigid(pu, 'hips')
sp = prim('torus', 'strap', loc=(0, 0, 1.27), rot=(0, 32, 0), scale=(1, .72, 1), R=.21, r=.016, seg=14, seg2=4)
paint(sp, lambda c, p: C['belt'])
weight_fn(sp, lambda co: {'chest': 1.0} if co.z > 1.25 else {'spine': 1.0})
for o in (bt, bk, pu, sp):
    set_mat(o, CLOTH)
    parts.append(o)

join(parts, body)
bind(body, arm)
body.name = 'hero'

# ---------- 動き ----------
REST = {'upper_arm.R': (-14, 0, 0), 'forearm.R': (-48, 0, 0), 'hand.R': (34, 0, 0),
        'upper_arm.L': (-6, 0, 0), 'forearm.L': (-22, 0, 0), 'spine': (3, 0, 0), 'chest': (2, 0, 0), 'head': (-4, 0, 0),
        'thigh.L': (-2, 0, 0), 'thigh.R': (2, 0, 0), 'shin.L': (4, 0, 0), 'shin.R': (4, 0, 0)}


ARMB = ('upper_arm', 'forearm', 'hand')


def X(*ps):
    # 腕と手は「置き換え」、胴や脚は「足し算」：攻撃の腕の形を、立ち姿の腕の曲げに左右されないようにする
    out = {}
    for p in ps:
        for k, v in p.items():
            if k.startswith(ARMB) and k in out and p is not ps[0]:
                out[k] = v
            else:
                o = out.get(k, (0, 0, 0))
                out[k] = (o[0] + v[0], o[1] + v[1], o[2] + v[2])
    return out


def P(**k):
    return X(REST, {n.replace('_L', '.L').replace('_R', '.R'): v for n, v in k.items()})




clips = {}
# 立つ：息をする
clips['idle'] = [(0, P()), (1, P(chest=(3, 0, 0), loc=(0, 0, -.012))), (2, P())]
# 歩く・走る
def gait(a, lean, armk, bob, kneek, name):
    S = lambda s: {
        'thigh.L': (-a * s, 0, 0), 'thigh.R': (a * s, 0, 0), 'shin.L': (6 if s > 0 else 20, 0, 0), 'shin.R': (20 if s > 0 else 6, 0, 0),
        'foot.L': (-10 * s, 0, 0), 'foot.R': (10 * s, 0, 0), 'upper_arm.R': (-armk * s, 0, 0), 'upper_arm.L': (armk * s, 0, 0),
        'spine': (lean, 0, -4 * s), 'chest': (0, 0, 6 * s), 'loc': (0, 0, -bob)}
    M = lambda up: {'thigh.L': (-a * .3 if up else 0, 0, 0), 'thigh.R': (0 if up else -a * .3, 0, 0),
                    'shin.L': (kneek if up else 6, 0, 0), 'shin.R': (6 if up else kneek, 0, 0), 'spine': (lean, 0, 0), 'loc': (0, 0, bob * .6)}
    T = 1.0 if name == 'walk' else 0.72
    clips[name] = [(0, X(P(), S(1))), (T * .25, X(P(), M(False))), (T * .5, X(P(), S(-1))), (T * .75, X(P(), M(True))), (T, X(P(), S(1)))]


gait(28, 4, 18, .02, 40, 'walk')
gait(42, 14, 34, .045, 75, 'run')

# 攻撃：0〜0.3 構え、0.3〜0.45 振る、0.45〜1 戻る（ゲームの技の長さに合わせて引き伸ばす）
def atk(name, wind, mid, strike, crouch=0.0):
    clips[name] = [(0, P()), (.3, X(P(), wind)), (.37, X(P(), mid)), (.45, X(P(), strike)), (.62, X(P(), strike, {'loc': (0, 0, crouch * .5)})), (1, P())]


# 横薙ぎ（左から右へ＝ゲームの dir 1）
atk('slash1', {'upper_arm.R': (-70, 0, 75), 'forearm.R': (-25, 0, 0), 'hand.R': (75, 0, 0), 'chest': (0, 0, 28), 'spine': (0, 0, 10), 'loc': (0, 0, -.03)},
    {'upper_arm.R': (-82, 0, 20), 'forearm.R': (5, 0, 0), 'hand.R': (80, 0, 0), 'chest': (4, 0, 0)},
    {'upper_arm.R': (-75, 0, -40), 'forearm.R': (10, 0, 0), 'hand.R': (75, 0, 0), 'chest': (6, 0, -20), 'spine': (0, 0, -8), 'loc': (0, 0, -.05)}, -.04)
# 横薙ぎ（右から左へ＝dir -1）
atk('slash2', {'upper_arm.R': (-70, 0, -45), 'forearm.R': (10, 0, 0), 'hand.R': (75, 0, 0), 'chest': (0, 0, -30), 'spine': (0, 0, -10), 'loc': (0, 0, -.03)},
    {'upper_arm.R': (-84, 0, -20), 'forearm.R': (5, 0, 0), 'hand.R': (80, 0, 0), 'chest': (4, 0, 0)},
    {'upper_arm.R': (-72, 0, 70), 'forearm.R': (-15, 0, 0), 'hand.R': (70, 0, 0), 'chest': (6, 0, 28), 'spine': (0, 0, 10), 'loc': (0, 0, -.05)}, -.04)
# 振り下ろし
atk('overhead', {'upper_arm.R': (-165, 0, 8), 'forearm.R': (-40, 0, 0), 'hand.R': (60, 0, 0), 'upper_arm.L': (-150, 0, -8), 'forearm.L': (-50, 0, 0), 'chest': (-12, 0, 0), 'spine': (-6, 0, 0), 'loc': (0, 0, .01)},
    {'upper_arm.R': (-110, 0, 4), 'forearm.R': (-5, 0, 0), 'hand.R': (70, 0, 0), 'upper_arm.L': (-90, 0, -10), 'chest': (8, 0, 0)},
    {'upper_arm.R': (-55, 0, 0), 'forearm.R': (-5, 0, 0), 'hand.R': (40, 0, 0), 'upper_arm.L': (-30, 0, 0), 'chest': (24, 0, 0), 'spine': (12, 0, 0), 'thigh.L': (-22, 0, 0), 'shin.L': (25, 0, 0), 'thigh.R': (12, 0, 0), 'shin.R': (30, 0, 0), 'loc': (0, 0, -.1)}, -.1)
# 突き
atk('thrust', {'upper_arm.R': (25, 0, -10), 'forearm.R': (-105, 0, 0), 'hand.R': (85, 0, 0), 'upper_arm.L': (-40, 0, 0), 'chest': (0, 0, -24), 'spine': (-4, 0, 0), 'loc': (0, .04, -.02)},
    {'upper_arm.R': (-60, 0, 0), 'forearm.R': (-40, 0, 0), 'hand.R': (85, 0, 0), 'chest': (4, 0, 0)},
    {'upper_arm.R': (-88, 0, -6), 'forearm.R': (0, 0, 0), 'hand.R': (66, 0, 0), 'upper_arm.L': (20, 0, 0), 'chest': (10, 0, 6), 'spine': (10, 0, 0),
     'thigh.L': (-32, 0, 0), 'shin.L': (28, 0, 0), 'thigh.R': (18, 0, 0), 'shin.R': (10, 0, 0), 'loc': (0, -.08, -.08)}, -.08)
# 双短剣の交差
atk('cross', {'upper_arm.R': (-95, 0, 55), 'forearm.R': (-35, 0, 0), 'hand.R': (75, 0, 0), 'upper_arm.L': (-95, 0, -55), 'forearm.L': (-35, 0, 0), 'hand.L': (75, 0, 0), 'chest': (-6, 0, 0)},
    {'upper_arm.R': (-85, 0, 0), 'hand.R': (75, 0, 0), 'upper_arm.L': (-85, 0, 0), 'hand.L': (75, 0, 0), 'chest': (6, 0, 0)},
    {'upper_arm.R': (-60, 0, -70), 'forearm.R': (10, 0, 0), 'hand.R': (70, 0, 0), 'upper_arm.L': (-60, 0, 70), 'forearm.L': (10, 0, 0), 'hand.L': (70, 0, 0), 'chest': (14, 0, 0), 'loc': (0, 0, -.06)}, -.05)
# 回転斬り（体の回転はゲームが行う）
atk('spin', {'upper_arm.R': (-80, 0, -95), 'forearm.R': (10, 0, 0), 'hand.R': (75, 0, 0), 'upper_arm.L': (-40, 0, 40), 'chest': (0, 0, -40), 'loc': (0, 0, -.06)},
    {'upper_arm.R': (-85, 0, -80), 'forearm.R': (15, 0, 0), 'hand.R': (75, 0, 0), 'upper_arm.L': (-50, 0, 50), 'chest': (6, 0, -10), 'loc': (0, 0, -.08)},
    {'upper_arm.R': (-85, 0, -75), 'forearm.R': (15, 0, 0), 'hand.R': (75, 0, 0), 'upper_arm.L': (-50, 0, 50), 'chest': (6, 0, -10), 'loc': (0, 0, -.08)}, -.08)
# 駆け抜け（双短剣の強攻撃）
atk('dash', {'upper_arm.R': (30, 0, -10), 'forearm.R': (-30, 0, 0), 'hand.R': (60, 0, 0), 'upper_arm.L': (30, 0, 10), 'forearm.L': (-30, 0, 0), 'hand.L': (60, 0, 0), 'spine': (25, 0, 0), 'chest': (10, 0, 0), 'loc': (0, 0, -.1)},
    {'upper_arm.R': (45, 0, -15), 'hand.R': (60, 0, 0), 'upper_arm.L': (45, 0, 15), 'hand.L': (60, 0, 0), 'spine': (35, 0, 0), 'chest': (10, 0, 0), 'thigh.L': (-40, 0, 0), 'thigh.R': (30, 0, 0), 'shin.R': (40, 0, 0), 'loc': (0, 0, -.12)},
    {'upper_arm.R': (45, 0, -15), 'hand.R': (60, 0, 0), 'upper_arm.L': (45, 0, 15), 'hand.L': (60, 0, 0), 'spine': (35, 0, 0), 'chest': (10, 0, 0), 'thigh.L': (30, 0, 0), 'thigh.R': (-40, 0, 0), 'shin.L': (40, 0, 0), 'loc': (0, 0, -.12)}, -.1)
# 左手の横薙ぎ（双短剣の 2・4 撃目）
clips['slashL1'] = [(t, mirror_pose(p)) for t, p in clips['slash1']]
clips['slashL2'] = [(t, mirror_pose(p)) for t, p in clips['slash2']]
# 転がる（前転の回転はゲームが行う。ここでは体を丸める）
tuck = {'spine': (40, 0, 0), 'chest': (30, 0, 0), 'head': (30, 0, 0), 'neck': (10, 0, 0), 'thigh.L': (-100, 0, 0), 'thigh.R': (-95, 0, 0), 'shin.L': (125, 0, 0), 'shin.R': (125, 0, 0),
        'upper_arm.R': (-40, 0, 20), 'forearm.R': (-80, 0, 0), 'upper_arm.L': (-40, 0, -20), 'forearm.L': (-90, 0, 0)}
clips['roll'] = [(0, X(P(), {'spine': (20, 0, 0), 'thigh.L': (-30, 0, 0), 'shin.L': (40, 0, 0), 'loc': (0, 0, -.1)})), (.18, tuck), (.75, tuck), (1, P())]
# 盾を構える（左腕だけ使う）
clips['guard'] = [(0, P(upper_arm_L=(-62, 0, -38), forearm_L=(-78, 0, 0), hand_L=(0, 0, 0), chest=(4, 0, -6))), (1, P(upper_arm_L=(-62, 0, -38), forearm_L=(-78, 0, 0), chest=(4, 0, -6)))]
# よろける
clips['stag'] = [(0, P()), (.22, P(spine=(-14, 0, 0), chest=(-14, 0, 6), head=(-24, 0, 0), upper_arm_R=(10, -30, 0), upper_arm_L=(5, 25, 0), loc=(0, .05, -.03))), (1, P())]
# 瓶を飲む（左手を口へ）
drink = P(upper_arm_L=(-55, 0, -85), forearm_L=(-128, 0, 0), hand_L=(-20, 0, 0), head=(-22, 0, 0), chest=(-6, 0, 0))
clips['heal'] = [(0, P()), (.3, drink), (.7, X(drink, {'head': (-6, 0, 0)})), (1, P())]
# とどめ（深く突き、引き抜く）
deep = {'upper_arm.R': (-82, 0, 8), 'forearm.R': (0, 0, 0), 'hand.R': (88, 0, 0), 'upper_arm.L': (-50, 0, -10), 'forearm.L': (-40, 0, 0), 'chest': (16, 0, 14), 'spine': (14, 0, 0),
        'thigh.L': (-38, 0, 0), 'shin.L': (32, 0, 0), 'thigh.R': (22, 0, 0), 'shin.R': (14, 0, 0), 'loc': (0, -.1, -.12)}
clips['crit'] = [(0, P()), (.33, X(P(), {'upper_arm.R': (30, 0, -10), 'forearm.R': (-110, 0, 0), 'hand.R': (85, 0, 0), 'chest': (-4, 0, -28), 'loc': (0, .05, -.04)})),
                 (.45, deep), (.75, deep), (1, P())]
# 倒れる（膝から崩れ、前へ）
clips['death'] = [(0, P()), (.25, P(thigh_L=(-30, 0, 0), thigh_R=(-25, 0, 0), shin_L=(70, 0, 0), shin_R=(65, 0, 0), spine=(20, 0, 0), head=(20, 0, 0), loc=(0, 0, -.3))),
                  (.6, P(thigh_L=(-70, 0, 0), thigh_R=(-65, 0, 0), shin_L=(140, 0, 0), shin_R=(140, 0, 0), spine=(45, 0, 0), chest=(25, 0, 0), head=(30, 0, 0),
                         upper_arm_R=(-20, 0, 0), forearm_R=(-10, 0, 0), upper_arm_L=(-10, 0, 0), forearm_L=(-5, 0, 0), loc=(0, 0, -.5))),
                  (1, P(thigh_L=(-75, 0, 0), thigh_R=(-70, 0, 0), shin_L=(150, 0, 0), shin_R=(150, 0, 0), spine=(70, 0, 0), chest=(30, 0, 0), head=(20, 0, 0),
                        upper_arm_R=(-60, 0, 0), forearm_R=(-10, 0, 0), upper_arm_L=(-50, 0, 0), forearm_L=(-10, 0, 0), loc=(0, -.25, -.62)))]

for name, keys in clips.items():
    clip(arm, name, keys)
arm.animation_data.action = bpy.data.actions['idle']

# ---------- 書き出し ----------
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
body.select_set(True)
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_animations=True, export_animation_mode='ACTIONS',
                          export_force_sampling=True, export_frame_step=2, export_optimize_animation_size=True, export_skins=True,
                          export_vertex_color='ACTIVE', export_yup=True, export_apply=False, export_def_bones=False, export_texcoords=False,
                          export_reset_pose_bones=True)
tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
print('EXPORTED', OUT, 'tris', tris, 'verts', len(body.data.vertices), 'bones', len(arm.data.bones), 'clips', len(clips))

# ---------- 絵（確かめ用） ----------
if RENDER:
    import render_util
    if os.environ.get('PROBE'):
        exec(open(os.environ['PROBE']).read())
        sys.exit(0)
    render_util.turntable_and_poses(arm, body, RENDER, 'hero', poses=[('idle', 0), ('slash1', .37), ('slash1', .45), ('overhead', .3), ('overhead', .45), ('thrust', .45), ('roll', .4), ('heal', .5), ('guard', .5)])
