"""灰被りの司祭の動き。手で付けた「狙い」の姿勢を、pose.Solver（IK）で一コマずつ解いて打つ。

動きの芯（設定から）
- 司祭は、灰が喉を塞ぐまで地上へ戻る祈りを唱えていた。ふだんの姿は祈りの続き：
  杖を胸の前に立て、左手は祝福の形のまま、首を小さく上下させて唱え続ける。肩で重く息をする。
- 歩みは行列の歩み：一歩ずつ確かめるように、杖を体の前に捧げ持って進む。香炉が揺れる。
- 技のときだけ、老人とは思えない速さで振る。構えは大きくゆっくり（何が来るか形で分かる）、
  振りは一瞬、振り切った後は杖の重さに体を持っていかれて止まる（ここが反撃の隙）。
- 後半へ移る咆哮は「祈りが壊れる瞬間」：頭を抱えるように身を縮め、両腕を開いて天を仰ぎ、叫ぶ。
- 倒れ方：膝をつき、杖にすがり、最後に両手を合わせて祈りの形のまま前へ崩れる（そこからゲームが灰に変える）。

香炉は鎖で吊った振り子。動きの中では、手の動きから振り子を解いて揺れを打ち込む（ゲームでも同じ振り子を走らせる）。
時間の割合：技は 0〜.3 溜め、.3〜.45 振る、.45〜1 戻る（ゲームが技の長さに合わせて伸び縮みさせる）"""
import math
from mathutils import Vector, Quaternion
import pose as PZ
import hero_anim as HA

V = Vector
LOCO = {}
FPS = 30


# ---------------------------------------------------------------- 杖の持ち方
F0 = V((.04, -.1, 1)).normalized()                  # 立てて持つときの杖の向き（形を確かめた姿勢）
U0 = V((0, -1, 0))
U0 = (U0 - F0 * U0.dot(F0)).normalized()


def sf(fwd, roll=0.0):
    """杖の向き fwd に対する、右手の手のひらの向き。立てた持ち方から最短の回転で向け、roll 度だけ杖のまわりにひねる"""
    f = V(fwd).normalized()
    q = F0.rotation_difference(f)
    u = q @ U0
    if roll:
        u = Quaternion(f, math.radians(roll)) @ u
    return tuple(f), tuple(u)


def staff(grip, fwd, roll=0.0, elbow=(-.8, .3, -.3)):
    f, u = sf(fwd, roll)
    return {'grip': tuple(grip), 'fwd': f, 'up': u, 'elbow': tuple(elbow), 'elbow_local': False}


def both(P, off=.34, elbow=(.8, .3, -.3)):
    """左手を杖に添える（off：右手から石突きの側へ何 m）"""
    R = P['arm.R']
    f, u = V(R['fwd']), V(R['up'])
    P['arm.L'] = {'grip': tuple(V(R['grip']) - f * off), 'fwd': tuple(f), 'up': tuple(-u), 'elbow': tuple(elbow), 'elbow_local': False}
    P['fist.L'] = .95
    return P


def M(*ds):
    return HA.merge(*ds)


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


# ---------------------------------------------------------------- 基準の姿勢
class Kit:
    def __init__(self, S):
        HA.STANCE_W = .15
        self.B = HA.Body(S)
        self.S = S
        B = self.B
        # 立ち姿：背を丸め、首を突き出し、見下ろす。杖は胸の前に立て、左手は祝福の形で顔の前へ
        self.st = {
            'hips': {'p': (0, .02, -.045), 'r': (6, 0, 0)},
            'spine': (8, 0, 0), 'chest': (9, 0, 0), 'neck': (8, 0, 0), 'head_abs': (16, 0, 0),
            'leg.L': B.foot('L', (0, -.05, 0), yaw=8),
            'leg.R': B.foot('R', (0, .08, 0), yaw=-10),
            'arm.R': staff((-.32, -.36, 1.2), (.04, -.1, 1), elbow=(-.8, .4, -.3)),
            'arm.L': {'grip': (.1, -.42, 1.52), 'fwd': (-.15, -.25, 1), 'up': (-.3, -.95, 0), 'elbow': (.8, .2, -.5), 'elbow_local': False},
            'fist.R': 1.0, 'fist.L': .15,
        }

    def foot(self, L, x=0, y=0, z=0, pitch=0, yaw=None):
        return self.B.foot(L, (x, y, z), pitch=pitch, yaw=(8 if L == 'L' else -10) if yaw is None else yaw)


def keys_to_frames(keys, n, loop=False):
    """[(割合, 姿勢)] を n コマに（Catmull-Rom）"""
    return [(f / FPS, HA.sample(keys, f / n, loop=loop)) for f in range(n + 1)]


# ---------------------------------------------------------------- 立つ・歩く
def idle(K):
    """重い呼吸（二呼吸）と、祈りを唱える首の小さな上下。杖の先が呼吸に合わせてかすかに揺れる"""
    st, n = K.st, 150
    out = []
    for f in range(n + 1):
        t = f / n
        br = .5 - .5 * math.cos(t * 2 * math.pi * 2)           # 吸う 0→1
        ch = math.sin(t * 2 * math.pi * 9) * (.5 + .5 * math.sin(t * 2 * math.pi))   # 唱える（首）
        sw = math.sin(t * 2 * math.pi)
        P = M(st, {
            'hips': {'p': (.01 * sw, .02, -.045 + .006 * br), 'r': (6, 1.2 * sw, 0)},
            'spine': (8 - 1.5 * br, 0, 0), 'chest': (9 - 3 * br, -1.0 * sw, 0),
            'shoulder.L': (0, -3 * br, 0), 'shoulder.R': (0, 3 * br, 0),
            'neck': (8 + 1.2 * ch, 0, 0), 'head_abs': (16 + 2.5 * ch - 2 * br, 0, 2 * sw),
            'arm.R': staff((-.32 + .008 * sw, -.36, 1.2 + .012 * br), (.04 + .02 * sw, -.1, 1), elbow=(-.8, .4, -.3)),
            'arm.L': {'grip': (.1, -.42 + .01 * br, 1.52 + .015 * br + .004 * ch), 'fwd': (-.15, -.25, 1), 'up': (-.3, -.95, 0),
                      'elbow': (.8, .2, -.5), 'elbow_local': False},
        })
        out.append((f / FPS, P))
    return out


