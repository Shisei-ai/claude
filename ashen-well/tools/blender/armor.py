"""板金の鎧・殻・海藻を作る道具（溺れた聖騎士のために書いた。ほかの宿敵でも使える）

板金の作り方（shell）
  体のまわりに格子（行 u・列 v）を張り、各点で「外から中心へ向けて光線を撃ち、体の面に当たる距離」を測る。
  その距離をならし、へこんだ所だけを持ち上げる（板金は筋肉の凹凸を拾わず、くぼみをまたいで張る）。
  最後に「ゆとり」だけ外へ出して板にする。格子のまま作るので、縁（ふち）を丸めた巻き縁や、重ね板（ラメ）が作りやすい。
座標は Blender：Z が上、正面が -Y、+X が体の左。"""
import math, random
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree
import garment as G


def link(name, me):
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def trees_of(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    return [BVHTree.FromObject(o, dg) for o in objs]


def frame(axis):
    """axis に直角な二つの向き（u：なるべく前 -Y、v：u と axis に直角）"""
    a = axis.normalized()
    ref = Vector((0, -1, 0)) if abs(a.y) < .9 else Vector((0, 0, 1))
    u = (ref - a * ref.dot(a)).normalized()
    v = a.cross(u).normalized()
    return u, v


def cast(trees, c, d, far=.9):
    """c から d の向きに、いちばん外の面までの距離（外から中心へ撃って測る）。当たらなければ None"""
    best = None
    for t in trees:
        h = t.ray_cast(c + d * far, -d, far)
        if h[0] is not None:
            r = far - h[3]
            if best is None or r > best:
                best = r
    return best


def _smooth_grid(R, wrap, n=1, k=.5):
    for _ in range(n):
        P = np.pad(R, ((1, 1), (0, 0)), mode='edge')
        if wrap:
            P = np.concatenate([P[:, -1:], P, P[:, :1]], 1)
        else:
            P = np.pad(P, ((0, 0), (1, 1)), mode='edge')
        avg = (P[:-2, 1:-1] + P[2:, 1:-1] + P[1:-1, :-2] + P[1:-1, 2:]) / 4
        R = R + (avg - R) * k
    return R


def radii(trees, rayf, U, V, wrap=False, fill=None, convex=6, smooth=2, far=.9):
    """格子の各点で体までの距離を測り、ならして、へこみを埋める"""
    R = np.full((len(U), len(V)), np.nan)
    for i, u in enumerate(U):
        for j, v in enumerate(V):
            c, d = rayf(u, v)
            r = cast(trees, c, d, far)
            if r is not None:
                R[i, j] = r
    if np.isnan(R).all():
        R[:] = fill or .1
    # 当たらなかった所は、近い行・列の値で埋める
    for _ in range(200):
        m = np.isnan(R)
        if not m.any():
            break
        P = np.pad(R, 1, mode='edge')
        nb = np.stack([P[:-2, 1:-1], P[2:, 1:-1], P[1:-1, :-2], P[1:-1, 2:]])
        cnt = (~np.isnan(nb)).sum(0)
        s = np.nansum(nb, 0)
        R[m & (cnt > 0)] = (s / np.maximum(cnt, 1))[m & (cnt > 0)]
    if fill is not None:
        R[np.isnan(R)] = fill
    for _ in range(convex):           # へこみだけを持ち上げる（板金は、くぼみをまたいで張る）
        R = np.maximum(R, _smooth_grid(R, wrap, 2, .6))
    return _smooth_grid(R, wrap, smooth, .5)


def grid_mesh(name, PTS, wrap=False, keep=None, uv=True):
    """点の格子（行×列）から面を張る。keep(i, j) が偽の四角は張らない"""
    nU, nV = len(PTS), len(PTS[0])
    bm = bmesh.new()
    vs = [[bm.verts.new(PTS[i][j]) for j in range(nV)] for i in range(nU)]
    uvl = bm.loops.layers.uv.new('UVMap') if uv else None
    nj = nV if wrap else nV - 1
    for i in range(nU - 1):
        for j in range(nj):
            j2 = (j + 1) % nV
            if keep and not keep(i, j):
                continue
            f = bm.faces.new((vs[i][j], vs[i][j2], vs[i + 1][j2], vs[i + 1][j]))
            if uv:
                for lo, (a, b) in zip(f.loops, ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))):
                    lo[uvl].uv = (b / nV, a / nU)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(name, me)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def shell(name, trees, rayf, U, V, off, wrap=False, extra=None, keep=None, convex=6, smooth=2, fill=None, far=.9, R=None):
    """板金一枚。rayf(u, v) -> (中心, 外向き)。extra(u, v) で場所ごとにふくらみを足す。返り値：(物, 点の格子, 距離)"""
    if R is None:
        R = radii(trees, rayf, U, V, wrap, fill, convex, smooth, far)
    PTS = []
    for i, u in enumerate(U):
        row = []
        for j, v in enumerate(V):
            c, d = rayf(u, v)
            row.append(c + d * (R[i, j] + off + (extra(u, v) if extra else 0)))
        PTS.append(row)
    o = grid_mesh(name, PTS, wrap, keep)
    if keep is not None:
        relax_boundary(o, 10, .5, 0)      # 格子を切り抜いた縁の段々をならす（板金の縁はなめらか）
    return o, PTS, R


def rim(name, pts, r=.006, seg=6, closed=False):
    """巻き縁：板の縁に沿った細い管（板金の縁は外へ丸めてある）"""
    pts = list(pts)
    if closed:
        pts = pts + pts[:1]
    return G.tube(name, pts, r, seg=seg, cap=not closed)


def boundary_chains(ob):
    """開いた縁を、つながった点の列にして返す（輪になっていれば最初の点を最後に足さない）"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    nb = {}
    for e in bm.edges:
        if e.is_boundary:
            a, b = e.verts
            nb.setdefault(a.index, []).append(b.index)
            nb.setdefault(b.index, []).append(a.index)
    co = {i: bm.verts[i].co.copy() for i in nb}
    bm.free()
    seen, out = set(), []
    for s in nb:
        if s in seen:
            continue
        chain, prev, cur = [s], None, s
        seen.add(s)
        while True:
            nxt = [n for n in nb[cur] if n != prev and n not in seen]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            chain.append(cur)
            seen.add(cur)
        out.append([co[i] for i in chain])
    return out


RIMPTS = []      # 巻き縁の通り道（質感で、縁の金の縁取り・擦れを描くのに使う）


def rims_of(name, ob, r=.006, min_len=6, smooth_it=2):
    parts = []
    for ch in boundary_chains(ob):
        if len(ch) < min_len:
            continue
        closed = (ch[0] - ch[-1]).length < 3 * (ch[0] - ch[1]).length
        for _ in range(smooth_it):     # 段々の縁をならす
            ch = [ch[0]] + [(ch[k - 1] + ch[k] * 2 + ch[k + 1]) / 4 for k in range(1, len(ch) - 1)] + [ch[-1]]
        parts.append(rim(name, ch, r, closed=closed))
        for a, b in zip(ch[:-1], ch[1:]):
            n = max(1, int((b - a).length / .004))
            RIMPTS.extend(tuple(a.lerp(b, i / n)) for i in range(n))
    return G.join(parts, name) if parts else None


def thicken(ob, t=.007):
    G.solidify(ob, t, off=-1)
    for p in ob.data.polygons:
        p.use_smooth = True


# ---------------------------------------------------------------- 殻・海藻・珊瑚
def barnacle(name, p, n, r, h, seed=0):
    """富士壺：火山のような低い円錐。口は落ちくぼみ、殻の板の筋が六つ"""
    rnd = random.Random(seed)
    u = n.orthogonal().normalized()
    v = n.cross(u)
    prof = [(1.0, 0), (.9, .45), (.6, .92), (.46, 1.0), (.3, .75), (0, .55)]
    S = 8
    tw = rnd.uniform(0, 6.3)
    bm = bmesh.new()
    rings = []
    for k, (rr, hh) in enumerate(prof):
        ring = []
        for s in range(S):
            a = s / S * math.tau
            bump = 1 + (.1 * math.cos(4 * a + tw) if k < 3 else 0) + rnd.uniform(-.05, .05)
            q = p + (u * math.cos(a) + v * math.sin(a)) * r * rr * bump + n * (h * hh - r * .25)
            ring.append(bm.verts.new(q))
            if rr == 0:
                break
        rings.append(ring)
    for k in range(len(rings) - 1):
        A, Bs = rings[k], rings[k + 1]
        for s in range(S):
            if len(Bs) == 1:
                bm.faces.new((A[s], A[(s + 1) % S], Bs[0]))
            else:
                bm.faces.new((A[s], A[(s + 1) % S], Bs[(s + 1) % S], Bs[s]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


def sample_surface(ob, n, ok, seed=0, min_d=.02):
    """物の面の上に、点を n 個ほど散らす（面積に比例）。ok(位置, 向き) で場所を選ぶ。返り値 [(位置, 向き)]"""
    rnd = random.Random(seed)
    me = ob.data
    me.calc_loop_triangles()
    tris = []
    for t in me.loop_triangles:
        a, b, c = (me.vertices[i].co for i in t.vertices)
        cen = (a + b + c) / 3
        if ok(cen, t.normal):
            tris.append((t.area, a, b, c, t.normal.copy()))
    if not tris:
        return []
    W = np.cumsum([t[0] for t in tris])
    out = []
    tries = 0
    while len(out) < n and tries < n * 40:
        tries += 1
        k = int(np.searchsorted(W, rnd.uniform(0, W[-1])))
        _, a, b, c, nr = tris[min(k, len(tris) - 1)]
        r1, r2 = rnd.random(), rnd.random()
        if r1 + r2 > 1:
            r1, r2 = 1 - r1, 1 - r2
        q = a + (b - a) * r1 + (c - a) * r2
        if all((q - o[0]).length > min_d for o in out):
            out.append((q, nr))
    return out


def kelp(name, root, length, width, trees=None, seed=0, sway=.04, lift=.006, seg=None, curl=1.0):
    """海藻（昆布のような帯）：根元から重さで垂れ、縁は波打つ。体や鎧に当たる所は外へ押し出す"""
    rnd = random.Random(seed)
    seg = seg or max(5, int(length / .03))
    ph = rnd.uniform(0, 6.3)
    pts = [root.copy()]
    for k in range(1, seg + 1):
        t = k / seg
        q = pts[-1] + Vector((sway * math.sin(t * 5 * curl + ph) * .25, sway * math.cos(t * 4 * curl + ph * .7) * .25, -length / seg))
        if trees:
            for tr in trees:
                loc, nr, _, d = tr.find_nearest(q, lift + .03)
                if loc is not None and (q - loc).dot(nr) < lift:
                    q = loc + nr * lift
        pts.append(q)
    bm = bmesh.new()
    Ls, Rs = [], []
    for k, p in enumerate(pts):
        t = k / seg
        tg = (pts[min(k + 1, seg)] - pts[max(k - 1, 0)]).normalized()
        side = tg.cross(Vector((0, 0, 1)) if abs(tg.z) < .95 else Vector((1, 0, 0)))
        side = side.normalized() if side.length > 1e-6 else Vector((1, 0, 0))
        rot = math.sin(t * 7 + ph) * .9          # 帯のねじれ
        side = Matrix.Rotation(rot, 3, tg) @ side
        nrm = tg.cross(side).normalized()
        w = width * (.35 + .65 * math.sin(math.pi * min(1, t * 1.15 + .08))) * (1 - .55 * t)
        wav = .006 * math.sin(k * 2.3 + ph)
        Ls.append(bm.verts.new(p + side * w / 2 + nrm * wav))
        Rs.append(bm.verts.new(p - side * w / 2 - nrm * wav))
    for k in range(seg):
        bm.faces.new((Ls[k], Ls[k + 1], Rs[k + 1], Rs[k]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(name, me)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def coral(name, root, d0, length, r0, depth=3, seed=0, spread=.55, up=.5, jit=.18):
    """枝分かれする珊瑚（角のような枝）。返り値：管のリスト"""
    rnd = random.Random(seed)
    out = []

    def grow(p, d, L, r, lv):
        pts, rr = [p], [r]
        n = max(4, int(L / .025))
        for k in range(1, n + 1):
            d = (d + Vector((rnd.uniform(-1, 1), rnd.uniform(-.2, 1), rnd.uniform(-.3, 1) * up)) * jit).normalized()
            pts.append(pts[-1] + d * L / n)
            rr.append((r * (1 - .7 * k / n) + .0012) * (1 + .22 * max(0, math.sin(k * 2.1 + seed))))
        out.append(G.tube(name, pts, rr, seg=6))
        if lv > 0:
            for _ in range(rnd.choice((1, 2, 2))):
                k = rnd.randint(n // 3, n - 1)
                nd = (d + Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 1))) * spread).normalized()
                grow(pts[k], nd, L * rnd.uniform(.45, .7), rr[k] * .85, lv - 1)

    grow(root, d0.normalized(), length, r0, depth)
    return out


def blob(name, c, rx, ry, rz, seg=(12, 8), wob=0.0, seed=0):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg[0], v_segments=seg[1], radius=1)
    off = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
    for v in bm.verts:
        k = 1 + wob * noise.noise(v.co * 2.2 + off)
        v.co = c + Vector((v.co.x * rx, v.co.y * ry, v.co.z * rz)) * k
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(name, me)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def orient(ob, M):
    ob.data.transform(M)
    return ob


def basis_from(n, hint=Vector((0, 0, 1))):
    """n を Z に、hint をなるべく Y にした回転"""
    z = n.normalized()
    y = (hint - z * hint.dot(z))
    if y.length < 1e-5:
        y = z.orthogonal()
    y.normalize()
    x = y.cross(z)
    return Matrix((x, y, z)).transposed().to_4x4()


def relax_boundary(ob, iters=6, fac=.5, jag=.004, seed=0):
    """面を消してできた階段状の縁を、縁に沿ってならす。そのあと少しだけ乱す"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bv_ = [v for v in bm.verts if v.is_boundary]
    nb = {v: [e.other_vert(v) for e in v.link_edges if e.is_boundary] for v in bv_}
    for _ in range(iters):
        new = {v: v.co.lerp(sum((u.co for u in nb[v]), Vector()) / len(nb[v]), fac) for v in bv_ if len(nb[v]) == 2}
        for v, c in new.items():
            v.co = c
    off = Vector((seed * 1.3, seed * 2.1, seed * .7))
    if jag:
        for v in bv_:
            q = v.co * 90 + off
            v.co += Vector((noise.noise(q), noise.noise(q + Vector((5, 1, 3)))  , noise.noise(q + Vector((2, 7, 1))))) * jag
    bm.to_mesh(ob.data)
    bm.free()


def tatter_keep(U, V, hem, slits, holes=(), seed=0):
    """布の裾の裂け方：裾の高さ hem[j]（列ごと）、縦の裂け目 slits=[(列, 裂け目の上端の行)]、穴 holes=[(行, 列, 半径)]。
    返り値は grid_mesh の keep(i, j)"""
    sl = {}
    for j, top in slits:
        sl[j] = min(sl.get(j, 1e9), top)

    def keep(i, j):
        if i + 1 > hem[j] or i + 1 > hem[min(j + 1, len(hem) - 1)]:
            return False
        if j in sl and i >= sl[j]:
            return False
        for (hi, hj, r) in holes:
            if (i - hi) ** 2 / (r * 1.6) ** 2 + (j - hj) ** 2 / r ** 2 < 1:
                return False
        return True
    return keep
