"""骨の姿勢を「狙い」から解く小さな仕組み（IK：逆運動学）。
角度を一つずつ書く代わりに、
- 足首をどこに置くか（足は地面につけたまま滑らせない）
- 剣の握りをどこに、どちら向きに持つか（刃の向きと手のひらの向き）
を書くと、腿・脛・上腕・前腕の向きを計算で決める。胴や首は「親からの曲げ」を度で書く。

座標は Blender のアーマチュア空間：Z が上、キャラクターは -Y を向く、+X が体の左。
回転の書き方 (x, y, z) 度：x は前へ曲げる（+ で前屈み）、y は横へ傾ける、z はひねる（+ で左を向く）"""
import math
from mathutils import Vector, Quaternion, Matrix, Euler

FWD = Vector((0, -1, 0))
UP = Vector((0, 0, 1))
FINGERS = ('index', 'middle', 'ring', 'pinky')


def E(r):
    """(x, y, z) 度 → 回転。x は前屈み、y は横、z はひねり"""
    if r is None:
        return Quaternion()
    x, y, z = r
    return Euler((math.radians(x), math.radians(y), math.radians(z)), 'XYZ').to_quaternion()


def basis(y, ref):
    """y を骨の向き、ref を骨の z（側の向き）に近い向きとして、直交する向きの組を作る"""
    y = y.normalized()
    z = (ref - y * ref.dot(y))
    if z.length < 1e-6:
        z = Vector((0, 0, 1)) if abs(y.z) < .9 else Vector((0, 1, 0))
        z = z - y * z.dot(y)
    z.normalize()
    x = y.cross(z)
    return Matrix((x, y, z)).transposed().to_quaternion()


def swing_to(a, b):
    """向き a を b へ回す最小の回転"""
    return a.normalized().rotation_difference(b.normalized())


def twist_about(q, axis):
    """回転 q のうち、axis まわりのひねり（角度）"""
    v = Vector((q.x, q.y, q.z))
    p = axis * v.dot(axis)
    t = Quaternion((q.w, p.x, p.y, p.z))
    if t.magnitude < 1e-9:
        return 0.0
    t.normalize()
    ang = 2 * math.atan2(Vector((t.x, t.y, t.z)).dot(axis), t.w)
    return (ang + math.pi) % (2 * math.pi) - math.pi


