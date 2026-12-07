"""亡者の動き。主人公と同じ素材の動き（人が演じた動き）を、亡者の骨へ写し、次の手を加える
- 背を丸める：背骨と胸を前へ折り、腰を落として膝を緩める（胸についた腕の狙いも、胸と一緒に動かす）
- 首を突き出し、頭を少し傾ける（首だけが前へ出て、顔は獲物を見上げる）
- 腕は重さで垂れる：狙いを、肩の真下へ引き寄せる（左手は何も持たず、だらりと下がる）
- 遅くする：立つ・倒れるは時間を引き伸ばす（歩きの速さと技の長さはゲームが決める）"""
import math
from mathutils import Vector, Quaternion
import pose as PZ
import ual
import hero_anim as HA

V = Vector
HUNCH = {'hips': 6, 'spine': 13, 'chest': 14}     # 前へ折る角度（度）
DROP = .05                                        # 腰を落とす（m）
SLOW = {'idle': 1.6, 'death': 1.45, 'stun': 1.0}  # 時間を何倍に引き伸ばすか


def chest_frame(S, P):
    """姿勢 P の、胸の骨の位置と向き（世界）"""
    E = PZ.E
    hp = P.get('hips', {})
    D = E(hp.get('r'))
    pos = S.h['hips'] + V(hp.get('p', (0, 0, 0)))
    chain = []
    n = 'chest'
    while n != 'hips':
        chain.append(n)
        n = S.par[n]
    prev = 'hips'
    for n in reversed(chain):
        pos = pos + D @ (S.h[n] - S.h[prev])
        r = P.get(n)
        if isinstance(r, dict):
            r = r.get('r')
        D = D @ E(r) if r is not None else D
        prev = n
    return pos, D


def add3(a, b):
    a = a or (0, 0, 0)
    return tuple(x + y for x, y in zip(a, b))


def hunch(S, P, w=1.0, hang=(.55, .7), head=(5, 0, 7)):
    """P を背を丸めた姿勢に（w：効き具合 0〜1）。hang：右手・左手を肩の真下へ寄せる割合"""
    if w <= 0:
        return P
    P = __import__('copy').deepcopy(P)
    p0, D0 = chest_frame(S, P)
    hp = P.setdefault('hips', {})
    hp['p'] = add3(hp.get('p'), (0, .01 * w, -DROP * w))
    hp['r'] = add3(hp.get('r'), (HUNCH['hips'] * w, 0, 0))
    for k in ('spine', 'chest'):
        P[k] = add3(P.get(k), (HUNCH[k] * w, 0, 0))
    if P.get('head_abs') is not None:
        P['head_abs'] = add3(P['head_abs'], tuple(x * w for x in head))
    p1, D1 = chest_frame(S, P)
    Dd = D1 @ D0.inverted()
    for L, hk in (('R', hang[0]), ('L', hang[1])):
        am = P.get(f'arm.{L}')
        if not am:
            continue
        g = p1 + Dd @ (V(am['grip']) - p0)
        if hk:
            sh = p1 + D1 @ (S.h[f'upper_arm.{L}'] - S.h['chest'])
            s = 1 if L == 'L' else -1
            hangp = sh + V((s * .05, -.06, -.56))
            g = g.lerp(hangp, hk * w)
        am['grip'] = tuple(g)
        for k in ('fwd', 'up'):
            if k in am:
                am[k] = tuple(Dd @ V(am[k]))
    return P


def stretch(frames, k, loop=False):
    """一コマ 1/30 秒の並びを k 倍の長さへ（間は二つの姿勢を混ぜる）"""
    if abs(k - 1) < 1e-3:
        return frames
    n = len(frames) - 1
    m = max(1, round(n * k))
    out = []
    for f in range(m + 1):
        x = f / m * n
        i = min(int(x), n - 1)
        u = x - i
        out.append((f / 30, HA.plerp(frames[i][1], frames[i + 1][1], u)))
    if loop:
        out[-1] = (out[-1][0], out[0][1])
    return out


