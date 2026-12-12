"""溺れた聖騎士の動き。体の動きは素材（Quaternius「Universal Animation Library」1・2、CC0）を骨へ移し（ual.py）、
長柄の大刃を握る両手は、胸に対する位置で手で付ける（胸が回れば刃も一緒に回る）。pose.Solver（IK）で一コマずつ解いて打つ。

動きの芯（設定から）
- 聖騎士は、沈んだ聖堂を守って溺れ、鎧の中で異形となった。それでも身に染みた騎士の型は崩れない。
  ふだんは長柄を体の右に立てて持つ（番兵の構え）。背筋を伸ばし、膨れた左腕だけが重く垂れる。
- 歩みは儀礼の歩み（素材の「改まった歩き」）：肩をいからせず、足を真っすぐ前へ運ぶ。刃は立てたまま揺らさない。
- 技は騎士の剣術そのもの：腰から胸、肩、腕、刃の順に回して振る（素材の剣の技の体の運び）。長柄は両手で操る。
  振り切ったあとは、刃の重さを受け止めて構え直す（ここが反撃の隙）。
- 異形の技だけは型が崩れる：掴みかかりは、膨れた左腕を獣のように振りかぶって叩きつける（素材の「屍の引っ掻き」を左右に映す）。
- 後半へ移る咆哮：長柄を床に突き立て、左腕を振り上げて天を仰ぐ（兜が割れるのはゲームが骨 helm_break を外して見せる）。
- 倒れ方：膝をつき、長柄にすがって頭を垂れる。騎士の礼のまま前へ崩れる。

時間の割合：技は 0〜.3 溜め、.3〜.45 振る、.45〜1 戻る（ゲームが技の長さに合わせて伸び縮みさせる）"""
import math, os, copy
import numpy as np
from mathutils import Vector, Quaternion
import pose as PZ
import hero_anim as HA
import ual

V = Vector
LOCO = {}
FPS = 30
M = HA.merge


# ---------------------------------------------------------------- 長柄の持ち方
F0 = V((.03, -.06, 1)).normalized()                 # 立てて持つときの長柄の向き（形を確かめた姿勢と同じ）
U0 = V((0, -1, 0))
U0 = (U0 - F0 * U0.dot(F0)).normalized()


def sf(fwd, roll=0.0):
    """長柄の向き fwd に対する、右手の手のひらの向き。立てた持ち方から最短の回転で向け、roll 度だけ柄のまわりにひねる"""
    f = V(fwd).normalized()
    u = F0.rotation_difference(f) @ U0
    if roll:
        u = Quaternion(f, math.radians(roll)) @ u
    return f, u


def glaive(grip, fwd, roll=0.0, elbow=(-.8, .4, -.3)):
    f, u = sf(fwd, roll)
    return {'grip': tuple(grip), 'fwd': tuple(f), 'up': tuple(u), 'elbow': tuple(elbow), 'elbow_local': False}


def both(P, off=.42, elbow=(.8, .3, -.3)):
    """左手を長柄に添える（off：右手から石突きの側へ何 m。負なら刃の側＝前の手）"""
    R = P['arm.R']
    f, u = V(R['fwd']), V(R['up'])
    P['arm.L'] = {'grip': tuple(V(R['grip']) - f * off), 'fwd': tuple(f), 'up': tuple(-u), 'elbow': tuple(elbow), 'elbow_local': False}
    P['fist.L'] = .95
    P.pop('shoulder.L', None)
    P.pop('shoulder.R', None)
    return P


def chain(*fs):
    def f(P, t):
        for g in fs:
            P = g(P, t)
        return P
    return f


def upright(P, t=0):
    """騎士は振っても背を丸めない：頭は前（敵）を見続け、胸の前屈みを浅くする"""
    x, y, z = P['head_abs']
    P['head_abs'] = (min(max(x, -18), 14), y, z)
    cx, cy, cz = P['chest']
    P['chest'] = (cx * .6 if cx > 0 else cx, cy, cz)
    return P