def gait(K, dirv, cyc, T, beta=.62, lift=.07, lean=0.0, frames=None, side=False):
    """足どり。dirv：進む向き（体の座標の (x, y)、前は (0, -1)）。cyc：一周（二歩）の距離、T：一周の時間"""
    B = K.B
    n = frames or int(round(T * FPS))
    dx, dy = dirv
    out = []
    for f in range(n + 1):
        ph = f / n
        P = HA.merge(K.st, {})
        for L, off in (('L', 0.0), ('R', .5)):
            q = (ph + off) % 1
            if q < beta:          # 着いている：後ろへ流れる
                s = q / beta
                d = cyc * beta / 2 - cyc * beta * s
                z, pitch = 0.0, 0.0
                if not side:
                    pitch = 22 * max(0, (s - .75) / .25) ** 1.6 - 10 * max(0, 1 - s / .12)
            else:                 # 振り出す：重い足を持ち上げて前へ
                s = (q - beta) / (1 - beta)
                e = .5 - .5 * math.cos(math.pi * s)
                d = -cyc * beta / 2 + cyc * beta * e
                z = lift * math.sin(math.pi * s) ** 1.4
                pitch = 0 if side else 22 * (1 - s) ** 2 - 10 * max(0, (s - .8) / .2)
            # d は「進む向きへのずれ」。前へ進む向きは -y なので、符号に気を付ける
            x, y = -dx * d, -dy * d
            yaw = (8 if L == 'L' else -10) if not side else 0
            P[f'leg.{L}'] = B.foot(L, (x, y + (-.02 if L == 'L' else .02) * (not side), z), pitch=pitch, yaw=yaw)
        w2 = math.cos(4 * math.pi * (ph - beta / 2))
        sway = math.sin(2 * math.pi * (ph - beta / 2 + .25))
        yawb = 6 * math.sin(2 * math.pi * ph + math.pi / 2) * (0 if side else 1)
        P['hips'] = {'p': (.03 * sway, .02, -.05 + .018 * w2), 'r': (6 + lean, 3 * sway, yawb)}
        P['spine'] = (8 + lean * .5, -sway * 1.5, -yawb * .5)
        P['chest'] = (9 + lean * .5, -sway * 1.5, -yawb * .9)
        # 杖は捧げ持ったまま、一歩ごとに前へ押し出す（行列の杖の運び）
        push = math.sin(2 * math.pi * ph) * .03
        P['arm.R'] = staff((-.32 + .02 * sway, -.4 + push, 1.22 + .012 * w2), (.04 + .03 * sway, -.14 - push, 1), elbow=(-.8, .4, -.3))
        P['arm.L'] = M(K.st['arm.L'], {'grip': (.1 + .01 * sway, -.42, 1.5 + .01 * w2)})
        P['head_abs'] = (16 - 2 * w2, 0, 0)
        out.append((f / FPS, P))
    return out


# ---------------------------------------------------------------- 技
def attack_frames(keys, n=60):
    return keys_to_frames(keys, n)


def sweep(K):
    """薙ぎ払い：右から左へ。杖を両手で右後ろへ大きく引き、腰→胸→腕の順に回して振り抜く。振り切った重さで体が左へ流れる"""
    st, F = K.st, K.foot
    gather = both(M(st, {'hips': {'p': (0, .03, -.08), 'r': (8, 0, -6)}, 'chest': (10, 0, -8),
                         'arm.R': staff((-.3, -.3, 1.35), (.05, .05, 1), elbow=(-.8, .3, -.4))}), off=.3)
    wind = both(M(st, {
        'hips': {'p': (-.05, .06, -.13), 'r': (8, -4, -34)}, 'spine': (6, 0, -18), 'chest': (4, -4, -22), 'neck': (4, 0, 0),
        'head_abs': (10, 0, -10),
        'leg.L': F('L', .02, -.16, 0, pitch=10, yaw=20), 'leg.R': F('R', -.06, .16, 0, yaw=-30),
        'arm.R': staff((-.5, .16, 1.3), (-.55, .75, .38), roll=-20, elbow=(-.4, .5, -.6))}), off=.36, elbow=(.3, -.2, -.8))
    mid = both(M(st, {
        'hips': {'p': (.02, -.08, -.16), 'r': (12, 2, 8)}, 'spine': (10, 0, 14), 'chest': (8, 4, 18), 'head_abs': (8, 0, 0),
        'leg.L': F('L', .04, -.42, 0, yaw=10), 'leg.R': F('R', -.04, .18, 0, pitch=12, yaw=-16),
        'arm.R': staff((-.24, -.62, 1.36), (-.15, -1, .12), roll=-60, elbow=(-.6, .5, -.4))}), off=.36, elbow=(.5, .4, -.6))
    hit = both(M(st, {
        'hips': {'p': (.06, -.13, -.18), 'r': (14, 4, 26)}, 'spine': (10, 2, 18), 'chest': (8, 6, 26), 'head_abs': (10, 0, 22),
        'leg.L': F('L', .06, -.48, 0, yaw=20), 'leg.R': F('R', -.06, .2, 0, pitch=18, yaw=-10),
        'arm.R': staff((.12, -.6, 1.3), (.85, -.5, 0), roll=-90, elbow=(-.4, .7, -.4))}), off=.36, elbow=(.6, .6, -.4))
    follow = both(M(st, {
        'hips': {'p': (.1, -.14, -.2), 'r': (16, 6, 40)}, 'spine': (10, 4, 20), 'chest': (8, 8, 30), 'head_abs': (14, 0, 30),
        'leg.L': F('L', .08, -.48, 0, yaw=30), 'leg.R': F('R', -.04, .2, 0, pitch=22, yaw=-4),
        'arm.R': staff((.32, -.3, 1.18), (.85, .45, -.22), roll=-110, elbow=(-.2, .8, -.5))}), off=.34, elbow=(.5, .7, -.5))
    sag = M(follow, {'hips': {'p': (.1, -.13, -.23), 'r': (20, 6, 38)}, 'chest': (14, 8, 28), 'head_abs': (22, 0, 26)})
    keys = [(0, st), (.1, gather), (.3, wind), (.345, mid), (.39, hit), (.45, follow), (.62, sag), (.82, M(st, {'hips': {'p': (0, .02, -.06)}})), (1, st)]
    return attack_frames(keys)


