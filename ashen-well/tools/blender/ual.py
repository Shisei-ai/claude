"""素材の動き（Quaternius「Universal Animation Library」CC0）を、主人公の骨へ移す（リターゲット）。

考え方
- 素材の人と主人公とでは、脚の長さ・腰の幅・腕の長さ・休みの姿勢（素材は T 字、主人公は A 字）が違う。
  骨の角度をそのまま写すと、足が床から浮いたり沈んだり、手が剣の柄からずれたりする。
- そこで、素材の一コマごとに「狙い」を読み取り、主人公の骨で解き直す（pose.Solver の IK を使う）。
    腰・背骨・首・頭 … 休みの姿勢からの「世界での回転の差」を写す（背骨の形の違いに強い）
    足 …… 足首の位置を「股関節から見た向きと距離」で写し、脚の長さの比で伸ばす（床に着いた足は床に着いたまま）
    膝・肘 … 曲がる向き（膝頭・肘の先がどちらを向くか）を写す
    手 …… 手のひらの向きと、握りこぶしの穴の位置を写す（剣は握りの骨に付くので、手の中に収まる）
    指 …… 曲がり具合を 0〜1 の「握り」に直す
- 姿勢は hero_anim と同じ辞書（角度は度、XYZ オイラー）で返すので、手で書いた姿勢と混ぜられる。"""
import os, math
import numpy as np
from mathutils import Vector, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data', 'ual.npz')
FING = ('index', 'middle', 'ring', 'pinky')


def deg(q):
    e = q.to_euler('XYZ')
    return (math.degrees(e.x), math.degrees(e.y), math.degrees(e.z))


class Source:
    """書き出した表（ual_extract.py）を読む"""

    def __init__(self, path=DATA):
        z = np.load(path)
        self.names = [str(n) for n in z['names']]
        self.ix = {n: i for i, n in enumerate(self.names)}
        rest = z['rest']
        self.rh = {n: Vector(rest[i, :3]) for n, i in self.ix.items()}
        self.rq = {n: Quaternion(rest[i, 6:10]) for n, i in self.ix.items()}
        self.clips = {k[5:]: z[k] for k in z.files if k.startswith('clip:')}

    def frame(self, clip, i):
        """i コマ目（小数も可：前後のコマを、位置は直線で、向きは球面で混ぜる）"""
        C = self.clips[clip]
        i = min(max(float(i), 0.0), len(C) - 1.0)
        i0 = int(math.floor(i))
        i1, a = min(i0 + 1, len(C) - 1), i - i0
        f0, f1 = C[i0], C[i1]
        pos, rot = {}, {}
        for n, j in self.ix.items():
            pos[n] = Vector(f0[j, :3]).lerp(Vector(f1[j, :3]), a)
            q0, q1 = Quaternion(f0[j, 3:]), Quaternion(f1[j, 3:])
            if q0.dot(q1) < 0:
                q1 = -q1
            rot[n] = q0.slerp(q1, a) if a > 1e-6 else q0
        # 休みの姿勢からの、世界での回転の差
        dl = {n: rot[n] @ self.rq[n].inverted() for n in self.names}
        return pos, rot, dl


def hand_frame(c, L, wrist, mid, idx, pinky):
    """手の「解剖の向きの組」：a＝手首から中指の付け根、c＝小指から人差し指の付け根へ、p＝その直交"""
    a = (mid - wrist).normalized()
    cc = idx - pinky
    cc = (cc - a * cc.dot(a)).normalized()
    p = a.cross(cc)
    return a, cc, p, (mid - wrist).length


