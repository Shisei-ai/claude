"""墓守の動き。主人公と同じ素材の動き（人が演じた動き、Quaternius UAL・CC0）を墓守の骨へ写し、次の手を加える
- 背を丸め、首を前へ突き出す（亡者と同じ hunch。墓守は少し浅い）
- 左手：長い腕で手提げ灯を頭より高く掲げたまま（胸に対する位置で置くので、歩いて胸が揺れれば灯も揺れる）。
        灯の骨は世界に対して真下へ向ける（ゲームではさらに振り子で揺らす）
- 右手：鋤を前下がりに提げる（刃が床をこするくらい）。技は剣の素材の振りを鋤でなぞる
- 技：横薙ぎ（素材「剣の一撃」）→ 返しの薙ぎ（その鏡写し）、振り下ろし（同じ振りを体の正面へ寄せる）、
      灰すくい（腰を落として刃で灰をすくい、前へ浴びせる：手で置いた姿勢をつなぐ）、灯を掲げる（眠る亡者を起こす）
ゲームの技の時間の決まり：0〜0.3 溜め／0.3〜0.45 振る／0.45〜1 戻る"""
import math, copy
from mathutils import Vector, Quaternion
import pose as PZ
import ual
import hero_anim as HA
import hollow_anim as HO

V = Vector
GLEN = 1.27            # 握りから鋤の刃先まで（m）
SLOW = {'idle': 1.4, 'death': 1.3}


def ortho(up, fwd):
    f = V(fwd).normalized()
    u = V(up)
    return tuple((u - f * u.dot(f)).normalized())