def sweep_b(K):
    """返し：振り抜いた左から、逆手で右へ戻す。始まりは薙ぎ払いの振り切りの形（続けて出る）"""
    st, F = K.st, K.foot
    start = both(M(st, {
        'hips': {'p': (.08, -.1, -.18), 'r': (14, 6, 34)}, 'spine': (10, 4, 18), 'chest': (8, 8, 26), 'head_abs': (14, 0, 24),
        'leg.L': F('L', .08, -.42, 0, yaw=26), 'leg.R': F('R', -.04, .18, 0, pitch=16, yaw=-6),
        'arm.R': staff((.28, -.34, 1.2), (.85, .4, -.15), roll=-110, elbow=(-.2, .8, -.5))}), off=.34, elbow=(.5, .7, -.5))
    wind = both(M(st, {
        'hips': {'p': (.1, -.06, -.17), 'r': (10, 6, 44)}, 'spine': (8, 4, 22), 'chest': (6, 8, 32), 'head_abs': (8, 0, 14),
        'leg.L': F('L', .08, -.4, 0, yaw=30), 'leg.R': F('R', -.04, .16, 0, pitch=20, yaw=-4),
        'arm.R': staff((.34, -.06, 1.42), (.6, .72, .3), roll=-150, elbow=(-.1, .6, .2))}), off=.34, elbow=(.6, .5, -.4))
    mid = both(M(st, {
        'hips': {'p': (0, -.12, -.18), 'r': (12, 0, 0)}, 'spine': (10, 0, -10), 'chest': (8, -4, -14), 'head_abs': (8, 0, 0),
        'leg.L': F('L', .04, -.36, 0, pitch=8, yaw=10), 'leg.R': F('R', -.08, -.06, 0, yaw=-20),
        'arm.R': staff((-.14, -.66, 1.42), (.1, -1, .1), roll=-170, elbow=(-.6, .4, -.3))}), off=.34, elbow=(.6, .5, -.4))
    hit = both(M(st, {
        'hips': {'p': (-.06, -.14, -.2), 'r': (14, -4, -30)}, 'spine': (10, -2, -16), 'chest': (8, -6, -24), 'head_abs': (10, 0, -24),
        'leg.L': F('L', .02, -.3, 0, pitch=16, yaw=4), 'leg.R': F('R', -.12, -.12, 0, yaw=-36),
        'arm.R': staff((-.56, -.42, 1.3), (-.9, -.35, .05), roll=-190, elbow=(-.4, .6, -.6))}), off=.34, elbow=(.5, .1, -.8))
    follow = both(M(st, {
        'hips': {'p': (-.1, -.12, -.21), 'r': (16, -6, -42)}, 'spine': (10, -4, -20), 'chest': (8, -8, -30), 'head_abs': (16, 0, -30),
        'leg.L': F('L', .02, -.28, 0, pitch=22, yaw=0), 'leg.R': F('R', -.14, -.1, 0, yaw=-44),
        'arm.R': staff((-.62, -.06, 1.18), (-.75, .6, -.2), roll=-200, elbow=(-.3, .7, -.6))}), off=.32, elbow=(.3, -.1, -.9))
    sag = M(follow, {'hips': {'p': (-.1, -.1, -.24), 'r': (20, -6, -40)}, 'chest': (14, -8, -28), 'head_abs': (24, 0, -28)})
    keys = [(0, start), (.3, wind), (.345, mid), (.39, hit), (.45, follow), (.62, sag), (.82, M(st, {'hips': {'p': (0, .02, -.06)}})), (1, st)]
    return attack_frames(keys)


def overhead(K, hold=0.0):
    """叩きつけの構えの姿勢：杖を両手で頭上高く、背を反らせて伸び上がる（hold：止まっているあいだの、さらなる溜め）"""
    st, F = K.st, K.foot
    return both(M(st, {
        'hips': {'p': (0, .1 + .02 * hold, .0 - .02 * hold), 'r': (-8 - 3 * hold, 0, -6)}, 'spine': (-10 - 3 * hold, 0, -4),
        'chest': (-12 - 4 * hold, 0, -4), 'neck': (-4, 0, 0), 'head_abs': (-14 - 4 * hold, 0, 0),
        'leg.L': F('L', .02, -.18, 0, pitch=0, yaw=8), 'leg.R': F('R', -.02, .22, 0, pitch=28, yaw=-12),
        'arm.R': staff((-.12, .14 + .03 * hold, 2.42), (.1, .75, .62), roll=-180, elbow=(-.8, .2, .2))}), off=.3, elbow=(.8, .2, .2))


