"""最初の灯持ちの動き。体の動きは素材（Quaternius「Universal Animation Library」1・2、CC0）を骨へ移し（ual.py）、
右手の長剣は素材の手のまま、焔の技は手でキーを打つ。pose.Solver（IK）で一コマずつ解いて打つ。

動きの芯（設定から）
- 最初の灯持ちは、自分の名をすべて火に注ぎ、火を消さずにおいた者。主人公と同じ道を先に歩いた「灯持ち」なので、
  剣は主人公と同じ流派（同じ素材の振り）を、より長く、より重く、より鋭く振る。
- 右腕は焔の鎧。剣を握ったまま、焔そのものを武器にする（剣を床へ突き立てて火の環、剣を天へ掲げて火柱、
  剣を振り抜いて火の玉、床を擦り上げて地を這う蒼い波）。左腕は外套の下に垂らしたまま、決して見せない。
- 立ち姿：背を伸ばし、わずかに顎を引いて見下ろす。剣は右の腰の脇に下げ、切っ先を前の床へ。歩みは改まった歩き。
- 倒れ方：膝をつき、剣を床へ突き立てて手を離し、腰の灯を外して差し出す（物語の結末とつながる）。

技（ゲームの f_*）と動き
  十太刀 c1〜c10：主人公と同じ素材の連なり（Sword_Regular_Combo の四振り → Sword_Regular_C の一回転 →
                  Sword_Heavy_Combo の三振り → 溜めた踏み込み突き → 跳ねて叩きつける大振り）。
                  一振りの終わりの姿が次の振りの始まりの姿になるよう、同じ素材の続きのコマから切り出す（連なりが途切れず流れる）
  quick 焔払い  ：素材「鉤打ち」の速い振り。焔の腕が爆ぜる（隙を潰す技）
  raid 灯渡り    ：低く沈んで床を滑るように駆け、突き上げる（こちらの隙を咎める急襲）
  leap 跳び斬り  ：素材「忍びの跳躍」で高く跳び、頭上から叩きつける
  nova 原初の灯  ：剣を高く掲げ、片膝をついて床へ突き立てる。蒼い火の環が全方位へ広がる
  pillar 火柱    ：剣を天へ掲げ、敵へ振り下ろして指す。足もとから火柱が噴き上がる
  orbs 火の玉    ：素材「上手投げ」の体で剣を振り抜き、火の玉を扇に放つ
  wave 蒼い波    ：素材の斬り上げで床を擦り上げ、地を這う波
  impale 串刺し  ：深く踏み込んで突き入れ、焔が刃を伝って爆ぜる（掴み技）
  delay 溜め斬り ：頭上で長く溜め、遅れて叩きつける（司祭の溜め）

時間の割合：技は 0〜.3 溜め、.3〜.45 振る、.45〜1 戻る（ゲームが技の長さに合わせて伸び縮みさせる）"""
import math, os, copy
import numpy as np
from mathutils import Vector, Quaternion, Matrix
import pose as PZ
import hero_anim as HA
import ual

V = Vector
LOCO = {}
FPS = 30
M = HA.merge
GL = 1.8             # 剣の長さ（刃先が床へ入らないように見る長さ）


def arm(g, f, u, e):
    f = V(f).normalized()
    u = V(u)
    u = (u - f * u.dot(f)).normalized()
    return {'grip': tuple(g), 'fwd': tuple(f), 'up': tuple(u), 'elbow': tuple(V(e).normalized()), 'elbow_local': False}


# ---------------------------------------------------------------- 持ち方（休みの姿勢の世界の座標。体の背丈 2.29m）
G0 = V((-.36, -.13, 1.46))
HOLD = arm(G0, V((-.55, -1.45, .12)) - G0, (-1, -.15, .3), (-.35, .9, 0))       # 剣を右の腰の脇に下げ、切っ先を前の床へ
LEFT = arm((.27, -.06, 1.2), (.02, -.1, -1), (-1, 0, 0), (.3, .9, -.1))           # 左腕は外套の下に、体に沿って垂らす