def clips(B):
    S = B.S
    RT = B.RT = ual.Retarget(S)
    base = RT.pose('Idle_Loop', 0)
    HA.blade(base, 'R', HA.TILT)
    for k in ('leg.L', 'leg.R'):
        base[k].pop('knee', None)
    for k in ('arm.L', 'arm.R'):
        base[k].pop('elbow', None)
        base[k].pop('elbow_local', None)
    B.base = base
    H = lambda fr, **kw: [(t, hunch(S, P, **kw)) for t, P in fr]
    C = {}
    # ---- 立つ：ゆっくり、肩で息をする ----
    C['idle'] = stretch(H(HA.asset_loop(RT, 'Idle_Loop', tilt=HA.TILT, align=False)), SLOW['idle'], loop=True)
    # ---- 歩く：足を引きずるように。腕は振らずに垂れる ----
    C['walk'] = H(HA.asset_loop(RT, 'Walk_Loop', tilt=HA.TILT), hang=(.7, .8))
    # ---- 斬る（右上から左下へ）。左手は垂れたまま ----
    SA = 'Sword_Attack'

    def limp_left(P, t):
        P['arm.L'] = HA.stance(B)['arm.L']
        P['fist.L'] = .35
        P.pop('shoulder.L', None)
        return P
    C['slash'] = H(HA.asset_attack(B, SA, pose=limp_left), hang=(0, .8))
    C['slash_b'] = H(HA.asset_attack(B, SA, pose=lambda P, t: limp_left(HA.backhand(P), t)), hang=(0, .8))

    def chop(P, t):
        # 振り下ろし（片手）：手の通り道を体の正面へ寄せる
        R = P['arm.R']
        g = V(R['grip'])
        g.x = -.08 + (g.x + .08) * .3
        R['grip'] = tuple(g)
        return limp_left(P, t)
    C['chop'] = H(HA.asset_attack(B, SA, pose=chop), hang=(0, .8))
    C['thrust'] = H(HA.asset_attack(B, 'Punch_Cross', pose=limp_left, reach=('R',)), hang=(0, .8))
    # ---- よろける ----
    C['stag'] = H(HA.asset_once(RT, 'Hit_Chest', tilt=HA.TILT))
    # ---- 崩れる（弾かれた・掴まれた）：頭を打たれてから、膝をついてうなだれる ----
    hh = H(HA.asset_once(RT, 'Hit_Head', tilt=HA.TILT))
    st = HA.stance(B)
    slump = HA.merge(st, {'hips': {'p': (0, .06, -.36), 'r': (24, 0, 6)}, 'spine': (18, 0, 0), 'chest': (16, 0, -4),
                          'head_abs': (40, 0, 18),
                          'leg.L': B.foot('L', (-.01, -.2, 0), yaw=6),
                          'leg.R': {'ankle': tuple(B.ank['R'] + V((0, .22, .05))), 'foot': (60, 0, -10), 'toe': -30, 'knee': (0, -1, -.2)},
                          'fist.R': .8, 'fist.L': .3})
    slump = hunch(S, slump, hang=(.85, .95), head=(0, 0, 0))
    k = max(4, len(hh) // 2)
    stun = hh[:k]
    a = stun[-1][1]
    for i in range(1, 13):
        stun.append((len(stun) / 30, HA.plerp(a, slump, HA.smooth01(i / 12))))
    for i in range(1, 46):   # うなだれたまま、かすかに揺れる
        s = math.sin(i / 45 * math.pi * 2)
        stun.append((len(stun) / 30, HA.merge(slump, {'head_abs': (40 + 3 * s, 0, 18 - 4 * s), 'chest': (16 + 2 * s, 0, -4)})))
    C['stun'] = stun
    # ---- 倒れる：背の丸みは倒れながらほどける ----
    dth = HA.asset_once(RT, 'Death01', tilt=HA.TILT)
    n = len(dth)
    C['death'] = stretch([(t, hunch(S, P, w=1 - HA.smooth01(i / (n * .45)))) for i, (t, P) in enumerate(dth)], SLOW['death'])

    HA.LOCO.clear()
    HA.LOCO.update(walk=RT.foot_speed('Walk_Loop') * (RT.n('Walk_Loop') - 1) / 30,
                   walkT=(RT.n('Walk_Loop') - 1) / 30,
                   idle=(len(C['idle']) - 1) / 30, death=(len(C['death']) - 1) / 30)
    print('足どりの寸法', HA.LOCO)
    return C


def build(arm, S):
    B = HA.Body(S)
    acts = {}
    for name, fr in clips(B).items():
        fr = [(f / 30, P) for f, (_, P) in enumerate(fr)]
        acts[name] = PZ.write(arm, S, fr, name)
    return acts