class Retarget:
    def __init__(self, S, U=None, lat=.5):
        self.S, self.U = S, U or Source()
        self.lat = lat          # 足を横へ開く幅（股関節から見て）を、素材の何倍にするか
        h, u = S.h, self.U.rh
        # 脚の長さの比（股関節から足首まで）
        self.kl = (h['thigh.L'] - h['foot.L']).length / (u['DEF-thigh.L'] - u['DEF-foot.L']).length
        # 腕の長さの比（肩から手首まで、二本の骨の長さの和）
        la = (h['forearm.L'] - h['upper_arm.L']).length + (h['hand.L'] - h['forearm.L']).length
        ls = (u['DEF-forearm.L'] - u['DEF-upper_arm.L']).length + (u['DEF-hand.L'] - u['DEF-forearm.L']).length
        self.ka = la / ls
        # 主人公の手：握りの点・刃の向き・手のひらの向きを、手の解剖の向きの組で表しておく
        self.gc = {}
        for L in 'LR':
            a, c, p, ln = hand_frame(S, L, h[f'hand.{L}'], h[f'middle.01.{L}'], h[f'index.01.{L}'], h[f'pinky.01.{L}'])
            H = S.hand[L]
            co = lambda v: Vector((v.dot(a), v.dot(c), v.dot(p)))
            self.gc[L] = dict(g=co(H['grip'] - h[f'hand.{L}']) / ln, f=co(H['fwd']), n=co(H['n']))
        print('リターゲット：脚の比 %.3f、腕の比 %.3f' % (self.kl, self.ka))

    # ------------------------------------------------------------
    def pose(self, clip, i, hold=('R',), arms=True, reach=()):
        """素材 clip の i コマ目を、主人公の姿勢の辞書にする。hold：剣を握っている手（こぶしを閉じる）"""
        S, U = self.S, self.U
        h = S.h
        pos, rot, dl = U.frame(clip, i)
        g = lambda n: dl['DEF-' + n]
        P = {}
        # ---- 腰 ----
        Dh = g('hips')
        hp = (pos['DEF-hips'] - U.rh['DEF-hips']) * self.kl
        P['hips'] = {'p': tuple(hp), 'r': deg(Dh)}
        hips = h['hips'] + hp
        # ---- 背骨：素材は四本、主人公は二本（spine と chest）。下の二本の平均を spine、上を chest に ----
        Ds = g('spine.001').slerp(g('spine.002'), .5)
        Dc = g('spine.003')
        Dn, Dhd = g('neck'), g('head')
        P['spine'] = deg(Dh.inverted() @ Ds)
        P['chest'] = deg(Ds.inverted() @ Dc)
        P['neck'] = deg(Dc.inverted() @ Dn)
        P['head_abs'] = deg(Dhd)
        p_sp = hips + Dh @ (h['spine'] - h['hips'])
        p_ch = p_sp + Ds @ (h['chest'] - h['spine'])
        # ---- 脚 ----
        for L in 'LR':
            th_s, an_s, kn_s = pos[f'DEF-thigh.{L}'], pos[f'DEF-foot.{L}'], pos[f'DEF-shin.{L}']
            th_d = hips + Dh @ (h[f'thigh.{L}'] - h['hips'])
            d = (an_s - th_s) * self.kl
            # 素材の人は立つと足を肩幅より広く開く。腰の横向きの成分だけ縮め、狩人らしく足を体の下へ寄せる
            sx = Dh @ Vector((1, 0, 0))
            d -= sx * d.dot(sx) * (1 - self.lat)
            ank = th_d + d
            # 膝の向き：股関節と足首を結ぶ線から、膝がどちらへ出ているか
            ax = (an_s - th_s).normalized()
            kv = kn_s - th_s
            kv = kv - ax * kv.dot(ax)
            knee = kv.normalized() if kv.length > 1e-4 else (Dh @ Vector((0, -1, 0)))
            Df, Dt = g(f'foot.{L}'), g(f'toe.{L}')
            toe = deg(Df.inverted() @ Dt)[0]
            P[f'leg.{L}'] = {'ankle': tuple(ank), 'foot': deg(Df), 'toe': toe, 'knee': tuple(knee)}
        if not arms:
            return P
        # ---- 腕 ----
        for L in 'LR':
            Dsh = g(f'shoulder.{L}')
            P[f'shoulder.{L}'] = deg(Dc.inverted() @ Dsh)
            p_sh = p_ch + Dc @ (h[f'shoulder.{L}'] - h['chest'])
            p_ua = p_sh + Dsh @ (h[f'upper_arm.{L}'] - h[f'shoulder.{L}'])
            ua_s = pos[f'DEF-upper_arm.{L}']
            a, c, p, ln = hand_frame(None, L, pos[f'DEF-hand.{L}'], pos[f'DEF-f_middle.01.{L}'], pos[f'DEF-f_index.01.{L}'], pos[f'DEF-f_pinky.01.{L}'])
            G = self.gc[L]
            back = lambda v: a * v.x + c * v.y + p * v.z
            grip_s = pos[f'DEF-hand.{L}'] + back(G['g']) * ln
            grip = p_ua + (grip_s - ua_s) * self.ka
            # 肘の向き
            el_s, wr_s = pos[f'DEF-forearm.{L}'], pos[f'DEF-hand.{L}']
            ax = (wr_s - ua_s).normalized()
            ev = el_s - ua_s
            ev = ev - ax * ev.dot(ax)
            fwd, up = back(G['f']), back(G['n'])
            if L in reach:
                # 突き：素材の人はこぶしで殴っているので、刃を「肩から手へ」の向き（腕の延長）に向け直す
                fwd = (grip - p_ua).normalized()
                up = (up - fwd * up.dot(fwd)).normalized()
            am = {'grip': tuple(grip), 'fwd': tuple(fwd), 'up': tuple(up), 'elbow_local': False}
            if ev.length > 1e-4:
                am['elbow'] = tuple(ev.normalized())
            P[f'arm.{L}'] = am
            # 指の曲がり：付け根から先まで、骨どうしの角度の和（握りきると約 236 度）
            if L in hold:
                P[f'fist.{L}'] = 1
            else:
                tot = 0
                for f in FING:
                    d = [pos[f'DEF-f_{f}.0{k}.{L}'] for k in (1, 2, 3)]
                    hd = (d[0] - pos[f'DEF-hand.{L}']).normalized()
                    d1, d2 = (d[1] - d[0]).normalized(), (d[2] - d[1]).normalized()
                    tot += math.degrees(hd.angle(d1)) + math.degrees(d1.angle(d2))
                P[f'fist.{L}'] = max(.2, min(1, tot / len(FING) / 150))
        return P

    def strike(self, clip, L='R'):
        """振りの区間（コマ）：手がいちばん速いコマの前後で、速さが最大の 4 割を超えているあいだ"""
        fr = self.U.clips[clip]
        j = self.U.ix[f'DEF-hand.{L}']
        p = fr[:, j, :3]
        v = np.linalg.norm(np.diff(p, axis=0), axis=1)
        v = np.convolve(v, np.ones(3) / 3, mode='same')
        k = int(np.argmax(v))
        a = k
        while a > 0 and v[a - 1] > v[k] * .4:
            a -= 1
        b = k
        while b < len(v) - 1 and v[b + 1] > v[k] * .4:
            b += 1
        return float(a), float(b + 1), len(fr) - 1.0

    def frames(self, clip, **k):
        return [self.pose(clip, i, **k) for i in range(len(self.U.clips[clip]))]

    def n(self, clip):
        return len(self.U.clips[clip])

    # ------------------------------------------------------------
    def foot_speed(self, clip, L='L'):
        """足が床に着いているあいだ、足首が後ろへ流れる速さ（m/秒、主人公の寸法で）。歩幅を知るのに使う"""
        fr = self.U.clips[clip]
        j = self.U.ix[f'DEF-foot.{L}']
        z = fr[:, j, 2]
        y = fr[:, j, 1]
        low = z < z.min() + .02
        v = [(y[i + 1] - y[i]) * 30 for i in range(len(y) - 1) if low[i] and low[i + 1]]
        return float(np.median(v)) * self.kl if v else 0.0

    def contact_start(self, clip, L='L'):
        """左足が前で床に着く瞬間（踵が着く）のコマ。歩きと走りの位相をそろえるために使う"""
        fr = self.U.clips[clip]
        j = self.U.ix[f'DEF-foot.{L}']
        y = fr[:-1, j, 1]
        return int(np.argmin(y))