class Kit:
    def __init__(self, S):
        HA.STANCE_W = .15
        self.S = S
        B = self.B = HA.Body(S)
        self.RT = ual.Retarget(S, lat=.7)                                            # UAL 1
        U2 = ual.Source(os.path.join(ual.HERE, 'data', 'ual2.npz'))
        U2.clips['RiseA'] = np.concatenate([U2.clips['Sword_Regular_A'], U2.clips['Sword_Regular_A_Rec'][1:]])
        self.R2 = ual.Retarget(S, U2, lat=.7)                                        # UAL 2（剣・投げ）
        U3 = ual.Source(os.path.join(ual.HERE, 'data', 'ual3.npz'))
        self.R3 = R3 = ual.Retarget(S, U3, lat=.7)                                   # 改まった歩き・盾を割られる
        U4 = ual.Source(os.path.join(ual.HERE, 'data', 'ual4.npz'))
        self.R4 = ual.Retarget(S, U4, lat=.7)                                        # 剣の連なり・跳躍・膝をつく・灯を掲げる
        base = R3.pose('Idle_Loop', 0)
        for k in ('leg.L', 'leg.R'):
            base[k].pop('knee', None)
        for k in ('arm.L', 'arm.R'):
            base[k].pop('elbow', None)
            base[k].pop('elbow_local', None)
        B.base = base
        self.H = HA.to_chest(B, base, {'arm.R': HOLD, 'arm.L': LEFT})
        self.st = self.hold(noble(HA.stance(B)))

    def hold(self, P, k=1.0):
        P = HA.put_hold(self.B, P, self.H, k=k)
        P['fist.R'] = 1
        P['fist.L'] = .35
        return P

    def left(self, P, k=1.0):
        """左腕は外套の下に垂らしたまま（素材の左腕の振りは使わない：外套を突き破る）"""
        HA.put_hold(self.B, P, {'arm.L': self.H['arm.L']}, k=k)
        P['fist.L'] = .35
        return P

    def foot(self, L, x=0, y=0, z=0, pitch=0, yaw=None):
        return self.B.foot(L, (x, y, z), pitch=pitch, yaw=(6 if L == 'L' else -12) if yaw is None else yaw)

    def right(self, P, g, f, u, e, fist=1.0, stiff=.3):
        """右手を胸に乗せて置く（g・f・u・e は休みの姿勢の世界の座標で書く。体がひねれば一緒に回る）"""
        p, D = HA.hold_frame(self.B, P, stiff)
        c0 = self.S.h['chest']
        a = arm(g, f, u, e)
        P['arm.R'] = {'grip': tuple(p + D @ (V(a['grip']) - c0)), 'fwd': tuple(D @ V(a['fwd'])), 'up': tuple(D @ V(a['up'])),
                      'elbow': tuple(D @ V(a['elbow'])), 'elbow_local': False}
        P['fist.R'] = fist
        P.pop('shoulder.R', None)
        return P


def noble(P, t=0):
    """背を伸ばし、わずかに顎を引いて見下ろす（深い頭巾の奥から）"""
    cx, cy, cz = P['chest']
    P['chest'] = (cx - 2, cy, cz)
    x, y, z = P['head_abs']
    P['head_abs'] = (min(max(x + 6, -14), 18), y, z)
    return P


def upright(P, t=0):
    """素材の剣士は低く振るとき床を見下ろし、背を丸める。頭は敵を見据え、胸の前屈みは 3 割浅く"""
    x, y, z = P['head_abs']
    P['head_abs'] = (min(max(x, -18), 14), y, z)
    cx, cy, cz = P['chest']
    P['chest'] = (cx * .7 if cx > 0 else cx, cy, cz)
    return P


def sink(k):
    """腰の沈みを k 倍に（素材の剣士はしゃがみ込みが深い。背の高い灯持ちは、深くは沈まない）"""
    def f(P, t):
        x, y, z = P['hips']['p']
        P['hips']['p'] = (x, y, z * k if z < 0 else z)
        return P
    return f


def stride(K, k=.6, drop=.22):
    """背の高い灯持ちは、素材の剣士ほど足を大きく開かない（開くと外套と草摺が引き伸ばされ、裾が跳ね上がる）。
    足の置き場所を立ち姿の側へ k 倍に寄せ、腰の沈みは drop m まで。腰の傾きは半分に留め、残りは背骨で曲げる"""
    def f(P, t):
        for L in 'LR':
            lg = P['leg.' + L]
            b = K.B.ank[L]
            d = V(lg['ankle']) - b
            lg['ankle'] = (b.x + d.x * k * .7, b.y + d.y * k, b.z + max(0.0, d.z) * .7)
            lg.pop('knee', None)
        x, y, z = P['hips']['p']
        P['hips']['p'] = (x * k, y * k, max(-drop, z * .7) if z < 0 else z * .7)
        rx, ry, rz = P['hips']['r']
        P['hips']['r'] = (rx * .5, ry * .6, rz * .7)
        sx, sy, sz = P['spine']
        P['spine'] = (sx + rx * .5, sy, sz + rz * .2)
        return P
    return f


