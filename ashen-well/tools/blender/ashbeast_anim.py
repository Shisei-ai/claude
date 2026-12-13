"""獣「灰喰らい」の動き。牛（Quaternius、CC0）の動きを土台に、頭・首・顎・尾・脚へ回転を足して、灰喰らいの技とふるまいを作る。

使い方：
  ashbeast.py が書き出しのときに run() を呼ぶ（SAVE=…blend で骨に結んだ形を保存できる）。
  動きだけ作り直す：python ashbeast_anim.py -- 保存した.blend OUT.glb [確かめの絵の出力先]
    ONLY=gore,bite  その動きだけ作って撮る（書き出さない）

足し方の約束（骨の向きに関係なく、体の向きで言う）
- 体の向き：頭は −Y、+X が獣の左、+Z が上
- +X 回り（pitch）：頭・首は「下を向く」、顎は「開く」、尾は「上がる」、脚は「後ろへ振る」
- +Z 回り（yaw）  ：頭は「左を向く」、尾は「右へ振れる」
- +Y 回り（roll） ：体が右へ傾く
足は脚の骨とは別の骨（IK…と、その子の FF…）で動いているので、脚を変えたら足を脛に付け直す（脛に対する足の向きは土台の動きのまま）。

ふるまいと動きの芯（DESIGN-beasts.md）
- 灰を掘る獣：鼻先を低く構え、匂いを嗅ぎながら歩く。走るときは門歯を前へ向けて頭を下げる
- 突き上げ：頭を灰に沈めて門歯を地面すれすれに構え、首の力で一気にしゃくり上げる
- 噛みつき：口をいっぱいに開けて首を引き、踏み込んで噛み、首を振って引き裂く
- 尾の薙ぎ払い：頭を回る向きへ向けて尾を逆へ溜め、体ごと一回転して尾の棍棒を振り抜く（回るのはゲーム）
- 突進：前足で灰を掻いて頭を下げ（牛の前掻き）、門歯を前に突っ込む
- 潜る：前足で灰を掻き出し、鼻先から沈む（沈むのはゲーム）。出るときは灰を割って伸び上がり、前足で叩きつける
- 灰の息：喉の灰袋を膨らませて頭をもたげ、口を開けて首を左右に振りながら吐く（袋の膨らみはゲーム）
- 咆哮：一度頭を沈めてから、首を振り上げて口を裂けるほど開き、頭を震わせる
- 眠り：灰に半ば潜り（沈めるのはゲーム）、顎を灰に乗せ、尾を体に巻く

技の時間の割合（ゲームの BATK の溜め・放つ・隙の長さの比と同じ。ゲームは段ごとにこの区間を伸び縮みさせて流す）"""
import sys, os, math, json
import bpy
import numpy as np
from mathutils import Vector, Quaternion, Matrix

FPS = 30
# 技ごとの［溜めの終わり, 放つの終わり］（全体を 1 とした割合）
PHASE = {'gore': (.37, .54), 'bite': (.33, .5), 'tail_L': (.32, .56), 'tail_R': (.32, .56), 'breath': (.29, .72)}
X_, Y_, Z_ = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
NECK = ('Neck1', 'Neck2', 'Neck3')
TAIL = tuple(f'Tail{i}' for i in range(1, 8))
LEGS = {'FL': ('FrontUpperLeg.L', 'FrontLowerLeg.L', 'IKFrontLeg.L'), 'FR': ('FrontUpperLeg.R', 'FrontLowerLeg.R', 'IKFrontLeg.R'),
        'BL': ('BackUpperLeg.L', 'BackLowerLeg.L', 'IKBackLeg.L'), 'BR': ('BackUpperLeg.R', 'BackLowerLeg.R', 'IKBackLeg.R')}