def keys_to_frames(keys, n, loop=False):
    """[(割合, 姿勢)] を n コマに（Catmull-Rom）"""
    return [(f / FPS, HA.sample(keys, f / n, loop=loop)) for f in range(n + 1)]


# ---------------------------------------------------------------- 基準
class Kit:
    def __init__(self, S):
        HA.STANCE_W = .15
        self.S = S
        B = self.B = HA.Body(S)
        self.RT = ual.Retarget(S, lat=.7)                                        # UAL 1（走り）
        U3 = ual.Source(os.path.join(ual.HERE, 'data', 'ual3.npz'))              # 聖騎士のために取り出した UAL 1・2 の動き
        cat = lambda *ks: np.concatenate([U3.clips[ks[0]]] + [U3.clips[k][1:] for k in ks[1:]])
        U3.clips['SwB'] = cat('Sword_Regular_B', 'Sword_Regular_B_Rec')          # 薙いだあと、構えへ戻るところまで
        d = U3.clips['Sword_Dash']                                               # 溜め突き：沈んだ所で長く止まる
        U3.clips['DashHold'] = np.concatenate([d[:7], np.repeat(d[6:7], 14, 0), d[7:]])
        self.R3 = R3 = ual.Retarget(S, U3, lat=.7)
        # 基準の立ち姿：素材の立ち姿の最初のコマ。膝・肘の向きは技ごとに決めるので外す
        base = R3.pose('Idle_Loop', 0)
        for k in ('leg.L', 'leg.R'):
            base[k].pop('knee', None)
        for k in ('arm.L', 'arm.R'):
            base[k].pop('elbow', None)
            base[k].pop('elbow_local', None)
        B.base = base
        # 番兵の構え：右手で長柄を体の右に立てて持つ（石突きは床のすぐ上）。手の位置は胸に乗せる（歩けば一緒に揺れる）
        self.HOLD = HA.to_chest(B, base, {'arm.R': glaive((-.42, -.28, 1.18), (.03, -.08, 1), elbow=(-.7, .4, -.35))})
        self.st = self.hold(HA.stance(B))

    def hold(self, P, left=True):
        P = HA.put_hold(self.B, P, self.HOLD)
        P['fist.R'] = 1
        if left:
            P['fist.L'] = .45          # 膨れた左手は半ば開いたまま
        return P

    def foot(self, L, x=0, y=0, z=0, pitch=0, yaw=None):
        return self.B.foot(L, (x, y, z), pitch=pitch, yaw=(6 if L == 'L' else -10) if yaw is None else yaw)

    def on_chest(self, P, g, f, roll=0.0, off=None, eR=(-.8, .4, -.3), eL=(.8, .3, -.3), k=1.0):
        """長柄を握る両手を、姿勢 P の胸に乗せて置く。g（握り）・f（刃の向き）・肘の向きは「休みの姿勢の胸」から見た値を、
        世界の座標で書く（体が回れば手も刃も一緒に回る）。off：左手を柄に添える距離（None なら左手は素材のまま）"""
        # 胸の向きのうち、水平のひねりは丸ごと、前後左右の傾きは 3 割だけ手に伝える（深く沈んで胸が前へ倒れても、刃先は敵を指す）
        p, D = HA.hold_frame(self.B, P, .3)
        c0 = self.S.h['chest']
        fc, uc = sf(f, roll)
        R = {'grip': tuple(p + D @ (V(g) - c0)), 'fwd': tuple(D @ fc), 'up': tuple(D @ uc), 'elbow': tuple(D @ V(eR)), 'elbow_local': False}
        P['arm.R'] = R if k >= 1 else HA.plerp(P['arm.R'], R, k)
        P['fist.R'] = 1
        P.pop('shoulder.R', None)
        if off is not None:
            fw, up = V(P['arm.R']['fwd']), V(P['arm.R']['up'])
            Lh = {'grip': tuple(V(P['arm.R']['grip']) - fw * off), 'fwd': tuple(fw), 'up': tuple(-up), 'elbow': tuple(D @ V(eL)), 'elbow_local': False}
            P['arm.L'] = Lh if k >= 1 else HA.plerp(P['arm.L'], Lh, k)
            P['fist.L'] = .95
            P.pop('shoulder.L', None)
        return P