def chain(*fs):
    def f(P, t):
        for g in fs:
            P = g(P, t)
        return P
    return f


def keys_to_frames(keys, n, loop=False):
    return [(f / FPS, HA.sample(keys, f / n, loop=loop)) for f in range(n + 1)]


def strike_frames(K, RT, clip, win, pose=None, frames=120, head=.2, tail=.78, start=None, hold_top=None):
    """素材の技を、ゲームの技の時間の決まり（0〜.3 溜め／.3〜.45 振る／.45〜1 戻る）に合わせて伸び縮みさせる。
    win：(始まり, 振り始め, 振り終わり, 終わり) のコマ。start：始まりに溶かす姿（連なりの前の技の終わりの姿。無ければ立ち姿）。
    hold_top：溜めの何割で振りかぶりきるか（遅れて来る溜め技：振りかぶったまま、震えて待つ）"""
    t0, ts, te, tn = win
    out = []
    for f in range(frames + 1):
        u = f / frames
        if u < .3:
            w = u / .3
            if hold_top:
                w = min(1.0, w / hold_top)
            t = t0 + (ts - t0) * HA.smooth01(w) if hold_top else t0 + (ts - t0) * w
        elif u < .45:
            t = ts + (te - ts) * (u - .3) / .15
        else:
            t = te + (tn - te) * (u - .45) / .55
        P = RT.pose(clip, t)
        if pose:
            P = pose(P, t)
        P = K.left(P)
        if hold_top and u < .3 and u / .3 > hold_top:      # 溜めの頂で震える（力を溜める）
            s = math.sin(u * 140) * .6
            x, y, z = P['chest']
            P['chest'] = (x + s, y, z + s * .5)
        s0 = start if start is not None else K.st
        if head and u < head:
            P = HA.plerp(s0, P, HA.smooth01(u / head))
        if u > tail:
            P = HA.plerp(P, K.st, HA.smooth01((u - tail) / (1 - tail)))
        HA.floor_guard(P, 'R', GL)
        P['fist.R'] = 1
        out.append((f / FPS, P))
    return out


# ---------------------------------------------------------------- 立つ・歩く
def idle(K):
    def ex(P, u):
        P = noble(P)
        P['fist.R'], P['fist.L'] = 1, .35
        return P
    return HA.held_loop(K.B, K.R3, 'Idle_Loop', K.H, align=False, extra=ex, calm=.6)


def walk(K):
    def ex(P, u):
        P = noble(P)
        x, y, z = P['head_abs']
        P['head_abs'] = (x, y * .5, z * .5)
        P['fist.R'], P['fist.L'] = 1, .35
        return P
    return HA.held_loop(K.B, K.R3, 'Walk_Formal_Loop', K.H, extra=ex, calm=.55)


# ---------------------------------------------------------------- 十太刀（灯送りの十太刀）
# 窓：素材の手の速さの山から読んだ「振り始め・振り終わり」。前の振りの戻りの .55（ゲームが次の技へ移る割合）の姿から、
# 次の振りが始まるように、同じ素材の続きのコマを始まりにする
RC, HC = 'Sword_Regular_Combo', 'Sword_Heavy_Combo'
TEN = [
    # (名, 素材, 窓, 体の手直し)
    ('c1', RC, (0, 4, 10, 16), 'up'),          # 一：右下から斬り上げ
    ('c2', RC, (13, 18, 25, 31), 'up'),        # 二：返して薙ぐ
    ('c3', RC, (28, 32, 41, 43), 'up'),        # 三：振り下ろし
    ('c4', RC, (42, 43, 50, 90), 'up'),        # 四：間を置かずにもう一太刀（速い二連）
    ('c5', 'Sword_Regular_C', (2, 16, 22, 60), 'spin'),   # 五：体ごと一回転する大振り（間が変わる）
    ('c6', HC, (0, 10, 17, 26), 'heavy'),      # 六〜八：重い連なり
    ('c7', HC, (24, 30, 37, 46), 'heavy'),
    ('c8', HC, (44, 51, 57, 66), 'heavy'),
    ('c9', 'Sword_Dash', (0, 8, 11, 47), 'dash'),        # 九：溜めて踏み込む突き（遅れて来る）
    ('c10', HC, (62, 76, 80, 130), 'fin'),     # 十：跳ねて叩きつける。焔が爆ぜる
]