def fcurves(act):
    if hasattr(act, 'fcurves'):
        return list(act.fcurves)
    return [fc for ly in act.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def env(u, keys):
    """[(割合, 値), …] を滑らかにつなぐ（区間ごとに smoothstep）"""
    if u <= keys[0][0]:
        return keys[0][1]
    for (u0, v0), (u1, v1) in zip(keys, keys[1:]):
        if u <= u1:
            return v0 + (v1 - v0) * ease((u - u0) / max(u1 - u0, 1e-6))
    return keys[-1][1]


def bump(u, a, b, c, d):
    """a〜b で 0→1、c〜d で 1→0"""
    return ease((u - a) / max(b - a, 1e-6)) * (1 - ease((u - c) / max(d - c, 1e-6)))


class Rig:
    def __init__(self, arm):
        self.arm = arm
        self.names = [pb.name for pb in arm.pose.bones]
        self.rest = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}
        self.cache = {}

    def curves(self, act):
        if act not in self.cache:
            m = {}
            for fc in fcurves(bpy.data.actions[act]):
                if '"' not in fc.data_path:
                    continue
                bn = fc.data_path.split('"')[1]
                m[(bn, fc.data_path.rsplit('.', 1)[1], fc.array_index)] = fc
            a = bpy.data.actions[act]
            self.cache[act] = (m, a.frame_range[0], a.frame_range[1])
        return self.cache[act]

    def base(self, act, u):
        """動き act の割合 u の姿勢：{骨: [位置, 向き]}（骨の基準からの差）"""
        m, f0, f1 = self.curves(act)
        f = f0 + (f1 - f0) * u
        P = {}
        for bn in self.names:
            loc = Vector([m[(bn, 'location', i)].evaluate(f) if (bn, 'location', i) in m else 0.0 for i in range(3)])
            q = Quaternion([m[(bn, 'rotation_quaternion', i)].evaluate(f) if (bn, 'rotation_quaternion', i) in m else (1.0 if i == 0 else 0.0)
                            for i in range(4)])
            q.normalize()
            P[bn] = [loc, q]
        return P

    def rot(self, P, bn, axis, deg):
        """骨 bn を、体の向きの軸 axis のまわりに deg 度（親の姿勢に乗って）回す"""
        if not deg:
            return
        ax = self.rest[bn].inverted() @ Vector(axis)
        P[bn][1] = Quaternion(ax, math.radians(deg)) @ P[bn][1]

    def move(self, P, bn, d):
        """骨 bn（根の骨）を、体の向きで d（m）動かす"""
        P[bn][0] = P[bn][0] + self.rest[bn].inverted() @ Vector(d)


def blend(A, B, w):
    if w <= 0:
        return A
    out = {}
    for k in A:
        q = A[k][1].slerp(B[k][1], w) if A[k][1].dot(B[k][1]) >= 0 else A[k][1].slerp(-B[k][1], w)
        out[k] = [A[k][0].lerp(B[k][0], w), q]
    return out


def copyP(P):
    return {k: [v[0].copy(), v[1].copy()] for k, v in P.items()}


# ---------------------------------------------------------------- 体の部分ごとの足し算
def neck(R, P, dn=0.0, yaw=0.0, head=None, hyaw=None, chest=0.0):
    """首を dn 度下へ（三つの首の骨に分ける）、yaw 度左へ。頭は head（既定は dn の 1.2 倍）"""
    for b in NECK:
        R.rot(P, b, X_, dn / 3)
        R.rot(P, b, Z_, yaw / 3)
    R.rot(P, 'Head', X_, dn * 1.2 if head is None else head)
    R.rot(P, 'Head', Z_, yaw * .5 if hyaw is None else hyaw)
    R.rot(P, 'Torso3', X_, chest)


def jaw(R, P, deg):
    R.rot(P, 'Jaw', X_, deg)


def tail(R, P, yaw=0.0, up=0.0, wave=0.0, ph=0.0, k=.6):
    """尾：各節 yaw 度右へ・up 度上へ。wave は付け根から先へ伝わる波（節ごとに位相を k ずらす）"""
    for i, b in enumerate(TAIL):
        w = .6 + .4 * i / 6
        R.rot(P, b, Z_, yaw * w + wave * math.sin(ph - i * k))
        R.rot(P, b, X_, up)