def track(keys):
    """手の狙いの列 [(素材のコマ, {g, f, roll, off, eR, eL})] を、コマ t で読む（なめらかに）"""
    ks = [(t, dict(d)) for t, d in keys]

    def at(t):
        d = HA.sample(ks, t)
        d['f'] = tuple(V(d['f']).normalized())
        return d
    return at


def two(off=.45, eL=None):
    """素材の剣士の右手の握りはそのまま、左手を長柄の後ろ（石突きの側）へ添える"""
    def f(P, t):
        HA.two_hand(P, off)
        if eL:
            P['arm.L']['elbow'] = eL
            P['arm.L']['elbow_local'] = False
        return P
    return f


def tall(k):
    """素材の剣士は低くしゃがみ込んで振る。大きな騎士は膝を深く折らない：腰の沈みを k 倍に"""
    def f(P, t):
        x, y, z = P['hips']['p']
        P['hips']['p'] = (x, y, z * k if z < 0 else z)
        return P
    return f


def swing(K, clip, win, pose, head=.22, tail=.78, frames=120, RT=None, k=.6):
    return HA.asset_attack(K.B, clip, frames=frames, win=win, head=head, tail=tail, RT=RT or K.R3, st=lambda u: K.st,
                           pose=chain(tall(k), pose), guard=False)


# ---------------------------------------------------------------- 立つ・歩く
def idle(K):
    """素材の立ち姿（重心の小さな移し替えと呼吸）に、番兵の構えの手を乗せる。背筋を伸ばし、顎を引く"""
    def ex(P, u):
        P['chest'] = (P['chest'][0] - 2, P['chest'][1], P['chest'][2])
        P['head_abs'] = (P['head_abs'][0] + 4, P['head_abs'][1], P['head_abs'][2])
        return P
    fr = HA.held_loop(K.B, K.R3, 'Idle_Loop', K.HOLD, align=False, fists={'fist.R': 1, 'fist.L': .45}, extra=ex)
    return fr


def walk(K):
    """儀礼の歩み（素材「改まった歩き」）。長柄は立てたまま、胴のひねりを抑えて揺らさない。左腕だけが素材のまま重く振れる"""
    def ex(P, u):
        P['head_abs'] = (P['head_abs'][0] + 3, P['head_abs'][1] * .5, P['head_abs'][2] * .5)
        return P
    return HA.held_loop(K.B, K.R3, 'Walk_Formal_Loop', K.HOLD, fists={'fist.R': 1, 'fist.L': .45}, extra=ex, calm=.55)


def gait(K, dirv, cyc, T, beta=.62, lift=.06, frames=None, side=False):
    """横・後ろへの足どり（素材に無いので手で）。dirv：進む向き（体の座標の (x, y)、前は (0, -1)）。cyc：一周（二歩）の距離"""
    B = K.B
    n = frames or int(round(T * FPS))
    dx, dy = dirv
    out = []
    for f in range(n + 1):
        ph = f / n
        P = copy.deepcopy(K.st)
        for L, off in (('L', 0.0), ('R', .5)):
            q = (ph + off) % 1
            if q < beta:
                s = q / beta
                d = cyc * beta / 2 - cyc * beta * s
                z, pitch = 0.0, 0.0
            else:
                s = (q - beta) / (1 - beta)
                e = .5 - .5 * math.cos(math.pi * s)
                d = -cyc * beta / 2 + cyc * beta * e
                z = lift * math.sin(math.pi * s) ** 1.4
                pitch = 0 if side else 12 * (1 - s) ** 2
            P[f'leg.{L}'] = K.foot(L, -dx * d, -dy * d, z, pitch=pitch, yaw=0 if side else None)
        w2 = math.cos(4 * math.pi * (ph - beta / 2))
        sway = math.sin(2 * math.pi * (ph - beta / 2 + .25))
        hp = P['hips']
        x, y, z = hp['p']
        hp['p'] = (x + .025 * sway, y, z - .02 + .014 * w2)
        rx, ry, rz = hp['r']
        hp['r'] = (rx + 2, ry + 2.5 * sway, rz)
        P['chest'] = (P['chest'][0], P['chest'][1] - sway * 1.5, P['chest'][2])
        out.append((f / FPS, K.hold(P)))
    return out