def slam_keys(K, delay=False):
    """叩きつけ：頭上から香炉を地面へ。灰が爆ぜる。振り下ろした後は、杖の重さで前屈みのまま動けない"""
    st, F = K.st, K.foot
    up = overhead(K)
    pre = both(M(st, {'hips': {'p': (0, .04, -.09), 'r': (10, 0, 0)}, 'chest': (12, 0, 0), 'head_abs': (20, 0, 0),
                      'arm.R': staff((-.22, -.2, 1.5), (.02, .25, 1), roll=-90, elbow=(-.8, .3, -.2))}), off=.3)
    mid = both(M(st, {
        'hips': {'p': (0, -.06, -.12), 'r': (14, 0, 0)}, 'spine': (12, 0, 0), 'chest': (12, 0, 0), 'head_abs': (6, 0, 0),
        'leg.L': F('L', .02, -.36, .02, pitch=-6, yaw=8), 'leg.R': F('R', -.02, .22, 0, pitch=22, yaw=-12),
        'arm.R': staff((-.1, -.45, 2.05), (0, -.45, .9), roll=-180, elbow=(-.8, .3, .1))}), off=.3, elbow=(.8, .3, .1))
    hit = both(M(st, {
        'hips': {'p': (0, -.2, -.32), 'r': (24, 0, 0)}, 'spine': (14, 0, 0), 'chest': (10, 0, 0), 'neck': (2, 0, 0), 'head_abs': (4, 0, 0),
        'leg.L': F('L', .02, -.62, 0, yaw=8), 'leg.R': F('R', -.02, .3, 0, pitch=30, yaw=-12),
        'arm.R': staff((-.1, -.72, .92), (0, -.78, -.62), roll=-180, elbow=(-.7, .5, -.2))}), off=.3, elbow=(.7, .5, -.2))
    stuck = M(hit, {'hips': {'p': (0, -.19, -.35), 'r': (28, 0, 0)}, 'chest': (14, 0, 0), 'head_abs': (12, 0, 0)})
    heave = M(stuck, {'hips': {'p': (0, -.18, -.32), 'r': (24, 0, 0)}, 'chest': (8, 0, 0), 'head_abs': (2, 0, 0)})
    rise = both(M(st, {'hips': {'p': (0, -.08, -.16), 'r': (18, 0, 0)}, 'chest': (16, 0, 0),
                       'leg.L': F('L', .02, -.3, 0, yaw=8),
                       'arm.R': staff((-.18, -.55, 1.15), (0, -.45, .9), roll=-120, elbow=(-.8, .4, -.3))}), off=.3)
    if not delay:
        return [(0, st), (.12, pre), (.3, up), (.345, mid), (.38, hit), (.45, stuck), (.6, heave), (.72, stuck), (.86, rise), (1, st)]
    # 溜め叩き：頭上に掲げたまま、わざと止まる。震えながら、さらに反り返る（香炉の火が強まる：ゲームが光らせる）
    k = [(0, st), (.07, pre), (.15, up)]
    for i, u in enumerate((.18, .21, .24, .27)):
        tr = (-1) ** i * .4
        k.append((u, M(overhead(K, hold=.3 + .7 * (i + 1) / 4), {'chest': (-14 - 3 * (i + 1) / 4 * 1.0 + tr, tr, -4)})))
    k += [(.3, overhead(K, hold=1)), (.345, mid), (.38, hit), (.45, stuck), (.6, heave), (.72, stuck), (.86, rise), (1, st)]
    return k


def slam(K):
    return attack_frames(slam_keys(K))


def delay(K):
    return attack_frames(slam_keys(K, True), 72)


def orbs(K):
    """火の玉：香炉を頭上で大きく振り回し（溜め）、前へ突き出して火の粉を扇に撒く。左手は前へ開く（呪いを放つ手）"""
    st, F = K.st, K.foot
    keys = [(0, st)]
    # 頭上で輪を描く：杖を斜めに掲げ、握りを円く回す（香炉は振り子なので、遅れて大きく回る）
    for i in range(7):
        a = i / 6 * 2 * math.pi * 1.25
        u = .04 + .25 * i / 6
        g = (-.28 + .12 * math.cos(a), -.2 + .14 * math.sin(a), 1.95 + .05 * math.sin(a))
        fw = (.3 * math.cos(a + 1.2), -.6 + .3 * math.sin(a + 1.2), .75)
        keys.append((u, M(st, {
            'hips': {'p': (0, .05, -.08), 'r': (2, 0, -14 + 6 * math.sin(a))}, 'spine': (0, 0, -8), 'chest': (-4, 0, -10 + 6 * math.sin(a)),
            'head_abs': (2, 0, 0),
            'leg.L': F('L', .02, -.14, 0, yaw=10), 'leg.R': F('R', -.04, .18, 0, pitch=12, yaw=-24),
            'arm.R': staff(g, fw, roll=-160, elbow=(-.9, .3, .1)),
            'arm.L': {'grip': (.3, -.3, 1.25), 'fwd': (-.2, -.7, .7), 'up': (-.5, -.5, -.7), 'elbow': (.8, .2, -.5), 'elbow_local': False},
            'fist.L': .4})))
    throw = M(st, {
        'hips': {'p': (0, -.14, -.15), 'r': (14, 0, 10)}, 'spine': (10, 0, 8), 'chest': (8, 0, 10), 'head_abs': (6, 0, 0),
        'leg.L': F('L', .02, -.46, 0, yaw=10), 'leg.R': F('R', -.04, .2, 0, pitch=20, yaw=-20),
        'arm.R': staff((-.2, -.78, 1.5), (.05, -1, .22), roll=-100, elbow=(-.8, .4, -.2)),
        'arm.L': {'grip': (.34, -.72, 1.5), 'fwd': (.1, -1, .25), 'up': (0, .2, -1), 'elbow': (.8, .3, -.3), 'elbow_local': False},
        'fist.L': .05})
    hold = M(throw, {'hips': {'p': (0, -.13, -.16), 'r': (16, 0, 8)}, 'head_abs': (10, 0, 0),
                     'arm.R': staff((-.22, -.74, 1.42), (.05, -1, .1), roll=-100, elbow=(-.8, .4, -.2))})
    keys += [(.36, throw), (.5, hold), (.75, M(st, {'hips': {'p': (0, -.03, -.07)}})), (1, st)]
    return attack_frames(keys)