def ten(K):
    out = {}
    prev = None
    for name, clip, win, kind in TEN:
        RT = K.R2 if clip == 'Sword_Dash' else K.R4
        pose = chain(stride(K, .62 if kind in ('heavy', 'fin') else .68), upright)
        if kind == 'dash':
            pose = chain(stride(K, .75, .3), upright)
        fr = strike_frames(K, RT, clip, win, pose=pose, head=.12 if prev else .2, start=prev,
                           tail=.8 if kind != 'fin' else .72, hold_top=.45 if kind == 'dash' else None)
        out[name] = fr
        prev = fr[int(round(.55 * (len(fr) - 1)))][1]       # 次の振りは、この振りの .55 の姿から始まる
    return out


# ---------------------------------------------------------------- 焔の技
def quick(K):
    """焔払い：素材「鉤打ち」の速い振り。溜めは短く、焔の腕ごと払う（隙を潰す技）"""
    RT = K.R2
    a, b, n = RT.strike('Melee_Hook')
    src = 'Melee_Hook'
    return strike_frames(K, RT, src, (0, a, b, n), pose=chain(stride(K, .7), upright), frames=90, head=.25, tail=.7)


def raid(K):
    """灯渡り：低く沈み（溜め）、床を滑るように駆けて（ゲームが体を運ぶ）、切っ先を突き上げる"""
    R2 = K.R2
    n = 120
    out = []
    for f in range(n + 1):
        u = f / n
        if u < .3:                     # 沈む：素材の駆け込み突きの溜め
            P = R2.pose('Sword_Dash', 7 * HA.smooth01(u / .3))
        elif u < .45:                  # 滑る：駆け込む姿のまま
            P = R2.pose('Sword_Dash', 7 + 3 * (u - .3) / .15)
        else:                          # 突き上げ → 戻る
            P = R2.pose('Sword_Dash', 10 + 37 * (u - .45) / .55)
        P = chain(stride(K, .8, .34), upright)(P, 0)
        P = K.left(P)
        if u < .1:
            P = HA.plerp(K.st, P, HA.smooth01(u / .1))
        if u > .8:
            P = HA.plerp(P, K.st, HA.smooth01((u - .8) / .2))
        HA.floor_guard(P, 'R', GL)
        out.append((f / FPS, P))
    return out


def leap(K):
    """跳び斬り：素材「忍びの跳躍」で沈んで跳び（溜め）、宙で剣を頭上へ（振る区間＝宙）、着地とともに叩きつける"""
    R4 = K.R4
    n = 120
    js, jl = R4.n('NinjaJump_Start') - 1, R4.n('NinjaJump_Land') - 1
    top = arm((-.2, -.05, 2.75), (.1, .55, .8), (1, 0, 0), (-.7, -.2, .5))          # 頭上に振りかぶる
    hit = arm((-.18, -.85, 1.05), (0, -.75, -.65), (1, 0, 0), (-.6, .5, -.3))        # 叩きつける
    out = []
    for f in range(n + 1):
        u = f / n
        if u < .3:
            P = R4.pose('NinjaJump_Start', 15 * HA.smooth01(u / .3))
            w, g = HA.smooth01(max(0, u - .1) / .2), top
        elif u < .45:
            P = R4.pose('NinjaJump_Start', 15 + (js - 15) * (u - .3) / .15)
            w, g = 1.0, top
        else:
            k = (u - .45) / .55
            P = R4.pose('NinjaJump_Land', min(jl, jl * k * 1.3))
            w, g = 1 - HA.smooth01(max(0, k - .5) / .5), None
        P = chain(stride(K, .8, .4), upright)(P, 0)
        P = K.left(P)
        if g is not None:
            P['arm.R'] = HA.plerp(K.st['arm.R'], dict(g), w) if w < 1 else dict(g)
        else:
            k = (u - .45) / .55
            hh = HA.plerp(top, hit, HA.smooth01(min(1, k / .08))) if k < .08 else hit
            P['arm.R'] = HA.plerp(dict(hh), K.st['arm.R'], HA.smooth01(max(0, k - .4) / .6))
        P.pop('shoulder.R', None)
        P['fist.R'] = 1
        if u < .06:
            P = HA.plerp(K.st, P, HA.smooth01(u / .06))
        if u > .85:
            P = HA.plerp(P, K.st, HA.smooth01((u - .85) / .15))
        HA.floor_guard(P, 'R', GL)
        out.append((f / FPS, P))
    return out