# ---------------------------------------------------------------- 技：剣士の素材の体に、長柄の両手を乗せる
WB, WC, WO = (5, 9.5, 46), (2, 22, 60), (62, 76, 80, 110)


def combo1(K):
    """一の太刀：右から左への大きな薙ぎ。素材 B（左肩の上から右へ薙ぐ）を左右に映し、両手で長柄を振り抜く"""
    return swing(K, 'SwB', WB, chain(lambda P, t: HA.backhand(P), two(.42), upright), head=.24)


def combo2(K):
    """二の太刀：返しの薙ぎ（左から右）。振り抜いた左の高い所から、踏み込みながら右へ"""
    return swing(K, 'SwB', WB, chain(two(.42), upright), head=.2)


def combo3(K):
    """三の太刀：頭上から叩きつける（素材の重い連続技の、跳ねて打ち下ろす所）。刃が床を割る"""
    return swing(K, 'Sword_Heavy_Combo', WO, chain(two(.38), upright), head=.15, tail=.75)


def spin(K):
    """回転斬り：長柄を水平に寝かせ、体ごと一回転して周りを薙ぎ払う（素材 C の大振り）"""
    return swing(K, 'Sword_Regular_C', WC, chain(two(.42), upright), head=.18, tail=.75)


def lance(K, pulled=0.0):
    """突きの手：右手は腰の右後ろ、左手は前で柄を導く。刃は真っすぐ前（敵）を指し、少し下がる。pulled：さらに引き絞る"""
    return {'g': (-.3, .22 + .22 * pulled, 1.08 + .04 * pulled), 'f': (.04, -1, .02 - .05 * pulled), 'roll': -70, 'off': -.62,
            'eR': (-.6, .7, -.2), 'eL': (.6, -.2, -.7)}


def thrust_keys(K, delay=False):
    sh = 14 if delay else 0          # 溜めの止まる長さ（素材のコマ）
    lo, pu = lance(K), lance(K, 1.0)
    out_ = {'g': (-.16, -.62, 1.22), 'f': (.02, -1, .04), 'roll': -70, 'off': -.6, 'eR': (-.7, .5, -.3), 'eL': (.6, -.2, -.6)}
    ext = M(out_, {'g': (-.12, -.82, 1.2)})
    ks = [(0, M(lo, {'g': (-.34, -.1, 1.2)})), (4, lo), (7, pu)]
    if delay:     # 引き絞って震える（刃先が細かく揺れる）
        for i in range(1, 5):
            s = (-1) ** i
            ks.append((7 + sh * i / 4, M(pu, {'g': (-.3, .46 + .01 * i, 1.12 + .006 * s), 'f': (.04 + .01 * s, -1, -.03)})))
    ks += [(8 + sh, pu), (10 + sh, out_), (12 + sh, ext), (24 + sh, ext), (36 + sh, M(lo, {'g': (-.32, -.12, 1.18)})), (47 + sh, M(lo, {'g': (-.34, -.1, 1.2)}))]
    return track(ks)


def thrust(K):
    """踏み込み突き：素材の剣の駆け込み（右足を大きく前へ、左脚を後ろへ伸ばす低い踏み込み）に、両手の突きを乗せる"""
    tr = thrust_keys(K)

    def pose(P, t):
        d = tr(t)
        return upright(K.on_chest(P, d['g'], d['f'], d['roll'], d['off'], d['eR'], d['eL']))
    return swing(K, 'Sword_Dash', (0, 8, 11, 47), pose, head=.1, tail=.8)


