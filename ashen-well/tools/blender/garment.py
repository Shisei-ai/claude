"""服を作る道具：体の面を「どの骨に近いか・骨のどのあたりか」で選び、ふくらませて服にする"""
import bpy, bmesh, math, random
import numpy as np
from mathutils import Vector, kdtree


def skeleton(J):
    """関節の位置から、体を分ける骨の線分を作る。名前 -> (始点, 終点)"""
    up = J['head'] + Vector((0, 0, .17))
    S = {'pelvis': (J['pelvis'] - Vector((0, 0, .06)), J['spine-3']), 'spine': (J['spine-3'], J['spine-1']),
         'chest': (J['spine-1'], J['neck']), 'neck': (J['neck'], J['head']), 'head': (J['head'], up)}
    for s, L in (('l', 'L'), ('r', 'R')):
        S['clav.' + L] = (J['neck'] * .5 + J['spine-1'] * .5, J[s + '-shoulder'])
        S['uarm.' + L] = (J[s + '-shoulder'], J[s + '-elbow'])
        S['farm.' + L] = (J[s + '-elbow'], J[s + '-hand'])
        S['hand.' + L] = (J[s + '-hand'], J[s + '-finger-3-1'] * .3 + J[s + '-finger-3-4'] * .7)
        S['thigh.' + L] = (J[s + '-upper-leg'], J[s + '-knee'])
        S['shin.' + L] = (J[s + '-knee'], J[s + '-ankle'])
        S['foot.' + L] = (J[s + '-ankle'], J[s + '-foot-2'] * .5 + J[s + '-toe-3-3'] * .5)
    return S


def classify(S, p):
    """点 p に一番近い骨と、その骨の上の位置 t（0〜1）"""
    best, bt, bd = None, 0, 1e9
    for k, (a, b) in S.items():
        ab = b - a
        t = max(0, min(1, (p - a).dot(ab) / ab.length_squared))
        d = (a + ab * t - p).length
        if d < bd:
            best, bt, bd = k, t, d
    return best, bt


def region(S, rules):
    """rules: {骨名: (t の下限, t の上限)}。骨名の末尾 .* は左右両方"""
    R = {}
    for k, v in rules.items():
        if k.endswith('.*'):
            R[k[:-1] + 'L'] = v
            R[k[:-1] + 'R'] = v
        else:
            R[k] = v
    def ok(p):
        k, t = classify(S, p)
        return k in R and R[k][0] <= t <= R[k][1]
    return ok


def smooth(ob, iters=6, fac=.5):
    m = ob.modifiers.new('sm', 'SMOOTH')
    m.iterations, m.factor = iters, fac
    apply_mods(ob)


def inflate(ob, d):
    """面の向きへ d だけふくらませる（頂点の法線方向）"""
    me = ob.data
    me.update()
    for v in me.vertices:
        v.co += v.normal * d
    me.update()


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)


def decimate(ob, ratio):
    m = ob.modifiers.new('dc', 'DECIMATE')
    m.ratio = ratio
    m.use_collapse_triangulate = False
    apply_mods(ob)


def solidify(ob, t, off=-1):
    m = ob.modifiers.new('so', 'SOLIDIFY')
    m.thickness, m.offset = t, off
    m.use_even_offset = False
    m.use_quality_normals = True
    apply_mods(ob)


def subdiv(ob, lv=1):
    m = ob.modifiers.new('sd', 'SUBSURF')
    m.levels = m.render_levels = lv
    apply_mods(ob)


def mat(name, col, rough=.85):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = col
    b.inputs['Roughness'].default_value = rough
    return m


def setmat(ob, m, smooth_shade=True):
    ob.data.materials.clear()
    ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.use_smooth = smooth_shade