def nova(K):
    """原初の灯：剣を逆さに高く掲げ（溜め）、片膝をついて床へ突き立てる。蒼い火の環が全方位へ（ゲーム）。
    突き立てたまま顔を上げ、引き抜いて立つ（この長い戻りが攻め時）"""
    st, F, B = K.st, K.foot, K.B
    lift = K.right(M(st, {'hips': {'p': (0, .02, .03), 'r': (-4, 0, 0)}, 'spine': (-5, 0, 0), 'chest': (-8, 0, 0), 'head_abs': (-14, 0, 0),
                          'leg.L': F('L', .02, -.12, 0), 'leg.R': F('R', -.04, .1, 0, pitch=12)}),
                   (-.12, -.6, 2.5), (.02, -.15, -1), (1, 0, 0), (-.9, .2, .3))
    lift2 = M(lift, {'chest': (-12, 0, 0), 'head_abs': (-22, 0, 0)})
    knee = {'ankle': tuple(B.ank['R'] + V((0, .72, .08))), 'foot': (72, 0, -12), 'toe': -40, 'knee': (0, -1, -.3)}
    down = K.right(M(st, {'hips': {'p': (0, .16, -.62), 'r': (12, 0, 4)}, 'spine': (8, 0, 0), 'chest': (10, 0, -4), 'neck': (6, 0, 0), 'head_abs': (16, 0, 0),
                          'leg.L': F('L', .02, -.36, 0), 'leg.R': knee}),
                   (-.14, -.78, 1.02), (.02, -.3, -1), (1, 0, 0), (-.9, .3, -.2))
    look = M(down, {'chest': (2, 0, -4), 'head_abs': (-6, 0, 0)})
    keys = [(0, st), (.14, lift), (.29, lift2), (.36, down), (.5, down), (.72, look), (.86, M(st, {'hips': {'p': (0, .04, -.14)}})), (1, st)]
    return [(t, K.left(P)) for t, P in keys_to_frames(keys, 120)]


def pillar(K):
    """火柱：剣を天へ掲げ（灯を掲げるように。溜め）、敵へ振り下ろして指す。足もとから火柱が噴き上がる（ゲーム）"""
    st, F = K.st, K.foot
    up = K.right(M(st, {'hips': {'p': (0, .02, .02), 'r': (-3, 0, -6)}, 'spine': (-4, 0, -4), 'chest': (-8, 0, -6), 'head_abs': (-16, 0, 0),
                        'leg.L': F('L', .03, -.14, 0), 'leg.R': F('R', -.05, .12, 0, pitch=10)}),
                 (-.32, -.1, 2.68), (-.05, .05, 1), (1, 0, 0), (-.9, .1, .3))
    up2 = M(up, {'chest': (-11, 0, -6), 'head_abs': (-20, 0, 0)})
    point = K.right(M(st, {'hips': {'p': (0, -.04, -.12), 'r': (8, 0, 6)}, 'spine': (6, 0, 4), 'chest': (6, 0, 6), 'head_abs': (6, 0, 0),
                           'leg.L': F('L', .03, -.3, 0), 'leg.R': F('R', -.05, .2, 0, pitch=16)}),
                    (-.3, -.82, 1.7), (.02, -1, -.32), (1, 0, 0), (-.8, .3, -.4))
    keys = [(0, st), (.16, up), (.3, up2), (.38, point), (.62, point), (.85, M(st, {'hips': {'p': (0, 0, -.05)}})), (1, st)]
    return [(t, K.left(P)) for t, P in keys_to_frames(keys, 120)]


def orbs(K):
    """火の玉：素材「上手投げ」の体で、剣を頭上から前へ振り抜く。剣の軌跡から火の玉が扇に飛ぶ（ゲーム）"""
    a, b, n = K.R2.strike('OverhandThrow')
    return strike_frames(K, K.R2, 'OverhandThrow', (0, a, b, n), pose=chain(stride(K, .7), upright), frames=90, head=.15)


def wave(K):
    """蒼い波：低く沈んで切っ先で床を擦り、斬り上げる（素材の斬り上げ）。擦った跡から地を這う波（ゲーム）"""
    a, b, n = K.R2.strike('RiseA')
    return strike_frames(K, K.R2, 'RiseA', (0, a, b, n), pose=chain(stride(K, .75, .3), upright), head=.15)