def combo3d(K):
    """三の太刀・溜め突き：沈み込んで長柄を引き絞り、わざと止まる（刃先が震える）。そこから一気に突き出す"""
    tr = thrust_keys(K, True)

    def pose(P, t):
        d = tr(t)
        return upright(K.on_chest(P, d['g'], d['f'], d['roll'], d['off'], d['eR'], d['eL']))
    return swing(K, 'DashHold', (0, 22, 25, 61), pose, head=.08, tail=.8)


def charge(K):
    """突進：低く沈んで長柄を槍のように前へ寝かせ（溜め）、全力で駆ける（素材の全力疾走）。止まると踏ん張って起き上がる"""
    B, R3, RT = K.B, K.R3, K.RT
    n = 120
    ns = RT.n('Sprint_Loop') - 1
    s0 = RT.contact_start('Sprint_Loop')
    lv = lance(K)
    run = M(lv, {'g': (-.26, .05, 1.12), 'f': (.06, -1, .08)})
    out = []
    for f in range(n + 1):
        u = f / n
        if u < .3:          # 沈む：駆け込みの低い構え（素材のコマ 0〜6）
            P = R3.pose('Sword_Dash', 6 * HA.smooth01(u / .3))
            d = HA.plerp(dict(lv, g=(-.34, -.1, 1.2)), lv, HA.smooth01(u / .3))
        elif u < .45:       # 駆ける：全力疾走を一周半
            P = RT.pose('Sprint_Loop', (s0 + (u - .3) / .15 * ns * 1.5) % ns)
            d = run
        else:               # 止まる：低い踏み込みの形から起き上がる（素材のコマ 8〜47）
            k = (u - .45) / .55
            P = R3.pose('Sword_Dash', 8 + 39 * k)
            d = HA.plerp(run, dict(lv, g=(-.34, -.1, 1.2)), HA.smooth01(k))
        P = tall(.7)(P, 0)
        P = upright(K.on_chest(P, d['g'], V(d['f']).normalized(), d['roll'], d['off'], d['eR'], d['eL']))
        if u < .06:
            P = HA.plerp(K.st, P, HA.smooth01(u / .06))
        if u > .8:
            P = HA.plerp(P, K.st, HA.smooth01((u - .8) / .2))
        out.append((f / FPS, P))
    return out


def grab(K):
    """掴みかかり（後半）：膨れた左腕を獣のように振りかぶり、叩きつけて掴む（素材「屍の引っ掻き」を左右に映す）。
    騎士の型が崩れる唯一の技。右手の長柄は後ろへ下げて引きずる"""
    G = {'g': (-.5, .12, 1.02), 'f': (-.2, .35, 1), 'roll': -20, 'off': None, 'eR': (-.8, .3, -.3)}

    def pose(P, t):
        P = HA.mirror(P)
        # 映した右腕（＝素材の左腕）は捨てて、長柄を持たせる。左手は大きく開いて掴む
        K.on_chest(P, G['g'], G['f'], G['roll'], None, G['eR'])
        P['fist.L'] = .1 if t < 19 else .9
        x, y, z = P['head_abs']
        P['head_abs'] = (min(max(x, -20), 25), y, z)
        return P
    return swing(K, 'Zombie_Scratch', (2, 14, 20, 54), pose, head=.12, tail=.8)