class Solver:
    def __init__(self, arm, sockets=None):
        bs = arm.data.bones
        self.names = [b.name for b in bs]
        self.par = {b.name: (b.parent.name if b.parent else None) for b in bs}
        self.R = {b.name: b.matrix_local.copy() for b in bs}
        self.rq = {n: m.to_quaternion() for n, m in self.R.items()}
        self.h = {n: m.translation.copy() for n, m in self.R.items()}
        self.t = {b.name: b.tail_local.copy() for b in bs}
        order, seen = [], set()

        def visit(n):
            if n in seen:
                return
            if self.par[n]:
                visit(self.par[n])
            seen.add(n)
            order.append(n)
        for n in self.names:
            visit(n)
        self.order = order
        # 手：握りの点と向き（休みの形）、指の曲げ軸
        self.hand = {}
        for L in ('L', 'R'):
            g = f'grip.{L}'
            if g not in self.R:
                continue
            fwd = (self.t[g] - self.h[g]).normalized()
            n = self.rq[g] @ Vector((0, 0, 1))          # 骨の z ＝ 手のひらの向き
            self.hand[L] = dict(grip=self.h[g].copy(), fwd=fwd, n=n)
        self.curl_axis = {}
        for L, hd in self.hand.items():
            for f in FINGERS + ('thumb',):
                for k in (1, 2, 3, 4):
                    b = f'{f}.{k:02d}.{L}'
                    if b in self.R:
                        d = (self.t[b] - self.h[b]).normalized()
                        a = d.cross(hd['n'])
                        if a.length < 1e-4:
                            a = Vector((1, 0, 0))
                        self.curl_axis[b] = a.normalized()

    # ------------------------------------------------------------
    def solve(self, P):
        """P：姿勢の指定（辞書）。返り値：{骨: (局所の回転, 局所の位置 or None)}"""
        D, pos = {}, {}
        get = P.get

        def inherit(n, extra=None):
            p = self.par[n]
            Dp = D.get(p, Quaternion()) if p else Quaternion()
            pos[n] = (pos[p] + Dp @ (self.h[n] - self.h[p])) if p else self.h[n].copy()
            D[n] = Dp @ extra if extra is not None else Dp.copy()

        legs = {L: get(f'leg.{L}') for L in ('L', 'R')}
        arms = {L: get(f'arm.{L}') for L in ('L', 'R')}
        for n in self.order:
            p = self.par[n]
            if n == 'hips':
                hp = get('hips', {})
                D[n] = E(hp.get('r'))
                pos[n] = self.h[n] + Vector(hp.get('p', (0, 0, 0)))
                continue
            side = n[-1] if n[-2:] in ('.L', '.R') else None
            base = n[:-2] if side else n
            if base in ('thigh', 'shin') and legs.get(side):
                if base == 'thigh':
                    self._leg(side, legs[side], D, pos)
                continue
            if base in ('foot', 'toe') and legs.get(side):
                lg = legs[side]
                if base == 'foot':
                    pos[n] = pos[self.par[n]] + D[self.par[n]] @ (self.h[n] - self.h[self.par[n]])
                    D[n] = E(lg.get('foot'))
                else:
                    inherit(n, E((lg.get('toe', 0), 0, 0)))
                continue
            if base in ('upper_arm', 'forearm', 'hand') and arms.get(side):
                if base == 'upper_arm':
                    self._arm(side, arms[side], D, pos, P)
                continue
            if n.startswith(FINGERS + ('thumb',)) and side:
                inherit(n, self._finger(n, side, P))
                continue
            r = get(n)
            if isinstance(r, dict):
                r = r.get('r')
            inherit(n, E(r) if r is not None else None)
            if n == 'head' and get('head_abs') is not None:    # 頭は世界に対して向きを決める（歩いても視線が揺れない）
                D[n] = E(get('head_abs'))
            elif get(n + '_abs') is not None:                    # 吊るした物（手提げ灯など）は世界に対して向きを決める
                D[n] = E(get(n + '_abs'))
        return self._local(D, pos)

    def _local(self, D, pos):
        out = {}
        for n in self.order:
            p = self.par[n]
            Dp = D[p] if p else Quaternion()
            L = self.rq[n].inverted() @ Dp.inverted() @ D[n] @ self.rq[n]
            loc = None
            if n == 'hips':
                loc = self.rq[n].inverted() @ (pos[n] - self.h[n])
            out[n] = (L, loc)
        return out

    # ------------------------------------------------------------
    def _two_bone(self, a, b, c, root, target, pole):
        """a→b→c の二本の骨。root（a の位置）から target へ。肘・膝は pole の側へ曲げる"""
        l1 = (self.h[b] - self.h[a]).length
        l2 = (self.h[c] - self.h[b]).length
        d = target - root
        dist = min(max(d.length, abs(l1 - l2) + 1e-4), (l1 + l2) * .9995)
        dn = d.normalized()
        cosA = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
        sinA = math.sqrt(max(0, 1 - cosA * cosA))
        pp = pole - dn * pole.dot(dn)
        if pp.length < 1e-6:
            pp = Vector((0, 0, 1)) - dn * dn.z
        pp.normalize()
        mid = root + dn * l1 * cosA + pp * l1 * sinA
        end = root + dn * dist
        return mid, end

    def _orient(self, n, y_new, ref_new, ref_rest):
        """骨 n の休みの向き（y と ref_rest）を、新しい向き（y_new と ref_new）へ回す回転"""
        y0 = (self.t[n] - self.h[n]).normalized()
        return basis(y_new, ref_new) @ basis(y0, ref_rest).inverted()

    def _leg(self, L, lg, D, pos):
        th, sh, ft = f'thigh.{L}', f'shin.{L}', f'foot.{L}'
        Dh = D['hips']
        pos[th] = pos['hips'] + Dh @ (self.h[th] - self.h['hips'])
        kd = lg.get('knee')
        # 膝は、腰の正面と足先の向きの間を向く（腰だけひねったとき、膝が内へ折れないように）
        knee_dir = Vector(kd) if kd is not None else (Dh @ FWD) * .4 + (E(lg.get('foot')) @ FWD) * .6
        mid, end = self._two_bone(th, sh, ft, pos[th], Vector(lg['ankle']), knee_dir)
        D[th] = self._orient(th, mid - pos[th], knee_dir, FWD)
        pos[sh] = mid
        D[sh] = self._orient(sh, end - mid, knee_dir, FWD)

    def _arm(self, L, am, D, pos, P):
        sh, ua, fa, hd = f'shoulder.{L}', f'upper_arm.{L}', f'forearm.{L}', f'hand.{L}'
        H = self.hand[L]
        # 手の向き：握りの「刃の向き」と「手のひらの向き」を合わせる
        fwd, n = Vector(am['fwd']).normalized(), Vector(am['up']).normalized()
        Dhand = basis(fwd, n) @ basis(H['fwd'], H['n']).inverted()
        wrist = Vector(am['grip']) - Dhand @ (H['grip'] - self.h[hd])
        # 鎖骨：手が高いほど肩をすくめる（腕を上げると肩も上がる、人の体のしくみ）
        Dc = D['chest']
        p_sh = pos['chest'] + Dc @ (self.h[sh] - self.h['chest'])
        p_ua_rest = p_sh + Dc @ (self.h[ua] - self.h[sh])
        if P.get(sh) is None:
            lift = max(0.0, (wrist.z - p_ua_rest.z + .15)) * 55     # 度
            fwdk = max(0.0, -(Dc.inverted() @ (wrist - p_ua_rest)).y) * 25
            s = 1 if L == 'L' else -1
            Ecl = E((-fwdk * .3, -s * min(lift, 22), s * min(fwdk, 14)))
        else:
            Ecl = E(P.get(sh))
        pos[sh] = p_sh
        D[sh] = Dc @ Ecl
        pos[ua] = p_sh + D[sh] @ (self.h[ua] - self.h[sh])
        s = 1 if L == 'L' else -1
        pole = Vector(am.get('elbow', (s * .35, .6, -.5)))
        pole = Dc @ pole if am.get('elbow_local', True) else pole
        mid, end = self._two_bone(ua, fa, hd, pos[ua], wrist, pole)
        rest_pole = Vector((s * .35, .6, -.5))
        D[ua] = self._orient(ua, mid - pos[ua], pole, rest_pole)
        pos[fa] = mid
        Dfa = self._orient(fa, end - mid, pole, rest_pole)
        # 前腕のひねりを、手のひねりの半分だけ受け持つ（手首だけがねじれて見えないように）
        y0 = (self.t[fa] - self.h[fa]).normalized()
        res = (Dfa.inverted() @ Dhand)
        tw = twist_about(res, y0)
        Dfa = Dfa @ Quaternion(y0, tw * .55)
        D[fa] = Dfa
        pos[hd] = end
        D[hd] = Dhand

    def _finger(self, n, L, P):
        f = n.split('.')[0]
        k = int(n.split('.')[1])
        c = P.get(f'fist.{L}', .25)
        if isinstance(c, dict):
            c = c.get(f, c.get('all', .25))
        if f == 'thumb':
            ang = (14, 20, 26, 36)[k - 1] * c
        else:
            spread = {'index': -1, 'middle': 0, 'ring': 1, 'pinky': 2}[f]
            ang = (82 + spread * 3, 96, 58)[k - 1] * c + (4 * spread if k == 1 else 0) * (1 - c)
        return Quaternion(self.curl_axis[n], math.radians(ang))


def write(arm, solver, frames, name, fps=30):
    """frames=[(秒, 姿勢)] を一つの動き（Action）にする。四元数の符号をそろえる（補間で裏返らないように）"""
    import bpy
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    prev = {}
    for t, P in frames:
        f = t * fps
        sol = solver.solve(P)
        for n, (q, loc) in sol.items():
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