def clips(B):
    S = B.S
    RT = B.RT = ual.Retarget(S)
    # 腕の長さの比は右腕で測る（左腕は人ならざる長さなので、素材の手の位置をそのまま伸ばすと右手が届きすぎる）
    h = S.h
    la = (h['forearm.R'] - h['upper_arm.R']).length + (h['hand.R'] - h['forearm.R']).length
    u = RT.U.rh
    ls = (u['DEF-forearm.R'] - u['DEF-upper_arm.R']).length + (u['DEF-hand.R'] - u['DEF-forearm.R']).length
    RT.ka = la / ls
    base = RT.pose('Idle_Loop', 0)
    for k in ('leg.L', 'leg.R'):
        base[k].pop('knee', None)
    B.base = base
    # 構えの手（立った体の、世界の座標で決めて、胸から見た値に直す）
    lf = V((-.35, -.94, .05))
    ARMS = {'arm.L': {'grip': (.38, -.1, 1.95), 'fwd': tuple(lf), 'up': ortho((-.3, .1, -1), lf), 'elbow': (.6, .2, -.3)},
            'arm.R': {'grip': (-.23, -.1, .9), 'fwd': tuple(V((-.06, -.6, -.8)).normalized()), 'up': ortho((1, 0, 0), (-.06, -.6, -.8))}}
    HOLD = HA.to_chest(B, base, ARMS)
    RAISE = HA.to_chest(B, base, {'arm.L': {'grip': (.3, -.22, 2.22), 'fwd': tuple(lf), 'up': ortho((-.3, .1, -1), lf), 'elbow': (.7, .3, 0)}})
    LAMP = {'arm.L': HOLD['arm.L']}

    def lamp(P, t=0):
        HA.put_hold(B, P, LAMP)
        P['fist.L'] = 1
        return P

    def fin(fr, w=1.0, guard=True):
        """背を丸め（w：効き）、刃先を床から上げ、灯を真下へ"""
        out = []
        for i, (t, P) in enumerate(fr):
            ww = w(i / max(1, len(fr) - 1)) if callable(w) else w
            P = HO.hunch(S, P, w=ww * .85, hang=(0, 0), head=(2, 0, 4))
            if guard:
                HA.floor_guard(P, 'R', GLEN, .04)
            P['lantern_abs'] = (0, 0, 0)
            out.append((t, P))
        return out

    C = {}
    # ---- 立つ：ゆっくり。灯を掲げ、鋤は前下がりに提げる ----
    C['idle'] = fin(HO.stretch(HA.held_loop(B, RT, 'Idle_Loop', HOLD, keep=.25, align=False, fists={'fist.R': 1, 'fist.L': 1}), SLOW['idle'], loop=True))
    # ---- 歩く：引きずる足どり。灯は掲げたまま ----
    C['walk'] = fin(HA.held_loop(B, RT, 'Walk_Loop', HOLD, keep=.3, fists={'fist.R': 1, 'fist.L': 1}, calm=.6))
    # ---- 横薙ぎ（右から左）と、返しの薙ぎ ----
    SA = 'Sword_Attack'
    C['sweep'] = fin(HA.asset_attack(B, SA, pose=lamp, glen=GLEN))
    C['sweep_b'] = fin(HA.asset_attack(B, SA, pose=lambda P, t: lamp(HA.backhand(P)), glen=GLEN))

    def chop(P, t):
        R = P['arm.R']
        g = V(R['grip'])
        g.x = -.1 + (g.x + .1) * .3          # 手の通り道を体の正面へ（上から真っすぐ振り下ろす）
        R['grip'] = tuple(g)
        return lamp(P)
    C['slam'] = fin(HA.asset_attack(B, SA, pose=chop, glen=GLEN))

    # ---- 灰すくい：腰を落として刃を床へ差し入れ、すくい上げて前へ浴びせる ----
    st = HA.stance(B)
    lamp(st)

    def key(over, arms):
        P = HA.merge(copy.deepcopy(st), over)
        for k, am in arms.items():
            P[k] = dict(am, elbow_local=False)
        return P
    low = key({'hips': {'p': (.02, .1, -.22), 'r': (18, 0, -14)}, 'spine': (10, 0, -10), 'chest': (8, 0, -8),
               'leg.L': B.foot('L', (.02, -.28, 0), yaw=10), 'leg.R': B.foot('R', (-.02, .12, 0), pitch=12, yaw=-20), 'fist.R': 1},
              {'arm.R': {'grip': (-.3, -.42, .42), 'fwd': tuple(V((.1, -.75, -.65)).normalized()), 'up': ortho((1, 0, .3), (.1, -.75, -.65))}})
    fling = key({'hips': {'p': (0, -.1, -.03), 'r': (-4, 0, 16)}, 'spine': (-6, 0, 10), 'chest': (-8, 0, 10),
                 'leg.L': B.foot('L', (.02, -.32, 0), yaw=6), 'leg.R': B.foot('R', (-.02, .18, 0), pitch=20, yaw=-14), 'fist.R': 1},
                {'arm.R': {'grip': (-.05, -.5, 1.38), 'fwd': tuple(V((.1, -.7, .7)).normalized()), 'up': ortho((1, 0, 0), (.1, -.7, .7))}})
    for P in (low, fling):
        lamp(P)
    KS = [(0, st), (.22, low), (.3, low), (.45, fling), (.62, fling), (1, st)]
    fr = []
    for f in range(91):
        u_ = f / 90
        for (a, Pa), (b, Pb) in zip(KS, KS[1:]):
            if a <= u_ <= b:
                fr.append((f / 30, HA.plerp(Pa, Pb, HA.smooth01((u_ - a) / (b - a) if b > a else 1))))
                break
    C['scoop'] = fin(fr)

    # ---- 灯を掲げる：背を伸ばし、長い腕を頭の上いっぱいへ。灯を揺らして眠る亡者を呼ぶ ----
    up_ = copy.deepcopy(st)
    HA.put_hold(B, up_, {'arm.L': RAISE['arm.L']})
    up_['head_abs'] = (-22, 0, 6)
    up_['neck'] = (-6, 0, 0)
    up_['fist.L'] = 1
    fr = []
    for f in range(91):
        u_ = f / 90
        k = HA.smooth01(u_ / .3) if u_ < .45 else 1 - HA.smooth01((u_ - .6) / .4) if u_ > .6 else 1
        P = HA.plerp(st, up_, k)
        if .3 < u_ < .62:      # 掲げたまま、手首で灯を小刻みに揺らす
            s = math.sin((u_ - .3) * 70)
            am = P['arm.L']
            am['grip'] = tuple(V(am['grip']) + V((.025 * s, 0, .01 * abs(s))))
        fr.append((f / 30, P))
    C['raise'] = fin(fr, w=lambda x: 1 - .55 * (HA.smooth01(x / .3) if x < .45 else 1 - HA.smooth01((x - .6) / .4) if x > .6 else 1))

    # ---- よろける・崩れる・倒れる（亡者と同じ素材。灯は離さない）----
    C['stag'] = fin([(t, lamp(P)) for t, P in HA.asset_once(RT, 'Hit_Chest', tilt=HA.TILT)])
    hh = [(t, lamp(P)) for t, P in HA.asset_once(RT, 'Hit_Head', tilt=HA.TILT)]
    slump = HA.merge(st, {'hips': {'p': (0, .06, -.36), 'r': (24, 0, 6)}, 'spine': (18, 0, 0), 'chest': (16, 0, -4),
                          'head_abs': (40, 0, 18),
                          'leg.L': B.foot('L', (-.01, -.2, 0), yaw=6),
                          'leg.R': {'ankle': tuple(B.ank['R'] + V((0, .22, .05))), 'foot': (60, 0, -10), 'toe': -30, 'knee': (0, -1, -.2)},
                          'fist.R': .9, 'fist.L': 1})
    slump['arm.L'] = dict(slump['arm.L'], grip=tuple(V(B.sh['L']) + V((.12, -.25, -.55))), elbow_local=False)
    k = max(4, len(hh) // 2)
    stun = hh[:k]
    a = stun[-1][1]
    for i in range(1, 13):
        stun.append((len(stun) / 30, HA.plerp(a, slump, HA.smooth01(i / 12))))
    for i in range(1, 46):
        s = math.sin(i / 45 * math.pi * 2)
        stun.append((len(stun) / 30, HA.merge(slump, {'head_abs': (40 + 3 * s, 0, 18 - 4 * s), 'chest': (16 + 2 * s, 0, -4)})))
    C['stun'] = fin(stun)
    dth = HA.asset_once(RT, 'Death01', tilt=HA.TILT)
    n = len(dth)
    C['death'] = HO.stretch(fin(dth, w=lambda x: 1 - HA.smooth01(x / .45)), SLOW['death'])

    HA.LOCO.clear()
    HA.LOCO.update(walk=RT.foot_speed('Walk_Loop') * (RT.n('Walk_Loop') - 1) / 30,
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