def leap(K):
    """跳びかかり：深く沈み、長柄を両手で頭上へ振りかぶりながら跳ぶ。落ちる勢いのまま刃を叩きつけ、着地の衝撃を膝で受ける"""
    st, F = K.st, K.foot
    sw = combo3(K)
    hit = sw[int(.4 * 120)][1]              # 叩きつけの振り下ろした形（素材の体）
    low = sw[int(.47 * 120)][1]
    crouch = both(M(st, {
        'hips': {'p': (0, .1, -.34), 'r': (22, 0, 0)}, 'spine': (10, 0, 0), 'chest': (8, 0, 0), 'head_abs': (2, 0, 0),
        'leg.L': F('L', .02, -.24, 0), 'leg.R': F('R', -.04, .26, 0, pitch=16),
        'arm.R': glaive((-.48, .12, .98), (-.3, .9, -.2), roll=-40, elbow=(-.6, .5, -.4))}), off=.4, elbow=(.4, .2, -.8))
    deep = M(crouch, {'hips': {'p': (0, .12, -.44), 'r': (26, 0, 0)}})
    over = both(M(st, {
        'hips': {'p': (0, .06, .02), 'r': (-6, 0, 0)}, 'spine': (-8, 0, 0), 'chest': (-10, 0, 0), 'head_abs': (-6, 0, 0),
        'leg.L': F('L', .02, -.04, 0, pitch=12), 'leg.R': F('R', -.02, .1, 0, pitch=36),
        'arm.R': glaive((-.16, .2, 2.3), (.05, .8, .55), roll=-180, elbow=(-.8, .2, .3))}), off=.4, elbow=(.8, .2, .3))
    air = M(over, {'hips': {'p': (0, .04, .06), 'r': (-2, 0, 0)},
                   'leg.L': F('L', .02, -.16, .26, pitch=-10), 'leg.R': F('R', -.02, .1, .18, pitch=20)})
    fall = M(air, {'hips': {'p': (0, -.02, .04), 'r': (6, 0, 0)}, 'chest': (4, 0, 0),
                   'leg.L': F('L', .02, -.3, .14), 'leg.R': F('R', -.02, .16, .1, pitch=10)})
    keys = [(0, st), (.14, crouch), (.28, deep), (.31, over), (.36, air), (.41, fall), (.45, hit), (.55, low), (.7, low), (.86, M(st, {'hips': {'p': (0, .02, -.1)}})), (1, st)]
    return keys_to_frames(keys, 120)


# ---------------------------------------------------------------- 咆哮・よろけ・崩れ・倒れる
def roar(K):
    """後半へ：長柄を床へ突き立て、身を縮めて震え（〜.25）、爆ぜる瞬間（.29）に膨れた左腕を振り上げて天を仰ぐ"""
    st, F = K.st, K.foot
    plant = glaive((-.36, -.42, 1.3), (.02, -.05, 1), roll=0, elbow=(-.8, .3, -.3))
    curl = M(st, {
        'hips': {'p': (0, .06, -.18), 'r': (18, 0, 0)}, 'spine': (14, 0, 0), 'chest': (16, 0, -4), 'neck': (10, 0, 0), 'head_abs': (44, 0, 0),
        'leg.L': F('L', .04, -.12, 0), 'leg.R': F('R', -.04, .14, 0),
        'arm.R': plant,
        'arm.L': {'grip': (.16, -.3, 1.62), 'fwd': (-.6, .1, .7), 'up': (-.2, .9, -.3), 'elbow': (.8, -.2, -.3), 'elbow_local': False},
        'fist.L': .9})
    spread = M(st, {
        'hips': {'p': (0, .08, -.1), 'r': (-6, 0, 0)}, 'spine': (-10, 0, 0), 'chest': (-18, 0, 4), 'neck': (-12, 0, 0), 'head_abs': (-46, 0, 6),
        'leg.L': F('L', .04, -.2, 0, yaw=14), 'leg.R': F('R', -.06, .18, 0, yaw=-18),
        'arm.R': glaive((-.4, -.42, 1.36), (.02, -.05, 1), roll=0, elbow=(-.8, .3, -.2)),
        'arm.L': {'grip': (.82, -.25, 2.25), 'fwd': (.4, -.1, .9), 'up': (.3, -.9, -.2), 'elbow': (.6, .4, -.5), 'elbow_local': False},
        'fist.L': .0})
    keys = [(0, st), (.1, M(curl, {'arm.R': glaive((-.4, -.36, 1.3), (.02, -.05, 1))})), (.14, curl)]
    for i, u in enumerate((.18, .22, .26)):
        s = (-1) ** i
        keys.append((u, M(curl, {'chest': (16 + s, s * 2, -4), 'head_abs': (44 + 2 * s, 0, 3 * s), 'hips': {'p': (0, .06, -.19 - .01 * i)}})))
    keys.append((.3, spread))
    for i, u in enumerate((.38, .46, .54, .62, .7)):
        s = (-1) ** i
        keys.append((u, M(spread, {'chest': (-18 + 1.5 * s, s, 4), 'head_abs': (-46 + 2 * s, 0, 6 + 2 * s)})))
    low = M(st, {'hips': {'p': (0, .02, -.1), 'r': (10, 0, 0)}, 'chest': (8, 0, 0), 'head_abs': (6, 0, 0)})
    keys += [(.85, low), (1, st)]
    return keys_to_frames(keys, 57)


