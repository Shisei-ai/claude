"""質感づくり。
1. 服ごとに UV を開き（展開）、一枚の絵（アトラス）にまとめて並べる。顔と目は大きめに取る
2. Cycles で「その画素が体のどこか（位置）」「どちらを向くか（法線）」「何の素材か」「陰（AO）」を焼く
3. numpy で、位置と素材から布目・刺し子・革の肌理・縫い目・肌・眉・汚れを一画素ずつ描く
4. 色の絵・法線の絵・粗さの絵を書き出し、一つの素材にして glTF に埋め込む
立体の位置から模様を描くので、UV の継ぎ目で模様が途切れにくい"""
import bpy, bmesh, math, os
import numpy as np

UV = 'UVMap'


# ---------------------------------------------------------------- UV
def _sel_only(ob):
    if bpy.context.object and bpy.context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def unwrap(ob, how='smart', angle=66):
    """UV を開く。how='keep' は元の UV（MakeHuman の顔など）を使う"""
    me = ob.data
    if how == 'keep' and me.uv_layers:
        return
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name=UV)
    _sel_only(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    if how == 'smart':
        bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=0, area_weight=0, scale_to_bounds=False)
    else:   # 一枚布（外套・頭巾）：継ぎ目なしで平らに開く
        bpy.ops.uv.unwrap(method=how, margin=0)
    bpy.ops.object.mode_set(mode='OBJECT')