def leg(R, P, key, upper=0.0, lower=0.0):
    """脚：上の骨を upper 度後ろへ、下の骨を lower 度後ろへ（膝・肘の曲げ）"""
    u, l, _ = LEGS[key]
    R.rot(P, u, X_, upper)
    R.rot(P, l, X_, lower)


# ---------------------------------------------------------------- 一つの動きを打つ
class Clip:
    def __init__(self, name, n, fn, loop=False, base_legs=None):
        self.name, self.n, self.fn, self.loop = name, n, fn, loop


def apply_pose(R, P):
    for pb in R.arm.pose.bones:
        loc, q = P[pb.name]
        pb.location = loc
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = q


def feet_follow(R, P, Pbase):
    """脚を変えた分だけ、足（IK… の骨）を脛に付け直す。土台の姿勢での脛→足の関係を保つ"""
    arm = R.arm
    apply_pose(R, Pbase)
    bpy.context.view_layer.update()
    rel = {}
    for k, (u, l, ik) in LEGS.items():
        rel[k] = arm.pose.bones[l].matrix.inverted() @ arm.pose.bones[ik].matrix
    apply_pose(R, P)
    bpy.context.view_layer.update()
    for k, (u, l, ik) in LEGS.items():
        want = arm.pose.bones[l].matrix @ rel[k]
        cur = arm.pose.bones[ik].matrix
        if (want.translation - cur.translation).length < 1e-4 and want.to_quaternion().rotation_difference(cur.to_quaternion()).angle < 1e-3:
            continue
        pb = arm.pose.bones[ik]
        pb.matrix = want
        bpy.context.view_layer.update()
        P[ik] = [pb.location.copy(), pb.rotation_quaternion.copy()]


def write(R, name, frames):
    """frames：[{骨: [位置, 向き]}…] を、動き name として打つ（30 コマ毎秒）"""
    arm = R.arm
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    ad = arm.animation_data or arm.animation_data_create()
    ad.action = act
    if hasattr(ad, 'action_slot') and ad.action_slot is None:
        try:
            ad.action_slot = act.slots.new('OBJECT', arm.name) if not len(act.slots) else act.slots[0]
        except Exception:
            pass
    n = len(frames)
    t = np.arange(n, dtype=np.float32)
    for bn in R.names:
        L = np.array([list(f[bn][0]) for f in frames], np.float32)
        Qs = [f[bn][1].copy() for f in frames]
        for i in range(1, n):                       # 向きの符号をそろえる（補間が遠回りしないように）
            if Qs[i].dot(Qs[i - 1]) < 0:
                Qs[i] = -Qs[i]
        Qa = np.array([list(q) for q in Qs], np.float32)
        for prop, arr in (('location', L), ('rotation_quaternion', Qa)):
            if np.abs(arr - arr[0]).max() < 1e-6 and (prop == 'location' and np.abs(arr[0]).max() < 1e-6 or
                                                     prop != 'location' and np.abs(arr[0] - [1, 0, 0, 0]).max() < 1e-6):
                continue                             # 動かず基準のまま
            for i in range(arr.shape[1]):
                dp = f'pose.bones["{bn}"].{prop}'
                if hasattr(act, 'fcurve_ensure_for_datablock'):
                    fc = act.fcurve_ensure_for_datablock(arm, dp, index=i, group_name=bn)
                else:
                    fc = act.fcurves.new(dp, index=i, action_group=bn)
                fc.keyframe_points.add(n)
                fc.keyframe_points.foreach_set('co', np.c_[t, arr[:, i]].ravel())
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'
                fc.update()
    return act


def make(R, clip):
    n = clip.n
    frames = []
    for i in range(n):
        u = i / (n - 1)
        out = clip.fn(R, u)
        if isinstance(out, tuple):
            P, Pb = out
            feet_follow(R, P, Pb)
        else:
            P = out
        frames.append(P)
    if clip.loop:                                    # 輪にする：終わりを始めにそろえる
        frames[-1] = copyP(frames[0])
    return write(R, clip.name, frames)