def stag(K):
    """よろける：素材の「盾を割られた」仰け反り。長柄は手放さない"""
    fr = []
    n = K.R3.n('Idle_Shield_Break')
    for i in range(n):
        P = K.hold(K.R3.pose('Idle_Shield_Break', i), left=False)
        u = i / (n - 1)
        if u > .75:
            P = HA.plerp(P, K.st, HA.smooth01((u - .75) / .25))
        fr.append((i / FPS, P))
    return fr


def kneel_pose(K, head=40, lean=0.0):
    st, F, B = K.st, K.foot, K.B
    return M(st, {
        'hips': {'p': (0, .12, -.66), 'r': (14 + lean, 0, 4)}, 'spine': (10 + lean * .5, 0, 0), 'chest': (10 + lean * .5, 0, -4), 'neck': (10, 0, 0),
        'head_abs': (head, 0, 6),
        'leg.L': F('L', .02, -.3, 0),
        'leg.R': {'ankle': tuple(B.ank['R'] + V((0, .5, .07))), 'foot': (70, 0, -10), 'toe': -40, 'knee': (0, -1, -.3)},
        'arm.R': glaive((-.34, -.5, .98), (.04, -.12, 1), elbow=(-.8, .3, -.4)),
        'arm.L': {'grip': (.26, -.42, .78), 'fwd': (-.1, -.4, -.9), 'up': (-.8, 0, .3), 'elbow': (.8, .3, -.3), 'elbow_local': False},
        'fist.L': .5})


def stun(K):
    """崩れる（致命の一撃を受ける姿）：片膝をつき、長柄にすがってうなだれる。かすかに揺れる"""
    st = K.st
    knock = M(st, {'hips': {'p': (0, .1, -.1), 'r': (-8, 0, 4)}, 'chest': (-10, 0, 4), 'head_abs': (-18, 0, 6)})
    kn = kneel_pose(K, 52)
    keys = [(0, st), (.06, knock), (.2, kn)]
    for i in range(1, 7):
        s = math.sin(i / 6 * math.pi * 2)
        keys.append((.2 + .8 * i / 6, M(kn, {'head_abs': (52 + 3 * s, 0, 6 - 3 * s), 'chest': (10 + 2 * s, 0, -4)})))
    return keys_to_frames(keys, 75)