def absorb_slivers(ob, frac=.004):
    """小さな UV の島（布の厚みの縁の細い帯など）を、となりの大きな島に吸収させる。
    同じ頂点の、大きな島の側の UV をそのまま使う（縁の色をそのまま引き延ばす）。島が減り、絵の場所の無駄がなくなる"""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    uv = bm.loops.layers.uv.active
    bm.faces.ensure_lookup_table()
    par = list(range(len(bm.faces)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for e in bm.edges:
        fs = list(e.link_faces)
        for a in range(len(fs)):
            for b in range(a + 1, len(fs)):
                ua = {l.vert.index: l[uv].uv for l in fs[a].loops if l.vert in e.verts}
                ub = {l.vert.index: l[uv].uv for l in fs[b].loops if l.vert in e.verts}
                if all((ua[k] - ub[k]).length < 1e-6 for k in ua):
                    par[find(fs[a].index)] = find(fs[b].index)
    area = {}
    for f in bm.faces:
        r = find(f.index)
        area[r] = area.get(r, 0) + f.calc_area()
    tot = sum(area.values()) or 1
    small = {r for r, a in area.items() if a < frac * tot}
    n = 0
    for f in bm.faces:
        if find(f.index) not in small:
            continue
        # 一つの島だけから写す（二つの島にまたがって伸びた面ができると、焼くときに他の島を塗りつぶすため）
        cand = {}
        for l in f.loops:
            for l2 in l.vert.link_loops:
                r2 = find(l2.face.index)
                if r2 not in small:
                    cand.setdefault(r2, {})[l.index] = l2[uv].uv.copy()
        if not cand:
            continue
        best = max(cand, key=lambda r: len(cand[r]))
        got = cand[best]
        first = next(iter(got.values()))
        for l in f.loops:
            l[uv].uv = got.get(l.index, first)
        n += 1
    bm.to_mesh(ob.data)
    bm.free()
    return len(small), n


def uv_area(ob):
    me = ob.data
    n = len(me.loops)
    uv = np.empty(n * 2, np.float32)
    me.uv_layers[UV].data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2)
    a = 0.0
    for p in me.polygons:
        q = uv[p.loop_start:p.loop_start + p.loop_total]
        a += .5 * abs(np.dot(q[:, 0], np.roll(q[:, 1], -1)) - np.dot(q[:, 1], np.roll(q[:, 0], -1)))
    return a


def set_density(ob, k=1.0):
    """UV の広さを、立体の広さ×k² に揃える（どの服も同じ細かさで描ける。k を大きくすると細かく描ける）"""
    me = ob.data
    a3 = sum(p.area for p in me.polygons)
    s = k * math.sqrt(a3 / max(uv_area(ob), 1e-12))
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[UV].data.foreach_get('uv', uv)
    me.uv_layers[UV].data.foreach_set('uv', uv * s)


def offset_uv(ob, du, dv=0.0):
    me = ob.data
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[UV].data.foreach_get('uv', uv)
    uv = uv.reshape(-1, 2) + (du, dv)
    me.uv_layers[UV].data.foreach_set('uv', uv.ravel())


def chain_uv(ob, per=44, seg=4, su=.06, sv=.02):
    """鎖の輪（G.tube で作った輪を並べたもの）に、どの輪も同じ UV を与える。pack(merge=True) で一つの島になる"""
    me = ob.data
    if UV not in me.uv_layers:
        me.uv_layers.new(name=UV)
    uv = np.empty((len(me.loops), 2), np.float32)
    for lo in me.loops:
        r = lo.vertex_index % per
        uv[lo.index] = ((r // seg) / (per // seg - 1) * su, (r % seg) / seg * sv)
    me.uv_layers[UV].data.foreach_set('uv', uv.ravel())


def join(objs, name):
    """一つの物にまとめる（素材の枠は残る＝何の素材かを焼くのに使う）"""
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = name
    return ob


def pack(ob, margin=.004, merge=False):
    """merge：重なった島を一つにまとめる（鎖の輪のように、同じ形の小さな物が千個あるとき、全部に同じ絵の場所を使わせる）"""
    _sel_only(ob)
    ts = bpy.context.scene.tool_settings
    ts.use_uv_select_sync = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=margin, merge_overlap=merge,
                            shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')


# ---------------------------------------------------------------- 焼き
def _img(name, size, float_=True):
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    im = bpy.data.images.new(name, size, size, alpha=True, float_buffer=float_)
    im.colorspace_settings.name = 'Non-Color'
    im.pixels.foreach_set(np.zeros(size * size * 4, np.float32))
    return im


def _bake_mats(ob, img, emit):
    """焼くための仮の素材。emit(nodes, links, 番号) が出す色を Emission に繋ぐ"""
    olds = [s.material for s in ob.material_slots]
    for i, s in enumerate(ob.material_slots):
        m = bpy.data.materials.new(f'_bk{i}')
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new('ShaderNodeOutputMaterial')
        em = nt.nodes.new('ShaderNodeEmission')
        nt.links.new(em.outputs[0], out.inputs[0])
        if emit:
            nt.links.new(emit(nt.nodes, nt.links, i), em.inputs[0])
        tx = nt.nodes.new('ShaderNodeTexImage')
        tx.image = img
        nt.nodes.active = tx
        s.material = m
    return olds


def _restore(ob, olds):
    for s, m in zip(ob.material_slots, olds):
        tmp = s.material
        s.material = m
        bpy.data.materials.remove(tmp)


def _px(img):
    n = img.size[0]
    a = np.empty(n * n * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(n, n, 4)


def bake_maps(ob, size=2048, ao_size=1024, ao_samples=48, ao_dist=.25, margin=6, rest=None):
    """位置・法線・素材番号・陰を焼いて numpy で返す。
    rest='属性名' なら、その頂点属性（布を平らに広げた時の位置など）も焼いて R['Q'] に入れる"""
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.render.bake.margin = margin
    sc.render.bake.margin_type = 'EXTEND'
    sc.render.bake.use_clear = False
    _sel_only(ob)
    R = {}

    def run(kind, name, sz, emit, samples=1, **kw):
        sc.cycles.samples = samples
        img = _img(name, sz)
        olds = _bake_mats(ob, img, emit)
        bpy.ops.object.bake(type=kind, margin=margin, use_clear=False, **kw)
        _restore(ob, olds)
        R[name] = _px(img)
        bpy.data.images.remove(img)

    def pos(nodes, links, i):
        g = nodes.new('ShaderNodeNewGeometry')
        mp = nodes.new('ShaderNodeVectorMath')
        mp.operation = 'MULTIPLY_ADD'
        mp.inputs[1].default_value = (1 / 3, 1 / 3, 1 / 3)
        mp.inputs[2].default_value = (1 / 3, 1 / 3, 1 / 3)
        links.new(g.outputs['Position'], mp.inputs[0])
        return mp.outputs[0]

    def mid(nodes, links, i):
        c = nodes.new('ShaderNodeRGB')
        c.outputs[0].default_value = ((i + .5) / 64, 0, 0, 1)
        return c.outputs[0]

    run('EMIT', 'pos', size, pos)
    if rest:
        def rpos(nodes, links, i):
            g = nodes.new('ShaderNodeAttribute')
            g.attribute_name = rest
            mp = nodes.new('ShaderNodeVectorMath')
            mp.operation = 'MULTIPLY_ADD'
            mp.inputs[1].default_value = (1 / 3, 1 / 3, 1 / 3)
            mp.inputs[2].default_value = (1 / 3, 1 / 3, 1 / 3)
            links.new(g.outputs['Vector'], mp.inputs[0])
            return mp.outputs[0]
        run('EMIT', 'rest', size, rpos)
    run('EMIT', 'mid', size, mid)
    run('NORMAL', 'nrm', size, None, normal_space='OBJECT')
    sc.world = sc.world or bpy.data.worlds.new('w')
    sc.world.light_settings.distance = ao_dist
    run('AO', 'ao', ao_size, None, samples=ao_samples)
    P = R['pos'][..., :3] * 3 - 1
    N = R['nrm'][..., :3] * 2 - 1
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-6
    cov = R['pos'][..., 3] > .5
    M = np.floor(R['mid'][..., 0] * 64).astype(np.int32)
    M[~cov] = -1
    ao = R['ao'][..., 0]
    if ao_size != size:   # 拡大（最近傍＋ぼかしで十分）
        r = size // ao_size
        ao = np.repeat(np.repeat(ao, r, 0), r, 1)
        ao = blur(ao, 2)
    out = dict(P=P, N=N, M=M, cov=cov, ao=ao, size=size)
    if rest:
        out['Q'] = R['rest'][..., :3] * 3 - 1
    return out


# ---------------------------------------------------------------- 模様の部品（numpy）
def _hash(ix, iy, iz, seed):
    h = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791) ^ (seed * 2654435761 + 1013904223)
    h &= 0xffffffff
    h = ((h ^ (h >> 16)) * 0x45d9f3b) & 0xffffffff
    h = ((h ^ (h >> 16)) * 0x45d9f3b) & 0xffffffff
    h ^= h >> 16
    return (h & 0xffffff).astype(np.float32) / 0x1000000


def vnoise(P, f, seed=0):
    """値ノイズ（0〜1）。P は (…,3) の位置[m]、f は 1m あたりの数"""
    q = P * f
    i = np.floor(q)
    t = q - i
    t = t * t * (3 - 2 * t)
    i = i.astype(np.int64)
    out = np.zeros(P.shape[:-1], np.float32)
    for dx in (0, 1):
        wx = t[..., 0] if dx else 1 - t[..., 0]
        for dy in (0, 1):
            wy = t[..., 1] if dy else 1 - t[..., 1]
            for dz in (0, 1):
                wz = t[..., 2] if dz else 1 - t[..., 2]
                out += wx * wy * wz * _hash(i[..., 0] + dx, i[..., 1] + dy, i[..., 2] + dz, seed)
    return out


def fbm(P, f, octaves=4, seed=0, gain=.5):
    s, a, tot = 0, 1, 0
    for k in range(octaves):
        s = s + a * vnoise(P, f * 2 ** k, seed + k * 17)
        tot += a
        a *= gain
    return s / tot


def blur(a, r):
    """箱ぼかしを 2 回（ほぼガウス）。r は画素"""
    for _ in range(2):
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in range(a.ndim)], mode='edge'), axis=ax)
            sl_hi = [slice(None)] * a.ndim
            sl_lo = [slice(None)] * a.ndim
            sl_hi[ax] = slice(2 * r + 1, None)
            sl_lo[ax] = slice(0, -2 * r - 1)
            a = (c[tuple(sl_hi)] - c[tuple(sl_lo)]) / (2 * r + 1)
    return a