def nova(K):
    """灰の環：杖を両手で掲げて祈るように身をかがめ（溜め）、地へ突き立てる。その瞬間、背を反らせて天を仰ぎ、周りへ灰を噴き出す"""
    st, F = K.st, K.foot
    pray = both(M(st, {
        'hips': {'p': (0, .02, -.12), 'r': (14, 0, 0)}, 'spine': (16, 0, 0), 'chest': (16, 0, 0), 'neck': (14, 0, 0), 'head_abs': (50, 0, 0),
        'arm.R': staff((-.1, -.42, 1.62), (0, -.08, 1), roll=-70, elbow=(-.8, .2, -.4))}), off=-.12, elbow=(.8, .2, -.4))
    bow = both(M(pray, {
        'hips': {'p': (0, .06, -.3), 'r': (30, 0, 0)}, 'spine': (22, 0, 0), 'chest': (20, 0, 0), 'head_abs': (62, 0, 0),
        'leg.L': F('L', .02, -.2, 0, yaw=10), 'leg.R': F('R', -.04, .22, 0, pitch=20, yaw=-14),
        'arm.R': staff((-.08, -.46, 1.5), (0, -.05, 1), roll=-70, elbow=(-.8, .2, -.4))}), off=-.12, elbow=(.8, .2, -.4))
    lift = both(M(bow, {'hips': {'p': (0, .04, -.24), 'r': (22, 0, 0)}, 'head_abs': (40, 0, 0),
                        'arm.R': staff((-.08, -.5, 1.86), (0, -.05, 1), roll=-70, elbow=(-.8, .2, -.2))}), off=-.12, elbow=(.8, .2, -.2))
    plant = both(M(bow, {
        'hips': {'p': (0, -.02, -.42), 'r': (34, 0, 0)}, 'spine': (24, 0, 0), 'chest': (20, 0, 0), 'head_abs': (66, 0, 0),
        'leg.L': F('L', .02, -.3, 0, yaw=10), 'leg.R': F('R', -.04, .26, 0, pitch=34, yaw=-14),
        'arm.R': staff((-.08, -.62, .72), (0, -.05, 1), roll=-70, elbow=(-.8, .4, -.2))}), off=-.12, elbow=(.8, .4, -.2))
    cry = M(plant, {
        'hips': {'p': (0, -.04, -.3), 'r': (12, 0, 0)}, 'spine': (-6, 0, 0), 'chest': (-16, 0, 0), 'neck': (-10, 0, 0), 'head_abs': (-42, 0, 0),
        'arm.R': staff((-.1, -.62, .76), (0, -.05, 1), roll=-70, elbow=(-.9, .2, -.2)),
        'arm.L': {'grip': (.72, -.2, 1.9), 'fwd': (.5, -.1, .85), 'up': (.3, -.9, -.2), 'elbow': (.6, .2, -.6), 'elbow_local': False},
        'fist.L': .0})
    keys = [(0, st), (.12, pray), (.24, bow), (.28, lift), (.3, plant), (.38, cry), (.46, cry), (.62, M(plant, {'head_abs': (30, 0, 0)})),
            (.85, M(st, {'hips': {'p': (0, .0, -.1)}})), (1, st)]
    return attack_frames(keys)


def wave(K):
    """地を這う波：杖を右後ろの床へ下ろして引きずり（溜め）、下から前へすくい上げる。灰の波が床を這う"""
    st, F = K.st, K.foot
    drag0 = both(M(st, {
        'hips': {'p': (-.04, .06, -.2), 'r': (22, -4, -26)}, 'spine': (14, 0, -14), 'chest': (12, -4, -16), 'head_abs': (18, 0, -6),
        'leg.L': F('L', .04, -.24, 0, yaw=16), 'leg.R': F('R', -.1, .16, 0, pitch=10, yaw=-30),
        'arm.R': staff((-.52, .02, .98), (-.35, .82, -.45), roll=-30, elbow=(-.5, .6, -.4))}), off=.34, elbow=(.3, .1, -.9))
    drag1 = M(drag0, {'hips': {'p': (-.04, .02, -.24), 'r': (26, -4, -30)}, 'chest': (14, -4, -20),
                      'arm.R': staff((-.55, .08, .92), (-.4, .78, -.48), roll=-30, elbow=(-.5, .6, -.4))})
    drag1 = both(drag1, off=.34, elbow=(.3, .1, -.9))
    mid = both(M(st, {
        'hips': {'p': (0, -.1, -.24), 'r': (20, 0, 0)}, 'spine': (12, 0, 4), 'chest': (8, 0, 6), 'head_abs': (6, 0, 0),
        'leg.L': F('L', .04, -.46, 0, yaw=10), 'leg.R': F('R', -.06, .18, 0, pitch=18, yaw=-20),
        'arm.R': staff((-.26, -.6, .95), (0, -.9, -.4), roll=-90, elbow=(-.6, .5, -.4))}), off=.34, elbow=(.6, .4, -.5))
    up = both(M(st, {
        'hips': {'p': (0, -.16, -.12), 'r': (2, 0, 6)}, 'spine': (-4, 0, 4), 'chest': (-8, 0, 4), 'head_abs': (-8, 0, 0),
        'leg.L': F('L', .04, -.5, 0, yaw=10), 'leg.R': F('R', -.06, .22, 0, pitch=30, yaw=-20),
        'arm.R': staff((-.2, -.58, 1.9), (0, -.55, .85), roll=-120, elbow=(-.8, .3, -.1))}), off=.34, elbow=(.8, .3, -.1))
    hold = M(up, {'hips': {'p': (0, -.15, -.14), 'r': (6, 0, 6)}, 'head_abs': (0, 0, 0)})
    keys = [(0, st), (.12, M(drag0, {'hips': {'p': (-.02, .04, -.14)}})), (.2, drag0), (.3, drag1), (.35, mid), (.42, up), (.55, hold),
            (.8, M(st, {'hips': {'p': (0, -.04, -.08)}})), (1, st)]
    return attack_frames(keys)