def death(K):
    """倒れる：仰け反り、片膝をつき、両手で長柄を握って騎士の礼のまま頭を垂れる。最後に長柄ごと前へ崩れ伏す"""
    st, F, B = K.st, K.foot, K.B
    hit = M(st, {'hips': {'p': (0, .14, -.06), 'r': (-12, 0, 4)}, 'chest': (-16, 0, 4), 'head_abs': (-30, 0, 6),
                 'arm.L': {'grip': (.55, -.2, 1.45), 'fwd': (.5, -.4, .6), 'up': (-.2, -.7, -.7), 'elbow': (.8, .2, -.4), 'elbow_local': False}})
    kn = kneel_pose(K, 30)
    vow = both(M(kn, {'spine': (6, 0, 0), 'chest': (4, 0, 0), 'head_abs': (46, 0, 0),
                      'arm.R': glaive((-.12, -.5, 1.3), (.06, -.18, 1), roll=-50, elbow=(-.8, .2, -.5))}), off=-.1, elbow=(.8, .2, -.5))
    vow2 = M(vow, {'head_abs': (58, 0, 0), 'chest': (8, 0, 0)})
    knees = {'ankle': tuple(B.ank['L'] + V((0, .46, .07))), 'foot': (70, 0, 10), 'toe': -40, 'knee': (0, -1, -.3)}
    fall = both(M(vow, {'hips': {'p': (0, .04, -.86), 'r': (46, 0, 0)}, 'spine': (22, 0, 0), 'chest': (20, 0, 0), 'neck': (14, 0, 0), 'head_abs': (78, 0, 0),
                        'leg.L': knees,
                        'arm.R': glaive((-.14, -.86, .55), (.05, -.8, .55), roll=-50, elbow=(-.8, .2, -.5))}), off=-.1, elbow=(.8, .2, -.5))
    down = both(M(fall, {'hips': {'p': (0, -.02, -.96), 'r': (54, 0, 0)}, 'chest': (22, 0, 0), 'head_abs': (92, 0, 0),
                         'arm.R': glaive((-.14, -1.0, .3), (.05, -.95, .22), roll=-50, elbow=(-.8, .2, -.5))}), off=-.1, elbow=(.8, .2, -.5))
    keys = [(0, st), (.06, hit), (.22, kn), (.4, vow), (.62, vow2), (.84, fall), (1, down)]
    return keys_to_frames(keys, 105)


# ---------------------------------------------------------------- まとめ
def clips(S):
    K = Kit(S)
    C = {}
    C['idle'] = idle(K)
    C['walk'] = walk(K)
    T = (K.R3.n('Walk_Formal_Loop') - 1) / FPS
    cyc = abs(K.R3.foot_speed('Walk_Formal_Loop')) * T
    C['strafeL'] = gait(K, (1, 0), .5, 1.1, beta=.6, lift=.05, side=True)
    C['strafeR'] = gait(K, (-1, 0), .5, 1.1, beta=.6, lift=.05, side=True)
    C['back'] = gait(K, (0, 1), .9, 1.2, lift=.06)
    C['combo1'] = combo1(K)
    C['combo2'] = combo2(K)
    C['combo3'] = combo3(K)
    C['combo3d'] = combo3d(K)
    C['thrust'] = thrust(K)
    C['spin'] = spin(K)
    C['charge'] = charge(K)
    C['leap'] = leap(K)
    C['grab'] = grab(K)
    C['roar'] = roar(K)
    C['stag'] = stag(K)
    C['stun'] = stun(K)
    C['death'] = death(K)
    LOCO.clear()
    LOCO.update(walk=cyc, walkT=T, strafe=.5, strafeT=1.1, back=.9, backT=1.2,
                idle=(len(C['idle']) - 1) / FPS, death=(len(C['death']) - 1) / FPS, roar=(len(C['roar']) - 1) / FPS)
    print('聖騎士の歩幅', {k: round(v, 3) for k, v in LOCO.items()})
    return C


LOOPS = {'idle', 'walk', 'strafeL', 'strafeR', 'back'}
# 確かめ用の絵：(動き, 割合, 向き)
SHOTS = [('idle', 0, 20), ('walk', .25, 70), ('combo1', .3, 20), ('combo1', .4, 20), ('combo2', .3, 20), ('combo2', .4, 20),
         ('combo3', .3, 70), ('combo3', .42, 70), ('combo3d', .29, 70), ('thrust', .4, 70), ('spin', .3, 30), ('spin', .38, 30),
         ('charge', .38, 70), ('leap', .33, 60), ('leap', .45, 60), ('grab', .29, 40), ('grab', .4, 40), ('roar', .45, 20),
         ('stag', .3, 30), ('stun', .6, 40), ('death', .6, 50), ('death', 1, 70)]


def build(arm, S, only=None):
    acts = {}
    for name, fr in clips(S).items():
        if only and name not in only:
            continue
        fr = [(f / FPS, P) for f, (_, P) in enumerate(fr)]
        acts[name] = PZ.write(arm, S, fr, name)
    return acts