def impale(K):
    """串刺し：剣を腰へ引き絞り（溜め）、深く踏み込んで突き入れる。突き入れたまま焔が刃を伝い（ゲームが爆ぜさせる）、
    蹴るように引き抜く"""
    st, F = K.st, K.foot
    draw = K.right(M(st, {'hips': {'p': (0, .08, -.1), 'r': (2, 0, -18)}, 'spine': (2, 0, -10), 'chest': (-2, 0, -14), 'head_abs': (4, 0, -6),
                          'leg.L': F('L', .03, -.16, 0), 'leg.R': F('R', -.05, .22, 0, pitch=14)}),
                   (-.42, .22, 1.48), (.04, -1, .06), (-.3, 0, 1), (-.5, .85, .1))
    deep = K.right(M(st, {'hips': {'p': (0, -.3, -.2), 'r': (12, 0, 10)}, 'spine': (10, 0, 6), 'chest': (8, 0, 8), 'head_abs': (8, 0, 0),
                          'leg.L': F('L', .03, -.62, 0, yaw=8), 'leg.R': F('R', -.05, .28, 0, pitch=30, yaw=-20)}),
                   (-.2, -1.02, 1.5), (.03, -1, .02), (-.3, 0, 1), (-.7, .45, -.4))
    twist = K.right(M(deep, {'chest': (10, 0, 12)}), (-.22, -.96, 1.55), (.03, -1, .1), (-.6, 0, .8), (-.7, .45, -.4))
    rip = K.right(M(st, {'hips': {'p': (0, .02, -.1), 'r': (2, 0, -10)}, 'chest': (-4, 0, -10), 'head_abs': (2, 0, 0),
                         'leg.L': F('L', .03, -.2, 0), 'leg.R': F('R', -.05, .16, 0)}),
                  (-.46, .05, 1.42), (-.3, -.8, .5), (-1, 0, .3), (-.6, .7, -.2))
    keys = [(0, st), (.22, draw), (.3, draw), (.38, deep), (.5, deep), (.62, twist), (.72, rip), (.86, M(st, {'hips': {'p': (0, 0, -.04)}})), (1, st)]
    return [(t, K.left(P)) for t, P in keys_to_frames(keys, 120)]


def delay(K):
    """溜め斬り（司祭の溜め）：頭上へ振りかぶって長く溜め、震えて待ち、遅れて叩きつける（素材の重い連なりの最後の大振り）"""
    return strike_frames(K, K.R4, HC, (62, 74, 80, 130), pose=chain(stride(K, .62), upright), head=.15, tail=.72, hold_top=.35)


# ---------------------------------------------------------------- 咆哮・よろけ・崩れ・倒れる
def roar(K):
    """後半へ：身を縮めて剣を胸の前に引き寄せ（〜.25）、爆ぜる瞬間に焔の腕ごと剣を天へ突き上げて仰ぐ（焔が燃え広がるのはゲーム）"""
    st, F = K.st, K.foot
    curl = K.right(M(st, {'hips': {'p': (0, .06, -.22), 'r': (14, 0, 0)}, 'spine': (10, 0, 0), 'chest': (14, 0, 0), 'neck': (8, 0, 0), 'head_abs': (22, 0, 0),
                          'leg.L': F('L', .04, -.14, 0), 'leg.R': F('R', -.05, .16, 0)}),
                   (-.16, -.36, 1.55), (.05, -.2, 1), (1, 0, 0), (-.8, .4, -.3))
    spread = K.right(M(st, {'hips': {'p': (0, .08, -.08), 'r': (-6, 0, 0)}, 'spine': (-10, 0, 0), 'chest': (-16, 0, 0), 'neck': (-10, 0, 0), 'head_abs': (-18, 0, 0),
                            'leg.L': F('L', .05, -.22, 0, yaw=14), 'leg.R': F('R', -.07, .2, 0, yaw=-18)}),
                     (-.42, -.16, 2.72), (-.1, -.1, 1), (1, 0, 0), (-.9, .1, .3))
    keys = [(0, st), (.14, curl)]
    for i, u in enumerate((.18, .22, .26)):
        s = (-1) ** i
        keys.append((u, M(curl, {'chest': (14 + s, s * 2, 0), 'hips': {'p': (0, .06, -.23 - .01 * i)}})))
    keys.append((.3, spread))
    for i, u in enumerate((.38, .46, .54, .62, .7)):
        s = (-1) ** i
        keys.append((u, M(spread, {'chest': (-16 + 1.5 * s, s, 0), 'head_abs': (-18 + 2 * s, 0, 2 * s)})))
    keys += [(.85, M(st, {'hips': {'p': (0, .02, -.1)}})), (1, st)]
    return [(t, K.left(P)) for t, P in keys_to_frames(keys, 57)]