def jab(K):
    """杖突き：構えをほとんど見せず、腰の高さから杖頭を前へ突き出す。老いた祈り手が、近づく者を払いのける短い一撃。
    溜めは杖を脇へ少し引くだけ（ほぼ予兆がない）。突き出した後は腕が伸びきり、引き戻すまでがわずかな隙"""
    st, F = K.st, K.foot
    cock = both(M(st, {
        'hips': {'p': (-.02, .06, -.1), 'r': (10, 0, -10)}, 'spine': (8, 0, -8), 'chest': (8, 0, -12), 'head_abs': (12, 0, 4),
        'leg.L': F('L', .02, -.16, 0, yaw=10), 'leg.R': F('R', -.04, .16, 0, pitch=10, yaw=-20),
        'arm.R': staff((-.3, .02, 1.16), (.08, -1, .18), roll=-90, elbow=(-.7, .5, -.4))}), off=.34, elbow=(.6, .5, -.4))
    thrust = both(M(st, {
        'hips': {'p': (.02, -.16, -.16), 'r': (16, 2, 10)}, 'spine': (10, 0, 6), 'chest': (8, 2, 10), 'head_abs': (8, 0, -4),
        'leg.L': F('L', .04, -.56, 0, yaw=10), 'leg.R': F('R', -.04, .22, 0, pitch=24, yaw=-18),
        'arm.R': staff((-.12, -.86, 1.28), (.05, -1, .04), roll=-90, elbow=(-.6, .5, -.3))}), off=.34, elbow=(.6, .5, -.3))
    ext = M(thrust, {'hips': {'p': (.02, -.17, -.18), 'r': (18, 2, 10)}, 'head_abs': (12, 0, -4)})
    keys = [(0, st), (.2, cock), (.3, cock), (.37, thrust), (.45, ext), (.6, ext), (.82, M(st, {'hips': {'p': (0, -.02, -.07)}})), (1, st)]
    return attack_frames(keys)


def leap(K):
    """跳び叩き：深く沈み、杖を両手で頭上へ振りかぶりながら跳ぶ（宙で膝を抱える）。落ちる勢いのまま香炉を叩きつける。
    灰に埋もれた体を、怒りだけで持ち上げる。着いた後は叩きつけと同じく、杖の重さで前屈みに止まる"""
    st, F = K.st, K.foot
    crouch = both(M(st, {
        'hips': {'p': (0, .08, -.34), 'r': (28, 0, 0)}, 'spine': (16, 0, 0), 'chest': (14, 0, 0), 'head_abs': (6, 0, 0),
        'leg.L': F('L', .02, -.22, 0, yaw=10), 'leg.R': F('R', -.04, .22, 0, pitch=14, yaw=-14),
        'arm.R': staff((-.4, .1, .9), (-.2, .9, -.3), roll=-40, elbow=(-.6, .5, -.4))}), off=.34, elbow=(.4, .2, -.8))
    deep = M(crouch, {'hips': {'p': (0, .1, -.42), 'r': (32, 0, 0)}, 'head_abs': (2, 0, 0)})
    deep = both(M(deep, {'arm.R': staff((-.42, .16, .84), (-.2, .9, -.36), roll=-40, elbow=(-.6, .5, -.4))}), off=.34, elbow=(.4, .2, -.8))
    up = overhead(K, hold=.6)
    off = M(up, {'hips': {'p': (0, .04, .0)}, 'leg.L': F('L', .02, -.06, 0, pitch=10, yaw=8), 'leg.R': F('R', -.02, .08, 0, pitch=34, yaw=-12)})
    off = both(off, off=.3, elbow=(.8, .2, .2))
    air = M(up, {'hips': {'p': (0, .04, .02), 'r': (-2, 0, 0)},
                 'leg.L': F('L', .02, -.1, .2, pitch=-6, yaw=8), 'leg.R': F('R', -.02, .06, .16, pitch=16, yaw=-12)})
    air = both(air, off=.3, elbow=(.8, .2, .2))
    hit0 = dict(slam_keys(K))
    keys = [(0, st), (.14, crouch), (.28, deep), (.31, off), (.38, air), (.42, hit0[.345]),
            (.45, hit0[.38]), (.55, hit0[.45]), (.7, hit0[.6]), (.8, hit0[.72]), (.9, hit0[.86]), (1, st)]
    return attack_frames(keys)


# ---------------------------------------------------------------- 咆哮・よろけ・崩れ・倒れる
def roar(K):
    """後半へ：祈りが壊れる。身を縮めて震え（〜.25）、爆ぜる瞬間（.29）に両腕を開いて天を仰いで叫ぶ。最後は低く荒い構えへ"""
    st, F = K.st, K.foot
    curl = M(st, {
        'hips': {'p': (0, .06, -.2), 'r': (24, 0, 0)}, 'spine': (22, 0, 0), 'chest': (22, 0, 0), 'neck': (16, 0, 0), 'head_abs': (60, 0, 0),
        'arm.R': staff((-.2, -.3, 1.3), (.1, -.1, 1), roll=-40, elbow=(-.8, .3, -.4)),
        'arm.L': {'grip': (.08, -.32, 1.72), 'fwd': (-.6, .1, .7), 'up': (-.2, .9, -.3), 'elbow': (.8, -.2, -.3), 'elbow_local': False},
        'fist.L': .8})
    spread = M(st, {
        'hips': {'p': (0, .1, -.12), 'r': (-6, 0, 0)}, 'spine': (-12, 0, 0), 'chest': (-20, 0, 0), 'neck': (-14, 0, 0), 'head_abs': (-50, 0, 0),
        'leg.L': F('L', .02, -.14, 0, yaw=14), 'leg.R': F('R', -.03, .14, 0, yaw=-18),
        'arm.R': staff((-.88, -.12, 1.95), (-.3, -.1, 1), roll=-40, elbow=(-.6, .4, -.5)),
        'arm.L': {'grip': (.88, -.12, 1.95), 'fwd': (.5, -.1, .85), 'up': (.3, -.9, -.2), 'elbow': (.6, .4, -.5), 'elbow_local': False},
        'fist.L': .0})
    keys = [(0, st), (.12, curl)]
    for i, u in enumerate((.17, .21, .25)):
        s = (-1) ** i
        keys.append((u, M(curl, {'chest': (22 + s, s * 2, 0), 'head_abs': (60 + 2 * s, 0, 3 * s), 'hips': {'p': (0, .06, -.21 - .01 * i)}})))
    keys.append((.3, spread))
    for i, u in enumerate((.38, .46, .54, .62, .7)):
        s = (-1) ** i
        keys.append((u, M(spread, {'chest': (-20 + 1.5 * s, s, 0), 'head_abs': (-50 + 2 * s, 0, 2 * s)})))
    low = M(st, {'hips': {'p': (0, .0, -.12), 'r': (14, 0, 0)}, 'chest': (14, 0, 0), 'head_abs': (8, 0, 0)})
    keys += [(.85, low), (1, st)]
    return keys_to_frames(keys, 57)


def stag(K):
    """よろける：胸を打たれたように仰け反り、一歩下がって杖で踏みとどまる"""
    st, F = K.st, K.foot
    hit = M(st, {'hips': {'p': (0, .14, -.06), 'r': (-10, 0, 6)}, 'spine': (-8, 0, 4), 'chest': (-12, 2, 6), 'head_abs': (-24, 0, 10),
                 'leg.R': F('R', -.04, .3, 0, yaw=-14), 'leg.L': F('L', 0, -.02, .02, pitch=-10),
                 'arm.R': staff((-.42, -.2, 1.42), (-.3, -.3, .9), roll=-30, elbow=(-.8, .3, -.3)),
                 'arm.L': {'grip': (.5, -.14, 1.32), 'fwd': (.5, -.4, .6), 'up': (-.2, -.7, -.7), 'elbow': (.8, .2, -.4), 'elbow_local': False},
                 'fist.L': .2})
    catch = M(st, {'hips': {'p': (0, .12, -.14), 'r': (14, 0, 2)}, 'chest': (14, 0, 2), 'head_abs': (20, 0, 0),
                   'leg.R': F('R', -.04, .3, 0, yaw=-14),
                   'arm.R': staff((-.36, -.46, 1.02), (0, -.15, 1), roll=-20, elbow=(-.8, .4, -.3))})
    keys = [(0, st), (.12, hit), (.3, hit), (.55, catch), (1, st)]
    return keys_to_frames(keys, 27)


def stun(K):
    """崩れる（致命の一撃を受ける姿）：膝をつき、杖にすがってうなだれる。かすかに揺れる"""
    st, F = K.st, K.foot
    knock = M(st, {'hips': {'p': (0, .1, -.12), 'r': (-8, 0, 4)}, 'chest': (-10, 0, 4), 'head_abs': (-20, 0, 6)})
    kneel = M(st, {
        'hips': {'p': (0, .14, -.6), 'r': (26, 0, 4)}, 'spine': (16, 0, 0), 'chest': (16, 0, -4), 'neck': (14, 0, 0), 'head_abs': (58, 0, 10),
        'leg.L': F('L', .02, -.26, 0, yaw=8),
        'leg.R': {'ankle': tuple(K.B.ank['R'] + V((0, .42, .06))), 'foot': (70, 0, -10), 'toe': -40, 'knee': (0, -1, -.3)},
        'arm.R': staff((-.32, -.48, .9), (.05, -.12, 1), roll=-20, elbow=(-.8, .3, -.4)),
        'arm.L': {'grip': (.2, -.3, .98), 'fwd': (-.1, -.5, -.8), 'up': (-.8, 0, .3), 'elbow': (.8, .3, -.3), 'elbow_local': False},
        'fist.L': .5})
    keys = [(0, st), (.06, knock), (.2, kneel)]
    for i in range(1, 7):
        s = math.sin(i / 6 * math.pi * 2)
        keys.append((.2 + .8 * i / 6, M(kneel, {'head_abs': (58 + 3 * s, 0, 10 - 3 * s), 'chest': (16 + 2 * s, 0, -4)})))
    return keys_to_frames(keys, 75)


def death(K):
    """倒れる：仰け反り、膝から崩れて杖にすがる。最後に両手を合わせ、祈りの形のまま前へ崩れ伏す"""
    st, F = K.st, K.foot
    B = K.B
    hit = M(st, {'hips': {'p': (0, .14, -.06), 'r': (-12, 0, 4)}, 'chest': (-16, 0, 4), 'head_abs': (-34, 0, 6),
                 'arm.L': {'grip': (.5, -.18, 1.4), 'fwd': (.5, -.4, .6), 'up': (-.2, -.7, -.7), 'elbow': (.8, .2, -.4), 'elbow_local': False}})
    knees = {'ankle': tuple(B.ank['R'] + V((0, .42, .06))), 'foot': (70, 0, -10), 'toe': -40, 'knee': (0, -1, -.3)}
    kneesL = {'ankle': tuple(B.ank['L'] + V((0, .4, .06))), 'foot': (70, 0, 10), 'toe': -40, 'knee': (0, -1, -.3)}
    kneel1 = M(st, {
        'hips': {'p': (0, .14, -.6), 'r': (20, 0, 4)}, 'spine': (12, 0, 0), 'chest': (10, 0, 0), 'head_abs': (30, 0, 6),
        'leg.L': F('L', .02, -.26, 0, yaw=8), 'leg.R': knees,
        'arm.R': staff((-.32, -.5, .92), (.05, -.12, 1), roll=-20, elbow=(-.8, .3, -.4)),
        'arm.L': {'grip': (.26, -.34, .96), 'fwd': (-.1, -.5, -.8), 'up': (-.8, 0, .3), 'elbow': (.8, .3, -.3), 'elbow_local': False}})
    kneel2 = M(kneel1, {'hips': {'p': (0, .2, -.78), 'r': (10, 0, 0)}, 'leg.L': kneesL, 'leg.R': knees, 'head_abs': (20, 0, 0),
                        'arm.R': staff((-.26, -.46, .82), (.1, -.25, 1), roll=-20, elbow=(-.8, .3, -.4))})
    # 祈り：左手を杖を握る右手に重ね、頭を垂れる
    pray = M(kneel2, {'spine': (8, 0, 0), 'chest': (6, 0, 0), 'neck': (10, 0, 0), 'head_abs': (40, 0, 0),
                      'arm.R': staff((-.12, -.42, 1.18), (.1, -.2, 1), roll=-50, elbow=(-.8, .2, -.5))})
    pray = both(pray, off=-.08, elbow=(.8, .2, -.5))
    pray2 = M(pray, {'head_abs': (52, 0, 0), 'chest': (10, 0, 0)})
    fall = M(pray, {'hips': {'p': (0, .02, -.82), 'r': (50, 0, 0)}, 'spine': (24, 0, 0), 'chest': (20, 0, 0), 'neck': (16, 0, 0), 'head_abs': (80, 0, 0),
                    'arm.R': staff((-.12, -.84, .55), (.05, -.8, .55), roll=-50, elbow=(-.8, .2, -.5))})
    fall = both(fall, off=-.08, elbow=(.8, .2, -.5))
    down = M(fall, {'hips': {'p': (0, -.02, -.92), 'r': (54, 0, 0)}, 'spine': (24, 0, 0), 'chest': (22, 0, 0), 'head_abs': (95, 0, 0),
                    'arm.R': staff((-.12, -.98, .32), (.05, -.95, .25), roll=-50, elbow=(-.8, .2, -.5))})
    down = both(down, off=-.08, elbow=(.8, .2, -.5))
    keys = [(0, st), (.06, hit), (.2, kneel1), (.32, kneel2), (.48, pray), (.66, pray2), (.84, fall), (1, down)]
    return keys_to_frames(keys, 105)


