"""骨の書庫番の動き。体の動きは素材（Quaternius「Universal Animation Library」1・2、CC0）を骨へ移し（ual.py）、
左手の書物と右手の得物は、胸に対する位置で手で付ける。pose.Solver（IK）で一コマずつ解いて打つ。

動きの芯（設定から）
- 書庫番は、灯を失ってから他人の灯を書き写して生き延びてきた。戦い方も「書き写した誰かの真似」。
  左手の書物は決して手放さない（胸の前に開いたまま）。頁を捲ると、右手の得物と型が書き換わる。
- 型（ゲームの mode）と、右手に見える得物の骨
    gs 書庫番の大剣（gsword）：切っ先を床に引きずる。振りは重く、片手で鉄塊を振り回す
    st 司祭の写し（ph_staff）：香炉の杖を立てて持つ。杖を振りかぶって火の玉、床に突き立てて灰の環
    gl 聖騎士の写し（ph_glaive）：長柄を前へ寝かせる。突き・薙ぎ・突進
    sw 灯持ちの写し（ph_sword）：主人公の長剣の構え。主人公と同じ素材の振り（斬り上げ・薙ぎ・叩きつけ）と転がり
    mg 術の頁（得物なし）：書物を掲げ、右手のペン先の指で頁をなぞる。火の玉・亡者の呼び出し・地を這う波
- 立ち姿：ひどく背の高い学者が、首を突き出して見下ろす。歩みは静かな「改まった歩き」。
- 頁を捲る（flip）：書物を顔の前に掲げ、右手を下げる（得物が墨にほどける＝ゲームが縮めて消す）。
  頁が一枚めくれ（骨 page を書物の背のまわりに 180 度）、右手を払うと次の得物が描き起こされる。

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
CZ = 1.862           # 胸の骨の高さ（形の寸法。手の置き場所はこの高さを基準に書く）
MODES = ('gs', 'st', 'gl', 'sw', 'mg')
PAGE_SIGN = 1        # 頁が捲れる向き（書物の背のまわりの回転の符号）


def arm(g, f, u, e, fist=None):
    f = V(f).normalized()
    u = V(u)
    u = (u - f * u.dot(f)).normalized()
    return {'grip': tuple(g), 'fwd': tuple(f), 'up': tuple(u), 'elbow': tuple(V(e).normalized()), 'elbow_local': False}


# ---------------------------------------------------------------- 書物と得物の持ち方（休みの姿勢の世界の座標）
BOOK = arm((.3, -.34, CZ - .02), (-.6, -.75, .1), (0, -.4, -.92), (.8, .2, -.5))            # 胸の前に開いて載せる
BOOK_SHOW = arm((.26, -.62, CZ + .16), (-.55, -.55, .6), (0, .75, -.65), (.8, .1, -.5))     # 頁を敵へ向けて掲げる
BOOK_FACE = arm((.18, -.5, CZ + .08), (-.75, -.45, .4), (.1, .5, -.85), (.8, .2, -.5))      # 顔の前へ（頁を捲る）
BOOK_HIGH = arm((.34, -.28, CZ + .72), (-.4, -.5, .75), (0, .2, -1), (.8, .4, .2))          # 頭上へ（呼び出し・咆哮）

GS_G = V((-.4, -.2, 1.43))
HOLDS = {
    # 大剣：腕を自然に垂らし、切っ先は前の床へ（引きずる）
    'gs': arm(GS_G, V((-.62, -1.3, .03)) - GS_G, (-1, -.1, .25), (-.5, .7, -.3)),
    # 司祭の杖：体の右に立てて持つ
    'st': arm((-.42, -.32, 1.5), (.05, -.12, 1), (0, -1, 0), (-.7, .3, -.4)),
    # 聖騎士の長柄：前へ斜めに寝かせる
    'gl': arm((-.44, -.3, 1.45), (.1, -.6, .8), (0, -1, 0), (-.7, .4, -.3)),
    # 主人公の長剣：腰の高さで切っ先を前上へ（主人公の構えを真似る）
    'sw': arm((-.36, -.46, 1.5), (.25, -.85, .45), (-.3, -.2, 1), (-.6, .3, -.6)),
    # 術：右手のペン先の指を、開いた頁の上にかざす
    'mg': arm((.04, -.5, CZ + .08), (.45, -.35, -.75), (0, .1, 1), (-.8, .2, -.4)),
}
FISTR = {'gs': 1, 'st': 1, 'gl': 1, 'sw': 1, 'mg': .3}


class Kit:
    def __init__(self, S):
        HA.STANCE_W = .14
        self.S = S
        B = self.B = HA.Body(S)
        self.RT = ual.Retarget(S, lat=.7)                                        # UAL 1（走り・転がり・術）
        U2 = ual.Source(os.path.join(ual.HERE, 'data', 'ual2.npz'))
        U2.clips['RiseA'] = np.concatenate([U2.clips['Sword_Regular_A'], U2.clips['Sword_Regular_A_Rec'][1:]])
        self.R2 = ual.Retarget(S, U2, lat=.7)                                    # UAL 2（剣・投げ）
        U3 = ual.Source(os.path.join(ual.HERE, 'data', 'ual3.npz'))
        U3.clips['SwB'] = np.concatenate([U3.clips['Sword_Regular_B'], U3.clips['Sword_Regular_B_Rec'][1:]])
        self.R3 = R3 = ual.Retarget(S, U3, lat=.7)                               # 聖騎士のときに取り出した剣士の動き
        base = R3.pose('Idle_Loop', 0)
        for k in ('leg.L', 'leg.R'):
            base[k].pop('knee', None)
        for k in ('arm.L', 'arm.R'):
            base[k].pop('elbow', None)
            base[k].pop('elbow_local', None)
        B.base = base
        self.H = {m: HA.to_chest(B, base, {'arm.R': HOLDS[m], 'arm.L': BOOK}) for m in MODES}
        self.BK = {n: HA.to_chest(B, base, {'arm.L': a})['arm.L'] for n, a in
                   (('book', BOOK), ('show', BOOK_SHOW), ('face', BOOK_FACE), ('high', BOOK_HIGH))}
        self.st = {m: self.hold(hunch(HA.stance(B)), m) for m in MODES}

    def hold(self, P, m):
        P = HA.put_hold(self.B, P, self.H[m])
        P['fist.R'] = FISTR[m]
        P['fist.L'] = .15
        return P

    def book(self, P, which='book', k=1.0):
        """左手の書物を胸に乗せて置く（which：book 胸の前／show 掲げる／face 顔の前／high 頭上）"""
        HA.put_hold(self.B, P, {'arm.L': self.BK[which]}, k=k)
        P['fist.L'] = .15
        return P

    def foot(self, L, x=0, y=0, z=0, pitch=0, yaw=None):
        return self.B.foot(L, (x, y, z), pitch=pitch, yaw=(6 if L == 'L' else -10) if yaw is None else yaw)

    def right(self, P, g, f, u, e, fist=1.0):
        """右手を胸に乗せて置く（g・f・u・e は休みの姿勢の世界の座標で書く。体がひねれば一緒に回る）"""
        p, D = HA.hold_frame(self.B, P, .3)
        c0 = self.S.h['chest']
        a = arm(g, f, u, e)
        P['arm.R'] = {'grip': tuple(p + D @ (V(a['grip']) - c0)), 'fwd': tuple(D @ V(a['fwd'])), 'up': tuple(D @ V(a['up'])),
                      'elbow': tuple(D @ V(a['elbow'])), 'elbow_local': False}
        P['fist.R'] = fist
        P.pop('shoulder.R', None)
        return P


def hunch(P, t=0):
    """首を突き出して見下ろす学者の背。ただし頭を深く垂れると後ろへ流れる角が逆立つので、頭の向きは浅く留める"""
    cx, cy, cz = P['chest']
    P['chest'] = (cx + 4, cy, cz)
    nx, ny, nz = P.get('neck', (0, 0, 0))
    P['neck'] = (nx + 6, ny, nz)
    x, y, z = P['head_abs']
    P['head_abs'] = (min(max(x + 3, -16), 22), y, z)
    return P


def chain(*fs):
    def f(P, t):
        for g in fs:
            P = g(P, t)
        return P
    return f


def tall(k):
    """素材の剣士は低くしゃがみ込んで振る。細長い学者は膝を深く折らない：腰の沈みを k 倍に"""
    def f(P, t):
        x, y, z = P['hips']['p']
        P['hips']['p'] = (x, y, z * k if z < 0 else z)
        return P
    return f


def robe(K, k=.5, yaw=.6, sink=.4):
    """床までの長衣の学者は、剣士の素材のように足を大きく開いて踏み込まない（開くと裾が横へ引き伸ばされる）。
    足の置き場所と腰の動きを立ち姿の側へ k 倍に寄せ、腰と胸の水平のひねりを yaw 倍に、腰の沈みを sink 倍にする"""
    def f(P, t):
        for L in 'LR':
            lg = P['leg.' + L]
            b = K.B.ank[L]
            d = V(lg['ankle']) - b
            lg['ankle'] = (b.x + d.x * k * .6, b.y + d.y * k, b.z + max(0.0, d.z) * .6)
            lg.pop('knee', None)
        x, y, z = P['hips']['p']
        # 脚が長い（股から足首まで約 1.3m）ので、腰を深く沈めると膝が前や横へ大きく突き出して裾を引っ張る：沈みは 15cm まで
        P['hips']['p'] = (x * k, y * k, max(-.15, z * sink) if z < 0 else z * .6)
        rx, ry, rz = P['hips']['r']
        # 裾の下半分は腰の骨についている：腰を前へ深く傾けると、裾の後ろが板のように跳ね上がる。
        # 腰の傾きは 3 割に留め、残りは背骨で曲げる（上体の向きは素材のまま）
        # 腰のひねりも膝を横へ振り出す：腰は 3 割だけひねり、残りは背骨と胸でひねる（上体の向きは yaw 倍）
        P['hips']['r'] = (rx * .3, ry * .5, rz * .3)
        sx, sy, sz = P['spine']
        P['spine'] = (sx + rx * .7, sy * .8, sz * yaw + rz * (yaw - .3) * .5)
        a, b_, c = P['chest']
        P['chest'] = (a, b_ * .8, c * yaw + rz * (yaw - .3) * .5)
        return P
    return f


def keys_to_frames(keys, n, loop=False):
    return [(f / FPS, HA.sample(keys, f / n, loop=loop)) for f in range(n + 1)]


def swing(K, clip, win, pose, m='gs', head=.22, tail=.78, frames=120, RT=None, k=.75, glen=1.75, book='book'):
    bk = lambda P, t: K.book(P, book)
    return HA.asset_attack(K.B, clip, frames=frames, win=win, head=head, tail=tail, RT=RT or K.R3, st=lambda u: K.st[m],
                           pose=chain(robe(K), pose, bk, hunch), guard=True, glen=glen)


# ---------------------------------------------------------------- 立つ・歩く（型ごと）
def idle(K, m):
    def ex(P, u):
        P = hunch(P)
        P['fist.R'], P['fist.L'] = FISTR[m], .15
        return P
    return HA.held_loop(K.B, K.R3, 'Idle_Loop', K.H[m], align=False, extra=ex)


def walk(K, m):
    def ex(P, u):
        P = hunch(P)
        x, y, z = P['head_abs']
        P['head_abs'] = (x, y * .5, z * .5)
        P['fist.R'], P['fist.L'] = FISTR[m], .15
        return P
    return HA.held_loop(K.B, K.R3, 'Walk_Formal_Loop', K.H[m], extra=ex, calm=.55)


# ---------------------------------------------------------------- 剣の技（大剣・写しの長柄・写しの長剣が、同じ体の動きを使う）
WB, WO = (5, 9.5, 46), (62, 76, 80, 110)


def cut1(K):
    """横薙ぎ：引きずっていた右下から、左上へ大きく薙ぎ上げる（素材 B を左右に映す）"""
    return swing(K, 'SwB', WB, lambda P, t: HA.backhand(P), head=.24)


def cut2(K):
    """返しの薙ぎ：振り抜いた左の高い所から、右へ"""
    return swing(K, 'SwB', WB, lambda P, t: P, head=.2)


def smash(K):
    """叩きつけ：頭上へ振りかぶり、鉄塊を床へ落とす（素材の重い連続技の、跳ねて打ち下ろす所）"""
    return swing(K, 'Sword_Heavy_Combo', WO, lambda P, t: P, head=.15, tail=.75)


def rise(K):
    """斬り上げ：床を削りながら下から上へ（大剣では地を這う波、写しの長剣では主人公の一の太刀）"""
    a, b, n = K.R2.strike('RiseA')
    return swing(K, 'RiseA', (0, a, b, n), lambda P, t: P, RT=K.R2, head=.15)


# ---------------------------------------------------------------- 司祭の写し
def throw(K):
    """杖を頭上へ振りかぶり、前へ振り下ろして火の玉を扇に放つ（素材「上手投げ」）"""
    a, b, n = K.R2.strike('OverhandThrow')
    return swing(K, 'OverhandThrow', (0, a, b, n), lambda P, t: P, m='st', RT=K.R2, head=.12, glen=1.0)


def plant(K):
    """杖を頭上へ掲げ（溜め）、身を沈めて石突きを床へ突き立てる。灰の環が広がる"""
    st, F = K.st['st'], K.foot
    lift = K.right(M(st, {'hips': {'p': (0, .02, .02), 'r': (-4, 0, 0)}, 'spine': (-4, 0, 0), 'chest': (-8, 0, 0), 'head_abs': (-8, 0, 0),
                          'leg.R': F('R', -.03, .1, 0, pitch=20)}),
                   (-.3, -.36, 2.55), (0, -.1, 1), (0, -1, 0), (-.8, .3, .2))
    lift2 = M(lift, {'chest': (-10, 0, 0), 'head_abs': (-12, 0, 0)})
    down = K.right(M(st, {'hips': {'p': (0, .02, -.32), 'r': (14, 0, 0)}, 'spine': (8, 0, 0), 'chest': (10, 0, 0), 'head_abs': (14, 0, 0),
                          'leg.L': F('L', .02, -.2, 0), 'leg.R': F('R', -.04, .22, 0, pitch=18)}),
                   (-.22, -.72, 1.12), (0, -.12, 1), (0, -1, 0), (-.8, .4, -.2))
    hold_ = M(down, {'hips': {'p': (0, .02, -.34)}})
    keys = [(0, st), (.15, lift), (.28, lift2), (.36, down), (.6, hold_), (.85, M(st, {'hips': {'p': (0, 0, -.08)}})), (1, st)]
    return [(t, K.book(P)) for t, P in keys_to_frames(keys, 90)]


# ---------------------------------------------------------------- 聖騎士の写し
def lance(pulled=0.0, out=0.0):
    """片手の突きの右手：腰の右から真っすぐ前へ。pulled：引き絞る、out：突き出す"""
    g = V((-.36, .1 + .2 * pulled - .95 * out, 1.5 + .04 * pulled + .1 * out))
    return {'g': tuple(g), 'f': (.03, -1, .02 - .04 * pulled), 'u': (-1, 0, .15), 'e': (-.6, .7 - .6 * out, -.3)}


def track(keys):
    ks = [(t, dict(d)) for t, d in keys]
    return lambda t: HA.sample(ks, t)


def thrust(K):
    """踏み込み突き：素材の剣の駆け込みに、片手で長柄を突き出す（聖騎士の突きを片手で真似る）"""
    lo, pu, ex = lance(), lance(1.0), lance(0, 1.0)
    tr = track([(0, lance(0)), (4, lo), (7, pu), (8, pu), (10, lance(0, .8)), (12, ex), (24, ex), (36, lo), (47, lo)])

    def pose(P, t):
        d = tr(t)
        return K.right(P, d['g'], d['f'], d['u'], d['e'])
    return swing(K, 'Sword_Dash', (0, 8, 11, 47), pose, m='gl', head=.1, tail=.8, glen=1.2)


def charge(K):
    """突進：低く沈んで長柄を槍のように前へ寝かせ（溜め）、全力で駆ける。止まると踏ん張って起き上がる"""
    R3, RT = K.R3, K.RT
    n = 120
    ns = RT.n('Sprint_Loop') - 1
    s0 = RT.contact_start('Sprint_Loop')
    lv, run = lance(1.0), lance(.3, .3)
    out = []
    for f in range(n + 1):
        u = f / n
        if u < .3:
            P = R3.pose('Sword_Dash', 6 * HA.smooth01(u / .3))
            d = HA.plerp(lance(0), lv, HA.smooth01(u / .3))
        elif u < .45:
            P = RT.pose('Sprint_Loop', (s0 + (u - .3) / .15 * ns * 1.5) % ns)
            d = run
        else:
            k = (u - .45) / .55
            P = R3.pose('Sword_Dash', 8 + 39 * k)
            d = HA.plerp(run, lance(0), HA.smooth01(k))
        P = robe(K, .6)(P, 0)
        P = hunch(K.book(K.right(P, d['g'], V(d['f']), d['u'], d['e'])))
        if u < .06:
            P = HA.plerp(K.st['gl'], P, HA.smooth01(u / .06))
        if u > .8:
            P = HA.plerp(P, K.st['gl'], HA.smooth01((u - .8) / .2))
        out.append((f / FPS, P))
    return out


# ---------------------------------------------------------------- 灯持ちの写し：主人公の転がり
def roll(K):
    """主人公の転がり（素材「転がる」）。体の回転は素材のまま、進む分はゲームが動かす（その場で転がる）"""
    RT = K.RT
    n0 = RT.n('Roll') - 1
    hp0 = V(RT.pose('Roll', 0)['hips']['p'])
    hp1 = V(RT.pose('Roll', n0)['hips']['p'])
    out = []
    n = 60
    for f in range(n + 1):
        u = f / n
        # 溜め（.3 まで）で身を沈め、振る区間から転がる。転がりは素材の 6〜38 コマ
        t = 6 * HA.smooth01(u / .3) if u < .3 else 6 + 32 * min(1, (u - .3) / .5) + 6 * max(0, (u - .8) / .2)
        P = RT.pose('Roll', min(t, n0), hold=('R',))
        hp = V(P['hips']['p'])
        drift = hp0.lerp(hp1, min(1, t / n0))
        P['hips']['p'] = (hp.x - drift.x, hp.y - drift.y, hp.z)
        P = K.book(P, 'book')
        P = K.right(P, (-.36, -.3, 1.3), (.2, -.6, .7), (-.3, -.2, 1), (-.6, .3, -.6))
        s = K.st['sw']
        if u < .1:
            P = HA.plerp(s, P, HA.smooth01(u / .1))
        if u > .85:
            P = HA.plerp(P, s, HA.smooth01((u - .85) / .15))
        out.append((f / FPS, P))
    return out


# ---------------------------------------------------------------- 術の頁
def cast(K):
    """書物を敵へ掲げ、頁を右手の爪で裂いて投げつける（燃える頁＝火の玉）。素材「術を放つ」の体の運び"""
    a, b, n = K.RT.strike('Spell_Simple_Shoot')

    def pose(P, t):
        u = t / n
        return P
    fr = HA.asset_attack(K.B, 'Spell_Simple_Shoot', frames=90, win=(0, a, b, n), head=.2, tail=.75, RT=K.RT, st=lambda u: K.st['mg'],
                         pose=chain(lambda P, t: K.book(P, 'show'), hunch), guard=False)
    out = []
    for i, (t, P) in enumerate(fr):
        u = i / 90
        P['fist.R'] = .1 if u < .3 else .6 if u < .45 else .3
        P['page'] = 35 * math.sin(math.pi * min(1, u / .45)) ** 2           # 頁がめくれかけて裂ける
        out.append((t, P))
    return out


def summon(K):
    """書物を頭上へ高く掲げ、右手を床へ払う：床から亡者が這い出す"""
    st, F = K.st['mg'], K.foot
    up = K.right(M(st, {'hips': {'p': (0, .04, -.04), 'r': (-6, 0, 0)}, 'spine': (-6, 0, 0), 'chest': (-12, 0, 0), 'head_abs': (-20, 0, 0),
                        'leg.L': F('L', .03, -.1, 0), 'leg.R': F('R', -.03, .12, 0)}),
                 (-.55, -.4, 1.75), (-.6, -.5, .2), (0, 0, 1), (-.8, .2, -.3), .1)
    sweep = K.right(M(up, {'hips': {'p': (0, .04, -.16), 'r': (6, 0, 0)}, 'chest': (-4, 0, 0), 'head_abs': (2, 0, 0)}),
                    (-.8, -.5, 1.1), (-.5, -.4, -.7), (-.2, 0, 1), (-.7, .5, -.2), .05)
    keys = [(0, st), (.12, M(up, {'head_abs': (-10, 0, 0)})), (.3, up), (.4, sweep), (.7, sweep), (1, st)]
    out = []
    for i, (t, P) in enumerate(keys_to_frames(keys, 90)):
        u = i / 90
        w = HA.smooth01(min(1, u / .25)) * (1 - HA.smooth01(max(0, (u - .7) / .3)))
        P = K.book(P, 'high', k=w) if w > 0 else K.book(P)
        P['page'] = 50 * w * (.5 + .5 * math.sin(u * 40))                    # 掲げた頁が風にばらばらとめくれる
        out.append((t, P))
    return out


def slap(K):
    """身を屈めて、右手のペン先の指で床を掻く：床を削る墨の線が、地を這う波になって走る"""
    st, F = K.st['mg'], K.foot
    lean = M(st, {'hips': {'p': (0, .14, -.3), 'r': (22, 0, 0)}, 'spine': (14, 0, 0), 'chest': (16, 0, 0), 'head_abs': (18, 0, 0),
                  'leg.L': F('L', .02, -.26, 0), 'leg.R': F('R', -.04, .26, 0, pitch=20)})
    back = K.right(M(lean, {'hips': {'p': (0, .1, -.2), 'r': (12, 0, -10)}, 'chest': (6, 0, -14)}),
                   (-.65, .05, 1.8), (-.3, .2, 1), (-1, 0, 0), (-.6, .6, -.1), .1)
    hit = K.right(M(lean, {'chest': (24, 0, 10)}), (-.28, -1.0, .6), (.1, -.6, -.8), (0, .3, 1), (-.7, .5, .2), .3)
    drag = K.right(M(hit, {'chest': (22, 0, 6)}), (-.3, -.75, .45), (.1, -.5, -.85), (0, .3, 1), (-.7, .5, .2), .4)
    keys = [(0, st), (.18, back), (.3, back), (.36, hit), (.5, drag), (.7, M(drag, {'hips': {'p': (0, .1, -.24)}})), (1, st)]
    return [(t, K.book(P)) for t, P in keys_to_frames(keys, 90)]


# ---------------------------------------------------------------- 頁を捲る（型の切り替え）
def flip(K):
    """書物を顔の前へ掲げ、右手を下げる（得物が墨にほどける）。頁が一枚めくれ、右手を払うと次の得物が描き起こされる"""
    st, F = K.st['gs'], K.foot
    look = K.right(M(st, {'hips': {'p': (0, .02, -.02), 'r': (0, 0, 6)}, 'chest': (2, 0, 8), 'head_abs': (18, 0, 10),
                          'leg.L': F('L', .03, -.08, 0), 'leg.R': F('R', -.03, .1, 0)}),
                   (-.62, -.12, 1.2), (-.3, -.3, -.9), (-1, 0, 0), (-.6, .6, -.2), .4)
    tear = M(look, {'head_abs': (22, 0, 12), 'chest': (4, 0, 10)})
    present = K.right(M(st, {'hips': {'p': (0, -.02, -.06), 'r': (-2, 0, -8)}, 'chest': (-4, 0, -12), 'head_abs': (2, 0, -6),
                             'leg.L': F('L', .03, -.12, 0), 'leg.R': F('R', -.05, .14, 0, pitch=10)}),
                      (-.62, -.62, 1.62), (-.35, -.75, .55), (-.4, -.2, 1), (-.6, .4, -.5), 1.0)
    keys = [(0, st), (.14, look), (.3, tear), (.42, present), (.6, M(present, {'chest': (-2, 0, -10)})), (1, st)]
    out = []
    for i, (t, P) in enumerate(keys_to_frames(keys, 90)):
        u = i / 90
        w = HA.smooth01(min(1, u / .14)) * (1 - HA.smooth01(max(0, (u - .55) / .3)))
        P = K.book(P, 'face', k=w) if w > 0 else K.book(P)
        # 頁：.16〜.42 で背のまわりに半周めくれ、燃えて消え（.8〜.88 で縮む）、新しい頁が元の場所に戻る
        if u < .16:
            P['page'] = 0.0
        elif u < .42:
            P['page'] = 180 * HA.smooth01((u - .16) / .26)
        elif u < .86:
            P['page'] = 180.0
        else:
            P['page'] = 0.0
        P['page_s'] = 1.0 if u < .78 else max(1e-3, 1 - (u - .78) / .08) if u < .86 else min(1, max(1e-3, (u - .88) / .1))
        out.append((t, P))
    return out


# ---------------------------------------------------------------- 咆哮・よろけ・崩れ・倒れる
def roar(K):
    """後半へ：書物を胸に抱いて身を縮め（〜.25）、爆ぜる瞬間に頭上へ開いて天を仰ぐ（角に火がつくのはゲーム）"""
    st, F = K.st['gs'], K.foot
    curl = K.right(M(st, {'hips': {'p': (0, .06, -.2), 'r': (16, 0, 0)}, 'spine': (12, 0, 0), 'chest': (16, 0, 0), 'neck': (10, 0, 0), 'head_abs': (22, 0, 0),
                          'leg.L': F('L', .04, -.12, 0), 'leg.R': F('R', -.04, .14, 0)}),
                   (-.5, -.1, 1.15), (-.2, -.5, -.8), (-1, 0, 0), (-.6, .6, -.2))
    spread = K.right(M(st, {'hips': {'p': (0, .08, -.08), 'r': (-6, 0, 0)}, 'spine': (-10, 0, 0), 'chest': (-16, 0, 0), 'neck': (-10, 0, 0), 'head_abs': (-16, 0, 0),
                            'leg.L': F('L', .04, -.2, 0, yaw=14), 'leg.R': F('R', -.06, .18, 0, yaw=-18)}),
                     (-.9, -.2, 1.85), (-.6, -.3, .6), (-.3, .2, 1), (-.6, .4, -.6))
    keys = [(0, st), (.14, curl)]
    for i, u in enumerate((.18, .22, .26)):
        s = (-1) ** i
        keys.append((u, M(curl, {'chest': (16 + s, s * 2, 0), 'hips': {'p': (0, .06, -.21 - .01 * i)}})))
    keys.append((.3, spread))
    for i, u in enumerate((.38, .46, .54, .62, .7)):
        s = (-1) ** i
        keys.append((u, M(spread, {'chest': (-16 + 1.5 * s, s, 0), 'head_abs': (-16 + 2 * s, 0, 2 * s)})))
    keys += [(.85, M(st, {'hips': {'p': (0, .02, -.1)}})), (1, st)]
    out = []
    for i, (t, P) in enumerate(keys_to_frames(keys, 57)):
        u = i / 57
        if u < .3:
            P = K.book(P, 'book')
        else:
            w = 1 - HA.smooth01(max(0, (u - .7) / .2))
            P = K.book(P, 'high', k=w) if w > 0 else K.book(P)
            P['page'] = 60 * w * (.5 + .5 * math.sin(u * 50))
        out.append((t, P))
    return out


def stag(K):
    """よろける：素材の「盾を割られた」仰け反り。書物は胸に抱えたまま"""
    fr = []
    n = K.R3.n('Idle_Shield_Break')
    for i in range(n):
        P = K.book(hunch(robe(K, .7, .8, .7)(K.R3.pose('Idle_Shield_Break', i), 0)))
        u = i / (n - 1)
        if u > .75:
            P = HA.plerp(P, K.st['gs'], HA.smooth01((u - .75) / .25))
        fr.append((i / FPS, P))
    return fr


def kneel_pose(K, head=20, lean=0.0):
    st, F, B = K.st['gs'], K.foot, K.B
    P = M(st, {
        'hips': {'p': (0, .14, -.6), 'r': (14 + lean, 0, 4)}, 'spine': (10 + lean * .5, 0, 0), 'chest': (12 + lean * .5, 0, -4), 'neck': (10, 0, 0),
        'head_abs': (head, 0, 6),
        'leg.L': F('L', .02, -.32, 0),
        'leg.R': {'ankle': tuple(B.ank['R'] + V((0, .62, .07))), 'foot': (70, 0, -10), 'toe': -40, 'knee': (0, -1, -.3)}})
    return K.right(P, (-.5, -.55, .95), (-.1, -.8, -.6), (-1, 0, 0), (-.7, .5, -.2), .6)


def stun(K):
    """崩れる（致命の一撃を受ける姿）：片膝をつき、書物を胸に抱えてうなだれる"""
    st = K.st['gs']
    knock = M(st, {'hips': {'p': (0, .1, -.1), 'r': (-8, 0, 4)}, 'chest': (-10, 0, 4), 'head_abs': (-12, 0, 6)})
    kn = kneel_pose(K, 22)
    keys = [(0, st), (.06, knock), (.2, kn)]
    for i in range(1, 7):
        s = math.sin(i / 6 * math.pi * 2)
        keys.append((.2 + .8 * i / 6, M(kn, {'head_abs': (22 + 3 * s, 0, 6 - 3 * s), 'chest': (12 + 2 * s, 0, -4)})))
    return [(t, K.book(P)) for t, P in keys_to_frames(keys, 75)]


def death(K):
    """倒れる：仰け反り、片膝をつき、書物を胸に抱いたまま頭を垂れる。最後に前へ崩れ伏し、書物が床に開く"""
    st, B = K.st['gs'], K.B
    hit = M(st, {'hips': {'p': (0, .14, -.06), 'r': (-12, 0, 4)}, 'chest': (-16, 0, 4), 'head_abs': (-16, 0, 6)})
    kn = kneel_pose(K, 18)
    bow = M(kn, {'spine': (14, 0, 0), 'chest': (16, 0, 0), 'head_abs': (24, 0, 0)})
    knees = {'ankle': tuple(B.ank['L'] + V((0, .58, .07))), 'foot': (70, 0, 10), 'toe': -40, 'knee': (0, -1, -.3)}
    fall = K.right(M(bow, {'hips': {'p': (0, .02, -.95), 'r': (48, 0, 0)}, 'spine': (22, 0, 0), 'chest': (20, 0, 0), 'neck': (12, 0, 0), 'head_abs': (40, 0, 0),
                           'leg.L': knees}), (-.5, -1.0, .35), (-.2, -.9, -.2), (-1, 0, 0), (-.7, .5, -.2), .3)
    down = M(fall, {'hips': {'p': (0, -.04, -1.05), 'r': (58, 0, 0)}, 'chest': (24, 0, 0), 'head_abs': (44, 0, 0)})
    keys = [(0, st), (.06, hit), (.22, kn), (.45, bow), (.7, M(bow, {'head_abs': (30, 0, 0)})), (.86, fall), (1, down)]
    out = []
    for i, (t, P) in enumerate(keys_to_frames(keys, 105)):
        u = i / 105
        P = K.book(P)
        if u > .86:
            P['page'] = 120 * HA.smooth01((u - .86) / .14)
        out.append((t, P))
    return out


# ---------------------------------------------------------------- まとめ
def clips(S):
    K = Kit(S)
    C = {}
    for m in MODES:
        C['idle_' + m] = idle(K, m)
        C['walk_' + m] = walk(K, m)
    C['cut1'] = cut1(K)
    C['cut2'] = cut2(K)
    C['smash'] = smash(K)
    C['rise'] = rise(K)
    C['throw'] = throw(K)
    C['plant'] = plant(K)
    C['thrust'] = thrust(K)
    C['charge'] = charge(K)
    C['roll'] = roll(K)
    C['cast'] = cast(K)
    C['summon'] = summon(K)
    C['slap'] = slap(K)
    C['flip'] = flip(K)
    C['roar'] = roar(K)
    C['stag'] = stag(K)
    C['stun'] = stun(K)
    C['death'] = death(K)
    T = (K.R3.n('Walk_Formal_Loop') - 1) / FPS
    cyc = abs(K.R3.foot_speed('Walk_Formal_Loop')) * T
    LOCO.clear()
    LOCO.update(walk=cyc, walkT=T, idle=(len(C['idle_gs']) - 1) / FPS, death=(len(C['death']) - 1) / FPS, roar=(len(C['roar']) - 1) / FPS)
    print('書庫番の歩幅', {k: round(v, 3) for k, v in LOCO.items()})
    return C


LOOPS = {'idle_' + m for m in MODES} | {'walk_' + m for m in MODES}
# 確かめ用の絵：(動き, 割合, 向き, 見せる得物)
SHOTS = [('idle_gs', 0, 20, 'gsword'), ('walk_gs', .25, 70, 'gsword'), ('idle_st', 0, 20, 'ph_staff'), ('idle_gl', 0, 20, 'ph_glaive'),
         ('idle_sw', 0, 20, 'ph_sword'), ('idle_mg', 0, 20, None),
         ('cut1', .3, 20, 'gsword'), ('cut1', .4, 20, 'gsword'), ('cut2', .4, 20, 'gsword'), ('smash', .3, 70, 'gsword'), ('smash', .42, 70, 'gsword'),
         ('rise', .38, 60, 'gsword'), ('throw', .3, 60, 'ph_staff'), ('throw', .4, 60, 'ph_staff'), ('plant', .28, 40, 'ph_staff'), ('plant', .4, 40, 'ph_staff'),
         ('thrust', .4, 70, 'ph_glaive'), ('charge', .38, 70, 'ph_glaive'), ('roll', .5, 70, 'ph_sword'), ('cast', .35, 30, None),
         ('summon', .3, 30, None), ('slap', .4, 50, None), ('flip', .3, 20, None), ('flip', .45, 20, 'ph_staff'),
         ('roar', .45, 20, 'gsword'), ('stag', .3, 30, 'gsword'), ('stun', .6, 40, 'gsword'), ('death', .7, 50, 'gsword'), ('death', 1, 70, 'gsword')]
WEAPONS = ('gsword', 'ph_staff', 'ph_glaive', 'ph_sword')


def write(arm, solver, frames, name):
    """PZ.write と同じ。姿勢に 'page'（度）・'page_s'（大きさ）があれば、捲る頁の骨にも打つ"""
    import bpy
    act = PZ.write(arm, solver, [(t, {k: v for k, v in P.items() if not k.startswith('page')}) for t, P in frames], name)
    if any('page' in P for _, P in frames):
        pb = arm.pose.bones['page']
        for t, P in frames:
            f = t * FPS
            pb.rotation_quaternion = Quaternion((0, 1, 0), math.radians(PAGE_SIGN * P.get('page', 0.0)))
            pb.keyframe_insert('rotation_quaternion', frame=f)
            if 'page_s' in P:
                s = P['page_s']
                pb.scale = (s, s, s)
                pb.keyframe_insert('scale', frame=f)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    return act


def build(arm, S, only=None):
    acts = {}
    for name, fr in clips(S).items():
        if only and name not in only:
            continue
        fr = [(f / FPS, P) for f, (_, P) in enumerate(fr)]
        acts[name] = write(arm, S, fr, name)
    return acts