def stag(K):
    """よろける：素材の「盾を割られた」仰け反り。剣は手放さない"""
    fr = []
    n = K.R3.n('Idle_Shield_Break')
    for i in range(n):
        P = K.left(upright(stride(K, .7)(K.R3.pose('Idle_Shield_Break', i), 0)))
        u = i / (n - 1)
        if u > .75:
            P = HA.plerp(P, K.st, HA.smooth01((u - .75) / .25))
        fr.append((i / FPS, P))
    return fr


def kneel_pose(K, head=20, lean=0.0, sword=True):
    """片膝をつき、剣を前の床へ突き立てて柄頭に手を置く"""
    st, F, B = K.st, K.foot, K.B
    P = M(st, {
        'hips': {'p': (0, .16, -.64), 'r': (12 + lean, 0, 4)}, 'spine': (8 + lean * .5, 0, 0), 'chest': (10 + lean * .5, 0, -4), 'neck': (8, 0, 0),
        'head_abs': (head, 0, 6),
        'leg.L': F('L', .02, -.36, 0),
        'leg.R': {'ankle': tuple(B.ank['R'] + V((0, .72, .08))), 'foot': (72, 0, -12), 'toe': -40, 'knee': (0, -1, -.3)}})
    if sword:
        P = K.right(P, (-.18, -.8, 1.06), (.02, -.28, -1), (1, 0, 0), (-.9, .3, -.2))
    return K.left(P)


def stun(K):
    """崩れる（致命の一撃を受ける姿）：片膝をつき、突き立てた剣にすがってうなだれる"""
    st = K.st
    knock = M(st, {'hips': {'p': (0, .1, -.1), 'r': (-8, 0, 4)}, 'chest': (-10, 0, 4), 'head_abs': (-12, 0, 6)})
    kn = kneel_pose(K, 24)
    keys = [(0, st), (.06, knock), (.2, kn)]
    for i in range(1, 7):
        s = math.sin(i / 6 * math.pi * 2)
        keys.append((.2 + .8 * i / 6, M(kn, {'head_abs': (24 + 3 * s, 0, 6 - 3 * s), 'chest': (10 + 2 * s, 0, -4)})))
    return [(t, K.left(P)) for t, P in keys_to_frames(keys, 75)]


def death(K):
    """倒れる：仰け反り、片膝をついて剣を床へ突き立てる。柄から手を離し（剣はその場に残る）、腰の灯を外して、
    両の手のひらに載せるように前へ差し出す。頭を垂れたまま動かなくなる"""
    st, B = K.st, K.B
    hit = M(st, {'hips': {'p': (0, .14, -.06), 'r': (-12, 0, 4)}, 'chest': (-16, 0, 4), 'head_abs': (-16, 0, 6)})
    kn = kneel_pose(K, 14)
    bow = M(kn, {'spine': (12, 0, 0), 'chest': (14, 0, -2), 'head_abs': (26, 0, 0)})
    # 剣を離した右手：腰の灯へ（灯の吊り輪は右の腰の少し後ろ）
    tolamp = K.right(M(bow, {'chest': (12, 0, -10), 'head_abs': (22, 0, -8)}), (-.3, .02, 1.34), (0, .2, -1), (1, 0, 0), (-.8, .5, -.2), .7)
    take = K.right(M(bow, {'chest': (12, 0, -8)}), (-.3, .0, 1.4), (0, .2, -1), (1, 0, 0), (-.8, .5, -.2), 1.0)
    # 差し出す：灯を体の前へ、胸の高さに掲げる（吊り輪を握った手の下に灯が下がる）
    offer = K.right(M(kn, {'spine': (14, 0, 0), 'chest': (12, 0, 2), 'neck': (10, 0, 0), 'head_abs': (30, 0, 0)}),
                    (.0, -.74, 2.0), (0, -.2, -1), (1, 0, 0), (-.8, .4, -.4), 1.0)
    still = M(offer, {'head_abs': (34, 0, 0), 'chest': (13, 0, 2)})
    keys = [(0, st), (.06, hit), (.2, kn), (.34, bow), (.44, tolamp), (.52, take), (.72, offer), (.86, still), (1, still)]
    out = []
    for i, (t, P) in enumerate(keys_to_frames(keys, 150)):
        u = i / 150
        P = K.left(P)
        P['_blade'] = u >= .36                         # 柄から手を離す：剣はその場に残る
        P['_lamp'] = HA.smooth01((u - .46) / .06)      # 灯の吊り輪を握る：灯は右手についていく
        out.append((t, P))
    return out