def boundary_loops(ob):
    """開いた縁（裾・袖口など）の頂点の番号"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    out = {v.index for e in bm.edges if e.is_boundary for v in e.verts}
    bm.free()
    return out


def push_from(ob, inner, gap=.006, iters=3):
    """内側の物（inner）を突き抜けないよう、近い面より外へ押し出す"""
    for _ in range(iters):
        dg = bpy.context.evaluated_depsgraph_get()
        ie = inner.evaluated_get(dg)
        mw = inner.matrix_world
        inv = mw.inverted()
        for v in ob.data.vertices:
            ok, loc, nor, idx = ie.closest_point_on_mesh(inv @ v.co)
            if not ok:
                continue
            d = (v.co - loc).dot(nor)
            if d < gap:
                v.co += nor * (gap - d)
    ob.data.update()


def inflate_fn(ob, f):
    """場所によって厚みを変えてふくらませる。f(位置) -> 厚み"""
    me = ob.data
    me.update()
    for v in me.vertices:
        v.co += v.normal * f(v.co)
    me.update()


def inflate_steps(ob, f, steps=5, sm=2, fac=.5):
    """少しずつふくらませ、そのたびにならす。くぼんだ所（胸の下・脇）で面が重なってしわくちゃになるのを防ぐ"""
    for _ in range(steps):
        inflate_fn(ob, lambda p: f(p) / steps)
        smooth(ob, sm, fac)


def delete_faces(ob, pred):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    dead = [f for f in bm.faces if pred(f.calc_center_median())]
    bmesh.ops.delete(bm, geom=dead, context='FACES')
    bm.to_mesh(ob.data)
    bm.free()


def delete_faces_n(ob, pred):
    """面の中心と向き（法線）で選んで消す"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    dead = [f for f in bm.faces if pred(f.calc_center_median(), f.normal)]
    bmesh.ops.delete(bm, geom=dead, context='FACES')
    bm.to_mesh(ob.data)
    bm.free()


def noise_push(ob, amp, scale, seed=1, along_normal=True):
    """布のゆるみ：ゆっくり変わるさざ波で面を少し出し入れする"""
    from mathutils import noise
    me = ob.data
    me.update()
    off = Vector((seed * 7.1, seed * 3.3, seed * 5.7))
    for v in me.vertices:
        n = noise.noise(v.co * scale + off)
        v.co += (v.normal if along_normal else Vector((0, 0, 1))) * n * amp
    me.update()