# ---------------------------------------------------------------- 動きの中身
TAU = math.tau


def c_idle(R, u):
    P = R.base('Idle', u)
    neck(R, P, dn=4 + 1.5 * math.sin(TAU * u))
    jaw(R, P, 2 + 1.5 * math.sin(TAU * u * 2))
    tail(R, P, wave=5, ph=TAU * u, up=-1 + 2 * math.sin(TAU * u * 2))
    return P


def c_sniff(R, u):
    P = R.base('Idle_Headlow', u)
    neck(R, P, dn=-4, yaw=18 * math.sin(TAU * u), head=2 * math.sin(TAU * u * 9))   # 首を左右へ振り、鼻先を小刻みに
    jaw(R, P, 1 + 2 * max(0, math.sin(TAU * u * 9)))
    tail(R, P, wave=6, ph=TAU * u * 2)
    return P


def c_walk(R, u):
    P = R.base('Walk', u)
    neck(R, P, dn=5 + 3 * math.sin(TAU * u * 2))
    jaw(R, P, 3)
    tail(R, P, wave=9, ph=TAU * u, up=-2)
    return P


def c_limp(R, u):
    P = R.base('Walk', u)
    neck(R, P, dn=16 + 4 * math.sin(TAU * u * 2))
    jaw(R, P, 12)
    R.rot(P, 'Body', Y_, 5 * math.sin(TAU * u))                      # 片脚をかばって体が傾く
    tail(R, P, wave=4, ph=TAU * u, up=-6)
    Pb = copyP(P)
    leg(R, P, 'BL', upper=-8 * max(0, math.sin(TAU * u)), lower=14 * max(0, math.sin(TAU * u)))   # 左後ろ脚を浮かせ気味に
    return P, Pb


def c_run(R, u):
    P = R.base('Gallop', u)
    neck(R, P, dn=10 + 3 * math.sin(TAU * u))
    jaw(R, P, 9)
    tail(R, P, wave=6, ph=TAU * u, up=5)
    return P


def c_charge(R, u):
    """突進：門歯を前へ突き出して頭を低く。尾は後ろへ真っすぐ"""
    P = R.base('Gallop', u)
    neck(R, P, dn=22 + 2 * math.sin(TAU * u), head=12, chest=4)
    jaw(R, P, 12)
    tail(R, P, wave=3, ph=TAU * u, up=8)
    return P


def c_charge_wind(R, u):
    """前掻き：右の前足で灰を二度掻き、頭を下げて構える"""
    P = R.base('Idle', u * .3)
    neck(R, P, dn=18 + 3 * math.sin(TAU * u * 2), head=14, chest=3)
    jaw(R, P, 8)
    tail(R, P, wave=12, ph=TAU * u * 2, up=4)
    Pb = copyP(P)
    s = math.sin(TAU * u * 2)
    leg(R, P, 'FR', upper=-12 + 26 * s, lower=-8 + 34 * max(0, -s))    # 前へ伸ばし、後ろへ掻く（戻すときに肘を畳む）
    return P, Pb


def c_eat(R, u):
    P = R.base('Eating', u)
    neck(R, P, dn=-6)                               # 牛の食べ方より少し浅く（大きな頭が灰に埋まらないように）
    jaw(R, P, 6 + 10 * max(0, math.sin(TAU * u * 14)))
    tail(R, P, wave=5, ph=TAU * u * 3)
    return P