def edge_dist(mask, n):
    """島の縁からの距離（画素、n まで）。縫い目・へりの擦れに使う"""
    d = np.full(mask.shape, float(n), np.float32)
    cur = mask.copy()
    for k in range(n):
        er = cur.copy()
        er[1:] &= cur[:-1]
        er[:-1] &= cur[1:]
        er[:, 1:] &= cur[:, :-1]
        er[:, :-1] &= cur[:, 1:]
        d[cur & ~er] = k
        cur = er
    d[~mask] = 0
    return d


def srgb(c):
    """16 進の色 → 線形の RGB"""
    c = np.array([(c >> 16) & 255, (c >> 8) & 255, c & 255], np.float32) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)


def lerp(a, b, t):
    t = np.asarray(t)[..., None] if np.ndim(t) else t
    return a + (b - a) * t


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def height_to_normal(h, texel_m, strength=1.0):
    """高さ[m]の絵 → 接空間の法線の絵（OpenGL 向き：+V が上）。Blender の画素は下の行から並ぶ"""
    gy, gx = np.gradient(h)
    gx = gx / texel_m * strength
    gy = gy / texel_m * strength
    n = np.stack([-gx, -gy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n * .5 + .5


def save(arr, path, quality=88, srgb_=True):
    """Blender の並び（下の行が先）の numpy を、画像ファイルへ（上の行が先）"""
    from PIL import Image
    a = to_srgb(arr) if srgb_ else np.clip(arr, 0, 1)
    a = (a[::-1] * 255 + .5).astype(np.uint8)
    im = Image.fromarray(a)
    ext = os.path.splitext(path)[1].lower()
    if ext == '.webp':
        im.save(path, quality=quality, method=6)
    elif ext in ('.jpg', '.jpeg'):
        im.save(path, quality=quality, subsampling=0)
    else:
        im.save(path)
    return path


# ---------------- 写真の質感（Poly Haven, CC0）を三方向から貼る ----------------
_IMG = {}


def load_img(path, gray=False):
    """写真を 0〜1 の浮動小数で読む（gray なら明るさだけ）"""
    from PIL import Image
    key = (path, gray)
    if key not in _IMG:
        im = Image.open(path).convert('L' if gray else 'RGB')
        _IMG[key] = np.asarray(im, np.float32) / 255.0
    return _IMG[key]


def _bilinear(img, u, v):
    h, w = img.shape[:2]
    x = np.mod(u * w, w)
    y = np.mod(-v * h, h)               # 上を v の正に
    x0 = np.floor(x).astype(np.int32) % w
    y0 = np.floor(y).astype(np.int32) % h
    fx, fy = x - x0, y - y0
    x1, y1 = (x0 + 1) % w, (y0 + 1) % h
    if img.ndim == 3:
        fx, fy = fx[:, None], fy[:, None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy)
            + img[y1, x0] * (1 - fx) * fy + img[y1, x1] * fx * fy)


def tri_sample(img, P, N, size_m, sharp=4.0, offset=(0.0, 0.0, 0.0)):
    """三方向から投影して写真を貼る（UV の島の向きや継ぎ目に左右されない。縦の織り目は縦のまま）。
    P, N：(n, 3) の位置と法線。size_m：写真一枚が実物で何 m 四方か"""
    P = P + np.asarray(offset, np.float32)
    w = np.abs(N) ** sharp
    w = w / (w.sum(-1, keepdims=True) + 1e-9)
    out = 0
    for ax, (a, b) in enumerate(((1, 2), (0, 2), (0, 1))):
        s = _bilinear(img, P[:, a] / size_m, P[:, b] / size_m)
        out = out + s * (w[:, ax:ax + 1] if img.ndim == 3 else w[:, ax])
    return out


def lum(rgb):
    return rgb[..., 0] * .3 + rgb[..., 1] * .59 + rgb[..., 2] * .11