# ---------------------------------------------------------------- まとめ
def clips(S):
    K = Kit(S)
    C = {}
    C['idle'] = idle(K)
    C['walk'] = walk(K)
    C.update(ten(K))
    C['quick'] = quick(K)
    C['raid'] = raid(K)
    C['leap'] = leap(K)
    C['nova'] = nova(K)
    C['pillar'] = pillar(K)
    C['orbs'] = orbs(K)
    C['wave'] = wave(K)
    C['impale'] = impale(K)
    C['delay'] = delay(K)
    C['roar'] = roar(K)
    C['stag'] = stag(K)
    C['stun'] = stun(K)
    C['death'] = death(K)
    T = (K.R3.n('Walk_Formal_Loop') - 1) / FPS
    cyc = abs(K.R3.foot_speed('Walk_Formal_Loop')) * T
    LOCO.clear()
    LOCO.update(walk=cyc, walkT=T, idle=(len(C['idle']) - 1) / FPS, death=(len(C['death']) - 1) / FPS, roar=(len(C['roar']) - 1) / FPS)
    print('最初の灯持ちの歩幅', {k: round(v, 3) for k, v in LOCO.items()})
    return C


LOOPS = {'idle', 'walk'}
# 確かめ用の絵：(動き, 割合, 向き)
SHOTS = [('idle', 0, 20), ('walk', .25, 70)] + [(f'c{i}', u, 40) for i in range(1, 11) for u in (.3, .4)] + [
    ('quick', .3, 40), ('quick', .4, 40), ('raid', .35, 80), ('raid', .5, 80), ('leap', .38, 70), ('leap', .48, 70),
    ('nova', .29, 40), ('nova', .4, 40), ('pillar', .3, 40), ('pillar', .42, 40), ('orbs', .38, 60), ('wave', .38, 60),
    ('impale', .45, 80), ('delay', .28, 60), ('delay', .42, 60), ('roar', .45, 20), ('stag', .3, 30), ('stun', .6, 40),
    ('death', .5, 40), ('death', 1, 30)]


def write(arm, solver, frames, name):
    """PZ.write と同じ。姿勢に '_blade'（剣をその場に残す）・'_lamp'（灯を右手につける割合）があれば、
    一コマずつ骨の世界の位置を計って、剣の骨・灯の骨にもキーを打つ（倒れて灯を差し出す動き）"""
    import bpy
    act = PZ.write(arm, solver, [(t, {k: v for k, v in P.items() if not k.startswith('_')}) for t, P in frames], name)
    if not any('_blade' in P or '_lamp' in P for _, P in frames):
        return act
    scn = bpy.context.scene
    pbB, pbL, pbG = arm.pose.bones['blade'], arm.pose.bones['lamp'], arm.pose.bones['grip.R']
    restL = arm.data.bones['lamp'].matrix_local.copy()
    lock = None
    for t, P in frames:
        f = t * FPS
        scn.frame_set(int(round(f)))
        for pb in (pbB, pbL):
            pb.location = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
        bpy.context.view_layer.update()
        if P.get('_blade'):
            if lock is None:
                lock = pbB.matrix.copy()
            pbB.matrix = lock
        w = P.get('_lamp', 0.0)
        if w > 0:
            cur = pbL.matrix.copy()
            tgt = Matrix.Translation(pbG.matrix.translation + V((0, 0, -.04))) @ restL.to_3x3().to_4x4()
            loc = cur.translation.lerp(tgt.translation, w)
            q = cur.to_quaternion().slerp(tgt.to_quaternion(), w)
            pbL.matrix = Matrix.Translation(loc) @ q.to_matrix().to_4x4()
        bpy.context.view_layer.update()
        for pb in (pbB, pbL):
            pb.keyframe_insert('rotation_quaternion', frame=f)
            pb.keyframe_insert('location', frame=f)
    for pb in (pbB, pbL):
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
    return act


def build(arm, S, only=None):
    acts = {}
    for name, fr in clips(S).items():
        if only and name not in only:
            continue
        fr = [(f / FPS, P) for f, (_, P) in enumerate(fr)]
        acts[name] = write(arm, S, fr, name)
    return acts