# ---------------------------------------------------------------- 香炉の振り子
class _Sol(PZ.Solver):
    def _local(self, D, pos):
        self.lastD, self.lastPos = D, pos
        return super()._local(D, pos)


LC = .42          # 吊り元から香炉の重心まで（m）
DAMP = .965       # 一コマごとの速さの残り（空気と鎖の摩擦）


def write(arm, S, frames, name, loop=False):
    """PZ.write と同じ。ただし香炉の骨を、手の動きから解いた振り子の向きで打ち込む"""
    import bpy
    sol = _Sol(arm)
    c0 = (sol.t['censer'] - sol.h['censer']).normalized()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    g = V((0, 0, -9.8)) / FPS / FPS
    m = mp = None
    passes = 2 if loop else 1
    prev = {}
    states = []
    for _, P in frames:
        o_ = sol.solve(P)
        states.append((o_, dict(sol.lastD), dict(sol.lastPos)))
    for ps in range(passes):
        for fi, (t, P) in enumerate(frames):
            out, D, pos = states[fi]
            piv = pos['censer']
            if m is None:
                m = mp = piv + V((0, 0, -LC))
            v = (m - mp) * DAMP
            mp = m
            m = m + v + g
            d = m - piv
            if d.length < 1e-6:
                d = V((0, 0, -1))
            m = piv + d.normalized() * LC
            if ps < passes - 1:
                continue
            Dp = D['hand.R']
            cur = Dp @ c0
            Dn = cur.rotation_difference(d.normalized()) @ Dp
            rq = sol.rq['censer']
            out = dict(out)
            out['censer'] = (rq.inverted() @ Dp.inverted() @ Dn @ rq, None)
            f = t * FPS
            for n, (q, loc) in out.items():
                pb = arm.pose.bones[n]
                if n in prev and prev[n].dot(q) < 0:
                    q = -q
                prev[n] = q
                pb.rotation_quaternion = q
                pb.keyframe_insert('rotation_quaternion', frame=f)
                if loc is not None:
                    pb.location = loc
                    pb.keyframe_insert('location', frame=f)
    return act


# ---------------------------------------------------------------- まとめ
def clips(S):
    K = Kit(S)
    C = {}
    C['idle'] = idle(K)
    # 行列の歩み：一周（二歩）1.5 m を 1.3 秒。重い足を少しだけ持ち上げる
    C['walk'] = gait(K, (0, -1), 1.5, 1.3, lift=.08, lean=4)
    C['strafeL'] = gait(K, (1, 0), .42, 1.0, beta=.6, lift=.06, side=True)
    C['strafeR'] = gait(K, (-1, 0), .42, 1.0, beta=.6, lift=.06, side=True)
    C['back'] = gait(K, (0, 1), .9, 1.2, lift=.06, lean=2)
    C['sweep'] = sweep(K)
    C['sweep_b'] = sweep_b(K)
    C['slam'] = slam(K)
    C['delay'] = delay(K)
    C['orbs'] = orbs(K)
    C['nova'] = nova(K)
    C['wave'] = wave(K)
    C['jab'] = jab(K)
    C['leap'] = leap(K)
    C['roar'] = roar(K)
    C['stag'] = stag(K)
    C['stun'] = stun(K)
    C['death'] = death(K)
    LOCO.clear()
    LOCO.update(walk=1.5, walkT=1.3, strafe=.42, strafeT=1.0, back=.9, backT=1.2,
                idle=(len(C['idle']) - 1) / FPS, death=(len(C['death']) - 1) / FPS, roar=(len(C['roar']) - 1) / FPS)
    return C


LOOPS = {'idle', 'walk', 'strafeL', 'strafeR', 'back'}
# 確かめ用の絵：(動き, 割合, 向き)
SHOTS = [('idle', 0, 20), ('walk', .25, 70), ('sweep', .3, 20), ('sweep', .39, 20), ('sweep_b', .39, 20), ('slam', .3, 70),
         ('slam', .4, 70), ('orbs', .36, 40), ('nova', .3, 30), ('nova', .4, 30), ('wave', .3, 60), ('wave', .42, 60),
         ('jab', .3, 60), ('jab', .4, 60), ('leap', .28, 60), ('leap', .38, 60), ('leap', .45, 60), ('roar', .4, 20), ('stun', .6, 40), ('death', .66, 50), ('death', 1, 70)]


def build(arm, S, only=None):
    acts = {}
    for name, fr in clips(S).items():
        if only and name not in only:
            continue
        fr = [(f / FPS, P) for f, (_, P) in enumerate(fr)]
        acts[name] = write(arm, S, fr, name, loop=name in LOOPS)
    return acts