def c_roar(R, u):
    P = R.base('Idle', 0)
    gather = bump(u, 0, .18, .2, .3)
    up = bump(u, .2, .3, .8, .97)
    shake = math.sin(TAU * u * 11) * bump(u, .3, .38, .72, .85)
    neck(R, P, dn=12 * gather - 12 * up, head=10 * gather + 4 * up, chest=-6 * up, yaw=5 * shake, hyaw=7 * shake)   # 頭は前へ向けたまま、口を裂けるほど開く
    jaw(R, P, 4 * gather + 46 * up + 4 * shake)
    tail(R, P, up=4 * up, wave=10 * up, ph=TAU * u * 4)
    Pb = copyP(P)
    for k in ('FL', 'FR'):                          # 前脚を突っ張る
        leg(R, P, k, upper=-6 * up, lower=4 * up)
    return P, Pb


def c_gore(R, u):
    """突き上げ：溜め（〜.37）で頭を灰すれすれに沈め、放つ（〜.54）でしゃくり上げる"""
    W, S = PHASE['gore']
    P = R.base('Idle', 0)
    low = env(u, [(0, 0), (W * .8, 1), (W, 1.05), (W + .04, .2), (S, -1), (S + .12, -1.05), (1, 0)])
    dn = 26 * low if low > 0 else 24 * low
    neck(R, P, dn=dn, head=(16 if low > 0 else 14) * low, chest=(6 if low > 0 else 8) * low)
    jaw(R, P, 4 + 12 * bump(u, W, W + .05, S, S + .2))
    R.move(P, 'Body', (0, .2 * max(low, 0) - .28 * max(-low, 0), -.12 * max(low, 0) + .06 * max(-low, 0)))
    tail(R, P, up=3 + 5 * max(-low, 0), wave=6, ph=TAU * u * 2)
    Pb = copyP(P)
    for k in ('FL', 'FR'):
        leg(R, P, k, upper=-8 * max(low, 0), lower=10 * max(low, 0))     # 構えで前脚を踏ん張る
    for k in ('BL', 'BR'):
        leg(R, P, k, upper=10 * max(-low, 0))                             # しゃくる瞬間に後ろ脚で蹴る
    return P, Pb


def c_bite(R, u):
    """噛みつき：首を引いて口を開け（〜.33）、踏み込んで噛み（〜.5）、首を振って引き裂く"""
    W, S = PHASE['bite']
    P = R.base('Idle', 0)
    back = bump(u, 0, W * .85, W, W + .06)
    lunge = bump(u, W, W + .1, S + .05, S + .3)
    tear = math.sin(TAU * (u - S) * 3) * bump(u, S, S + .05, S + .25, S + .35)
    neck(R, P, dn=-14 * back + 14 * lunge, head=-10 * back + 12 * lunge, chest=-4 * back + 6 * lunge, yaw=10 * tear, hyaw=14 * tear)
    jaw(R, P, env(u, [(0, 2), (W * .8, 36), (W + .06, 36), (W + .12, 0), (S + .3, 0), (1, 2)]))
    R.move(P, 'Body', (0, .15 * back - .35 * lunge, 0))
    tail(R, P, wave=8, ph=TAU * u * 2, up=2)
    return P


def mk_tail(d):
    """尾の薙ぎ払い（d=+1 左回り、-1 右回り）：頭を回る向きへ、尾を逆へ溜め、回りながら振り抜く"""
    def fn(R, u):
        W, S = PHASE['tail_L']
        P = R.base('Idle', 0)
        spin = bump(u, W, W + .05, S, S + .1)
        if spin > 0:
            P = blend(P, R.base('Gallop', ((u - W) / (S - W) * 2) % 1), .55 * spin)   # 回るあいだ足を運ぶ
        wind = bump(u, 0, W * .9, W, W + .08)
        neck(R, P, dn=8 * wind + 6 * spin, yaw=d * (18 * wind + 24 * spin), hyaw=d * (12 * wind + 16 * spin))
        jaw(R, P, 6 + 14 * spin)
        lash = env(u, [(0, 0), (W, -1), (W + .05, -1.1), (S * .9, .9), (S + .06, 1.1), (1, 0)])   # 溜めで逆へ、振り抜いて回る向きへ
        tail(R, P, yaw=d * 9 * lash, up=2 + 6 * (wind + spin), wave=4, ph=TAU * u * 3)
        R.rot(P, 'Body', Y_, -d * 7 * spin)                                 # 回る内側へ傾く
        return P
    return fn


def c_breath(R, u):
    """灰の息：頭をもたげて吸い（〜.29）、口を開けて首を左右に振りながら吐く（〜.72）"""
    W, S = PHASE['breath']
    P = R.base('Idle', 0)
    inh = bump(u, 0, W * .9, W, W + .05)
    blow = bump(u, W, W + .04, S, S + .1)
    sweep = math.sin(TAU * (u - W) / (S - W)) * blow
    neck(R, P, dn=-20 * inh + 6 * blow, head=-14 * inh + 6 * blow, chest=-7 * inh + 2 * blow, yaw=16 * sweep, hyaw=8 * sweep)
    jaw(R, P, 2 + 40 * blow + 3 * math.sin(TAU * u * 15) * blow)
    R.move(P, 'Body', (0, .1 * inh - .12 * blow, 0))
    tail(R, P, up=3 * inh, wave=5, ph=TAU * u * 2)
    return P


def c_dig(R, u):
    """前足で灰を掻き出し、鼻先から沈む（輪）"""
    P = R.base('Idle', 0)
    neck(R, P, dn=26, head=20, chest=7)
    jaw(R, P, 6)
    R.move(P, 'Body', (0, .1, -.1))
    tail(R, P, up=6, wave=10, ph=TAU * u * 2)
    Pb = copyP(P)
    for k, ph in (('FL', 0), ('FR', .5)):
        s = math.sin(TAU * (u + ph))
        leg(R, P, k, upper=-14 + 30 * s, lower=10 + 30 * max(0, -s))
    return P, Pb


def c_emerge(R, u):
    """灰を割って伸び上がり（〜.35）、前足で叩きつけ（〜.55）、構え直す"""
    P = R.base('Idle', 0)
    rise = bump(u, 0, .32, .36, .5)
    slam = bump(u, .4, .5, .55, .8)
    R.rot(P, 'Body', X_, -14 * rise + 3 * slam)                          # 前を持ち上げる
    R.move(P, 'Body', (0, .3 * rise, .35 * rise - .08 * slam))
    neck(R, P, dn=-14 * rise + 18 * slam, head=-16 * rise + 10 * slam, chest=-6 * rise)
    jaw(R, P, 40 * rise + 18 * slam)
    tail(R, P, up=10 * rise, wave=12 * (rise + slam), ph=TAU * u * 3)
    Pb = copyP(P)
    for k in ('FL', 'FR'):
        leg(R, P, k, upper=-40 * rise, lower=50 * rise)                  # 前足を振り上げる
    return P, Pb


def c_down(R, u):
    """柱にぶつかって倒れる：牛の倒れ方を途中まで（横倒し）"""
    P = R.base('Death', min(1, ease(u) * 1.0))
    jaw(R, P, 22 * ease(u))
    tail(R, P, up=-3 * u)
    return P


def c_down_loop(R, u):
    """倒れたまま、脚で灰を掻いてもがく（輪）"""
    P = R.base('Death', 1)
    lift = max(0, math.sin(TAU * u)) ** 2
    neck(R, P, dn=-14 * lift)
    jaw(R, P, 18 + 10 * math.sin(TAU * u * 2))
    tail(R, P, wave=8, ph=TAU * u * 2)
    R.rot(P, 'Torso2', X_, 2 * math.sin(TAU * u * 3))
    Pb = copyP(P)
    for k, ph in (('FL', 0), ('FR', .3), ('BL', .55), ('BR', .8)):
        s = math.sin(TAU * (u * 2 + ph))
        leg(R, P, k, upper=16 * s, lower=12 * max(0, s))
    return P, Pb


def c_getup(R, u):
    P = R.base('Death', 1 - ease(u))
    jaw(R, P, 18 * (1 - u))
    neck(R, P, dn=-8 * bump(u, .2, .5, .7, 1))
    return P


def mk_flinch(src, side):
    def fn(R, u):
        P = R.base(src, u)
        b = bump(u, 0, .15, .4, 1)
        jaw(R, P, 24 * b)
        neck(R, P, dn=-8 * b, yaw=side * 12 * b)
        tail(R, P, up=6 * b, yaw=-side * 4 * b)
        return P
    return fn


def c_tired(R, u):
    P = R.base('Idle_Headlow', u)
    neck(R, P, dn=4)
    jaw(R, P, 16 + 6 * math.sin(TAU * u * 4))                 # 口を開けて喘ぐ
    R.rot(P, 'Torso3', X_, 2.5 * math.sin(TAU * u * 4))
    R.rot(P, 'Torso2', X_, -1.5 * math.sin(TAU * u * 4))
    tail(R, P, up=-5, wave=3, ph=TAU * u)
    return P


def c_sleep(R, u):
    """灰に半ば潜って眠る（体を沈めるのはゲーム）：顎を灰に乗せ、尾を体に巻き、ゆっくり息をする"""
    P = R.base('Idle_Headlow', 0)
    br = math.sin(TAU * u)
    neck(R, P, dn=6 + 1.5 * br, head=8)
    jaw(R, P, 1)
    R.rot(P, 'Torso2', X_, 1.2 * br)
    R.rot(P, 'Torso3', X_, -1.2 * br)
    tail(R, P, yaw=12, up=-3, wave=1.5, ph=TAU * u)
    return P


def c_death(R, u):
    P = R.base('Death', ease(min(1, u * 1.15)))
    jaw(R, P, 30 * ease(u))
    neck(R, P, dn=-10 * bump(u, .1, .3, .4, .7))           # 最後に一度頭をもたげて、崩れる
    tail(R, P, up=-4 * u)
    return P


def clips():
    return [Clip('idle', 100, c_idle, loop=True), Clip('sniff', 100, c_sniff, loop=True), Clip('walk', 36, c_walk, loop=True),
            Clip('limp', 36, c_limp, loop=True), Clip('run', 19, c_run, loop=True), Clip('charge', 19, c_charge, loop=True),
            Clip('charge_wind', 30, c_charge_wind, loop=True), Clip('eat', 181, c_eat, loop=True), Clip('roar', 60, c_roar),
            Clip('gore', 90, c_gore), Clip('bite', 75, c_bite), Clip('tail_L', 75, mk_tail(1)), Clip('tail_R', 75, mk_tail(-1)),
            Clip('breath', 120, c_breath), Clip('dig', 17, c_dig, loop=True), Clip('emerge', 51, c_emerge), Clip('down', 30, c_down),
            Clip('down_loop', 60, c_down_loop, loop=True), Clip('getup', 36, c_getup), Clip('flinch1', 21, mk_flinch('Idle_HitReact1', 1)),
            Clip('flinch2', 21, mk_flinch('Idle_HitReact2', -1)), Clip('tired', 60, c_tired, loop=True), Clip('sleep', 150, c_sleep, loop=True),
            Clip('death', 45, c_death)]


# ---------------------------------------------------------------- 確かめの絵
CHECK = {'idle': (0, .5), 'sniff': (.25, .75), 'walk': (0, .25, .5, .75), 'run': (0, .33, .66), 'charge': (0, .5), 'charge_wind': (0, .25, .5, .75),
         'eat': (0, .3, .6), 'roar': (.15, .4, .6), 'gore': (0, .3, .45, .54, .7), 'bite': (.3, .42, .5, .65), 'tail_L': (.3, .45, .55),
         'breath': (.28, .45, .6), 'dig': (0, .5), 'emerge': (.1, .33, .5, .7), 'down': (.5, 1), 'down_loop': (0, .5), 'getup': (.5,),
         'flinch1': (.3,), 'tired': (0,), 'sleep': (0,), 'death': (.5, 1), 'limp': (0, .5)}


def shots(arm, names, out, log, ang=65, dist=9.0, res=380, samples=8):
    import studio
    os.makedirs(out, exist_ok=True)
    sc, cam = studio.stage(samples=samples, res=(res, res))
    fl = bpy.data.objects['floor']
    for nm in (() if fl.get('big') else ('key', 'rim', 'fill')):
        lo = bpy.data.objects[nm]
        lo.location = Vector(lo.location) * 2.4
        lo.data.energy *= 5.5
        lo.data.size *= 2.2
        lo.rotation_euler = (Vector((0, 0, 1.4)) - lo.location).to_track_quat('-Z', 'Y').to_euler()
    fl.scale, fl['big'] = (3.2, 3.2, 1), 1
    sc.view_settings.exposure = float(os.environ.get('EXPO', -.3))
    cam.data.lens = 40
    ad = arm.animation_data
    fs = []
    for nm in names:
        act = bpy.data.actions[nm]
        ad.action = act
        if hasattr(ad, 'action_slot') and len(act.slots):
            ad.action_slot = act.slots[0]
        f0, f1 = act.frame_range
        for u in CHECK.get(nm, (0, .5)):
            f = f0 + (f1 - f0) * u
            sc.frame_set(int(f), subframe=f - int(f))
            a = math.radians(ang)
            tg = Vector((0, -1.0, 1.2))
            cam.location = tg + Vector((math.sin(a) * dist, -math.cos(a) * dist, .9))
            cam.rotation_euler = (tg - cam.location).to_track_quat('-Z', 'Y').to_euler()
            p = os.path.join(out, f'{nm}_{int(u * 100):03d}.png')
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            fs.append(p)
    studio.sheet(fs, 5, os.path.join(out, 'anims.png'))
    log('絵（動き）', len(fs))
    return fs


def build(arm, only=None, log=print):
    R = Rig(arm)
    made = []
    for c in clips():
        if only and c.name not in only:
            continue
        make(R, c)
        made.append(c.name)
    log('動き', made)
    return made


def run(arm, body, OUT, RENDER, log=print):
    only = [s for s in os.environ.get('ONLY', '').split(',') if s]
    mods = [m for m in body.modifiers if m.type == 'ARMATURE']
    for m in mods:
        m.show_viewport = False                   # 姿勢を解くあいだは形を変形しない（速さのため）
    made = build(arm, only, log)
    for m in mods:
        m.show_viewport = True
    if RENDER:
        shots(arm, made, RENDER, log)
    if only or not OUT:
        return
    # 牛の元の動きは書き出さない（灰喰らいの動きだけ）
    for a in list(bpy.data.actions):
        if a.name not in made:
            bpy.data.actions.remove(a)
    ad = arm.animation_data
    ad.action = bpy.data.actions['idle']
    if hasattr(ad, 'action_slot') and len(ad.action.slots):
        ad.action_slot = ad.action.slots[0]
    arm['phase'] = json.dumps(PHASE)
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = arm
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', use_selection=True, export_animations=True,
                              export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=1,
                              export_optimize_animation_size=True, export_skins=True, export_yup=True, export_apply=False,
                              export_def_bones=False, export_texcoords=True, export_normals=True, export_vertex_color='NONE',
                              export_reset_pose_bones=True, export_image_format='WEBP', export_image_quality=82, export_extras=True,
                              export_tangents=False, export_materials='EXPORT')
    log('書き出し', OUT, os.path.getsize(OUT) // 1024, 'KB')


if __name__ == '__main__':
    import time
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    a = sys.argv[sys.argv.index('--') + 1:]
    T0 = time.time()
    lg = lambda *x: print(f'[{time.time() - T0:6.1f}s]', *x, flush=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a[0]))
    arm_ = bpy.data.objects['ash_rig']
    body_ = bpy.data.objects['ashbeast']
    run(arm_, body_, a[1] if len(a) > 1 and a[1] != '-' else None, a[2] if len(a) > 2 else None, lg)