def join(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = name
    return objs[0]


def tube(name, pts, radii, seg=8, cap=True):
    """点の列に沿った管（革帯・紐など）"""
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = d.orthogonal().normalized()
        b = d.cross(a)
        r = radii[i] if hasattr(radii, '__len__') else radii
        ring = []
        for k in range(seg):
            t = k / seg * math.tau
            rx, ry = (r if not hasattr(r, '__len__') else r[0]), (r if not hasattr(r, '__len__') else r[1])
            ring.append(bm.verts.new(p + a * math.cos(t) * rx + b * math.sin(t) * ry))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(seg):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
    if cap:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def hood_mantle(name, J, inner, ztop, zb, NZ=40, NA=60, open_top=None, open_bot=None, open_half=50, mantle_gap=26, seed=7,
                off_head=.028, off_back=.03, off_low=.012, brim=0.0, brim_droop=0.0, cap=True, center=None, drape=.99,
                tatter=0.0, tatter_zone=.1, slits=0, holes=0, ridge=0.0, ridge_w=.1, ridge_from=None, peak=0.0, brim_pow=.8, folds=0.0, brim_fall=.05, brim_side=.7,
                hug=1.0, bridge=0):
    """頭巾と肩掛けを一枚の布で作る。上から下へ輪を重ね、各角度で内側の物（頭・服）に当たるまでの距離＋ゆとりに置く。
    下へ行くほど狭くならない（布は顎の下へ回り込まず、まっすぐ落ちる）。
    顔の開きと胸元の合わせ目は、輪の角度の範囲そのものを開けて作る（縁がなめらかになる）。
    brim：顔の開きのまわりを前へせり出させる長さ（目深な頭巾。顔が奥の陰に沈む）。brim_droop：額の上の縁を下へ垂らす長さ。
    tatter：裾をぼろぼろに裂く（列ごとに長さの違う布の帯になり、slits 本の裂け目で分かれる）。holes：肩掛けの虫食い穴の数
    ridge：頭頂の縫い目を稜線として持ち上げる高さ（二枚の布を真ん中で縫い合わせた頭巾。正面から見ると尖った弓形）。
    ridge_w：持ち上げが効く横幅。ridge_from：稜線が始まる高さ。peak：頭頂の後ろを尖らせて後ろへ引く長さ。
    brim_pow：縁のせり出しを正面に集める度合い（小さいほど開きのまわりで均一。大きいと嘴のように尖る）。
    folds：首から下（肩掛け）の縦のひだの深さ。下ほど深い。brim_fall：縁のせり出しが上へ消えていく長さ（短いと額に段ができる）
    hug：肩より下の輪が、上の輪より狭くなってよい割合（1 だと筒のまま落ち、背中や腕から浮く。1 より小さいと体に沿って垂れる）
    bridge：くぼみ（腕と胸のあいだなど）に布が落ち込まないよう、まわりの高い所から張り渡す回数"""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(o, dg) for o in inner]
    hc = center if center is not None else (J['head'] + J['head-2']) / 2
    tc = Vector((0, J['spine-1'].y + .02, 0))
    rnd = random.Random(seed)
    zs = [ztop - (ztop - zb) * (k / (NZ - 1)) ** 1.1 for k in range(NZ)]
    Rs = ztop - hc.z + .01

    def half_at(z):
        if open_top and open_bot and open_bot < z < open_top:
            u = (z - open_bot) / (open_top - open_bot)
            return math.radians(open_half) * math.sin(math.pi * min(1, u * 1.12)) ** .55
        if open_bot and z <= open_bot:
            return math.radians(mantle_gap) * min(1, (open_bot - z) / .06) ** .7
        return 0.0

    def surf(c, a):
        d = Vector((math.sin(a), -math.cos(a), 0))
        r_in = 0
        for t in trees:
            hit = t.ray_cast(c + d * .7, -d, .7)
            if hit[0] is not None:
                r_in = max(r_in, (hit[0] - c).length)
        return r_in

    rows = []
    prev = None
    for k, z in enumerate(zs):
        u = min(1, max(0, (J['neck'].z - z) / .12))
        c = Vector((hc.x, hc.y * (1 - u) + tc.y * u, z))
        h = half_at(z)
        row = []
        for i in range(NA + 1):
            a = h + (math.tau - 2 * h) * i / NA        # 開きの片側からもう片側まで
            back = max(0, -math.cos(a))
            # 首の付け根より下は肩掛け：頭のまわりの大きなゆとりをやめ、体に沿うゆとりにする
            off = off_head + off_back * back if (u < .5 and (hug >= 1 or z > J['neck'].z)) else off_low + .01 * back
            ri = surf(c, a)
            # 頭頂より上（光線が頭に当たらない輪）は、丸い円蓋の形にする（四角い突起を作らない）
            dz = z - hc.z
            dome = math.sqrt(max(0.0, Rs * Rs - dz * dz)) * (1 + .25 * back)
            r = ri + off if ri > 0 else dome
            r = max(r, min(dome, ri + off) if ri > 0 else r)
            row.append([a, r])
        if prev:
            for i in range(NA + 1):   # 上の輪の同じ角度より狭くしない
                a = row[i][0]
                j = min(range(NA + 1), key=lambda q: abs(prev[q][0] - a))
                row[i][1] = max(row[i][1], prev[j][1] * (drape if (u < .5 and (hug >= 1 or z > J['neck'].z)) else hug))
        if u >= .5:
            for _ in range(bridge):   # 布は張る：両隣の平均より内へは落ち込まない
                rr = [r for _, r in row]
                for i in range(2, NA - 1):
                    row[i][1] = max(rr[i], (rr[i - 2] + rr[i + 2]) / 2)
        rr = [r for _, r in row]
        for i in range(1, NA):
            row[i][1] = (rr[i - 1] + 2 * rr[i] + rr[i + 1]) / 4
        rows.append((c, row))
        prev = row
    bm = bmesh.new()
    vs = []
    ph1, ph2 = rnd.uniform(0, 6.3), rnd.uniform(0, 6.3)
    fph = (rnd.uniform(0, 6.3), rnd.uniform(0, 6.3))
    for k, (c, row) in enumerate(rows):
        ring = []
        fw = 0.0
        if folds:
            fw = folds * max(0.0, min(1.0, (J['neck'].z - .03 - c.z) / .2)) ** 1.2
        for a, r in row:
            if fw:   # 肩掛けの縦のひだ：数本の大きな波に、細い波を重ねる
                r += fw * (.6 * math.sin(a * 7 + fph[0]) + .4 * math.sin(a * 13 + fph[1] + 1.3 * math.sin(a * 3)))
            p = Vector((c.x + math.sin(a) * r, c.y - math.cos(a) * r, c.z))
            if k == NZ - 1:   # 裾：ゆるい波と、小さなほつれ（紙の切り口のような鋸歯にしない）
                p.z -= .012 * (1 + math.sin(a * 5 + ph1)) + .006 * (1 + math.sin(a * 13 + ph2)) + rnd.uniform(0, .005)
            if brim and open_top and open_bot and k < NZ - 1:
                fr = max(0.0, math.cos(a)) ** brim_pow                # 正面ほど
                if c.z <= open_top:
                    zf = max(0.0, min(1.0, (c.z - open_bot) / (open_top - open_bot))) ** brim_side
                else:
                    zf = max(0.0, 1 - (c.z - open_top) / brim_fall) ** 1.5
                p.y -= brim * fr * zf
                p.z -= brim_droop * fr * zf * max(0.0, min(1.0, (c.z - (open_top - .04)) / .06))
            ring.append(bm.verts.new(p))
        vs.append(ring)
    tip = None
    if cap:
        tip = bm.verts.new(Vector((hc.x, hc.y + .02, ztop + .004)))
    if ridge or peak:
        # 縫い目の稜線：真ん中（x=0）ほど高く、横へ直線的に下がる「テント」の形を足す。丸い円蓋に折れ目ができ、尖った弓形になる
        z0 = ridge_from if ridge_from is not None else hc.z
        for v in [v for ring in vs for v in ring] + ([tip] if tip else []):
            s = max(0.0, min(1.0, (v.co.z - z0) / (ztop - z0)))
            if s <= 0:
                continue
            tent = max(0.0, 1 - abs(v.co.x - hc.x) / ridge_w)
            v.co.z += ridge * s ** 1.3 * tent
            bk = max(0.0, min(1.0, (v.co.y - hc.y) / .09))   # 後ろ側ほど
            v.co.y += peak * s ** 2.2 * tent ** 1.5 * bk
    if tatter:
        # 列ごとの垂れの長さ：となりの列と少しずつ違う（数列でひとまとまりの帯）
        ext = []
        cur = rnd.uniform(0, 1)
        for i in range(NA + 1):
            if i % rnd.choice((2, 3, 3, 4)) == 0:
                cur = rnd.uniform(0, 1) ** 1.5
            ext.append(cur)
        zt = zs[-1] + tatter_zone
        for k, ring in enumerate(vs):
            for i, v in enumerate(ring):
                w = max(0.0, (zt - rows[k][0].z) / tatter_zone)
                if w > 0:
                    v.co.z -= tatter * ext[i] * w ** 1.3
                    if k == NZ - 1:
                        v.co.z -= rnd.uniform(0, tatter * .25)
    skip = set()
    if slits:
        zt = zs[-1] + tatter_zone * 1.2
        cols = rnd.sample(range(2, NA - 2), slits)
        for i in cols:
            top = rnd.uniform(.3, 1.0)
            for k in range(NZ - 1):
                if rows[k + 1][0].z < zs[-1] + (zt - zs[-1]) * top:
                    skip.add((k, i))
    if holes:
        kz = [k for k in range(NZ - 1) if zs[-1] + tatter_zone * 1.3 < rows[k][0].z < (open_bot or zs[0]) - .06]
        for _ in range(holes):
            if not kz:
                break
            k0, i0 = rnd.choice(kz), rnd.randrange(3, NA - 4)
            for dk in range(rnd.choice((1, 2))):
                for di in range(rnd.choice((1, 2, 2))):
                    skip.add((k0 + dk, i0 + di))
    if cap:
        for i in range(NA):
            bm.faces.new((tip, vs[0][i + 1], vs[0][i]))
    for k in range(NZ - 1):
        for i in range(NA):
            if (k, i) in skip:
                continue
            bm.faces.new((vs[k][i], vs[k][i + 1], vs[k + 1][i + 1], vs[k + 1][i]))
    # 開いていない輪の継ぎ目（正面）を縫い合わせる
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.002)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def ribbon(name, target, plane_p, plane_n, width, lift=.006, n=90, zrange=None, side=None, bridge=0):
    """服の表面に沿って一周する帯（たすき掛けの革帯など）。plane の上で、外から target に向けて撃って表面を拾う"""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    trees = [BVHTree.FromObject(t, dg) for t in (target if isinstance(target, (list, tuple)) else [target])]
    a1 = plane_n.orthogonal().normalized()
    a2 = plane_n.cross(a1).normalized()
    pts, nrs = [], []
    for i in range(n):
        t = i / n * math.tau
        d = a1 * math.cos(t) + a2 * math.sin(t)
        hits = [h for h in (t.ray_cast(plane_p + d * .8, -d, .8) for t in trees) if h[0] is not None]
        if not hits:
            continue
        hit = min(hits, key=lambda h: h[3])        # 外からいちばん先に当たる面
        if zrange and not (zrange[0] < hit[0].z < zrange[1]):
            continue
        pts.append(hit[0] + hit[1] * lift)
        nrs.append(hit[1])
    if bridge:   # 開き（くぼみ）の上はまっすぐ渡す：中心からの距離を、近くの点の最大にそろえる
        rad = [(p - plane_p).length for p in pts]
        dirs = [(p - plane_p).normalized() for p in pts]
        m_ = len(pts)
        pts = [plane_p + dirs[i] * max(rad[(i + k) % m_] for k in range(-bridge, bridge + 1)) for i in range(m_)]
    bm = bmesh.new()
    L, R = [], []
    for i, (p, nr) in enumerate(zip(pts, nrs)):
        tg = (pts[(i + 1) % len(pts)] - pts[i - 1]).normalized()
        side_v = tg.cross(nr).normalized() * width / 2
        L.append(bm.verts.new(p + side_v))
        R.append(bm.verts.new(p - side_v))
    m = len(L)
    for i in range(m):
        j = (i + 1) % m
        if (pts[j] - pts[i]).length < .08:
            bm.faces.new((L[i], L[j], R[j], R[i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def ring_band(name, target, c, axis, width, R=.12, lift=.004, n=28):
    """脚や腕の一点のまわりを一周する帯（長靴の留め帯など）。c の近くから target の表面を拾う"""
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(target, dg)
    axis = axis.normalized()
    a1 = axis.orthogonal().normalized()
    a2 = axis.cross(a1).normalized()
    bm = bmesh.new()
    L, Rr = [], []
    for i in range(n):
        t = i / n * math.tau
        d = a1 * math.cos(t) + a2 * math.sin(t)
        hit = tree.ray_cast(c + d * R, -d, R)
        p = (hit[0] + d * lift) if hit[0] is not None else c + d * .05
        L.append(bm.verts.new(p + axis * width / 2))
        Rr.append(bm.verts.new(p - axis * width / 2))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((L[i], L[j], Rr[j], Rr[i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def box(name, c, ax, ay, az, sx, sy, sz):
    """向きのある小さな箱（留め金など）。ax/ay/az は箱の向き、sx/sy/sz は半分の大きさ"""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2)
    for v in bm.verts:
        x, y, z = v.co
        v.co = c + ax * x * sx + ay * y * sy + az * z * sz
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob
