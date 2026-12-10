"""主人公の動き。pose.Solver に「狙い」を渡して、一コマずつ解いて打つ。
自然に見せるための決まりごと
- 足は地面に着いているあいだ滑らせない（歩幅 × 一歩の時間 ＝ ゲームの中の速さ）
- 腰が先に回り、胸、肩、腕、剣の順に遅れて回る（体の芯から末端へ力が伝わる）
- 振る前に逆へ溜め（予備動作）、振った後も少し流れる（フォロースルー）
- 頭は狙いの方を向き続ける（視線が揺れない）
- 止まっていても、呼吸と体重の移し替えで、かすかに動き続ける
キーの合間は Catmull-Rom（なめらかに速さがつながる曲線）でつなぐ"""
import math, os
from mathutils import Vector, Quaternion
import pose as PZ
import ual
import numpy as np

V = Vector


# ---------------------------------------------------------------- 姿勢の辞書を混ぜる
def merge(*ds):
    out = {}
    for d in ds:
        for k, v in d.items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                out[k] = merge(out[k], v)
            else:
                out[k] = v
    return out


def _cr(p0, p1, p2, p3, u, t0, t1, t2, t3):
    """Catmull-Rom（間隔が不ぞろいなキーにも使える形）"""
    if isinstance(p1, dict):
        return {k: _cr(p0.get(k, p1[k]), p1[k], p2.get(k, p1[k]), p3.get(k, p2.get(k, p1[k])), u, t0, t1, t2, t3)
                for k in set(p1) | set(p2) if k in p1 and k in p2} | {k: (p1[k] if k in p1 else p2[k]) for k in set(p1) ^ set(p2)}
    if isinstance(p1, (int, float)):
        # 行き過ぎない曲線（止まるキーでは速さ 0。向きが変わるところで山を作らない）
        d1 = (p2 - p1) / (t2 - t1)
        d0 = (p1 - p0) / (t1 - t0) if t1 > t0 else d1
        d2 = (p3 - p2) / (t3 - t2) if t3 > t2 else d1

        def tan(a, b):
            if a * b <= 0:
                return 0.0
            m = (a + b) / 2
            return max(-3 * min(abs(a), abs(b)), min(3 * min(abs(a), abs(b)), m))
        m1 = tan(d0, d1) * (t2 - t1)
        m2 = tan(d1, d2) * (t2 - t1)
        u2, u3 = u * u, u * u * u
        return (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * m2
    if p1 is None or p2 is None:
        return p1 if u < .5 else p2
    return tuple(_cr(a, b, c, d, u, t0, t1, t2, t3) for a, b, c, d in zip(p0, p1, p2, p3))


def norm(P):
    """Vector を tuple に（混ぜやすく）"""
    if isinstance(P, dict):
        return {k: norm(v) for k, v in P.items()}
    if isinstance(P, Vector):
        return tuple(P)
    if isinstance(P, list):
        return tuple(P)
    return P


def sample(keys, t, loop=False):
    keys = [(a, norm(p)) for a, p in keys]
    ts = [k[0] for k in keys]
    if t <= ts[0]:
        return keys[0][1]
    if t >= ts[-1]:
        return keys[-1][1]
    i = max(j for j in range(len(ts) - 1) if ts[j] <= t)
    n = len(keys)
    if loop:
        span = ts[-1] - ts[0]
        k0 = keys[i - 1] if i > 0 else (keys[-2][0] - span, keys[-2][1])
        k3 = keys[i + 2] if i + 2 < n else (keys[1][0] + span, keys[1][1])
    else:
        k0 = keys[i - 1] if i > 0 else keys[i]
        k3 = keys[i + 2] if i + 2 < n else keys[i + 1]
    k1, k2 = keys[i], keys[i + 1]
    u = (t - k1[0]) / (k2[0] - k1[0])
    return _cr(k0[1], k1[1], k2[1], k3[1], u, k0[0], k1[0], k2[0], k3[0])


# ---------------------------------------------------------------- 体の寸法
STANCE_W = .12   # 立ち姿の足首の、体の中心からの距離 m


class Body:
    def __init__(self, S):
        self.S = S
        h = S.h
        # 骨の基準の姿勢は脚を少し開いている（足首が中心から約 20cm）。立ち姿の足は腰の関節の真下あたり（12cm）に寄せる
        self.ank, self.ball = {}, {}
        for L in 'LR':
            a, t = h[f'foot.{L}'].copy(), h[f'toe.{L}'].copy()
            dx = math.copysign(STANCE_W, a.x) - a.x
            a.x += dx
            t.x += dx
            self.ank[L], self.ball[L] = a, t
        self.hip = h['hips'].copy()
        self.sh = {L: h[f'upper_arm.{L}'].copy() for L in 'LR'}

    def foot(self, L, p, pitch=0.0, yaw=0.0):
        """足の置き場所 p（足首の真下の地面の位置からのずれ）と、つま先立ち（+）・かかと着き（-）"""
        a0 = self.ank[L]
        base = V((a0.x + p[0], a0.y + p[1], a0.z + p[2]))
        if pitch > 0:          # かかとを上げる：つま先の付け根を支点に
            piv = self.ball[L] + V((p[0], p[1], p[2]))
        else:                  # つま先を上げる：かかとを支点に
            piv = V((base.x, base.y + .045, p[2]))
        q = PZ.E((pitch, 0, 0))
        ank = piv + q @ (base - piv)
        return {'ankle': tuple(ank), 'foot': (pitch, 0, yaw), 'toe': -max(0.0, pitch) * .9}


# ---------------------------------------------------------------- 立ち姿（基準）
def stance(B, breathe=0.0, shift=0.0):
    """立ち姿。左足に体重を乗せ、右足を少し前へ緩める。breathe：吸う（0〜1）、shift：体重の揺れ
    素材の立ち姿（B.base）があれば、それを基準にする（技の始まりと終わりが、立っている動きと滑らかにつながる）"""
    if getattr(B, 'base', None):
        return __import__('copy').deepcopy(B.base)
    return {
        'hips': {'p': (.02 + shift * .01, 0, -.014 + breathe * .002), 'r': (0, -3 - shift, 4)},
        'spine': (1 - breathe * 1.5, 2, -2), 'chest': (-2 - breathe * 2.5, 2, -2), 'neck': (2 + breathe, 0, 0),
        'head_abs': (3 - breathe * .5, 0, 1 + shift * 1.5),
        'leg.L': B.foot('L', (-.01, 0, 0), yaw=6),
        'leg.R': B.foot('R', (-.03, -.07, 0), yaw=-14),
        'arm.R': {'grip': (-.25, -.07 - breathe * .005, .9 + breathe * .006), 'fwd': (-.12, -.75, -.6), 'up': (1, 0, 0)},
        'arm.L': {'grip': (.24, -.03, .91 + breathe * .006), 'fwd': (.05, -.6, -.8), 'up': (-1, 0, 0)},
        'shoulder.L': (0, -breathe * 2, 0), 'shoulder.R': (0, breathe * 2, 0),
        'fist.R': 1, 'fist.L': .55,
    }


def ready(B, crouch=0.0):
    """構え：膝を緩め、剣を前へ"""
    return merge(stance(B), {
        'hips': {'p': (.0, 0, -.04 - crouch), 'r': (4, 0, 10)},
        'spine': (6, 0, -4), 'chest': (2, 0, -6), 'head_abs': (2, 0, 0),
        'leg.L': B.foot('L', (.02, -.12, 0), yaw=8),
        'leg.R': B.foot('R', (-.04, .1, 0), yaw=-24),
        'arm.R': {'grip': (-.2, -.32, 1.0), 'fwd': (.1, -.8, .55), 'up': (1, 0, 0)},
        'arm.L': {'grip': (.2, -.12, 1.0), 'fwd': (0, -.7, -.7), 'up': (-1, 0, 0)},
        'fist.L': .75,
    })


# ---------------------------------------------------------------- 足どり
def gait(B, cyc, T, beta, lift, bob, lean, arms, frames, name, run=False):
    """cyc：一周（二歩）の距離 m、T：一周の時間 s、beta：足が地面に着いている割合"""
    out = []
    for f in range(frames + 1):
        ph = f / frames
        P = stance(B)
        P['hips'] = {'p': [0, 0, 0], 'r': [lean * .5, 0, 0]}
        for L, off in (('L', 0.0), ('R', .5)):
            q = (ph + off) % 1
            sgn = 1 if L == 'L' else -1
            if q < beta:                     # 着いている：後ろへ流れる（体が前へ進む）
                s = q / beta
                y = -cyc * beta / 2 + cyc * beta * s
                z = 0.0
                pitch = -14 * max(0, 1 - s / .12) if not run else 0
                pitch += (32 if not run else 45) * max(0, (s - .72) / .28) ** 1.6
            else:                            # 振り出す：持ち上げて前へ
                s = (q - beta) / (1 - beta)
                e = .5 - .5 * math.cos(math.pi * s)
                y = cyc * beta / 2 - cyc * beta * e
                z = lift * math.sin(math.pi * s) ** (1.3 if run else 1.6)
                pitch = (32 if not run else 45) * (1 - s) ** 2 - 14 * max(0, (s - .8) / .2) * (0 if run else 1)
            # 足は体の中心線の近くに着く（歩き：中心から 7.5cm、走り：6cm）。脚を開いたまま歩くと、がに股に見える
            x = -sgn * (STANCE_W - (.075 if not run else .06))
            P[f'leg.{L}'] = B.foot(L, (x, y, z), pitch=pitch, yaw=sgn * (6 if not run else 3))
        # 腰：歩きは片足立ちの真ん中で高い。走りは着地で沈み、宙で高い
        w2 = math.cos(4 * math.pi * (ph - beta / 2))
        P['hips']['p'][2] = (-.02 + bob * w2) if not run else (-.075 - bob * math.cos(4 * math.pi * (ph - beta / 2)))
        sway = math.sin(2 * math.pi * (ph - beta / 2 + .25))
        P['hips']['p'][0] = (.022 if not run else .008) * -sway * -1
        yaw = (7 if not run else 10) * math.sin(2 * math.pi * ph + math.pi / 2)
        P['hips']['r'] = [lean * .4, (4 if not run else 3) * sway, yaw]
        P['spine'] = (lean * .4, -sway * 1.5, -yaw * .6)
        P['chest'] = (lean * .3, -sway * 1.5, -yaw * 1.0)
        P['neck'] = (0, 0, 0)
        P['head_abs'] = (-lean * .2 + 4, 0, 0)
        # 腕：脚と逆に振る。右手は剣を持つので振りは小さく、刃は前下へ
        sw = math.sin(2 * math.pi * ph + math.pi / 2)
        ar, al = arms
        if not run:
            P['arm.R'] = {'grip': (-.25, -.06 - ar * sw, .9 + .02 * abs(sw)), 'fwd': (-.12, -.75, -.6), 'up': (1, 0, 0)}
            P['arm.L'] = {'grip': (.25, -.03 + al * sw, .92 + .03 * abs(sw)), 'fwd': (.05, -.6, -.8), 'up': (-1, 0, 0)}
        else:   # 走り：手は肩掛けの裾より下で振る（肘が裾の高さにあるので、胸まで振り上げると前腕が布を突き抜ける）
            P['arm.R'] = {'grip': (-.27, -.08 - ar * sw, .93 + .04 * max(0, sw)), 'fwd': (-.2, .35 - .4 * sw, -.85), 'up': (1, 0, .2),
                          'elbow': (-.3, .8, -.3)}
            P['arm.L'] = {'grip': (.23, -.1 + al * sw, .93 + .05 * max(0, -sw)), 'fwd': (.1, -.7, .1), 'up': (-1, 0, .2),
                          'elbow': (.3, .9, -.2)}
            P['fist.L'] = .8
        out.append((f / 30, P))
    return out


# ---------------------------------------------------------------- 攻撃
# 時間の割合：0〜.3 溜め、.3〜.45 振る、.45〜1 戻る（ゲームが技の長さに合わせて伸ばす）
TA = (0, .12, .3, .345, .39, .45, .6, .8, 1)


def attack(B, wind, strike_a, strike_b, follow, step=(.0, -.22), crouch=.05, body=None):
    """wind：溜めの姿勢、strike_a/b：振りの途中と振り切り、follow：流れ。step：左足の踏み込み（x, y）"""
    st = stance(B)
    rd = ready(B, 0)
    stepL = B.foot('L', (.02 + step[0], -.12 + step[1], 0), yaw=8)
    liftL = B.foot('L', (.02 + step[0] * .6, -.12 + step[1] * .6, .05), pitch=-8, yaw=8)
    keys = [
        (0, st),
        (.12, merge(rd, {'hips': {'p': (0, .02, -.04)}})),
        (.3, merge(rd, wind)),
        (.345, merge(rd, strike_a, {'leg.L': liftL, 'hips': {'p': (0, -.04, -.05 - crouch * .5)}})),
        (.39, merge(rd, strike_b, {'leg.L': stepL, 'hips': {'p': (0, -.1, -.06 - crouch)}})),
        (.45, merge(rd, follow, {'leg.L': stepL, 'hips': {'p': (0, -.11, -.07 - crouch)}})),
        (.6, merge(rd, follow, {'leg.L': stepL, 'hips': {'p': (0, -.09, -.06 - crouch * .6)}})),
        (.8, merge(rd, {'hips': {'p': (0, -.03, -.045)}})),
        (1, st),
    ]
    if body:
        keys = [(t, merge(p, body.get(t, {}))) for t, p in keys]
    return keys


def mirror(P):
    """左右を入れ替える（双短剣の左手の振りなど）"""
    if isinstance(P, dict):
        out = {}
        for k, v in P.items():
            mk = k
            if k.endswith('.L'):
                mk = k[:-2] + '.R'
            elif k.endswith('.R'):
                mk = k[:-2] + '.L'
            if k in ('grip', 'fwd', 'up', 'elbow', 'ankle', 'p', 'knee'):
                out[mk] = (-v[0], v[1], v[2])
            elif k in ('r', 'foot') or mk in ('spine', 'chest', 'neck', 'head', 'head_abs') or mk.startswith('shoulder'):
                out[mk] = (v[0], -v[1], -v[2])
            else:
                out[mk] = mirror(v)
        return out
    return P


# ---------------------------------------------------------------- 素材の動き（リターゲット）
LOCO = {'rollSpin': False}
ROLL_END = 32   # 前転の素材の、起き上がりかけたところ（毎秒 30 コマで数えて）。そこから立ち姿へ溶かす
TILT = 50   # 剣を持つ手首を小指の側へ折る角度（素材の人は素手なので、そのままだと刃が水平に突き出る）
def blade(P, L, ang):
    """剣の向きを、手のひらの向きの軸のまわりに ang 度まわす（手首を小指の側へ折ると、刃先が下がる）"""
    am = P[f'arm.{L}']
    q = Quaternion(Vector(am['up']).normalized(), math.radians(ang))
    am['fwd'] = tuple(q @ Vector(am['fwd']))


def asset_loop(RT, clip, hold=('R',), tilt=0.0, align=True):
    """素材の繰り返す動きを、そのまま一コマずつ。align：左足が前に着く瞬間から始める（歩きと走りを混ぜても脚がずれない）"""
    n = RT.n(clip) - 1            # 最後のコマは最初と同じ
    s = RT.contact_start(clip) if align else 0
    out = []
    for f in range(n + 1):
        P = RT.pose(clip, (s + f) % n, hold=hold)
        if tilt:
            blade(P, 'R', tilt)
        out.append((f / 30, P))
    return out


def asset_once(RT, clip, hold=('R',), tilt=0.0, a=0, b=None):
    out = []
    for i in range(a, b if b is not None else RT.n(clip)):
        P = RT.pose(clip, i, hold=hold)
        if tilt:
            blade(P, 'R', tilt)
        out.append((len(out) / 30, P))
    return out


def plerp(a, b, s):
    """二つの姿勢の辞書を s（0〜1）で混ぜる。片方にしかない値は、ある方を使う"""
    if isinstance(a, dict) and isinstance(b, dict):
        out = {k: (plerp(a[k], b[k], s) if k in a and k in b else (a[k] if k in a else b[k])) for k in set(a) | set(b)}
        if all(k in a and k in b for k in ('fwd', 'up')):
            # 手の向き：刃の向きと手のひらの向きを、一つの回転として球面で混ぜる（成分ごとに混ぜると、
            # 向きが大きく変わるとき途中で刃があらぬ方を向く）
            q = PZ.basis(V(a['fwd']), V(a['up'])).slerp(PZ.basis(V(b['fwd']), V(b['up'])), s)
            out['fwd'], out['up'] = tuple(q @ V((0, 1, 0))), tuple(q @ V((0, 0, 1)))
        return out
    if isinstance(a, bool) or isinstance(b, bool):
        return a if s < .5 else b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + (b - a) * s
    if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
        return tuple(x + (y - x) * s for x, y in zip(a, b))
    return a if s < .5 else b


def smooth01(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def asset_attack(B, clip, frames=120, pose=None, win=None, head=.06, tail=.82, reach=(), RT=None, st=None, guard=True, glen=1.3):
    """素材の技を、ゲームの技の時間の決まり（0〜0.3 溜め／0.3〜0.45 振る／0.45〜1 戻る）に合わせて伸び縮みさせる。
    frames：コマ数。書き出しは 2 コマおきなので、振る区間（15%）に 9 コマ残るよう 120 にしている（60 だと 4〜5 コマで、
    刃の通り道（＝当たりと風切りの帯）が角ばる。ゲームは技の動きを 0〜1 の割合で読むので、コマ数を変えても速さは変わらない）。
    pose(P, t)：一コマずつ手を加える（左右を入れ替える・両手で持つ など）。
    win：(振り始め, 振り終わり, 終わり) か (始まり, 振り始め, 振り終わり, 終わり) のコマ。長い連続技の一部だけを使うときは始まりを渡す。
    始まりと終わりは立ち姿へ溶かす（技どうし・立つ動きとの継ぎ目が跳ねないように）"""
    RT = RT or B.RT
    w = win or RT.strike(clip)
    t0, ts, te, tn = w if len(w) == 4 else (0.0,) + tuple(w)
    out = []
    for f in range(frames + 1):
        u = f / frames
        if u < .3:
            t = t0 + (ts - t0) * u / .3
        elif u < .45:
            t = ts + (te - ts) * (u - .3) / .15
        else:
            t = te + (tn - te) * (u - .45) / .55
        P = RT.pose(clip, t, reach=reach)
        if pose:
            P = pose(P, t)
        s0 = st(u) if callable(st) else (st or stance(B))
        if u < head:
            P = plerp(s0, P, smooth01(u / head))
        if u > tail:
            P = plerp(P, s0, smooth01((u - tail) / (1 - tail)))
        if guard:           # 混ぜたあとにも刃先が床へ入らないよう、最後に見る
            floor_guard(P, 'R', glen)
            if P.get('fist.L', 0) >= .95 and 'arm.L' in P:
                floor_guard(P, 'L', .6)
        out.append((f / 30, P))
    return out


def floor_guard(P, L='R', blade=1.3, low=.08):
    """剣先が床に刺さらないように、手首を返して刃先を上げる（素材の人は素手なので、低い振り抜きで刃が床へ届く）"""
    am = P.get(f'arm.{L}')
    if not am:
        return P
    g, f, n = Vector(am['grip']), Vector(am['fwd']).normalized(), Vector(am['up']).normalized()
    if g.z + f.z * blade >= low:
        return P
    best = None
    for sgn in (1, -1):
        for a in range(2, 91, 2):
            f2 = Quaternion(n, math.radians(a * sgn)) @ f
            if g.z + f2.z * blade >= low:
                if best is None or a < best[0]:
                    best = (a, f2)
                break
    if best is None:        # 手首だけでは足りない：刃を水平より上へ
        f2 = Vector((f.x, f.y, 0)).normalized()
        best = (0, f2)
    am['fwd'] = tuple(best[1])
    am['up'] = tuple((n - best[1] * n.dot(best[1])).normalized())
    return P


def two_hand(P, off=.1):
    """左手を右手の下（柄の後ろ）に添える：刃の向きは同じ、手のひらは向かい合う"""
    R = P['arm.R']
    f, up = Vector(R['fwd']), Vector(R['up'])
    P['arm.L'] = {'grip': tuple(Vector(R['grip']) - f * off), 'fwd': tuple(f), 'up': tuple(-up)}
    P['fist.L'] = .95
    P.pop('shoulder.L', None)
    return P


def backhand(P):
    """左右を映した体で、右手に「映した右手の軌跡」を持たせる（逆手の切り返し）"""
    M = mirror(P)
    R = dict(M['arm.L'])
    R['up'] = tuple(-Vector(R['up']))
    M['arm.L'], M['arm.R'] = P['arm.L'], R
    M['fist.R'], M['fist.L'] = 1, P.get('fist.L', .6)
    M.pop('shoulder.L', None)   # 鎖骨は腕の高さから自動で（手が上がれば肩もすくむ）
    M.pop('shoulder.R', None)
    return M


# ---------------------------------------------------------------- 武器ごとの構え（胸に対する手の位置）
def chest_frame(B, P):
    """姿勢 P の胸の骨の、位置と向き（世界の座標）。Solver と同じ順に、腰 → 背骨 → 胸と積む"""
    h = B.S.h
    Dh = PZ.E(P['hips'].get('r'))
    hp = h['hips'] + V(P['hips'].get('p', (0, 0, 0)))
    Ds = Dh @ PZ.E(P.get('spine'))
    ps = hp + Dh @ (h['spine'] - h['hips'])
    Dc = Ds @ PZ.E(P.get('chest'))
    return ps + Ds @ (h['chest'] - h['spine']), Dc


def hold_frame(B, P, stiff=.3):
    """構えの手を置く基準：胸の位置と、胸の向きのうち「水平の向き（ひねり）」を主に、前後左右の傾きは stiff 割だけ。
    走ると胸は 35〜45 度も前へ倒れる。手をそれに丸ごと付けると、担いだ刃が立ったり寝たりして暴れる"""
    p, D = chest_frame(B, P)
    f = D @ V((0, -1, 0))
    yaw = Quaternion((0, 0, 1), math.atan2(-f.x, -f.y) * -1) if f.xy.length > 1e-4 else Quaternion()
    return p, yaw.slerp(D, stiff)


def to_chest(B, ref, arms):
    """世界の座標で決めた手（姿勢 ref のときの）を、胸から見た値に直す"""
    p, D = hold_frame(B, ref)
    Di = D.inverted()
    return {k: {n: (Di @ (V(v) - p) if n == 'grip' else Di @ V(v)) for n, v in am.items() if n != 'elbow_local'}
            for k, am in arms.items()}


def put_hold(B, P, hold, k=1.0, off=None):
    """胸から見た手の位置 hold を、姿勢 P の胸に乗せて置く（歩いて胸が揺れれば、担いだ武器も一緒に揺れる）。
    k：素材の手からどれだけ寄せるか（0〜1）。off：胸から見た手のずれ（歩くときの腕の振りを少し残す）"""
    p, D = hold_frame(B, P)
    for key, am in hold.items():
        g = am['grip'] + (off[key] if off and key in off else V())
        w = {'grip': tuple(p + D @ g), 'fwd': tuple(D @ am['fwd']), 'up': tuple(D @ am['up']), 'elbow_local': False}
        if 'elbow' in am:
            w['elbow'] = tuple(D @ am['elbow'])
        P[key] = w if k >= 1 or key not in P else plerp(P[key], w, k)
        P.pop('shoulder.' + key[-1], None)
    return P


def held_loop(B, RT, clip, hold, keep=0.0, align=True, fists=None, extra=None, calm=1.0):
    """素材の足どり（立つ・歩く・走る）に、武器の構えの手を乗せる。keep：素材の腕の振りを何割残すか。
    calm：胴のひねり（左右へ振れる分）を何倍にするか。重い物を担ぐ人は、胴をひねらずに走る"""
    fr = asset_loop(RT, clip, tilt=TILT, align=align)
    if calm != 1.0:
        for key, k in (('hips', calm ** .5), ('spine', calm), ('chest', calm)):
            get = (lambda P: P['hips']['r']) if key == 'hips' else (lambda P, key=key: P[key])
            mz = sum(get(P)[2] for _, P in fr) / len(fr)
            for _, P in fr:
                x, y, z = get(P)
                r = (x, y * k, mz + (z - mz) * k)
                if key == 'hips':
                    P['hips']['r'] = r
                else:
                    P[key] = r
    off = None
    if keep:
        loc = []
        for _, P in fr:
            p, D = hold_frame(B, P)
            loc.append({k: D.inverted() @ (V(P[k]['grip']) - p) for k in hold})
        mean = {k: sum((l[k] for l in loc), V()) / len(loc) for k in hold}
    out = []
    for i, (t, P) in enumerate(fr):
        o = {k: (loc[i][k] - mean[k]) * keep for k in hold} if keep else None
        P = put_hold(B, P, hold, off=o)
        P.update(fists or {})
        if extra:
            P = extra(P, i / max(1, len(fr) - 1))
        out.append((t, P))
    return out


def unit(v):
    return tuple(V(v).normalized())


def ortho(up, fwd):
    f = V(fwd).normalized()
    u = V(up)
    return tuple((u - f * u.dot(f)).normalized())


def clips(B):
    C = {}
    RT = B.RT = ual.Retarget(B.S)
    # 手で書いた技の基準になる立ち姿：素材の立ち姿の最初のコマ。膝・肘の向きは技ごとに決めるので外す
    base = RT.pose('Idle_Loop', 0)
    blade(base, 'R', TILT)
    for k in ('leg.L', 'leg.R'):
        base[k].pop('knee', None)
    for k in ('arm.L', 'arm.R'):
        base[k].pop('elbow', None)
        base[k].pop('elbow_local', None)
    B.base = base
    # ---- 立つ：4 秒で一呼吸半。吸うと胸が上がり、ときどき体重を移す ----
    keys = []
    for i in range(9):
        t = i / 8 * 4
        br = .5 - .5 * math.cos(2 * math.pi * t / 4 * 1.0)
        sh = math.sin(2 * math.pi * t / 4) * .6
        keys.append((t, stance(B, br, sh)))
    C['idle'] = ('loop', keys, 120)
    # ---- 歩く：一周 1.5 m、1.07 秒（毎秒 1.4 m）。走る：一周 3.6 m、0.64 秒（毎秒 5.6 m）----
    C['walk'] = ('raw', gait(B, 1.5, 1.07, .62, .07, .012, 4, (.1, .16), 32, 'walk'), 32)
    C['run'] = ('raw', gait(B, 3.6, .64, .36, .2, .03, 14, (.16, .26), 20, 'run', run=True), 20)

    # ---- 横薙ぎ（左から右へ＝ゲームの dir 1）：手の甲を上に、刃を寝かせて ----
    C['slash1'] = ('keys', attack(B,
        {'hips': {'r': (4, 0, 28)}, 'spine': (6, 0, 14), 'chest': (0, 4, 22), 'head_abs': (2, 0, 6),
         'arm.R': {'grip': (.14, -.18, 1.2), 'fwd': (.75, .6, .2), 'up': (0, .2, -1), 'elbow': (-.2, .3, -.9)}},
        {'hips': {'r': (6, 0, 4)}, 'spine': (8, 0, 0), 'chest': (4, 0, -6),
         'arm.R': {'grip': (-.08, -.55, 1.18), 'fwd': (.15, -1, 0), 'up': (0, 0, -1), 'elbow': (-.4, .5, -.7)}},
        {'hips': {'r': (6, 0, -16)}, 'spine': (8, 0, -10), 'chest': (4, -4, -22),
         'arm.R': {'grip': (-.45, -.32, 1.12), 'fwd': (-.85, -.4, -.05), 'up': (0, 0, -1), 'elbow': (-.3, .6, -.6)}},
        {'hips': {'r': (6, 0, -22)}, 'spine': (8, 0, -12), 'chest': (4, -4, -26),
         'arm.R': {'grip': (-.42, -.05, 1.02), 'fwd': (-.7, .5, -.4), 'up': (0, 0, -1), 'elbow': (-.2, .7, -.6)}}), 60)
    # ---- 横薙ぎ（右から左へ＝dir -1）：手のひらを上に ----
    C['slash2'] = ('keys', attack(B,
        {'hips': {'r': (4, 0, -24)}, 'spine': (6, 0, -12), 'chest': (0, -4, -24), 'head_abs': (2, 0, -4),
         'arm.R': {'grip': (-.42, .02, 1.18), 'fwd': (-.6, .7, .25), 'up': (0, 0, 1), 'elbow': (-.5, .6, -.5)}},
        {'hips': {'r': (6, 0, -2)}, 'spine': (8, 0, 0), 'chest': (4, 0, 4),
         'arm.R': {'grip': (-.12, -.56, 1.16), 'fwd': (-.15, -1, 0), 'up': (0, 0, 1), 'elbow': (-.5, .3, -.7)}},
        {'hips': {'r': (6, 0, 18)}, 'spine': (8, 0, 10), 'chest': (4, 4, 22),
         'arm.R': {'grip': (.16, -.4, 1.12), 'fwd': (.85, -.4, -.05), 'up': (0, 0, 1), 'elbow': (-.6, .2, -.7)}},
        {'hips': {'r': (6, 0, 22)}, 'spine': (8, 0, 12), 'chest': (4, 4, 26),
         'arm.R': {'grip': (.2, -.2, 1.02), 'fwd': (.7, .3, -.55), 'up': (0, 0, 1), 'elbow': (-.6, .3, -.6)}}), 60)
    # ---- 振り下ろし：頭の上へ大きく溜めて、まっすぐ落とす。両手を添える ----
    C['overhead'] = ('keys', attack(B,
        {'hips': {'r': (-4, 0, 6)}, 'spine': (-8, 0, 2), 'chest': (-8, 0, 2), 'head_abs': (-4, 0, 0),
         'arm.R': {'grip': (-.06, .02, 1.72), 'fwd': (.05, .75, .35), 'up': (1, 0, 0), 'elbow': (-.6, -.2, .2)},
         'arm.L': {'grip': (.02, .0, 1.66), 'fwd': (.05, .75, .35), 'up': (-1, 0, 0), 'elbow': (.6, -.2, .2)}, 'fist.L': .9},
        {'hips': {'r': (8, 0, 0)}, 'spine': (10, 0, 0), 'chest': (6, 0, 0),
         'arm.R': {'grip': (-.06, -.4, 1.5), 'fwd': (0, -.6, .8), 'up': (1, 0, 0), 'elbow': (-.6, .3, -.3)},
         'arm.L': {'grip': (.0, -.4, 1.44), 'fwd': (0, -.6, .8), 'up': (-1, 0, 0), 'elbow': (.6, .3, -.3)}, 'fist.L': .9},
        {'hips': {'r': (16, 0, 0)}, 'spine': (20, 0, 0), 'chest': (12, 0, 0), 'head_abs': (14, 0, 0),
         'arm.R': {'grip': (-.06, -.52, .98), 'fwd': (0, -.85, -.5), 'up': (1, 0, 0), 'elbow': (-.6, .4, -.5)},
         'arm.L': {'grip': (.01, -.47, .94), 'fwd': (0, -.85, -.5), 'up': (-1, 0, 0), 'elbow': (.6, .4, -.5)}, 'fist.L': .9},
        {'hips': {'r': (18, 0, 0)}, 'spine': (22, 0, 0), 'chest': (12, 0, 0), 'head_abs': (16, 0, 0),
         'arm.R': {'grip': (-.06, -.44, .8), 'fwd': (0, -.6, -.8), 'up': (1, 0, 0), 'elbow': (-.6, .4, -.5)},
         'arm.L': {'grip': (.01, -.4, .78), 'fwd': (0, -.6, -.8), 'up': (-1, 0, 0), 'elbow': (.6, .4, -.5)}, 'fist.L': .9},
        step=(.0, -.3), crouch=.12), 60)
    # ---- 突き：剣を腰へ引き、体ごと前へ ----
    C['thrust'] = ('keys', attack(B,
        {'hips': {'r': (0, 0, -22)}, 'spine': (2, 0, -10), 'chest': (-2, 0, -18), 'head_abs': (0, 0, -4),
         'arm.R': {'grip': (-.3, .14, 1.06), 'fwd': (.05, -1, .05), 'up': (1, 0, .1), 'elbow': (-.4, .9, .1)},
         'arm.L': {'grip': (.3, -.25, 1.15), 'fwd': (0, -.6, .4), 'up': (-1, 0, 0)}},
        {'hips': {'r': (6, 0, -6)}, 'spine': (8, 0, 0), 'chest': (6, 0, 0),
         'arm.R': {'grip': (-.22, -.25, 1.12), 'fwd': (.05, -1, .03), 'up': (1, 0, 0), 'elbow': (-.4, .9, -.2)},
         'arm.L': {'grip': (.26, .02, 1.05), 'fwd': (0, -.4, -.8), 'up': (-1, 0, 0)}},
        {'hips': {'r': (10, 0, 10)}, 'spine': (12, 0, 6), 'chest': (8, 0, 10), 'head_abs': (6, 0, 0),
         'arm.R': {'grip': (-.1, -.78, 1.16), 'fwd': (.02, -1, .02), 'up': (1, 0, 0), 'elbow': (-.6, .4, -.5)},
         'arm.L': {'grip': (.28, .12, 1.0), 'fwd': (0, -.2, -.9), 'up': (-1, 0, 0)}},
        {'hips': {'r': (12, 0, 12)}, 'spine': (12, 0, 6), 'chest': (8, 0, 10), 'head_abs': (6, 0, 0),
         'arm.R': {'grip': (-.1, -.74, 1.12), 'fwd': (.02, -1, -.05), 'up': (1, 0, 0), 'elbow': (-.6, .4, -.5)},
         'arm.L': {'grip': (.28, .1, .98), 'fwd': (0, -.2, -.9), 'up': (-1, 0, 0)}},
        step=(.0, -.34), crouch=.1), 60)
    # ---- 双短剣：交差（両手を外から内へ） ----
    C['cross'] = ('keys', attack(B,
        {'hips': {'r': (-2, 0, 0)}, 'chest': (-8, 0, 0), 'head_abs': (0, 0, 0),
         'arm.R': {'grip': (-.5, -.15, 1.38), 'fwd': (-.6, .1, .8), 'up': (0, -1, 0), 'elbow': (-.5, .5, -.4)},
         'arm.L': {'grip': (.5, -.15, 1.38), 'fwd': (.6, .1, .8), 'up': (0, -1, 0), 'elbow': (.5, .5, -.4)}, 'fist.L': 1},
        {'hips': {'r': (6, 0, 0)}, 'chest': (6, 0, 0),
         'arm.R': {'grip': (-.18, -.5, 1.18), 'fwd': (.5, -.6, .4), 'up': (0, 0, -1), 'elbow': (-.5, .4, -.5)},
         'arm.L': {'grip': (.18, -.5, 1.18), 'fwd': (-.5, -.6, .4), 'up': (0, 0, -1), 'elbow': (.5, .4, -.5)}, 'fist.L': 1},
        {'hips': {'r': (10, 0, 0)}, 'spine': (8, 0, 0), 'chest': (10, 0, 0),
         'arm.R': {'grip': (.16, -.42, 1.0), 'fwd': (.75, -.3, -.4), 'up': (0, 0, -1), 'elbow': (-.4, .5, -.6)},
         'arm.L': {'grip': (-.16, -.42, 1.0), 'fwd': (-.75, -.3, -.4), 'up': (0, 0, -1), 'elbow': (.4, .5, -.6)}, 'fist.L': 1},
        {'hips': {'r': (12, 0, 0)}, 'spine': (10, 0, 0), 'chest': (10, 0, 0),
         'arm.R': {'grip': (.12, -.3, .92), 'fwd': (.6, .2, -.7), 'up': (0, 0, -1), 'elbow': (-.4, .5, -.6)},
         'arm.L': {'grip': (-.12, -.3, .92), 'fwd': (-.6, .2, -.7), 'up': (0, 0, -1), 'elbow': (.4, .5, -.6)}, 'fist.L': 1},
        crouch=.08), 60)
    # ---- 回転斬り（体の回転はゲームが行う）：剣を真横へ伸ばしたまま ----
    side = {'hips': {'r': (6, 0, -6)}, 'spine': (6, 0, -6), 'chest': (2, 0, -10),
            'arm.R': {'grip': (-.68, -.12, 1.2), 'fwd': (-.95, -.25, .05), 'up': (0, 0, -1), 'elbow': (-.1, .5, -.9)},
            'arm.L': {'grip': (.42, -.02, 1.15), 'fwd': (.3, -.5, -.6), 'up': (-1, 0, 0)}}
    C['spin'] = ('keys', attack(B,
        merge(side, {'hips': {'r': (6, 0, 22)}, 'chest': (2, 0, 24), 'arm.R': {'grip': (.1, -.2, 1.15), 'fwd': (.6, .7, .1)}}),
        side, side, merge(side, {'hips': {'p': (0, 0, -.1)}}), step=(-.06, -.05), crouch=.1), 60)
    # ---- 駆け抜け（双短剣の強攻撃）：低く前へ、両手を後ろへ流す ----
    low = {'hips': {'r': (24, 0, 0)}, 'spine': (16, 0, 0), 'chest': (8, 0, 0), 'head_abs': (8, 0, 0),
           'arm.R': {'grip': (-.3, .25, .9), 'fwd': (-.1, .6, -.6), 'up': (1, 0, 0), 'elbow': (-.3, .3, .8)},
           'arm.L': {'grip': (.3, .25, .9), 'fwd': (.1, .6, -.6), 'up': (-1, 0, 0), 'elbow': (.3, .3, .8)}, 'fist.L': 1}
    C['dash'] = ('keys', attack(B, merge(low, {'hips': {'r': (16, 0, 0)}}), low, low, low, step=(0, -.4), crouch=.16), 60)
    # ---- 双短剣の左手の振り：右の横薙ぎを鏡に映す ----
    for a, b in (('slashL1', 'slash1'), ('slashL2', 'slash2')):
        C[a] = ('keys', [(t, mirror(norm(p))) for t, p in C[b][1]], 60)

    # ---- 転がる（回転はゲームが行う）：顎を引き、膝を抱えて丸くなる ----
    tuck = merge(stance(B), {
        'hips': {'p': (0, .05, -.3), 'r': (38, 0, 0)}, 'spine': (24, 0, 0), 'chest': (20, 0, 0), 'neck': (14, 0, 0), 'head_abs': (70, 0, 0),
        'leg.L': {'ankle': (B.ank['L'].x - .02, B.ank['L'].y - .32, .62), 'foot': (40, 0, 0), 'toe': 0, 'knee': (0, -1, .3)},
        'leg.R': {'ankle': (B.ank['R'].x + .02, B.ank['R'].y - .28, .58), 'foot': (40, 0, 0), 'toe': 0, 'knee': (0, -1, .3)},
        'arm.R': {'grip': (-.2, -.42, .82), 'fwd': (.2, .5, -.8), 'up': (1, 0, 0), 'elbow': (-.4, .3, -.4)},
        'arm.L': {'grip': (.2, -.42, .82), 'fwd': (0, -.4, -.8), 'up': (-1, 0, 0), 'elbow': (.4, .3, -.4)}, 'fist.L': .8})
    pre = merge(ready(B, .06), {'hips': {'p': (0, -.06, -.16), 'r': (28, 0, 0)}, 'spine': (16, 0, 0)})
    C['roll'] = ('keys', [(0, ready(B)), (.1, pre), (.22, tuck), (.7, tuck), (.85, merge(ready(B, .1), {'hips': {'r': (20, 0, 0)}})), (1, ready(B))], 40)
    # ---- よろける：胸を打たれ、後ろへのけぞり、腕が泳ぐ ----
    hit = merge(stance(B), {'hips': {'p': (0, .07, -.05), 'r': (-6, 0, 6)}, 'spine': (-10, 0, 4), 'chest': (-12, 4, 6), 'head_abs': (-22, 0, 10),
                            'leg.R': B.foot('R', (-.03, .16, 0), yaw=-14),
                            'arm.R': {'grip': (-.42, .05, 1.02), 'fwd': (-.4, -.4, -.8), 'up': (1, 0, 0)},
                            'arm.L': {'grip': (.42, -.06, 1.05), 'fwd': (.3, -.5, -.8), 'up': (-1, 0, 0)}})
    C['stag'] = ('keys', [(0, stance(B)), (.15, hit), (.4, merge(hit, {'hips': {'p': (0, .09, -.08)}, 'spine': (-4, 0, 2)})), (.75, merge(stance(B), {'hips': {'p': (.02, .03, -.05)}})), (1, stance(B))], 40)
    # ---- 瓶を飲む：左手で口へ運び、頭を少し反らす ----
    drink = merge(stance(B), {'arm.L': {'grip': (.05, -.17, 1.58), 'fwd': (-.3, -.3, .9), 'up': (-.6, -.6, 0), 'elbow': (.9, .2, -.4)},
                              'fist.L': .9, 'head_abs': (-20, 0, 0), 'chest': (-6, 0, 0)})
    C['heal'] = ('keys', [(0, stance(B)), (.25, drink), (.7, merge(drink, {'head_abs': (-28, 0, 0)})), (.85, merge(drink, {'arm.L': {'grip': (.2, -.2, 1.2)}})), (1, stance(B))], 60)
    # ---- とどめ：深く踏み込んで突き入れ、蹴るように引き抜く ----
    deep = merge(ready(B), {'hips': {'p': (0, -.14, -.14), 'r': (14, 0, 12)}, 'spine': (12, 0, 6), 'chest': (10, 0, 8), 'head_abs': (18, 0, 0),
                            'leg.L': B.foot('L', (.02, -.48, 0), yaw=8), 'leg.R': B.foot('R', (-.04, .2, 0), pitch=30, yaw=-20),
                            'arm.R': {'grip': (-.08, -.72, .9), 'fwd': (0, -.6, -.8), 'up': (1, 0, 0), 'elbow': (-.6, .4, -.4)},
                            'arm.L': {'grip': (.05, -.66, .95), 'fwd': (0, -.6, -.8), 'up': (-1, 0, 0), 'elbow': (.6, .4, -.4)}, 'fist.L': .9})
    draw = merge(ready(B), {'hips': {'r': (-2, 0, -20)}, 'chest': (-4, 0, -14),
                            'arm.R': {'grip': (-.3, .1, 1.1), 'fwd': (.05, -1, .1), 'up': (1, 0, 0), 'elbow': (-.4, .9, 0)}})
    C['crit'] = ('keys', [(0, stance(B)), (.3, draw), (.45, deep), (.75, merge(deep, {'hips': {'p': (0, -.1, -.12)}})), (.88, merge(ready(B), {'hips': {'p': (0, -.05, -.06)}})), (1, ready(B))], 60)
    # ---- 倒れる：膝が折れ、前へ崩れて、横たわる ----
    k1 = merge(stance(B), {'hips': {'p': (0, -.04, -.35), 'r': (20, 0, 4)}, 'spine': (14, 0, 0), 'chest': (10, 0, 0), 'head_abs': (30, 0, 0),
                           'leg.L': {'ankle': tuple(B.ank['L'] + V((.0, .12, .0))), 'foot': (20, 0, 6), 'knee': (0, -1, 0)},
                           'leg.R': {'ankle': tuple(B.ank['R'] + V((.0, .18, .02))), 'foot': (40, 0, -10), 'knee': (0, -1, 0)},
                           'arm.R': {'grip': (-.3, -.25, .5), 'fwd': (-.3, -.8, -.4), 'up': (1, 0, 0)},
                           'arm.L': {'grip': (.3, -.25, .5), 'fwd': (.3, -.8, -.4), 'up': (-1, 0, 0)}, 'fist.L': .3})
    k2 = merge(k1, {'hips': {'p': (0, -.12, -.6), 'r': (55, 0, 6)}, 'spine': (20, 0, 0), 'chest': (16, 0, 0), 'head_abs': (70, 0, 20),
                    'leg.L': {'ankle': tuple(B.ank['L'] + V((.0, .3, .02))), 'foot': (70, 0, 6)},
                    'leg.R': {'ankle': tuple(B.ank['R'] + V((.0, .34, .04))), 'foot': (75, 0, -10)},
                    'arm.R': {'grip': (-.32, -.6, .12), 'fwd': (-.3, -.8, -.1), 'up': (1, 0, 0)},
                    'arm.L': {'grip': (.34, -.58, .12), 'fwd': (.3, -.8, -.1), 'up': (-1, 0, 0)}})
    k3 = merge(k2, {'hips': {'p': (0, -.3, -.78), 'r': (82, 0, 8)}, 'spine': (6, 0, 0), 'chest': (4, 0, 0), 'head_abs': (95, 0, 35),
                    'leg.L': {'ankle': tuple(B.ank['L'] + V((.0, .42, .12))), 'foot': (90, 0, 6), 'knee': (0, -.3, -1)},
                    'leg.R': {'ankle': tuple(B.ank['R'] + V((.0, .5, .16))), 'foot': (90, 0, -10), 'knee': (0, -.3, -1)},
                    'arm.R': {'grip': (-.5, -.95, .05), 'fwd': (-.5, -.8, 0), 'up': (0, 0, 1)},
                    'arm.L': {'grip': (.38, -.8, .06), 'fwd': (.2, -.9, 0), 'up': (0, 0, 1)}, 'fist.R': .5})
    C['death'] = ('keys', [(0, stance(B)), (.22, k1), (.55, k2), (.8, k3), (1, k3)], 60)

    # ---- 素材の動き（人が演じた動きに近い、重さと間のある動き）で置き換える ----
    tilt = TILT
    C['idle'] = ('raw', asset_loop(RT, 'Idle_Loop', tilt=tilt, align=False), 0)
    C['walk'] = ('raw', asset_loop(RT, 'Walk_Loop', tilt=tilt), 0)
    C['run'] = ('raw', asset_loop(RT, 'Jog_Fwd_Loop', tilt=tilt), 0)
    C['stag'] = ('raw', asset_once(RT, 'Hit_Chest', tilt=tilt), 0)
    C['death'] = ('raw', asset_once(RT, 'Death01', tilt=tilt), 0)
    # ---- 技も素材から（大きく溜めて、体ごと振り抜く。何をしたかが一目でわかる）----
    SA = 'Sword_Attack'
    C['slash2'] = ('raw', asset_attack(B, SA), 0)                                   # 右上から左下へ、踏み込んで斬り下ろす
    C['slash1'] = ('raw', asset_attack(B, SA, pose=lambda P, t: backhand(P)), 0)     # その鏡写し：左上から右下への切り返し

    def chop(P, t):
        # 振り下ろし：手の通り道を体の正面へ寄せ（斜めを縦に）、両手で持つ
        R = P['arm.R']
        g = Vector(R['grip'])
        g.x = -.06 + (g.x + .06) * .25
        R['grip'] = tuple(g)
        return two_hand(P)
    C['overhead'] = ('raw', asset_attack(B, SA, pose=chop), 0)
    C['spin'] = ('raw', asset_attack(B, SA, pose=lambda P, t: two_hand(P, .11)), 0)  # 体の回転はゲームが行う
    PC = 'Punch_Cross'
    def free_left(P, t):
        # 素材は拳で殴る動きなので、左手は顔の前の構えになっている。剣士らしく、左手は体の脇で釣り合いをとる
        st = stance(B)
        P['arm.L'] = st['arm.L']
        P['arm.L']['grip'] = tuple(Vector(st['arm.L']['grip']) + Vector((.06, .12, .06)))
        P['fist.L'] = .6
        P.pop('shoulder.L', None)
        return P
    C['thrust'] = ('raw', asset_attack(B, PC, pose=free_left, reach=('R',)), 0)    # 後ろの手の突き（腰をひねって伸ばす）

    def deep(P, t):
        P['hips']['p'] = tuple(Vector(P['hips']['p']) + Vector((0, -.06, -.12)) * smooth01(t / 8))
        return two_hand(P, .12)
    C['crit'] = ('raw', asset_attack(B, PC, pose=deep, reach=('R',)), 0)            # とどめ：両手で深く突き入れる

    def xcut(P, t):
        # 双短剣の交差：右手は素材のまま、左手はその鏡写し。胴は左右の平均（ひねらない）
        M = mirror(P)
        Q = plerp(P, M, .5)
        Q['arm.R'], Q['arm.L'] = P['arm.R'], M['arm.L']
        for k in ('leg.L', 'leg.R'):
            Q[k] = P[k]
        Q['fist.R'] = Q['fist.L'] = 1
        Q.pop('shoulder.L', None)
        Q.pop('shoulder.R', None)
        return Q
    C['cross'] = ('raw', asset_attack(B, SA, pose=xcut), 0)
    for a, b in (('slashL1', 'slash1'), ('slashL2', 'slash2')):                       # 左手の短剣：右の技を鏡に映す
        C[a] = ('raw', [(t, mirror(P)) for t, P in C[b][1]], 0)
    # 駆け抜け：全力で走る一周を縮め、両手の短剣を後ろへ流す
    n = RT.n('Sprint_Loop') - 1
    dash = []
    for f in range(41):
        P = RT.pose('Sprint_Loop', (RT.contact_start('Sprint_Loop') + f / 40 * n) % n)
        P['arm.R'] = {'grip': (-.3, .25, .9), 'fwd': (-.1, .6, -.6), 'up': (1, 0, 0), 'elbow': (-.3, .3, .8)}
        P['arm.L'] = {'grip': (.3, .25, .9), 'fwd': (.1, .6, -.6), 'up': (-1, 0, 0), 'elbow': (.3, .3, .8)}
        P.pop('shoulder.L'); P.pop('shoulder.R')
        P['fist.L'] = 1
        dash.append((f / 30, P))
    C['dash'] = ('raw', dash, 0)
    # ---- 剣の技を、剣を持った人が演じた素材（Universal Animation Library 2、CC0）で作り直す ----
    # 前の技（素手の「剣を振る」素材を腕だけで直したもの）は、振り抜く瞬間に背が丸まり、腕が外套に埋もれて片腕が消えて見えた。
    # 新しい素材は、踏み込み・腰のひねり・腕を伸ばしきるところまで、剣の重さを前提に演じられている
    U2 = ual.Source(os.path.join(ual.HERE, 'data', 'ual2.npz'))
    cat = lambda *ks: np.concatenate([U2.clips[ks[0]]] + [U2.clips[k][1:] for k in ks[1:]])
    U2.clips['SwB'] = cat('Sword_Regular_B', 'Sword_Regular_B_Rec')     # 振ったあと、構えへ戻るところまで
    RT2 = B.RT2 = ual.Retarget(B.S, U2)

    def light(k):
        # 軽い武器：腰を落とす深さを k 倍に（短剣は深く沈まず、浅く速く刻む）
        def f(P, t):
            h = P['hips']
            x, y, z = h['p']
            h['p'] = (x * k, y * k, z * k)
            return P
        return f

    def chain(*fs):
        def f(P, t):
            for g in fs:
                P = g(P, t)
            return P
        return f
    th = lambda P, t: two_hand(P, .12)

    def upright(P, t):
        # 素材の人は低く振るとき床を見下ろす。深い頭巾の主人公では、それが背を丸めてうずくまったように見えるので、
        # 頭は前（敵）を見続け、胸の前屈みも 3 割浅くする
        x, y, z = P['head_abs']
        P['head_abs'] = (min(max(x, -20), 12), y, z)
        cx, cy, cz = P['chest']
        P['chest'] = (cx * .7 if cx > 0 else cx, cy, cz)
        return P
    th = chain(upright, th)
    # 窓（コマ）：素材の手の速さから読んだ「振り始め・振り終わり」。A は低く沈んでから右下→左上へ斬り上げ、
    # B は左肩の上から右へ、踏み込みながら薙ぐ。C は体ごと一回転する大振り。重い連続技の 60〜80 コマは、跳ねて叩きつける振り下ろし
    WA, WB, WC, WO = (5, 9, 13), (5, 9.5, 46), (2, 22, 60), (62, 76, 80, 110)
    C['slash1'] = ('raw', asset_attack(B, 'SwB', win=WB, head=.2, RT=RT2, pose=upright), 0)        # dir 1：左上から右へ薙ぐ
    C['slash2'] = ('raw', asset_attack(B, 'Sword_Regular_A', win=WA, RT=RT2, tail=.7, pose=upright), 0)   # dir -1：右下から左上へ斬り上げる
    C['overhead'] = ('raw', asset_attack(B, 'Sword_Heavy_Combo', win=WO, head=.15, RT=RT2, pose=upright), 0)   # 頭上から叩きつける
    C['gslash'] = ('raw', asset_attack(B, 'SwB', win=WB, head=.2, RT=RT2, pose=th), 0)           # 大剣：両手で薙ぐ
    C['gover'] = ('raw', asset_attack(B, 'Sword_Heavy_Combo', win=WO, head=.15, RT=RT2, pose=th), 0)
    C['spin'] = ('raw', asset_attack(B, 'Sword_Regular_C', win=WC, RT=RT2, pose=th, tail=.75), 0)  # 体の回転も素材のまま（ゲームは回さない）
    # 双短剣：同じ素材を浅く。左手は鏡に映す
    C['dg1'] = ('raw', asset_attack(B, 'SwB', win=WB, head=.2, RT=RT2, pose=chain(upright, light(.45))), 0)
    C['dg2'] = ('raw', asset_attack(B, 'Sword_Regular_A', win=WA, RT=RT2, pose=light(.45), tail=.7), 0)
    C['dgL1'] = ('raw', [(t, mirror(P)) for t, P in C['dg1'][1]], 0)
    C['dgL2'] = ('raw', [(t, mirror(P)) for t, P in C['dg2'][1]], 0)
    C['slashL1'], C['slashL2'] = C['dgL1'], C['dgL2']
    C['cross'] = ('raw', asset_attack(B, 'SwB', win=WB, head=.2, RT=RT2, pose=chain(upright, light(.6), xcut)), 0)
    C['dash'] = ('raw', asset_attack(B, 'Sword_Dash', win=(8, 11, 47), RT=RT2, pose=chain(upright, xcut)), 0)   # 駆け抜けて両手で斬る

    # 突き：拳の素材のままでは、立ったまま腕だけ伸ばす軽い動きで、後ろから見ると腕が体に隠れる。
    # 腰を落として前へ踏み込み、胸を前へ倒し、突く手を体の右へ少し出す（槍の重さを体で運ぶ）
    ps, pe, pn = RT.strike(PC)

    def lunge(P, t):
        k = smooth01(t / pe) * (1 - smooth01((t - pe) / max(1.0, pn - pe) * 1.4))
        hp = P['hips']
        x, y, z = hp['p']
        hp['p'] = (x, y - .16 * k, z - .1 * k)
        cx, cy, cz = P['chest']
        P['chest'] = (cx + 10 * k, cy, cz)
        R = P['arm.R']
        g = Vector(R['grip'])
        R['grip'] = tuple(g + Vector((-.1 * k, -.08 * k, 0)))
        return P
    C['thrust'] = ('raw', asset_attack(B, PC, pose=chain(free_left, lunge), reach=('R',)), 0)
    C['crit'] = ('raw', asset_attack(B, PC, pose=chain(lunge, deep), reach=('R',)), 0)


    # ================================================================ 武器の種類ごとの構え
    # 大剣：両手で柄を握り、刃を右肩に担ぐ。右手は鍔元、左手は柄頭。歩くときも走るときも担いだまま、
    # 振るときは肩から刃を下ろして振り、振り終えたら肩へ担ぎ直す。
    # 槍：右手一本で腰の前を握り、穂先を前下がりに向けて軽く構える。左手は空けて釣り合いをとる。
    # 体の動き（立つ・歩く・走る・技の踏み込み）は素材（UAL 1・2、CC0）のまま、手と武器の向きだけを構えに合わせる
    ref = RT.pose('Idle_Loop', 0)
    gf = unit((-.22, .72, .62))                       # 握りから右肩の上を通って、斜め後ろ上へ
    GC = to_chest(B, ref, {
        'arm.R': {'grip': (-.12, -.27, 1.29), 'fwd': gf, 'up': ortho((1, 0, -.2), gf), 'elbow': (-.55, .1, -.85)},
        'arm.L': {'grip': tuple(V((-.12, -.27, 1.29)) - V(gf) * .15), 'fwd': gf, 'up': ortho((-1, 0, .2), gf), 'elbow': (.5, -.1, -.85)}})
    GF = {'fist.R': 1, 'fist.L': .95}
    sf = unit((.17, -.95, -.19))                     # 穂先：前へ、少し下へ、少し内へ
    SR = to_chest(B, ref, {'arm.R': {'grip': (-.27, -.17, .99), 'fwd': sf, 'up': ortho((1, 0, .3), sf), 'elbow': (-.35, .8, -.4)}})

    def g_st(P=None):
        P = P or stance(B)
        return put_hold(B, P, GC) | GF

    def s_st(P=None):
        P = P or stance(B)
        return put_hold(B, P, SR) | {'fist.R': 1}
    B.g_st, B.s_st = g_st, s_st

    def heavy_gait(P, u):
        # 担いだ重さ：胸をわずかに前へ（重心を前に置き、肩の荷を支える）
        cx, cy, cz = P['chest']
        P['chest'] = (cx + 3, cy, cz)
        return P
    C['idle_great'] = ('raw', held_loop(B, RT, 'Idle_Loop', GC, align=False, fists=GF), 0)
    C['walk_great'] = ('raw', held_loop(B, RT, 'Walk_Loop', GC, fists=GF, extra=heavy_gait, calm=.45), 0)
    C['run_great'] = ('raw', held_loop(B, RT, 'Jog_Fwd_Loop', GC, fists=GF, extra=heavy_gait, calm=.2), 0)
    C['idle_spear'] = ('raw', held_loop(B, RT, 'Idle_Loop', SR, align=False, fists={'fist.R': 1}), 0)
    C['walk_spear'] = ('raw', held_loop(B, RT, 'Walk_Loop', SR, keep=.3, fists={'fist.R': 1}, calm=.7), 0)
    C['run_spear'] = ('raw', held_loop(B, RT, 'Jog_Fwd_Loop', SR, keep=.3, fists={'fist.R': 1}, calm=.35), 0)

    # ---- 大剣の技：肩から下ろして振る ----
    th2 = lambda P, t: two_hand(P, .15)
    gst = lambda u: g_st()
    # 薙ぎ：素材 B（左肩の上から右へ）を鏡に映す。右肩に担いだ刃を、そのまま右から左へ振り抜く
    C['gslash'] = ('raw', asset_attack(B, 'SwB', win=WB, head=.24, tail=.78, RT=RT2, st=gst,
                                       pose=chain(lambda P, t: backhand(P), th2, upright), glen=2.0), 0)
    # 叩きつけ：木こりの素材（両手の斧を右肩の上へ振りかぶり、打ち下ろす）。担いだ構えから、そのまま振りかぶれる
    # 叩きつけ：木こりの素材。両手の斧を右肩の上に振りかぶった形から始まり、斜め前の下へ打ち込む。
    # 担いだ構えから、そのまま振りかぶれる。刃は腕の延長（肩から手へ）に向け、袈裟に叩き斬る
    C['gover'] = ('raw', asset_attack(B, 'TreeChopping_Loop', win=(0, 2, 5.5, 13), reach=('R',), head=.26, tail=.72, RT=RT2, st=gst,
                                      pose=chain(th2, upright), glen=2.0), 0)
    C['spin'] = ('raw', asset_attack(B, 'Sword_Regular_C', win=WC, head=.18, RT=RT2, st=gst, pose=th, tail=.75, glen=2.0), 0)

    # ---- 槍の技：両手で操る（スタイリッシュさ・間合い・突き破る勢い） ----
    # 槍の技の素材は無料の CC0 には無かった。体の動き（踏み込み・沈み込み・回転・突進）は素材（UAL 1・2）のまま使い、
    # 槍を持つ手だけを、槍の扱い方として手で付ける：
    #  ・突くときは両手。後ろの手（右）を腰から押し出し、前の手（左）は柄を滑らせて導く。槍は体の真ん中の線を通り、
    #    穂先は体のひねりに関係なく、まっすぐ前（主人公の向き）を刺す
    #  ・左手は必ず柄の上（右手から槍の向きへ d の所）に置く。腕が届かないときは、槍ごと手前へ引く
    sp_len = 2.6                                     # 握りから穂先まで（ゲームの槍 1.15 倍）
    SH = {L: B.S.h['upper_arm.' + L] - B.S.h['chest'] for L in 'LR'}

    # 腕の寸法（肩から手首まで・手首から握りまで）と、手の骨の休みの向き
    S_ = B.S
    L1 = {L: (S_.h['forearm.' + L] - S_.h['upper_arm.' + L]).length for L in 'LR'}
    ALEN = {L: L1[L] + (S_.h['hand.' + L] - S_.h['forearm.' + L]).length for L in 'LR'}
    GOFF = {L: (S_.hand[L]['grip'] - S_.h['hand.' + L]).length for L in 'LR'}
    HY0 = {L: (S_.t['hand.' + L] - S_.h['hand.' + L]).normalized() for L in 'LR'}

    FY0 = {L: (S_.t['forearm.' + L] - S_.h['forearm.' + L]).normalized() for L in 'LR'}

    def natural_up(L, grip, f, sh, pole):
        """刃の向き f を握る手の、手のひらの向き。前腕の形（肩から手首への二本の骨、肘は pole の側：ソルバーと同じ作り方）に
        手がそのままついて行った向きから、刃を f へ向ける「最小の手首の曲げ」だけを足す。
        こうすると手は前腕に対してひねられない（ひねりが 180 度を越えると、前腕ごと裏返って腕がちぎれたように見える）"""
        H = S_.hand[L]
        sgn = 1 if L == 'L' else -1
        rest_pole = V((sgn * .35, .6, -.5))
        l1, l2 = L1[L], ALEN[L] - L1[L]
        Dh = Quaternion()
        for _ in range(3):
            wr = grip - Dh @ (H['grip'] - S_.h['hand.' + L])
            dv = wr - sh
            dist = min(max(dv.length, 1e-3), ALEN[L] * .9995)
            cosA = max(-1.0, min(1.0, (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)))
            dn = dv.normalized()
            pp = pole - dn * pole.dot(dn)
            pp = pp.normalized() if pp.length > 1e-6 else V((0, 0, -1))
            mid = sh + dn * l1 * cosA + pp * l1 * math.sqrt(1 - cosA * cosA)
            end = sh + dn * dist
            Dfa = PZ.basis(end - mid, pole) @ PZ.basis(FY0[L], rest_pole).inverted()
            fn = Dfa @ H['fwd']
            Dh = fn.rotation_difference(f) @ Dfa
        return tuple(Dh @ H['n'])

    def spear_hands(P, R, d, f, eR=(-.5, .25, -.8), eL=(.5, -.1, -.85), w=1.0, left=None, lw=0.0):
        """R：胸から見た右手（主人公の向きの座標：-Y が前、-X が右、+Z が上）、d：左手は右手から穂先の向きへ d（負なら後ろ）、
        f：穂先の向き。left：柄から放した左手の姿勢（胸から見た位置, 指の向き, 手のひらの向き）、lw：放す割合（0＝柄の上、1＝放す）。
        手は、腕が届く所にしか置かない（届かない所へ置くと腕が一直線に伸びきり、肘と手首がねじれて裏返る）"""
        p, Dc = chest_frame(B, P)
        f = V(f).normalized()
        sh = {L: p + Dc @ SH[L] for L in 'LR'}
        # 手の置き場所は「両肩の真ん中」から測る（胸の骨から測ると、素材の体が深く前へ倒れたとき、手が肩に食い込んで腕が畳まれる）。
        # 数値は立ったときの胸の高さを基準に書いてあるので、肩の高さとの差 0.16m を引く
        # さらに、手の位置は胴のひねり（水平の向き）に 8 割ついて行かせる。世界の向きのままだと、体が右へひねった溜めで
        # 「後ろ」へ引いた手が背中の後ろへ回り込み、肘が後ろへ突き出て見える。穂先の向き f は世界の向き（敵を指す）のまま
        cf = Dc @ V((0, -1, 0))
        yaw = math.atan2(-cf.x, -cf.y) * .8 if math.hypot(cf.x, cf.y) > .2 else 0.0
        Ry = Quaternion(V((0, 0, 1)), -yaw)
        g = (sh['R'] + sh['L']) / 2 + Ry @ V(R) - V((0, 0, .16))
        rmax = {L: ALEN[L] * .9 + GOFF[L] * .35 for L in 'LR'}           # 握りは手のひらの横にずれているので、その分は半分も足さない
        # 両手が届く握りの位置：「右肩から届く球」と「左肩から届く球（を柄の d だけずらしたもの）」の重なりのうち、
        # 狙いに一番近い点（Dykstra の交互の射影。こまごとに少しずつしか動かないので、槍が一こまだけ跳ねることがない）。
        # 重ならないときは、二つの球の中心を結ぶ線の上の、両方の足りなさが同じになる所
        def ball(x, c, r):
            v = x - c
            return x if v.length <= r else c + v.normalized() * r
        cR, rR = sh['R'], rmax['R']
        if lw < .999:
            # 左手を放していく間は、左の球を少しずつ大きくして縛りを緩める（急に外すと、その一こまで槍が跳ぶ）
            cL, rL = sh['L'] - f * d, rmax['L'] + 2.0 * lw * lw
            gap = (cL - cR).length
            if gap >= rR + rL:
                g = cR + (cL - cR) * (rR / (rR + rL))
            else:
                x, pa, pb = g.copy(), V((0, 0, 0)), V((0, 0, 0))
                for _ in range(60):
                    y = ball(x + pa, cR, rR); pa = x + pa - y
                    x = ball(y + pb, cL, rL); pb = y + pb - x
                g = x
        else:
            g = ball(g, cR, rR)
        # 穂先を床に入れない：水平の向きはそのままに、穂先が床から 12cm 上に来るまで上げる（左右の手をそろえたまま。
        # あとで床よけが片手の向きだけを変えると、左手が柄から外れ、槍が急にはね上がって暴れて見える）
        if g.z + f.z * sp_len < .12:
            fz = min(.95, (.12 - g.z) / sp_len)
            h = V((f.x, f.y, 0))
            h = h.normalized() if h.length > 1e-4 else V((0, -1, 0))
            f = (h * math.sqrt(1 - fz * fz) + V((0, 0, fz))).normalized()
        # 肘の向き：技ごとの向き（胸から見て）に、「穂先と反対側」を足す。拳で棒を握ると、肘は刃と反対の側へ出るのが自然
        # （休みの形でも、刃は前・肘は後ろ）。こうすると前腕と手のひねりが小さく保たれ、ひねりが 180 度を越えて裏返らない
        # さらに、肘の向きから「肩→手の向き」の成分を除く。肘の向きが手を伸ばす向きに近いと、ソルバーが上腕・前腕のねじれを
        # 肘の向きから決めるため、肘を深く曲げたとき前腕だけが 180 度裏返る（腕がつながっていないように見える）
        def perp_pole(e, c, x):
            q = Dc @ V(unit(e)) - f * .8
            dn = (x - c).normalized()
            q = q - dn * q.dot(dn)
            return q.normalized() if q.length > 1e-4 else (Dc @ V(unit(e)))
        poleR = perp_pole(eR, sh['R'], g)
        poleL = perp_pole(eL, sh['L'], g + f * d)
        Di = Dc.inverted()      # 肘の向きは胸から見た向きで渡す（立ち姿の手と混ぜるとき、同じ測り方どうしで混ざるように）
        amR = {'grip': tuple(g), 'fwd': tuple(f), 'up': natural_up('R', g, f, sh['R'], poleR), 'elbow': tuple(Di @ poleR), 'elbow_local': True}
        gl = g + f * d
        amL = {'grip': tuple(gl), 'fwd': tuple(f), 'up': natural_up('L', gl, f, sh['L'], poleL), 'elbow': tuple(Di @ poleL), 'elbow_local': True}
        if lw > 0 and left is not None:
            gf, ff = p + Ry @ V(left[0]), Ry @ V(unit(left[1]))
            qf = Dc @ V(unit(eL)); dn = (gf - sh['L']).normalized(); qf = (qf - dn * qf.dot(dn)).normalized()
            fr = {'grip': tuple(gf), 'fwd': tuple(ff), 'up': natural_up('L', gf, ff, sh['L'], qf), 'elbow': tuple(Di @ qf), 'elbow_local': True}
            amL = fr if lw >= .999 else plerp(amL, fr, lw)
        for k, am in (('arm.R', amR), ('arm.L', amL)):
            P[k] = am if w >= 1 or k not in P else plerp(P[k], am, w)
            P.pop('shoulder.' + k[-1], None)
        P['fist.R'] = 1
        P['fist.L'] = .95 + (.35 - .95) * min(max(lw, 0.0), 1.0)
        return P

    def ease(s, kind):
        s = min(max(s, 0.0), 1.0)
        return s * s * (3 - 2 * s) if kind == 'io' else 1 - (1 - s) ** 3 if kind == 'out' else s ** 3 if kind == 'in' else s

    def radR(f, z):
        h = V((f[0], f[1], 0))
        h = h.normalized() if h.length > 1e-4 else V((0, -1, 0))
        return tuple(h * .32 + V((0, 0, z)))

    def keyed(keys, u):
        """keys：[(u, {R, d, f, eR, eL, ease, spin}), ...] の間を、次のキーの ease で補う。spin：前のキーから穂先を z 軸まわりに何度回すか"""
        if u <= keys[0][0]:
            return dict(keys[0][1])
        for (u0, a), (u1, b) in zip(keys, keys[1:]):
            if u <= u1:
                e = ease((u - u0) / max(u1 - u0, 1e-6), b.get('ease', 'io'))
                o = {}
                for n in ('R', 'eR', 'eL'):
                    o[n] = tuple(V(a.get(n, b.get(n))).lerp(V(b.get(n, a.get(n))), e))
                o['d'] = a.get('d', .4) + (b.get('d', .4) - a.get('d', .4)) * e
                fa, fb = V(a['f']).normalized(), V(b['f']).normalized()
                if b.get('spin'):
                    # 水平の向きを角度で回す（spin に近い回り方で、b の向きにちょうど着く）。高さは直線で
                    aa, ab = math.atan2(fa.y, fa.x), math.atan2(fb.y, fb.x)
                    dlt = math.degrees(ab - aa)
                    dlt += 360 * round((b['spin'] - dlt) / 360)
                    ang = aa + math.radians(dlt * e)
                    h = math.hypot(fa.x, fa.y) * (1 - e) + math.hypot(fb.x, fb.y) * e
                    o['f'] = tuple(V((math.cos(ang) * h, math.sin(ang) * h, fa.z + (fb.z - fa.z) * e)).normalized())
                else:
                    o['f'] = tuple(fa.lerp(fb, e).normalized())
                if a.get('rad') is not None and b.get('rad') is not None:
                    o['R'] = radR(o['f'], a['rad'] + (b['rad'] - a['rad']) * e)
                o['lw'] = a.get('lw', 0) + (b.get('lw', 0) - a.get('lw', 0)) * e
                return o
        return dict(keys[-1][1])

    def t2u(win):
        t0, ts, te, tn = win
        return lambda t: (.3 * (t - t0) / max(ts - t0, 1e-6) if t < ts else .3 + .15 * (t - ts) / max(te - ts, 1e-6) if t < te
                          else .45 + .55 * (t - te) / max(tn - te, 1e-6))

    def spear_move(keys, win, extra=None, left=None, mir=False):
        tu = t2u(win)
        for _, k in keys:
            if k.get('rad') is not None:
                k['R'] = radR(k['f'], k['rad'])

        def f(P, t):
            u = tu(t)
            k = keyed(keys, u)
            if mir:
                P = mirror(P)          # 体だけ鏡に映す（手は下で槍の持ち方に置き直す）
            P = upright(P, t)
            if extra:
                P = extra(P, u)
            return spear_hands(P, k['R'], k['d'], k['f'], k['eR'], k['eL'], left=left, lw=k.get('lw', 0))
        return f
    sst = lambda u: s_st()
    FW = (0, -1, 0)

    # 1 段目「踏み込み諸手突き」：素材 1 の左の突き（Punch_Jab：左肩を前に出して、前の手で打つ）の体を、深く踏み込ませる。
    # 槍は右手が後ろ・左手が前の諸手で、腰だめに引いてから、右手で押し出し左手で導いて一直線に突き出す。
    # （素材 2 の剣の駆け込みは、体が前へ倒れ込む飛び込みで、両手で柄を持つと腕が畳まれ手首がねじれたのでやめた）
    PJ = 'Punch_Jab'
    pj0, pj1, pj2 = RT.strike(PJ)
    w1 = (0.0, pj0, pj1, pj2)
    k1 = [(0, dict(R=(-.24, -.03, -.36), d=.4, f=(.2, -1, .05))),
          (.15, dict(R=(-.27, .05, -.34), d=.42, f=(.15, -1, .06))),
          (.3, dict(R=(-.28, .12, -.32), d=.44, f=(.12, -1, .08))),                            # 腰だめに引ききる（溜め）
          (.43, dict(R=(-.04, -.34, -.18), d=.4, f=(.02, -1, -.03), ease='out')),             # 一直線に突き出す
          (.62, dict(R=(-.04, -.36, -.19), d=.4, f=(.02, -1, -.04))),                         # 突き切った形で止める
          (.85, dict(R=(-.2, -.06, -.34), d=.4, f=(.18, -1, .04)))]
    for k in k1:
        k[1].setdefault('eR', (-.55, .35, -.75)); k[1].setdefault('eL', (.55, -.05, -.85))

    def deep1(P, u):
        # 踏み込み：溜めで腰を落とし、突く瞬間に前へ大きく出る
        k = smooth01((u - .12) / .2) * (1 - smooth01((u - .66) / .3))
        kf = smooth01((u - .3) / .14) * (1 - smooth01((u - .66) / .3))
        hp = P['hips']
        x, y, z = hp['p']
        hp['p'] = (x, y - .22 * kf, z - .14 * k)
        cx, cy, cz = P['chest']
        P['chest'] = (cx + 8 * kf, cy, cz)
        return P
    C['sp_t1'] = ('raw', asset_attack(B, PJ, win=w1, st=sst, head=.1, tail=.82, pose=spear_move(k1, w1, extra=deep1), glen=2.6), 0)

    # 2 段目「低い溜めからの片手の伸び突き」：両手で穂先を低く沈めて腰だめに引き、踏み込みながら左手で押し出して放し、
    # 右手一本で胸の高さへ、斜め上へ伸び上がるように遠く突く（片手で伸ばす分、間合いが長い）。
    # 体は素材 1 の後ろ手の突き（Punch_Cross：腰をひねって右肩を前へ出す）を、さらに低く深く踏み込ませる。
    # 前の版の「頭上で槍を回す」「肩の上に構える」は、前腕が立つため拳の握りでは穂先を前へ向けられず、手首が裏返って暴れて見えた。
    # 手は腰から胸の高さだけを通す
    ps2, pe2, pn2 = RT.strike(PC)
    w2 = (0.0, ps2, pe2, pn2)
    back = ((.34, .12, -.28), (.05, -1, -.25), (-.3, 0, 1))                                  # 流す左手：体の左やや後ろ、下げる（親指は前）
    k2 = [(0, dict(R=(-.24, -.03, -.36), d=.4, f=(.2, -1, .05))),
          (.15, dict(R=(-.27, .05, -.4), d=.44, f=(.12, -1, -.14))),                          # 穂先を低く沈める
          (.3, dict(R=(-.29, .12, -.42), d=.46, f=(.1, -1, -.18))),                           # 腰だめに引ききる（溜め）
          (.45, dict(R=(-.1, -.5, -.2), d=.46, f=(.02, -1, .05), ease='out', lw=1)),       # 左手で押し出して放し、片手で斜め上へ伸び突く
          (.62, dict(R=(-.1, -.52, -.2), d=.46, f=(.02, -1, .04), lw=1)),
          (.85, dict(R=(-.22, -.1, -.34), d=.4, f=(.18, -1, .03), lw=.4))]
    for k in k2:
        k[1].setdefault('eR', (-.55, .35, -.75)); k[1].setdefault('eL', (.55, -.05, -.85))

    def deep2(P, u):
        k = smooth01((u - .25) / .2) * (1 - smooth01((u - .62) / .3))
        hp = P['hips']
        x, y, z = hp['p']
        hp['p'] = (x, y - .2 * k, z - .16 * k)
        cx, cy, cz = P['chest']
        P['chest'] = (cx + 12 * k, cy, cz)
        return P
    C['sp_t2'] = ('raw', asset_attack(B, PC, win=w2, st=sst, head=.08, tail=.82, pose=spear_move(k2, w2, extra=deep2, left=back), glen=2.6), 0)

    # 3 段目「低い大薙ぎ」：素材 2 の低い回し打ち（Melee_Hook：踏み込んで体を回し、低く沈んで振り抜く）に、
    # 柄の後ろを両手で握った槍を乗せる。槍は胸から右手へ向かう水平の向き（体の外へ放射状）に伸ばし、体の回転で大きく円を描く
    # 素材はほとんど膝をつくほど沈むので、腰の沈みは 0.55 倍に（倒れ込むように見えないように）
    U2.clips['Hook'] = cat('Melee_Hook', 'Melee_Hook_Rec')
    print('回し打ちの振り', RT2.strike('Hook'), RT2.n('Hook'))
    dirr = lambda a, z=-.12: (-math.sin(math.radians(a)), -math.cos(math.radians(a)), z)   # a：前から右回りに何度
    wh = (0.0, 6.0, 11.0, 32.0)
    kh = [(0, dict(R=(-.24, -.03, -.36), d=.4, f=(.2, -1, .05))),
          (.12, dict(rad=-.3, d=-.32, f=dirr(60, -.05))),
          (.3, dict(rad=-.28, d=-.32, f=dirr(140, -.02))),                                    # 右後ろへ大きく引く
          (.45, dict(rad=-.3, d=-.32, f=dirr(-70, -.08), spin=200)),                          # 前を通って左まで、低く薙ぐ
          (.6, dict(rad=-.3, d=-.32, f=dirr(-85, -.07))),
          (.85, dict(R=(-.18, -.08, -.34), d=.4, f=(.15, -1, .03)))]
    for k in kh:
        k[1].setdefault('eR', (-.4, .5, -.8)); k[1].setdefault('eL', (.5, .3, -.8))
    C['sp_h'] = ('raw', asset_attack(B, 'Hook', win=wh, RT=RT2, st=sst, head=.12, tail=.82, pose=chain(light(.55), spear_move(kh, wh)), glen=2.6), 0)

    # 強攻撃「突進突き」：① 腰を落としてグッと溜め ② 後ろ足で強く地面を蹴って一気に速さを上げ ③ 勢いのまま槍を突き出す。
    # 前の版は、ほぼ止まった体（素材の盾の突進の最初の 1 コマ）のまま、ゲームが体を一定の速さで運んだので、ぬるっと滑って見えた。
    # 今は「体の進む速さ」をゲームと同じ式（RUSH、index.html の槍の強攻撃の rush）で決め、その道のりの上に足を一歩ずつ置く。
    # 着いている足は地面の一点に止まったまま体だけが前へ進むので、足が滑らない。
    RUSH = (.34, .48, .62, .92, 12.0)       # 蹴り出し・最高速・減速の始まり・止まる（秒）、最高速 m/s
    W_, A_, D_ = .74, .14, 1.44            # 溜め・振り・技の長さ（秒）＝ゲームの wind / act / dur

    def rush_v(t):
        t0, t1, t2, t3, vm = RUSH
        if t < t0 or t >= t3:
            return 0.0
        if t < t1:
            x = (t - t0) / (t1 - t0)
            return vm * (1 - (1 - x) ** 2)          # 蹴り出し：初めがいちばん強く伸びる
        if t < t2:
            return vm
        x = (t - t2) / (t3 - t2)
        return vm * (1 - x) ** 2                    # 前足で踏みとどまって、急に落ちる
    DT = .0005
    st_ = [0.0]
    for n in range(int(1.6 / DT)):
        st_.append(st_[-1] + rush_v(n * DT) * DT)
    s_at = lambda t: st_[min(len(st_) - 1, max(0, int(round(t / DT))))]

    def t_at(sv):
        for n, x in enumerate(st_):
            if x >= sv:
                return n * DT
        return 9.0
    S_END = st_[-1]
    # 足を置く所（体の道のりの上の距離 m）と、置く・離す体の位置。前へ蹴るほど足は体の後ろへ流れ、約 0.6m 後ろで離れる。
    # 足は体の前 0.5m より先には着けない（腰の高さと脚の長さで、それより先は膝が伸びきって届かず、足が浮いたまま流れる）。
    # 最後の踏み込みは、減速の途中（残り約 0.3m）で前足を 0.5m 先に着け、体はその手前 0.25m で止まる
    FT = [('R', -.4, None, .22),             # 溜め：右足は後ろで、かかとを上げて地面を押す
          ('L', .28, None, .9),              # 左足は前。体が越えていくまで地面を押し続ける
          ('R', 1.25, .92, 1.85),
          ('L', 2.30, 1.95, 2.85),
          ('R', S_END - .55, S_END - 1.0, None),   # 最後の右足：そのまま後ろ足として残す（体が越えて、かかとが上がる）
          ('L', S_END + .25, S_END - .27, None)]   # 最後の左足：踏み込んで止まる前足（槍を突き出す足）
    cts = {'L': [], 'R': []}
    for L, F, son, soff in FT:
        cts[L].append(dict(F=F, on=0.0 if son is None else t_at(son), off=None if soff is None else t_at(soff)))
    PLANT = cts['L'][-1]['on']
    print('突進：道のり %.2f m、前足が着く %.3f 秒' % (S_END, PLANT), [(L, round(c['on'], 3), c['off'] and round(c['off'], 3)) for L in 'LR' for c in cts[L]])

    def contact_pitch(L, d, t, last):
        # 足が体の後ろへ流れるほどかかとが上がる（つま先で蹴る）。溜めの右足は初めからかかとを上げて構える
        p = 48 * min(1, max(0, (d - .22) / .45)) ** 1.4
        if L == 'R' and t < RUSH[0] + .06 and not last:
            p = max(p, 28 * smooth01(t / .2))
        return min(p, 48)

    def leg_at(L, t):
        sv = s_at(t)
        cs = cts[L]
        sgn = 1 if L == 'L' else -1
        for k, c in enumerate(cs):
            if c['on'] <= t and (c['off'] is None or t <= c['off']):
                d = sv - c['F']                                     # 足が体のどれだけ後ろか
                x = -sgn * (.05 if 0 < k < len(cs) - 1 else .01)
                return B.foot(L, (x, d, 0), pitch=contact_pitch(L, d, t, k == len(cs) - 1), yaw=sgn * (8 if k == 0 or k == len(cs) - 1 else 3))
        for a, b in zip(cs, cs[1:]):
            if a['off'] <= t <= b['on']:
                q = (t - a['off']) / max(b['on'] - a['off'], 1e-6)
                ya, yb = s_at(a['off']) - a['F'], s_at(b['on']) - b['F']
                e = ease(q, 'io')
                y = ya + (yb - ya) * e
                lift = (.16 if b is not cs[-1] else .2) * math.sin(math.pi * q) ** 1.2   # 膝を高く引き上げて前へ運ぶ
                pa = contact_pitch(L, ya, a['off'], False)
                pitch = pa * (1 - q) ** 1.5 - (10 * smooth01((q - .75) / .25) if b is cs[-1] else 0)   # 最後の踏み込みはかかとから着く
                x = -sgn * .05
                return B.foot(L, (x, y, lift), pitch=pitch, yaw=sgn * 3)
        return B.foot(L, (0, 0, 0))

    def segs(t, ks):
        # (時刻, 値) の列を、なめらかにつないで読む
        if t <= ks[0][0]:
            return ks[0][1]
        for (t0, a), (t1, b) in zip(ks, ks[1:]):
            if t <= t1:
                e = smooth01((t - t0) / max(t1 - t0, 1e-6))
                return tuple(x + (y - x) * e for x, y in zip(a, b)) if isinstance(a, tuple) else a + (b - a) * e
        return ks[-1][1]
    # 体：溜め（深く沈み、前へ倒れ、左肩を前へ）→ 蹴り出し（脚が伸びて体が持ち上がる）→ 駆ける（前傾、上下に弾む）→ 踏み込み（深く沈む）
    HZ = [(0, -.02), (.14, -.18), (.3, -.3), (.35, -.32), (.47, -.13), (.66, -.13), (.76, -.23), (.92, -.27), (1.0, -.26)]
    HY = [(0, 0), (.3, .09), (.36, .08), (.48, -.02), (.7, -.02), (.85, .04), (1.0, .04)]
    HR = [(0, (2, 0, 4)), (.3, (36, 0, 18)), (.36, (40, 0, 14)), (.5, (30, 0, 4)), (.7, (24, 0, 8)), (.8, (18, 0, 16)), (.9, (14, 0, 4)), (1.0, (14, 0, 4))]
    SP = [(0, (2, 0, -2)), (.3, (14, 0, -6)), (.5, (10, 0, -2)), (.7, (8, 0, -4)), (.85, (8, 0, -2)), (1.0, (6, 0, 0))]
    CH = [(0, (0, 0, -2)), (.3, (10, 0, -8)), (.5, (6, 0, -2)), (.72, (4, 0, -6)), (.82, (16, 0, 4)), (1.0, (12, 0, 2))]
    kv = [(0, dict(R=(-.24, -.03, -.36), d=.4, f=(.2, -1, .05))),
          (.16, dict(R=(-.2, .12, -.36), d=.38, f=(.08, -1, -.04))),
          (.34, dict(R=(-.22, .2, -.36), d=.38, f=(.06, -1, -.06))),                        # 溜めきる：腰だめに深く引き、穂先を低く構える
          (.5, dict(R=(-.19, .09, -.34), d=.38, f=(.04, -1, 0))),
          (.72, dict(R=(-.2, .11, -.34), d=.38, f=(.03, -1, 0))),                            # 駆ける間は腰だめのまま
          (.82, dict(R=(-.02, -.45, -.16), d=.32, f=(0, -1, -.02), ease='out')),            # 前足が着くと同時に、両腕で正面へ突き出す
          (.96, dict(R=(-.02, -.46, -.16), d=.32, f=(0, -1, -.02))),
          (1.25, dict(R=(-.18, -.08, -.34), d=.4, f=(.15, -1, .03)))]
    for k in kv:
        k[1].setdefault('eR', (-.55, .35, -.75)); k[1].setdefault('eL', (.55, -.05, -.85))
    def step_to(a, b, q, lift):
        # 足を a から b へ、持ち上げて運ぶ（q：0〜1）
        aa, ab = V(a['ankle']), V(b['ankle'])
        o = {'ankle': tuple(aa.lerp(ab, q) + V((0, 0, lift * math.sin(math.pi * q)))),
             'foot': tuple(x + (y - x) * q for x, y in zip(a.get('foot', (0, 0, 0)), b.get('foot', (0, 0, 0)))),
             'toe': a.get('toe', 0) + (b.get('toe', 0) - a.get('toe', 0)) * q}
        return o
    sp_heavy = []
    NF = 120
    for fr in range(NF + 1):
        u = fr / NF
        t = u / .3 * W_ if u < .3 else W_ + (u - .3) / .15 * A_ if u < .45 else W_ + A_ + (u - .45) / .55 * (D_ - W_ - A_)
        P = s_st()
        tb = min(t, 1.0)
        bob = -.035 * abs(math.sin(math.pi * (s_at(t) / 1.08))) if RUSH[1] < t < .72 else 0   # 走る間、一歩ごとに沈む
        h = P['hips']
        h['p'] = (.0, segs(tb, HY), segs(tb, HZ) + bob)
        h['r'] = segs(tb, HR)
        P['spine'], P['chest'] = segs(tb, SP), segs(tb, CH)
        P['neck'] = (0, 0, 0)
        P['head_abs'] = (2, 0, 0)                                  # 前（敵）を見続ける
        P['leg.L'], P['leg.R'] = leg_at('L', t), leg_at('R', t)
        k = keyed(kv, t)
        P = spear_hands(P, k['R'], k['d'], k['f'], k['eR'], k['eL'])
        s0 = s_st()
        legs = {L: P['leg.' + L] for L in 'LR'}
        if t < .1:
            P = plerp(s0, P, smooth01(t / .1))
        if t > 1.0:
            P = plerp(P, s0, smooth01((t - 1.0) / (D_ - 1.0)))
        # 構えへ入る・構えから戻るときの足は、持ち上げて一歩ずつ運ぶ（混ぜるだけだと、着いたまま床を滑る）
        for L, (a0, a1), (b0, b1) in (('R', (0, .12), (1.0, 1.2)), ('L', (.05, .17), (1.14, 1.34))):
            if t < a1:
                P['leg.' + L] = step_to(s0['leg.' + L], legs[L], smooth01((t - a0) / (a1 - a0)), .07)
            elif t > b0:
                P['leg.' + L] = step_to(legs[L], s0['leg.' + L], smooth01((t - b0) / (b1 - b0)), .08)
            else:
                P['leg.' + L] = legs[L]
        floor_guard(P, 'R', 2.6)
        sp_heavy.append((fr / 30, P))
    C['sp_heavy'] = ('raw', sp_heavy, 0)
    B.rush_info = (RUSH, PLANT, S_END)

    # 瓶を飲む：素材 2 の「飲む」動き（左手で口へ運ぶ）。右手は剣を下げたまま
    st = stance(B)
    heal = []
    for t, P in asset_once(RT2, 'Consume', hold=('L',)):
        M = P
        M['arm.R'] = dict(st['arm.R'])
        M['fist.R'] = 1
        M.pop('shoulder.R', None)
        heal.append((t, M))
    C['heal'] = ('raw', heal, 0)

    # ---- 転がる：素材の飛び込み前転（体の回転も動きに入っているので、ゲームは体を回さない）----
    rl = asset_once(RT, 'Roll', tilt=0, b=ROLL_END)
    st = stance(B)
    for i in range(6):
        rl.append((len(rl) / 30, plerp(rl[-1][1], st, (i + 1) / 6)))
    C['roll'] = ('raw', rl, 0)

    # ゲームへ渡す寸法：一周（二歩）で進む距離（足が床で滑らない速さ ＝ 距離 ÷ 時間）と、立つ動きの一周の時間
    LOCO.update(walk=RT.foot_speed('Walk_Loop') * (RT.n('Walk_Loop') - 1) / 30,
                run=RT.foot_speed('Jog_Fwd_Loop') * (RT.n('Jog_Fwd_Loop') - 1) / 30,
                idle=(RT.n('Idle_Loop') - 1) / 30, death=(RT.n('Death01') - 1) / 30)
    print('足どりの寸法', LOCO)
    return C


def build(arm, S):
    """全部の動きを Action にする"""
    B = Body(S)
    acts = {}
    only = os.environ.get('CLIPS')          # 試すときだけ：書き出す動きを絞る（カンマ区切り）
    for name, (kind, keys, frames) in clips(B).items():
        if only and name not in only.split(','):
            continue
        if kind == 'raw':
            fr = [(f / 30, P) for f, (_, P) in enumerate(keys)]
        else:
            span = keys[-1][0]
            fr = []
            for f in range(frames + 1):
                t = f / frames * span
                fr.append((f / 30, sample(keys, t, loop=(kind == 'loop'))))
        acts[name] = PZ.write(arm, S, fr, name)
    return acts
