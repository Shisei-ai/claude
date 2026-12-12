"""宿敵その四「最初の灯持ち」を組み立てる。主人公の装いを下地に、原初の灯持ちとしての威厳・圧力・高貴さを前に出した姿。
頭・胴・腕・腰・脚に分けて、一つずつ作る：
  頭  ぼろぼろの長い頭巾。顔は闇に沈んで見えず、瞳だけが蒼く燃え盛る。喉元で、灯の紋の大きな留め金が肩掛けを留める
  胴  硬い革の胴着（金の縁取り・留め金）に革の外套。外套は左に長く垂れ（布の物理で垂らした片掛けの外套が左腕を覆う）、
      裾は右から左へ斜めに焼け落ちている。胴には蒼い炎の脈が不規則な線になって走る（質感）
  腕  右腕：焔が鎧のように吹き上がる（肩の焔の冠・上腕と前腕の焔の小札・肘と手の甲の焔）。腕そのものは焼けて黒い
      左腕：外套に隠れた、かつてと変わらない普通の腕（手袋）
  腰  ぼろぼろの革の草摺と、二本の帯。右の腰に灯を吊るす（中で蒼い火が燃える）
  脚  ところどころ蒼い炎が脈打つ（質感）。何本もの帯で締めた長靴
  剣  主人公と同じ形の黒い長剣（右手）
→ 骨と重み → 質感 → GLB
使い方：python firstlamp.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（質感を作らない）。CLAY=1 で形の絵を撮る
  STAGE=tex  質感まで（骨の動きは作らない）
素体と体つきの差分は MakeHuman（CC0）。灯と長剣は主人公と同じ Poly Haven（CC0）の wooden_lantern_01 と antique_estoc（形だけ借り、色は描き直す）。
目指すところは DESIGN-boss-models.md の「最初の灯持ち」。"""
import sys, os, math, time, random, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree
import human, fetch_mh, garment as G, skin, armor as A, cloth as CL
from rig import reset, lin

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else None)
RENDER = sys.argv[2] if len(sys.argv) > 2 else None
STAGE = os.environ.get('STAGE', 'all')
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


up = lambda v: max(0.0, min(1.0, v))
sstep = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(up((v - a) / (b - a)))
rad = math.radians
linspace = lambda a, b, n: [a + (b - a) * i / (n - 1) for i in range(n)]

# 体つき：背が高く、均整の取れた男。肩幅を少し広げる（外套と焔の鎧を載せる肩。正面からの圧力）
MIX = {'caucasian-male-young': .8, 'asian-male-young': .2,
       'universal-male-young-averagemuscle-minweight': .6,
       'male-young-averagemuscle-averageweight-maxheight': .8,
       'male-young-averagemuscle-averageweight-idealproportions': 1.0}
reset()
fetch_mh.fetch()
H = human.load(fetch_mh.CACHE, MIX)
human.repose(H, arm_down=(38, 22), elbow=(-45, 8))  # 左腕は肘を伸ばして体の脇へまっすぐ垂らす（素体の前へ曲がった前腕を戻す）     # 左腕は外套の下で体に沿って垂らす（外套が腕の形の天幕にならないように）
J = H['J']
S = G.skeleton(J)


def rejoint():
    Jn = {}
    for (vs, _), gg in zip(H['F'], H['G']):
        if gg and gg.startswith('joint-'):
            Jn.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(H['V'][list(s)].mean(0)) for k, s in Jn.items()}


def shrink_head(K=.9):
    """頭を首の付け根を中心に K 倍へ（頭身を上げる。頭巾も頭に沿って作るので一緒に小さくなる）"""
    V = H['V']
    piv = Vector(J['head'])
    for i in range(len(V)):
        p = Vector(V[i])
        k, t = G.classify(S, p)
        if k == 'head':
            f = K
        elif k == 'neck':
            f = 1 + (K - 1) * sstep(.5, 1, t)
        else:
            continue
        V[i] = tuple(piv + (p - piv) * f)
    rejoint()


def broaden(d=.024):
    """肩幅を広げる：腕ごと外へ d、鎖骨は付け根から肩へ向けてなめらかに"""
    V = H['V']
    for i in range(len(V)):
        p = Vector(V[i])
        k, t = G.classify(S, p)
        if k[:5] in ('uarm.', 'farm.', 'hand.'):
            f = 1.0
        elif k.startswith('clav.'):
            f = sstep(.15, 1, t)
        else:
            continue
        V[i] = (p.x + math.copysign(d * f, p.x), p.y, p.z)
    rejoint()


shrink_head()
J = H['J']
S = G.skeleton(J)
broaden()
J = H['J']
S = G.skeleton(J)
HEIGHT = float(H['V'][:, 2].max())
log('素体', 'height', round(HEIGHT, 3))

# 色（形の絵で形が読める程度に。質感の段で描き直す）
C = {'skin': 0x050505, 'flarm': 0x15120f, 'vest': 0x2e241d, 'trou': 0x2a2826, 'boot': 0x221b16, 'glove': 0x231c16,
     'leather': 0x30251d, 'belt': 0x281e16, 'gold': 0x6e5a34, 'iron': 0x3c3a37, 'mask': 0x262421, 'coat': 0x2c2a26, 'cloak': 0x2a2724,
     'hood': 0x2a2825, 'tass': 0x2d231b, 'blade': 0x1c1c1e, 'lamp': 0x3a332b}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
for k in ('gold', 'iron', 'blade'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .85
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .4
for k in ('boot', 'glove', 'leather', 'belt', 'vest', 'tass'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .6


def glow_mat(name, col, emit, k=8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Emission Color'].default_value = (*emit, 1)
    b.inputs['Emission Strength'].default_value = k
    return m


def flame_mat(name='flame', k=1.0):
    """蒼い焔の素材（確かめ用の絵のため。ゲームでは揺らめく自前の素材に差し替える）。
    熱さ heat（根元 1 → 先 0）で、熱い所は白に近い青、冷めるほど深い藍になり、先は透けて消える。
    heat は UV の「heatuv」の u に入れる（頂点の色は描く側で読まれないことがあった。GLB でも UV なら確実にゲームへ渡る）"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    at = nt.nodes.new('ShaderNodeUVMap')
    at.uv_map = 'heatuv'
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(at.outputs['UV'], sep.inputs[0])
    h = sep.outputs[0]
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (.0, .01, .12, 1)
    el[1].position, el[1].color = 1.0, (.55, .82, 1, 1)
    for p_, c_ in ((.3, (.005, .05, .55)), (.62, (.02, .2, 1)), (.88, (.15, .5, 1))):
        e_ = el.new(p_)
        e_.color = (*c_, 1)
    nt.links.new(h, ramp.inputs['Fac'])
    em = nt.nodes.new('ShaderNodeEmission')
    nt.links.new(ramp.outputs['Color'], em.inputs['Color'])
    pw = nt.nodes.new('ShaderNodeMath')           # 明るさは熱さの二乗ほど：板（中くらいの熱さ）は飽和した蒼、根元だけ白く光る
    pw.operation = 'POWER'
    pw.inputs[1].default_value = 2.2
    nt.links.new(h, pw.inputs[0])
    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['To Min'].default_value = .35 * k
    mr.inputs['To Max'].default_value = 4.5 * k
    nt.links.new(pw.outputs[0], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], em.inputs['Strength'])
    tr = nt.nodes.new('ShaderNodeBsdfTransparent')
    mix = nt.nodes.new('ShaderNodeMixShader')
    fa = nt.nodes.new('ShaderNodeMapRange')         # 先の一割半は透けていく
    fa.inputs['From Max'].default_value = .15
    fa.inputs['To Min'].default_value = .15
    nt.links.new(h, fa.inputs['Value'])
    nt.links.new(fa.outputs['Result'], mix.inputs['Fac'])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    return m


EYE = glow_mat('glow', (.7, .9, 1), (.3, .65, 1), 40)     # 燃え盛る瞳の芯（ゲームでは光る素材に差し替える）
JEWEL = glow_mat('jewel', (.1, .3, .9), (.15, .45, 1), 6)    # 留め金の灯の紋の石
FLAME = flame_mat()

# ---------- 骨組み：主人公と同じ骨（同じ動きの仕組みを使い回せる）----------
B, ROLLS = skin.bones(J)
arm = human.armature('firstlamp_rig', B, ROLLS)
wsrc = skin.weight_source(H, arm)
wsrc.hide_render = True
log('骨', len(B))

eye = (J['l-eye'] + J['r-eye']) / 2
neckz = J['neck'].z
waist = J['spine-3'].z - .01
TORSO = ('pelvis', 'spine', 'chest', 'neck')


def link(name, me):
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def sphere(name, c, r, sx=1, sy=1, sz=1, seg=(10, 7)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg[0], v_segments=seg[1], radius=1)
    for v in bm.verts:
        v.co = c + Vector((v.co.x * r * sx, v.co.y * r * sy, v.co.z * r * sz))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


def edge_pts(ob, step=.003):
    """布の縁（焼け残りの縁・刺繍の縁取り）に沿って点を並べる。質感で「縁からの距離」を測る"""
    out = []
    mw = ob.matrix_world
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if e.is_boundary:
            a, b = mw @ e.verts[0].co, mw @ e.verts[1].co
            n = max(1, int((b - a).length / step))
            out += [tuple(a.lerp(b, i / n)) for i in range(n)]
    bm.free()
    return out


def push_near(ob, inner, gap=.006, maxd=.04, iters=3):
    """G.push_from と同じく内側の物より外へ押し出す。ただし近い所（maxd 以内）だけ。
    開いた布（片掛けの外套など）は裏側の面の向きが逆なので、遠い頂点まで押し出すと板のように飛び出す"""
    for _ in range(iters):
        dg = bpy.context.evaluated_depsgraph_get()
        ie = inner.evaluated_get(dg)
        for v in ob.data.vertices:
            ok, loc, nor, idx = ie.closest_point_on_mesh(v.co)
            if not ok or (v.co - loc).length > maxd:
                continue
            d = (v.co - loc).dot(nor)
            if d < gap:
                v.co += nor * (gap - d)
    ob.data.update()


def tree(*objs):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    return [BVHTree.FromObject(o, dg) for o in objs]


EDGES = {}

# ================================================================ 頭と首（頭巾の奥の闇）
body = human.make(H, 'body', {'body'})
G.setmat(body, M['skin'])

# ================================================================ 右腕：焼けて黒い腕（この上に焔の鎧が吹き上がる）
flarm = human.make(H, 'flarm', {'body'}, G.region(S, {'clav.R': (.55, 1), 'uarm.R': (0, 1), 'farm.R': (0, 1), 'hand.R': (0, 1)}))
G.noise_push(flarm, .0025, 34, 5)       # 焼けて縮んだ筋の凹凸
G.noise_push(flarm, .001, 120, 6)
G.setmat(flarm, M['flarm'])
log('焔の腕（下地）')

# ================================================================ 胴：硬い革の胴着
vest = human.make(H, 'vest', {'helper-tights'}, G.region(S, {'pelvis': (.35, 1), 'spine': (0, 1), 'chest': (0, .92), 'clav.*': (0, .45)}))
G.smooth(vest, 14, .6)                 # 煮固めた革：しわを拾わない張った面
G.inflate(vest, .014)
G.push_from(vest, body, .012)
G.push_from(vest, flarm, .006)
vfront = J['spine-1'].y
for v in vest.data.vertices:            # 正面の中心に稜線（胸を張った硬い胴着の形）
    c = v.co
    if c.y < vfront and abs(c.x) < .07 and c.z > waist - .05:
        c.y -= .009 * (1 - abs(c.x) / .07) ** 1.6 * sstep(waist - .05, waist + .08, c.z)
EDGES['vest'] = edge_pts(vest)
vrim = A.rims_of('vestrim', vest, r=.0045, min_len=8, smooth_it=3)      # 縁の金の縁取り（巻いた金の線）
G.solidify(vest, .005)
G.setmat(vest, M['vest'])
G.setmat(vrim, M['gold'])
bt = human.make(H, 'belt', {'helper-tights'}, lambda p: abs(p.z - (waist - .045)) < .03 and G.classify(S, p)[0] in ('pelvis', 'spine'))
G.smooth(bt, 2, .5)
G.inflate(bt, .02)
G.push_from(bt, vest, .005)
G.solidify(bt, .009)
G.setmat(bt, M['belt'])
vtree = tree(vest)[0]


def on_surface(tr, c, d, far=.5, lift=0.0):
    """c の外（d の向き）から c へ撃って、面の上の点と法線"""
    h = tr.ray_cast(c + d * far, -d, far)
    if h[0] is None:
        return c + d * .1, d
    return h[0] + h[1] * lift, h[1]


def disc(name, p, n, r, depth, seg=24, rings=((1.0, 0), (1.0, .6), (.86, 1.0), (.62, .7), (.45, 1.0), (0, .85))):
    """回転体の小物（留め金・鋲）：rings は (半径の割合, 高さの割合) の断面"""
    u = n.orthogonal().normalized()
    w = n.cross(u)
    bm = bmesh.new()
    vs = []
    for rr, hh in rings:
        if rr == 0:
            vs.append([bm.verts.new(p + n * depth * hh)])
            continue
        vs.append([bm.verts.new(p + n * depth * hh + (u * math.cos(a) + w * math.sin(a)) * r * rr)
                   for a in (math.tau * k / seg for k in range(seg))])
    for a, b in zip(vs[:-1], vs[1:]):
        if len(b) == 1:
            for k in range(seg):
                bm.faces.new((a[k], a[(k + 1) % seg], b[0]))
        else:
            for k in range(seg):
                bm.faces.new((a[k], a[(k + 1) % seg], b[(k + 1) % seg], b[k]))
    bm.faces.new(list(reversed(vs[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


# 胴着の前の留め：三本の金の留め具（横に渡した帯と金の座金）
clasps = []
for k, zz in enumerate((J['spine-1'].z + .07, J['spine-1'].z - .03, J['spine-2'].z - .04)):
    p, n = on_surface(vtree, Vector((0, vfront, zz)), Vector((0, -1, 0)), lift=.004)
    xa = Vector((1, 0, 0))
    za = n.cross(xa).normalized()
    o = G.box(f'vstrap{k}', p, xa, n, za, .05, .003, .009)
    G.setmat(o, M['leather'], False)
    clasps.append(o)
    for sx in (-1, 1):
        q, n2 = on_surface(vtree, Vector((sx * .042, vfront, zz)), Vector((0, -1, 0)), lift=.006)
        o = disc(f'vboss{k}{sx}', q, n2, .011, .007, seg=14)
        G.setmat(o, M['gold'])
        clasps.append(o)
fy = min(v.co.y for v in bt.data.vertices if abs(v.co.x) < .02)
bk = disc('buckle', Vector((0, fy - .002, waist - .045)), Vector((0, -1, 0)), .032, .012, seg=6,
          rings=((1.0, 0), (1.0, .5), (.8, 1.0), (.55, .55), (.35, .9), (0, .7)))     # 六角の大きな金の締め金
G.setmat(bk, M['gold'])
log('胴着')

# ================================================================ 外套の胴と左の袖。右の袖は肩で焼け落ちている（焔の腕が出る）
coat = human.make(H, 'coat', {'helper-tights'}, G.region(S, {'pelvis': (.5, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                           'uarm.*': (0, 1), 'farm.L': (0, .85), 'neck': (0, .12)}))
G.smooth(coat, 10, .6)
G.inflate_steps(coat, lambda p: .03 if G.classify(S, p)[0] in TORSO + ('clav.L', 'clav.R') else .024)
G.push_from(coat, body, .024)
G.push_from(coat, vest, .01)
G.push_from(coat, bt, .007)
G.smooth(coat, 1, .3)


def burnt_sleeve(c):
    """右の袖の焼け落ちた縁：肩の付け根で、炎の舌のように長さが揃わない"""
    k, t = G.classify(S, c)
    if k == 'farm.R':
        return True
    if k == 'clav.R':
        a = math.atan2(c.y - J['r-shoulder'].y, c.z - J['r-shoulder'].z)
        return t > .8 + .1 * math.sin(a * 3 + .4) + .06 * noise.noise(c * 25)
    if k != 'uarm.R':
        return False
    return True


G.delete_faces(coat, burnt_sleeve)
ycut = J['spine-1'].y - .03
zo_top, zo_bot = J['spine-1'].z + .09, waist - .06


def open_w(z):
    if z > zo_top:
        return -1
    return .045 + .07 * (zo_top - z) / (zo_top - zo_bot)


def cut_open(ob):
    G.delete_faces(ob, lambda c: c.y < ycut and abs(c.x) < open_w(c.z))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if not e.is_boundary:
            continue
        for v in e.verts:
            c = v.co
            if c.y < ycut + .01 and c.z < zo_top + .015 and abs(c.x) < max(open_w(c.z), 0) + .035:
                c.x = math.copysign(max(open_w(c.z), 0.0), c.x)
    bm.to_mesh(ob.data)
    bm.free()


cut_open(coat)
A.relax_boundary(coat, iters=3, fac=.4, jag=.003, seed=2)
EDGES['coat'] = edge_pts(coat)
G.solidify(coat, .013)
G.setmat(coat, M['coat'])
coat_bot = min(v.co.z for v in coat.data.vertices if abs(v.co.x) < .2)
log('外套（胴）', round(coat_bot, 3))

# ================================================================ 脚：ズボンと、何本もの帯で締めた長靴
tr = human.make(H, 'trousers', {'helper-tights'}, G.region(S, {'thigh.*': (0, 1), 'shin.*': (0, .55), 'pelvis': (0, .5)}))
G.smooth(tr, 3, .5)
G.inflate(tr, .009)
G.push_from(tr, body, .007)
G.setmat(tr, M['trou'])
bo = human.make(H, 'boots', {'helper-tights'}, G.region(S, {'shin.*': (.0, 1), 'foot.*': (0, 1)}))
G.smooth(bo, 6, .5)
G.inflate_fn(bo, lambda p: .018 if p.z > .12 else .013)
G.push_from(bo, body, .014)
G.push_from(bo, tr, .004)
top = max(v.co.z for v in bo.data.vertices)
for v in bo.data.vertices:
    if v.co.z < .022:
        v.co.z = max(0.0, v.co.z - .01)
G.solidify(bo, .006)
G.setmat(bo, M['boot'])
# 膝の上へ張り出す硬い折り返し（膝当て）
cf = human.make(H, 'bootcuff', {'helper-tights'}, G.region(S, {'shin.*': (.0, .14), 'thigh.*': (.9, 1)}))
G.smooth(cf, 4, .5)
G.inflate(cf, .024)
G.push_from(cf, bo, .005)
for v in cf.data.vertices:
    kx = J['l-knee'] if v.co.x > 0 else J['r-knee']
    c = Vector((kx.x, kx.y, v.co.z))
    fr_ = max(0.0, -(v.co.y - kx.y)) / .08            # 前ほど高く張り出す
    v.co += (v.co - c).normalized() * .01 * up((v.co.z - (kx.z - .05)) / .08)
    v.co.z += .03 * up(fr_) * up((v.co.z - (kx.z - .02)) / .05)
G.solidify(cf, .007)
G.setmat(cf, M['boot'])
straps = []
btree = tree(bo)[0]
for s, L in (('l', 'L'), ('r', 'R')):
    kn, an = J[f'{s}-knee'], J[f'{s}-ankle']
    sx = 1 if s == 'l' else -1
    for k, t in enumerate((.2, .33, .46, .59, .72, .85)):
        cc = kn.lerp(an, t)
        tilt = Matrix.Rotation(rad(7 * (1 if k % 2 else -1)), 3, 'Y')           # 一本ずつ少し傾く（手で締めた帯）
        axv = tilt @ (kn - an).normalized()
        rb = G.ring_band(f'bstrap{L}{k}', bo, cc, axv, .018, lift=.003)
        G.solidify(rb, .0045)
        G.setmat(rb, M['belt'])
        straps.append(rb)
        out = Vector((sx, -.45 if k % 2 else .2, 0)).normalized()               # 留め金は外側の前と後ろに交互
        h = btree.ray_cast(cc + out * .12, -out, .12)
        p = (h[0] if h[0] is not None else cc + out * .06) + out * .007
        bb = G.box(f'bbuckle{L}{k}', p, out.cross(axv).normalized(), out, axv, .01, .003, .012)
        G.setmat(bb, M['gold'], False)
        straps.append(bb)
    # 甲を締める帯（足の甲から土踏まずの下へ）
    ft = J[f'{s}-foot-1'] if f'{s}-foot-1' in J else an + Vector((0, -.06, -.04))
    cc = an.lerp(Vector((ft.x, ft.y, an.z * .5)), .55)
    rb = G.ring_band(f'bstrap{L}in', bo, cc, Vector((0, .5, 1)).normalized(), .016, R=.14, lift=.003)
    G.solidify(rb, .0045)
    G.setmat(rb, M['belt'])
    straps.append(rb)
log('脚')

# ================================================================ 左手：かつてと変わらない普通の手（手袋と袖口）
gl = human.make(H, 'gloves', {'body'}, G.region(S, {'hand.L': (0, 1), 'farm.L': (.88, 1)}))
G.inflate(gl, .0025)
G.setmat(gl, M['glove'])
gc = human.make(H, 'gauntlet', {'helper-tights'}, G.region(S, {'farm.L': (.6, .97)}))
G.smooth(gc, 4, .5)
G.inflate_fn(gc, lambda p: .011 + .02 * (1 - up((G.classify(S, p)[1] - .6) / .37)) ** 1.5)
G.push_from(gc, coat, .004)
G.solidify(gc, .005)
G.setmat(gc, M['glove'])
log('左手')

# ================================================================ 腰：ぼろぼろの革の草摺（右と前。左は外套の下）
dg = bpy.context.evaluated_depsgraph_get()
legcol = human.make(H, 'legcol', {'body'}, G.region(S, {'pelvis': (0, 1), 'thigh.*': (0, 1), 'shin.*': (0, 1), 'foot.*': (0, 1)}), uv=False)
yc0 = J['pelvis'].y + .01


def ring_r(trees, z, a, base=.12):
    d = Vector((math.sin(a), -math.cos(a), 0))
    c = Vector((0, yc0, z))
    best = 0
    for t in trees:
        h = t.ray_cast(c + d * .6, -d, .6)
        if h[0] is not None:
            best = max(best, (h[0] - c).length)
    return best or base


def ring_skirt(name, trees, topz, botz, a0, a1, NS, NR, flare, gap_cols=None, cutf=None, holes=0.0, seed=1, fold=.02, rmin=.02, vent=None):
    """腰から下がる布や革の輪（外套の裾・草摺）。角度 a0..a1（0 が正面、+90 度が体の左）、上 topz から下 botz まで NR 段。
    gap_cols(i)：その列の右に隙間を空ける（草摺の帯の切れ目）。cutf(i, a)：その列が残る段の数。
    返り値：(物, 格子の頂点が残る前の行×列の数)"""
    rnd = random.Random(seed)
    ph = [rnd.uniform(0, 6.3) for _ in range(3)]
    radr = []
    for r in range(NR):
        t = r / (NR - 1)
        z = topz - (topz - botz) * t
        row = []
        for i in range(NS):
            a = a0 + (a1 - a0) * i / (NS - 1)
            b0 = ring_r(trees, z, a) + rmin
            if radr:
                b0 = max(b0, radr[-1][i][1])
            row.append([a, b0])
        for _ in range(2):
            rr = [q[1] for q in row]
            for i in range(1, NS - 1):
                row[i][1] = (rr[i - 1] + 2 * rr[i] + rr[i + 1]) / 4
        radr.append(row)
    cut = [cutf(i, a0 + (a1 - a0) * i / (NS - 1)) if cutf else NR - 1 for i in range(NS)]
    bm = bmesh.new()
    V_ = []
    for r, row in enumerate(radr):
        t = r / (NR - 1)
        z = topz - (topz - botz) * t
        ring = []
        for a, b0 in row:
            back = max(0.0, -math.cos(a))
            fo = (.5 * math.sin(a * 9 + ph[0] + .8 * math.sin(a * 3 + ph[1])) + .5 * math.sin(a * 5 + ph[2])) * (fold + .012 * back)
            rr = b0 + flare * t ** 1.4 + fo * min(1.0, t / .45) ** 1.2
            ring.append(bm.verts.new((math.sin(a) * rr, -math.cos(a) * rr + yc0, z + .01 * math.sin(a * 7 + ph[1]) * t)))
        V_.append(ring)
    for r in range(NR - 1):
        zr = topz - (topz - botz) * (r + 1) / (NR - 1)
        for i in range(NS - 1):
            if gap_cols and gap_cols(i):
                continue
            if vent and i == vent[0] and zr < vent[1]:
                continue
            if r >= min(cut[i], cut[i + 1]):
                continue
            if holes and r > NR * .45 and noise.noise(Vector((i * .55, r * .5, seed + .1))) > holes:
                continue
            bm.faces.new((V_[r][i], V_[r][i + 1], V_[r + 1][i + 1], V_[r + 1][i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


def drop_loose(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.to_mesh(ob.data)
    bm.free()


trees = tree(vest, bt, legcol)
# 草摺：幅のそろわない革の帯（3〜5 列で一枚、あいだに隙間）。長さも一枚ずつ違い、先は焼けてぼろぼろ
rt = random.Random(23)
TS, TR = 46, 26
gaps, i = set(), 0
while i < TS:
    i += rt.randint(3, 5)
    gaps.add(i)
tlen = {}


def t_cut(i, a):
    g = sum(1 for q in gaps if q <= i)
    if g not in tlen:
        tlen[g] = TR - 1 - int(rt.uniform(0, 1) ** 1.2 * 9)
    return tlen[g]


tass = ring_skirt('tassets', trees, waist - .035, J['l-knee'].z + .2, rad(-160), rad(45), TS, TR, .05, gap_cols=lambda i: i in gaps,
                  cutf=t_cut, holes=.5, seed=4, fold=.006, rmin=.016)
TASS_N = (TR, TS)
drop_loose(tass)
A.relax_boundary(tass, iters=3, fac=.45, jag=.005, seed=5)
EDGES['tass'] = edge_pts(tass)
G.solidify(tass, .006)
G.setmat(tass, M['tass'])
# 二本目の帯：腰に斜めに掛ける（右が下がる）。灯をここに吊るす
hb_c = Vector((0, yc0, waist - .1))
hb_n = (Matrix.Rotation(rad(-9), 3, 'Y') @ Vector((0, 0, 1))).normalized()
hbelt = G.ribbon('hipbelt', [tass, bt, vest], hb_c, hb_n, .036, lift=.006, bridge=4)
G.solidify(hbelt, .007)
G.setmat(hbelt, M['belt'])
log('草摺')

# ================================================================ 外套の裾：腰から下。右は腿の上で焼け落ち、後ろを斜めに下って、左は足首まで
trees = tree(vest, bt, legcol, tass, hbelt)
NS, NR = 72, 46
topz, botz = coat_bot + .04, .07


def hem_z(a):
    """裾の高さ：角度 a（0 が正面左の端、π が背、2π が正面右の端）"""
    a = a % math.tau
    if a <= math.pi:
        return .08 + .2 * math.cos(a) ** 2 * (1 if a < math.pi / 2 else 1.3)
    return .34 + .5 * sstep(math.pi * 1.05, math.pi * 1.5, a)


rs = random.Random(17)
cut, i = [], 0
while i < NS:
    w = rs.randint(2, 4)
    a = rad(10) + (math.tau - rad(20)) * i / (NS - 1)
    z = hem_z(a) + rs.uniform(-.02, .1) ** 1 * (1.6 if a > math.pi else 1)
    keep = int((topz - z) / (topz - botz) * (NR - 1))
    cut += [max(4, min(NR - 1, keep))] * w
    i += w
cut = cut[:NS]
gap0 = rad(10)
sk = ring_skirt('skirt', trees, topz, botz, gap0, math.tau - gap0, NS, NR, .05, cutf=lambda i, a: cut[i], holes=.45, seed=17, fold=.03,
                vent=((NS - 1) // 2, J['pelvis'].z - .3), rmin=.024)
bpy.data.objects.remove(legcol)
# 鎖の骨は格子の番号（行×列）で重みをつけるので、焼け落ちて浮いた頂点を消すのはそのあと
CHAINS = skin.cloak_chains(arm, sk, NR, NS, rows=(.06, .36, .66, 1.0), parent='hips')
drop_loose(sk)
A.relax_boundary(sk, iters=4, fac=.4, jag=.006, seed=3)
G.decimate(sk, .5)
EDGES['coat'] += edge_pts(sk)
G.solidify(sk, .014)
G.setmat(sk, M['coat'])
log('外套（裾）')

# ================================================================ 片掛けの外套：左の肩から足首まで。布の物理で垂らし、左腕を覆う
CA = Vector((J['l-shoulder'].x - .015, (J['l-shoulder'].y + J['l-hand'].y) / 2, 0))   # 垂らした左腕を通る縦の軸（腕が外套の内に収まるように）
rd_ = lambda ph: Vector((math.sin(ph), -math.cos(ph), 0))
ca_ = lambda z: Vector((CA.x, CA.y, z))
cl_trees = tree(coat, vest, sk, gl, gc, tass)
PHc = [rad(x) for x in linspace(-70, 222, 56)]
zc_top, zc_bot = J['l-shoulder'].z + .025, .1
NZ = 62
XMAX = J['l-shoulder'].x + .09                # 外套の横の広がりは肩幅ほどまで


def cast_thru(c, d, far=1.0, lo=-.16):
    """c から d の向きに、いちばん外の面までの距離。軸の向こう側（負の値）まで測る：
    腕や腰が軸より内側にあっても、外套がそこまで寄って垂れるように"""
    best = None
    side = Vector((-d.y, d.x, 0))
    for o in (-.035, 0, .035):                 # 細い前腕や手をすり抜けないよう、横に並べた三本で測る
        for t in cl_trees:
            h = t.ray_cast(c + side * o + d * far, -d, far - lo)
            if h[0] is not None and (best is None or far - h[3] > best):
                best = far - h[3]
    return best


def XMAX_r(ph):
    sx = math.sin(ph)
    return (XMAX - CA.x) / sx if sx > .05 else 9.


rows, R_ = [], None
for i in range(NZ):
    t = i / (NZ - 1)
    RR, ZZ = [], []
    for j, ph in enumerate(PHc):
        zt = zc_top - .09 * math.cos(ph - math.pi / 2) ** 2          # 上の縁は肩の線に沿う（肩の上が高く、前と後ろへ下がる）
        z = zt + (zc_bot - zt) * t
        ZZ.append(z)
        r = cast_thru(ca_(z), rd_(ph))
        if r is None:                          # 何にも当たらない（脚の脇など）ときは、上の段の形を引き継ぐ
            r = R_[j] if R_ is not None else .02
        r += .03 + .02 * t                     # 下ほど少しだけ広く（余った布が襞になる）
        if R_ is not None:
            r = max(r, R_[j] - .01)
        r = min(r, XMAX_r(ph))
        RR.append(r)
    R_ = RR
    rows.append([ca_(ZZ[j]) + rd_(ph) * RR[j] for j, ph in enumerate(PHc)])
# 上の二段を肩の上へ寄せて留める（襞が肩から放射状に落ちる）
goal = []
for i in range(2):
    row = []
    for j, ph in enumerate(PHc):
        ph2 = math.pi / 2 + (ph - math.pi / 2) * .72
        z = rows[i][j].z
        r = (A.cast(cl_trees, ca_(z), rd_(ph2), 1.0) or .15) + .02
        row.append(ca_(z) + rd_(ph2) * r)
    goal.append(row)
rc = random.Random(11)
nI, nJ = NZ, len(PHc)
hemc = [nI - 1 - int(7 * max(0, noise.noise(Vector((j * .33, 0, 9))) + .3)) - (rc.random() < .25) * rc.randint(2, 7) for j in range(nJ)]
slits = [(rc.randint(2, nJ - 3), rc.randint(nI * 2 // 3, nI - 5)) for _ in range(6)]
holes = [(rc.randint(nI // 2, nI - 9), rc.randint(4, nJ - 5), rc.uniform(.7, 1.1)) for _ in range(2)]
cloak, pin = CL.sheet('cloak', rows, A.tatter_keep(range(nI), PHc, hemc, slits, holes), goal, inward=(-1, 0, 0), seed=12)
ZP, PP = linspace(zc_top + .12, .0, 70), [rad(x) for x in linspace(-60, 245, 56)]
px = CL.proxy('cloak_px', cl_trees, [(ca_(z) + rd_(ph) * .8, -rd_(ph)) for z in ZP for ph in PP], len(ZP), len(PP), open_=(3, 9), miss=.8)
CL.drape(cloak, pin, [px], frames=90, gravity=(-.9, 0, -9.81), mass=.9, stiff=15, bend=5, quality=8, coll_dist=.008, thick=.012)
bpy.data.objects.remove(px)
A.relax_boundary(cloak, 3, .5, .005, 4)
EDGES['cloak'] = edge_pts(cloak)
G.solidify(cloak, .008)
G.setmat(cloak, M['cloak'])
log('片掛けの外套')

# ================================================================ 覆面と首巻き
mk = G.hood_mantle('mask', J, [body], eye.z - .021, neckz - .055, NZ=22, NA=56, cap=False, off_head=.007, off_back=.006, off_low=.006,
                   center=Vector((0, J['head'].y + .01, 0)), drape=.985)
G.smooth(mk, 2, .4)
G.solidify(mk, .004)
G.setmat(mk, M['mask'])
sc = human.make(H, 'scarf', {'helper-tights'}, G.region(S, {'neck': (0, .75), 'chest': (.88, 1), 'clav.*': (0, .3)}))
G.delete_faces(sc, lambda c: c.z < neckz - .06)
G.smooth(sc, 6, .6)
G.inflate(sc, .04)
G.noise_push(sc, .01, 18, 2)
G.push_from(sc, mk, .004)
G.push_from(sc, coat, .004)
G.solidify(sc, .008)
G.setmat(sc, M['mask'])
log('覆面')

# ================================================================ 頭：ぼろぼろの長い頭巾。頂は後ろへ長く尖り、肩掛けは背で長く垂れる。右肩は焔に焼け落ちている
headtop = max(v.co.z for v in body.data.vertices)
hm = G.hood_mantle('hood', J, [body, mk, sc, coat, vest, cloak, flarm], headtop + .05, neckz - .4, NZ=64, NA=80,
                   open_top=eye.z + .055, open_bot=J['jaw'].z - .05, open_half=40, mantle_gap=9, off_head=.045, off_back=.04,
                   brim=.045, brim_droop=.03, brim_pow=.3, brim_fall=.14, brim_side=.3, folds=.02, off_low=.02, tatter=.2, tatter_zone=.16,
                   slits=26, holes=0, seed=29, ridge=.03, ridge_w=.12, ridge_from=eye.z + .02, peak=.0, hug=.85, bridge=3)
hc_y = J['spine-1'].y + .02
for v in hm.data.vertices:              # 背の肩掛けを長く：首の付け根より下を、背の真ん中ほど下へ伸ばす
    c = v.co
    if c.z < neckz - .04:
        bk_ = up((c.y - hc_y) / .12) * (1 - up(abs(c.x) / .3) ** 2)
        c.z -= .1 * bk_ * sstep(neckz - .04, neckz - .4, c.z)


def burnt_mantle(c):
    """右の肩掛けは、吹き上がる焔に焼け落ちている（首の付け根の少し下で、ぎざぎざに）"""
    if c.x > -.07:
        return False
    lim = neckz - .05 + .03 * math.sin(c.y * 40 + 1.1) + .025 * noise.noise(c * 22)
    return c.z < lim - .06 * up((.1 + c.x) / .05)


G.delete_faces(hm, burnt_mantle)
drop_loose(hm)
A.relax_boundary(hm, iters=5, fac=.45, jag=.007, seed=8)
for o in (coat, cloak, vest):
    push_near(hm, o, .012)
G.decimate(hm, .45)
EDGES['hood'] = edge_pts(hm)
G.solidify(hm, .007)
G.setmat(hm, M['hood'])
log('頭巾')

# 喉元の留め金：灯の紋（輪の中に蒼い石、まわりに八つの焔の光芒）。肩掛けの合わせ目を留める
htree = tree(hm)[0]
bz = neckz - .1
fy_ = [v.co.y for v in hm.data.vertices if abs(v.co.x) < .06 and abs(v.co.z - bz) < .03]       # 合わせ目の両側の布のいちばん前
bp = Vector((0, (min(fy_) if fy_ else J['neck'].y - .12) - .006, bz))
bn = Vector((0, -1, .25)).normalized()
brooch = [disc('broochd', bp, bn, .052, .014, seg=32, rings=((1.0, 0), (1.0, .4), (.9, 1.0), (.78, .55), (.6, .5), (.52, .9), (.4, .4), (0, .4)))]
bu = Vector((0, 0, 1)) - bn * bn.z
bu.normalize()
bv = bn.cross(bu)
for k in range(8):
    a = math.tau * k / 8
    d = bu * math.cos(a) + bv * math.sin(a)
    L = .036 if k % 2 == 0 else .022
    q0 = bp + d * .045 + bn * .007
    brooch.append(G.tube(f'bray{k}', [q0, q0 + d * L * .5 + bn * .002, q0 + d * L], [.0075, .0045, .0006], seg=4))
brooch = G.join(brooch, 'brooch')
G.setmat(brooch, M['gold'])
jewel = sphere('jewel', bp + bn * .008, .019, 1, 1, 1, seg=(12, 8))
for v in jewel.data.vertices:          # 前へ少し潰した石
    rel = v.co - (bp + bn * .008)
    v.co = bp + bn * .008 + rel - bn * rel.dot(bn) * .45
G.setmat(jewel, JEWEL)

# ================================================================ 燃え盛る瞳：白い芯と、上へ外へ吹き上がる蒼い焔の舌


def set_heat(me, hv):
    """頂点ごとの熱さを UV「heatuv」の u に入れる（v は 0）"""
    uv = me.uv_layers.new(name='heatuv')
    for lo in me.loops:
        uv.data[lo.index].uv = (hv[lo.vertex_index], 0.0)


def flame(name, root, d, nh, L, W, curl=0.0, bend=0.0, seed=0, K=9, sec=6, th=.32, wav=.6):
    """焔の舌：根元が太く、先へ尖る平たい形。d は伸びる向き、nh は平たい面の向き（だいたい）。
    curl：横（面の中）へ曲がる量、bend：面の外へ反る量（長さに対する割合）。熱さ heat（UV の u）に根元 1 → 先 0"""
    rnd = random.Random(seed)
    d = d.normalized()
    s = d.cross(nh)
    if s.length < 1e-4:
        s = d.orthogonal()
    s.normalize()
    n = s.cross(d).normalized()
    ph = rnd.uniform(0, 6.3)
    cs = []
    for i in range(K):
        t = i / (K - 1)
        cs.append(root + d * L * t + s * (curl * L * t * t + wav * .06 * L * math.sin(t * 5.5 + ph) * t) + n * bend * L * t * t)
    bm = bmesh.new()
    rings, heat = [], []
    for i, c in enumerate(cs):
        t = i / (K - 1)
        tg = (cs[min(i + 1, K - 1)] - cs[max(i - 1, 0)]).normalized()
        si = tg.cross(n).normalized()
        ni = si.cross(tg).normalized()
        w = W * (1 - t) ** 1.1 * (.85 + .6 * math.sin(math.pi * t))
        if i == K - 1:
            rings.append([bm.verts.new(c)])
            heat.append(0.0)
            continue
        ring = []
        for q in range(sec):
            a = math.tau * q / sec
            ring.append(bm.verts.new(c + si * w * math.cos(a) + ni * w * th * math.sin(a)))
        rings.append(ring)
        heat.append(1 - t)
    for a_, b_ in zip(rings[:-1], rings[1:]):
        if len(b_) == 1:
            for q in range(sec):
                bm.faces.new((a_[q], a_[(q + 1) % sec], b_[0]))
        else:
            for q in range(sec):
                bm.faces.new((a_[q], a_[(q + 1) % sec], b_[(q + 1) % sec], b_[q]))
    bm.faces.new(list(reversed(rings[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    hv = []
    for k, ring in enumerate(rings):
        hv += [heat[k]] * len(ring)
    set_heat(me, hv)
    return link(name, me)


eyefl = []
for s_, sx in (('l', 1), ('r', -1)):
    E_ = J[f'{s_}-eye'] + Vector((0, -.024, .001))
    o = sphere('ember' + s_, E_, .0088, 1.5, .7, .85, seg=(10, 6))
    G.setmat(o, EYE)
    eyefl.append(o)
    # 瞳から外へ、後ろへ尾を引いて燃える焔（正面から見ると、目の両脇へ流れる蒼い筋）
    for k, (dx, dy, dz, L, W) in enumerate(((1, .25, .55, .05, .01), (.6, .2, 1, .045, .009), (1, .3, .15, .04, .008))):
        o = flame(f'eyefl{s_}{k}', E_ + Vector((sx * .004, .003, .001)), Vector((sx * dx, dy, dz)), Vector((0, -1, 0)),
                  L, W, curl=-.25 + .15 * k, seed=k + (5 if sx > 0 else 9), K=8, sec=5, th=.45)
        G.setmat(o, FLAME)
        eyefl.append(o)
eyes = human.make(H, 'eyes', {'helper-l-eye', 'helper-r-eye'})
G.setmat(eyes, M['skin'])
log('瞳')

# ================================================================ 右腕の焔の鎧
# 腕の面から、焔の舌を小札（鎧の小さな板）のように何段も重ねて吹き上げる。どの段も腕を肩の方へさかのぼる向きに伸び、
# 外へ開く。肩の上には背の高い焔の冠（肩当て）、肘の後ろに尖った焔（肘当て）、前腕に重なった焔の小札、手の甲に小さな焔
ftree = tree(flarm, coat)
shR, elR, hR = J['r-shoulder'], J['r-elbow'], J['r-hand']
WUP = Vector((0, 0, 1))
FL = {'shoulder.R': [], 'upper_arm.R': [], 'forearm.R': [], 'hand.R': []}
fr_ = random.Random(77)


def arm_frame(a, b):
    ax = (b - a).normalized()
    out = Vector((-1, 0, 0))
    out = (out - ax * out.dot(ax)).normalized()
    fw = ax.cross(out).normalized()
    if fw.y > 0:
        fw = -fw
    return ax, out, fw


def flame_lame(name, a, b, t0, t1, th0, th1, off0, off1, ext, ntong, flare=.7, seed=0, NU=48, NV=6, NT=9, curl=.35):
    """焔の小札：腕の面から少し浮いた一枚の板（骨の線の t1 → t0、角度 th0..th1。0 度が腕の外、+90 度が前）。
    板の上の縁（肩の側）は、そのまま幾つもの焔の舌になって吹き上がる。板は上ほど腕から浮いて開く（肩当て・籠手の形）。
    熱さ heat：板は 0.5〜0.8（深い蒼）、舌は根元 0.95 → 先 0（白い蒼 → 藍 → 消える）"""
    rnd = random.Random(seed)
    ax, out, fw = arm_frame(a, b)
    span = th1 - th0
    tc = [th0 + span * (k + .5) / ntong + rnd.uniform(-.22, .22) * span / ntong for k in range(ntong)]
    tl = [ext * rnd.uniform(.6, 1.25) for _ in range(ntong)]
    tw = [span / ntong * rnd.uniform(.5, .75) for _ in range(ntong)]
    tk = [rnd.uniform(-1, 1) for _ in range(ntong)]                     # 舌ごとの曲がる向きと強さ

    def E(th):
        """角度 th の列の舌の長さと、その舌の曲がり（となりの舌と滑らかにつながる釣鐘の形）"""
        best, kb = .08 * ext, 0.0
        for c, L, w, k_ in zip(tc, tl, tw, tk):
            d_ = abs(th - c) / w
            if d_ < 1:
                e_ = L * (.5 + .5 * math.cos(math.pi * d_)) ** 1.3
                if e_ > best:
                    best, kb = e_, k_
        return best, kb
    PTS, HT = [], []
    for th in linspace(th0, th1, NU):
        dr = out * math.cos(rad(th)) + fw * math.sin(rad(th))
        side = ax.cross(dr).normalized()
        edge = min(1.0, (th - th0) / (span * .12), (th1 - th) / (span * .12))     # 板の左右の端は腕へ寄せる
        col, hc = [], []
        for s in linspace(0, 1, NV):
            t = t1 + (t0 - t1) * s
            p, n = on_surface(ftree[0], a.lerp(b, t), dr, far=.3)
            q = p + n * (.006 + (off0 + (off1 - off0) * s ** 1.5) * (.35 + .65 * edge))
            col.append(q)
            hc.append(.52 + .3 * s + .1 * noise.noise(q * 60))
        e, kb = E(th)
        d = (-ax + dr * flare + WUP * .2).normalized()
        topq = col[-1]
        for u in linspace(0, 1, NT)[1:]:     # 舌は先へ行くほど横へ曲がり、根元近くで小さく揺れる（S 字の焔）
            col.append(topq + d * e * u + side * e * (curl * kb * u * u - .08 * kb * math.sin(u * math.pi)))
            hc.append(.95 * (1 - u) ** .8)
        PTS.append(col)
        HT.append(hc)
    o = A.grid_mesh(name, PTS, uv=False)
    set_heat(o.data, [h for hc in HT for h in hc])
    return o


# 肩の焔の冠：肩の上から高く吹き上がる。真ん中が一番高く、外へ、後ろへ反る
ax_u, out_u, fw_u = arm_frame(shR, elR)
crest = [(-.02, .0, .42, .075), (.02, -.04, .32, .06), (.02, .045, .35, .065), (-.07, -.02, .27, .055), (-.07, .04, .29, .055)]
for k, (dx, dy, L, W) in enumerate(crest):
    c = shR + Vector((dx - .01, dy, .0))
    p, n = on_surface(ftree[0], c, WUP, far=.35)
    p -= n * .008
    d = WUP * 1.0 + out_u * (.3 + 1.6 * max(0, -dx)) + Vector((0, 1, 0)) * (.2 + 2.0 * dy)
    o = flame(f'crest{k}', p, d, Vector((0, -1, 0)), L, W, curl=fr_.uniform(-.25, .25), bend=-.15, seed=100 + k, K=11, sec=6, th=.4)
    FL['shoulder.R'].append(o)
# 肩当て：三枚の小札。上ほど大きく開き、舌も長い
for k, (t0, t1, th0, th1, o0, o1, ext, nt) in enumerate(((-.03, .2, -120, 120, .02, .08, .22, 10), (.16, .38, -112, 112, .018, .062, .15, 9),
                                                          (.34, .55, -100, 100, .015, .046, .11, 8))):
    FL['upper_arm.R'].append(flame_lame(f'paul{k}', shR, elR, t0, t1, th0, th1, o0, o1, ext, nt, flare=.75 - .1 * k, seed=10 + k))
# 肘当て：肘の後ろで尖って後ろへ
FL['upper_arm.R'].append(flame_lame('couter', shR, elR, .72, 1.04, -160, -25, .018, .05, .15, 3, flare=1.1, seed=20, NU=18))
# 籠手：前腕に四枚。手首の一枚は大きく開く（籠手の袖口）
ax_f, out_f, fw_f = arm_frame(elR, hR)
for k, (t0, t1, ext, o1) in enumerate(((.06, .32, .11, .04), (.28, .54, .095, .036), (.5, .76, .085, .034), (.72, .98, .08, .055))):
    FL['forearm.R'].append(flame_lame(f'vamb{k}', elR, hR, t0, t1, -135, 135, .012, o1, ext, 8, flare=.6, seed=30 + k, NU=40))
# 手の甲：小さな焔
hf = skin.hand_frame(J, 'r')
hback = -hf['n']
for k, (u_, L) in enumerate(((.15, .07), (.45, .06), (.75, .05))):
    c = hR.lerp(J['r-finger-3-2'], u_) + hf['axis'] * (.012 * (k - 1))
    p, n = on_surface(ftree[0], c, hback, far=.2)
    d = -hf['d_hand'] * 1.0 + hback * .45 + WUP * .1
    o = flame(f'hand{k}', p - n * .003, d, hback, L, .024, curl=fr_.uniform(-.2, .2), seed=400 + k, K=7)
    FL['hand.R'].append(o)
FLAMES = {b: G.join(os_, 'fl_' + b.replace('.', '_')) for b, os_ in FL.items() if os_}
for o in FLAMES.values():
    G.setmat(o, FLAME)
log('焔の鎧', sum(len(v) for v in FL.values()), '枚')

# ================================================================ 灯：右の腰の、斜めの帯から吊るす（中で蒼い火が燃える）
import fetch_gear
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=fetch_gear.fetch(['wooden_lantern_01'])['wooden_lantern_01'])
imp = [o for o in bpy.data.objects if o not in before]
lam_b = []
for o in imp:
    if o.type != 'MESH':
        continue
    me = o.data.copy()
    me.transform(o.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(me)
    names = [m.name if m else '' for m in me.materials]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if 'glass' in names[f.material_index]], context='FACES')   # 硝子は焼けて割れ落ちた
    if bm.faces:
        m2 = bpy.data.meshes.new(o.name + 'body')
        bm.to_mesh(m2)
        lam_b.append(link(o.name + 'body', m2))
    bm.free()
    bpy.data.meshes.remove(me)
for o in imp:
    bpy.data.objects.remove(o)
lam_b = G.join(lam_b, 'lamp')
lam_b.data.materials.clear()
G.decimate(lam_b, .2)
zs = [v.co.z for v in lam_b.data.vertices]
LH = .3 * HEIGHT / 1.8
scl = LH / (max(zs) - min(zs))
ltop = Vector((sum(v.co.x for v in lam_b.data.vertices) / len(zs), sum(v.co.y for v in lam_b.data.vertices) / len(zs), max(zs)))
LA = rad(-102)                          # 右の腰の、少し後ろ（剣を握った右手の振りの邪魔にならない所）
dl = Vector((math.sin(LA), -math.cos(LA), 0))
hbt = tree(hbelt)[0]
h = hbt.ray_cast(Vector((0, yc0, hb_c.z - .025)) + dl * .7, -dl, .7)
lp0 = (h[0] if h[0] is not None else Vector((0, yc0, hb_c.z - .03)) + dl * .25) + dl * .012
ttree = tree(tass, sk)
zb_ = lp0.z - .06 - LH * .6
rb_ = max((A.cast([t_], Vector((0, yc0, zb_)), dl, .8) or .3) for t_ in ttree)
rl_ = Vector((lp0.x, lp0.y - yc0, 0)).length
tilt = math.atan2(max(0, rb_ + .09 - rl_), .06 + LH * .6)
Rl = Matrix.Rotation(-tilt, 4, Vector((0, 0, 1)).cross(dl))
hang = lp0 + (Rl @ Vector((0, 0, -.06)))
lam_b.data.transform(Matrix.Translation(hang) @ Rl @ Matrix.Scale(scl, 4) @ Matrix.Translation(-ltop))
G.setmat(lam_b, M['lamp'])
lchain = G.tube('lchain', [lp0, lp0.lerp(hang, .5) + dl * .004, hang], .005, seg=5)
G.setmat(lchain, M['iron'])
lring = disc('lring', lp0 + dl * .004, dl, .014, .006, seg=12, rings=((1, 0), (1, 1), (.6, 1), (.6, 0)))
G.setmat(lring, M['gold'])
# 蒼い火：灯の中で揺らめく。芯が白く、三枚の舌が絡む
fc = hang + Rl.to_3x3() @ Vector((0, 0, -LH * .62))
lflame = []
for k, (dx, dy, L) in enumerate(((0, 0, LH * .5), (.3, .2, LH * .36), (-.3, -.15, LH * .38))):
    lflame.append(flame(f'lfl{k}', fc + Rl.to_3x3() @ Vector((dx * .02, dy * .02, 0)), Rl.to_3x3() @ Vector((dx, dy, 1)), Rl.to_3x3() @ Vector((0, -1, 0)),
                        L, LH * .1, curl=.3 * (1 if k % 2 else -1), seed=500 + k, K=9, sec=6, th=.7))
lflame = G.join(lflame, 'lflame')
G.setmat(lflame, FLAME)
LAMP_PIVOT = lp0.copy()
log('灯', round(math.degrees(tilt), 1), '度')

# ================================================================ 黒い長剣：主人公の長剣（antique_estoc）と同じ形、一回り大きく


def socket_world(bone):
    h_, t_, _, _ = B[bone]
    fwd = (t_ - h_).normalized()
    upv = ROLLS[bone].normalized()
    x = upv.cross(fwd).normalized()
    upv = fwd.cross(x)
    return h_, x, fwd, upv


gh, gx, gf, gu = socket_world('grip.R')
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=fetch_gear.fetch(['antique_estoc'])['antique_estoc'])
imp = [o for o in bpy.data.objects if o not in before]
parts = []
for o in imp:
    if o.type == 'MESH' and o.name.startswith('antique_estoc'):
        me = o.data.copy()
        me.transform(o.matrix_world)
        parts.append(link('swp', me))
for o in imp:
    bpy.data.objects.remove(o)
sword = G.join(parts, 'sword')
sword.data.materials.clear()
G.decimate(sword, .3)
co = [v.co.copy() for v in sword.data.vertices]
zr = max(c.z for c in co) - min(c.z for c in co)
wide = sorted(co, key=lambda c: -abs(c.x))[:20]
gz = sorted(c.z for c in wide)[10]
SW_L = 1.32 * HEIGHT / 1.78 * 1.06          # 主人公の剣（1.32m）を体の大きさに合わせ、少し長く
s_ = SW_L / zr
GOFF = .15 * s_ / (1.32 / zr)               # 鍔から握りの中心まで（主人公の剣と同じ割合）
sword.data.transform(Matrix.Translation((0, 0, GOFF)) @ Matrix.Scale(s_, 4) @ Matrix.Translation((0, 0, -gz)))
Mw = Matrix(((gx.x, -gu.x, gf.x, gh.x), (gx.y, -gu.y, gf.y, gh.y), (gx.z, -gu.z, gf.z, gh.z), (0, 0, 0, 1)))
sword.data.transform(Mw)
G.setmat(sword, M['blade'])
log('長剣', round(SW_L, 2), 'm')

# 骨：剣は右手の子、灯は腰の子（ゲームが揺らす）
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb_ = arm.data.edit_bones.new('blade')
eb_.head, eb_.tail = gh, gh + gf * .15
eb_.parent = arm.data.edit_bones['hand.R']
eb_.use_deform = True
eb_.align_roll(gu)
eb_ = arm.data.edit_bones['lamp']
eb_.head, eb_.tail = LAMP_PIVOT, LAMP_PIVOT + Vector((0, 0, .1))
eb_.use_deform = True
bpy.ops.object.mode_set(mode='OBJECT')
for pb in arm.pose.bones:
    pb.rotation_mode = 'QUATERNION'

# ================================================================ 見えない体の面を消す
G.decimate(gl, .32)
G.decimate(bo, .5)
G.decimate(flarm, .6)
G.decimate(cloak, .6)
G.delete_faces(body, lambda c: G.classify(S, c)[0] not in ('head', 'neck') or (G.classify(S, c)[0] == 'neck' and c.z < neckz - .01))
G.decimate(body, .4)
if vrim:
    G.decimate(vrim, .5)

# ================================================================ 重み
skin.copy(wsrc, body)
skin.copy(wsrc, flarm)
skin.copy(wsrc, vest, smooth=1)
skin.copy(wsrc, vrim, smooth=1)
skin.copy(wsrc, coat, smooth=1)
skin.copy(wsrc, tr)
skin.copy(wsrc, bo)
skin.copy(wsrc, cf, allow={'shin.L', 'shin.R', 'thigh.L', 'thigh.R'})
for o in straps:
    skin.copy(wsrc, o, allow={'shin.L', 'shin.R', 'foot.L', 'foot.R'})
skin.copy(wsrc, gl)
skin.copy(wsrc, gc, allow={'forearm.L', 'hand.L'}, smooth=1)
for o in clasps:
    skin.copy(wsrc, o, allow={'chest', 'spine'})
for o in (bt, bk, lring):
    skin.rigid(o, 'hips')
skin.copy(wsrc, hbelt, allow={'hips', 'thigh.L', 'thigh.R'}, smooth=2, scale=lambda co, ws: {b: w * (1 if b == 'hips' else .25) for b, w in ws.items()})
for o in (lam_b, lchain, lflame):
    skin.rigid(o, 'lamp')
skin.rigid(sword, 'blade')
for b, o in FLAMES.items():
    skin.rigid(o, b)
skin.copy(wsrc, mk, allow={'head', 'neck'}, smooth=1)
skin.copy(wsrc, sc, allow={'neck', 'chest', 'head', 'shoulder.L', 'shoulder.R'}, smooth=2, scale=lambda co, ws: {b: w * (.3 if b == 'head' else 1) for b, w in ws.items()})
skin.copy(wsrc, cloak, allow={'chest', 'shoulder.L', 'upper_arm.L', 'forearm.L', 'hand.L', 'hips', 'thigh.L'}, smooth=6,
          scale=lambda co, ws: {b: w * {'chest': 1.0, 'shoulder.L': 1.0, 'upper_arm.L': .35, 'hips': 1.0, 'thigh.L': .22}.get(b, .2) for b, w in ws.items()})   # 腿は 2 割強だけ：踏み込みで脚を後ろへ引くと、裾が板のように跳ね上がる

# 片掛けの外套の揺れ：肩から裾まで、左の半身をぐるりと 7 本の鎖の骨（ゲームの中で遅れて揺れ、重さで垂れる）。
# 外套の裾は腰にはつけない：腰を前へ傾けたりひねったりすると、長い裾が板のように跳ね上がる。肩から吊って、重さで垂らす
MANTLE = skin.mantle_chains(arm, cloak, J['spine-1'].y + .02,
                            [(12, 'chest'), (40, 'chest'), (70, 'shoulder.L'), (100, 'shoulder.L'), (130, 'chest'), (162, 'chest'), (194, 'chest')],
                            J['l-shoulder'].z - .14, .3)
log('外套の鎖', len(MANTLE))


def hood_w(co, ws):
    if co.z > neckz - .02:
        return ws
    a = math.atan2(co.x, -(co.y - J['spine-1'].y))
    side = abs(math.sin(a)) ** 1.5
    low = up((J['l-shoulder'].z - .02 - co.z) / .12)
    out = {}
    for b, w in ws.items():
        if b.startswith('upper_arm'):
            w *= .6 * side * low
        elif b in ('head', 'neck'):
            w *= .3
        out[b] = w
    return out


skin.copy(wsrc, hm, allow={'head', 'neck', 'chest', 'spine', 'shoulder.L', 'shoulder.R', 'upper_arm.L', 'upper_arm.R'}, smooth=6, scale=hood_w)
skin.blend_copy(wsrc, sk, lambda co: .7 * up((yc0 - .02 - co.y) / .1) * up((topz - .08 - co.z) / .2), {'hips', 'thigh.L', 'thigh.R'})
skin.blend_copy(wsrc, sk, lambda co: .35 * up((abs(co.x) - .1) / .08) * up((.08 - abs(co.y - yc0)) / .08) * up((topz - .08 - co.z) / .2),
                {'hips', 'thigh.L', 'thigh.R'})
skin.copy(wsrc, tass, allow={'hips', 'thigh.L', 'thigh.R'}, smooth=3,
          scale=lambda co, ws: {b: w * (1 if b == 'hips' else .6 * up((waist - .1 - co.z) / .15)) for b, w in ws.items()})
for o in [eyes, brooch, jewel] + eyefl:
    skin.rigid(o, 'head' if o not in (brooch, jewel) else 'chest')
GLOW = eyefl + [jewel, lflame] + list(FLAMES.values())
MESHES = ([body, flarm, vest, vrim, bt, bk, coat, tr, bo, cf] + straps + [gl, gc] + clasps + [tass, hbelt, sk, cloak, mk, sc, hm, brooch, eyes,
          lam_b, lchain, lring, sword] + GLOW)
MESHES = [o for o in MESHES if o is not None]
for o in MESHES:
    skin.finish(o)
    nw = sum(1 for v in o.data.vertices if sum(g.weight for g in v.groups) < .5)
    if nw:
        log('重みのない頂点', o.name, nw)
bpy.data.objects.remove(wsrc)
bpy.context.view_layer.update()
arm['sockets'] = json.dumps(skin.sockets_extra(B, ROLLS))
log('重み')

tot = 0
for o in MESHES:
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    tot += n
    print('TRIS', o.name, n)
print('TRIS total', tot)
J['coat-bot'], J['skirt-c'] = Vector((0, 0, coat_bot)), Vector((0, yc0, topz))
J['cloak-ax'] = CA
J['brooch'] = bp
J['lamp-c'] = fc
J['sword-ax'] = gf
bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}
if os.environ.get('SAVE'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])


def stand(on=True):
    """確かめ用の姿勢：背を伸ばして胸を張り、わずかに顎を引いて見下ろす。右手は黒い長剣を下げて切っ先を前の床へ。左腕は外套の下で垂らす"""
    import pose as PZ
    for o in MESHES:
        if not o.modifiers.get('arm'):
            o.parent = arm
            m = o.modifiers.new('arm', 'ARMATURE')
            m.object = arm
    if not on:
        for pb in arm.pose.bones:
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
        bpy.context.view_layer.update()
        return
    sol = PZ.Solver(arm)
    gR = Vector((-.36, -.13, J['r-hand'].z + .1))       # 手は腰の脇、わずかに前。肘は軽く曲げて後ろへ逃がす
    tip = Vector((-.55, -1.45, .12))
    fR = (tip - gR).normalized()
    P = {'hips': {'r': (0, 0, -6)}, 'spine': (-2, 0, 2), 'chest': (-3, 0, 3), 'neck': (8, 0, 0), 'head': (8, -4, 0),
         'arm.R': {'grip': tuple(gR), 'fwd': tuple(fR), 'up': (-1, -.15, .3), 'elbow': (-.35, .9, 0), 'elbow_local': False},
         'fist.R': 1.0, 'fist.L': .5}
    for n, (q, loc) in sol.solve(P).items():
        pb = arm.pose.bones[n]
        pb.rotation_quaternion = q
        if loc is not None:
            pb.location = loc
    bpy.context.view_layer.update()


SH = dict(dist=5.4, h=1.4, tgt=1.15)
if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, **SH) for a in (0, 40, 90, 180, 270)]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.6, h=eye.z + .08, tgt=eye.z + .02, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_arm.png'), -70, dist=2.2, h=1.6, tgt=1.4, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_back.png'), 150, dist=3.0, h=1.5, tgt=1.2, lens=55))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
    stand(False)
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ================================================================ 質感：衣・革・金・剣・灯を一枚の絵に（焔・瞳・石は別：ゲームで光らせる）
import numpy as np
import texture as X, firstlamp_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
CLOTH = [o for o in MESHES if o not in GLOW]
DENS = {'body': .5, 'eyes': .5, 'flarm': 1.4, 'sword': 1.1, 'lamp': 1.2, 'brooch': 1.6, 'vest': 1.3, 'bucket': 1.5}
for i, o in enumerate(CLOTH):
    X.unwrap(o, 'keep' if o.name in ('body', 'eyes') else 'smart')
    if o.name not in ('body', 'eyes'):
        X.absorb_slivers(o)
    X.set_density(o, DENS.get(o.name, 1.0))
    X.offset_uv(o, 50.0 * i)
    for p in o.data.polygons:
        p.use_smooth = True
fl = X.join(CLOTH, 'firstlamp')
X.pack(fl, merge=True)
log('UV')
R = X.bake_maps(fl, TEX, ao_size=TEX // 2)
R['cov'] = R['M'] >= 0
names = [s_.material.name for s_ in fl.material_slots]
JJ = {k: list(v) for k, v in J.items()}
if os.environ.get('DUMP'):
    np.savez_compressed(os.environ['DUMP'], names=np.array(names), J=json.dumps(JJ),
                        edges=json.dumps(EDGES), **{k: v for k, v in R.items() if isinstance(v, np.ndarray)})
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='firstlamp_tex_')
os.makedirs(TD, exist_ok=True)
f_alb, f_nrm, f_orm = (os.path.join(TD, n_) for n_ in ('albedo.png', 'normal.png', 'orm.png'))
if os.environ.get('REUSE') and all(os.path.exists(f_) for f_ in (f_alb, f_nrm, f_orm)):
    log('描いた絵を使い回す', TD)      # 試し用：形と UV が同じなら、前に描いた絵をそのまま使う（描くのに 10 分かかるため）
else:
    col_c, hgt, rough, metal, burn = firstlamp_paint.paint(R, names, JJ, tex=fetch_tex.fetch(), edges=EDGES)
    log('描く')
    texel = 1.7e-3 * 2048 / TEX
    f_alb = X.save(col_c, f_alb)
    f_nrm = X.save(X.height_to_normal(hgt, texel), f_nrm, srgb_=False)
    # ORM の R（陰の欄）は使わない：蒼い炎の脈の目印を入れる（ゲームが脈打たせて光らせる）
    f_orm = X.save(np.stack([burn, rough, metal], -1), f_orm, srgb_=False)
for i in range(len(fl.material_slots) - 1, 0, -1):
    fl.active_material_index = i
    bpy.context.view_layer.objects.active = fl
    bpy.ops.object.material_slot_remove()
for p in fl.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('firstlamp')
m.use_nodes = True
nt = m.node_tree
bs = nt.nodes['Principled BSDF']


def timg(path, cs):
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = cs
    t = nt.nodes.new('ShaderNodeTexImage')
    t.image = im
    return t


ta = timg(f_alb, 'sRGB')
nt.links.new(ta.outputs['Color'], bs.inputs['Base Color'])
to = timg(f_orm, 'Non-Color')
spc = nt.nodes.new('ShaderNodeSeparateColor')
nt.links.new(to.outputs['Color'], spc.inputs[0])
nt.links.new(spc.outputs[1], bs.inputs['Roughness'])
nt.links.new(spc.outputs[2], bs.inputs['Metallic'])
# 確かめ用の絵では、蒼い炎の脈を光らせて見せる（ゲームでは脈打たせる）
em = nt.nodes.new('ShaderNodeMapRange')      # 0.55 より下（後半だけ燃える所）は光らせない
em.inputs['From Min'].default_value = .55
em.inputs['From Max'].default_value = 1.0
em.inputs['To Min'].default_value = 0
em.inputs['To Max'].default_value = 4.0
nt.links.new(spc.outputs[0], em.inputs['Value'])
nt.links.new(em.outputs['Result'], bs.inputs['Emission Strength'])
bs.inputs['Emission Color'].default_value = (.12, .45, 1, 1)
tn = timg(f_nrm, 'Non-Color')
nm_ = nt.nodes.new('ShaderNodeNormalMap')
nt.links.new(tn.outputs['Color'], nm_.inputs['Color'])
nt.links.new(nm_.outputs['Normal'], bs.inputs['Normal'])
m.use_backface_culling = False
fl.material_slots[0].material = m
MESHES = [fl] + GLOW
log('素材')

if RENDER and (STAGE == 'tex' or os.environ.get('FINREN')):      # 全部を作るときは、質感の絵は撮らない（FINREN=1 で撮る）
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    if os.environ.get('SAVETEX'):     # 試し用：質感を貼って姿勢を付けた状態を保存（描き直した絵を読み直して撮るだけで確かめられる）
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVETEX']))
    fs = [studio.shoot(os.path.join(RENDER, f'fin_{a:03d}.png'), a, **SH) for a in (0, 40, 90, 180, 300)]
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 20, dist=1.4, h=eye.z + .08, tgt=eye.z + .02, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_arm.png'), -70, dist=2.2, h=1.6, tgt=1.4, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_back.png'), 150, dist=3.0, h=1.5, tgt=1.2, lens=55))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    studio.shoot(os.path.join(RENDER, 'fin_low.png'), 18, dist=2.6, h=.85, tgt=1.5, lens=24, res=(900, 1200))
    for nm2, ang, d_, h_, t_ in (('detail_front', 15, 2.2, 1.55, 1.4), ('detail_lamp', -95, 1.5, .95, .85), ('detail_head', 25, 1.1, eye.z + .12, eye.z - .05)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    stand(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ================================================================ 骨に結び、動きを作る
# ゲームは「骨入りの形」を一つだけ読むので、衣・革・金・剣・灯・焔・瞳を一つにまとめる（素材は firstlamp・glow・jewel・flame）。
# 焔の熱さ（heatuv の u）は、焔の形の唯一の UV にしておく：ゲームは TEXCOORD_0 だけを読み、焔の素材は uv.x を熱さとして使う
import pose as PZ, firstlamp_anim
for o in GLOW:      # 素材の付いていない光る物は、焔（熱さの UV がある物）か瞳の芯の素材にする（一つにまとめたとき、空の素材が残らないように）
    if not o.material_slots or any(ms.material is None for ms in o.material_slots):
        log('素材のない光る物', o.name)
        o.data.materials.clear()
        o.data.materials.append(FLAME if 'heatuv' in o.data.uv_layers else EYE)
    uvs = o.data.uv_layers
    if 'heatuv' in uvs:
        for l in [l for l in uvs if l.name != 'heatuv']:
            uvs.remove(l)
        uvs['heatuv'].name = fl.data.uv_layers[0].name
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
    o.parent = None
for pb in arm.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
    pb.scale = (1, 1, 1)
bpy.ops.object.select_all(action='DESELECT')
for o in MESHES:
    o.select_set(True)
bpy.context.view_layer.objects.active = fl
bpy.ops.object.join()
fl = bpy.context.view_layer.objects.active
fl.name = 'firstlamp'
skin.finish(fl)
skin.bind([fl], arm)
log('まとめ', [s_.material.name for s_ in fl.material_slots], [l.name for l in fl.data.uv_layers], sum(len(p.vertices) - 2 for p in fl.data.polygons))
scn = bpy.context.scene
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = firstlamp_anim.build(arm, SOL)
arm['loco'] = json.dumps({k: round(v, 3) for k, v in firstlamp_anim.LOCO.items()})
arm.animation_data.action = acts['idle']
log('動き', len(acts))

bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
fl.select_set(True)
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUT), export_format='GLB', use_selection=True, export_animations=True,
                          export_animation_mode='ACTIONS', export_force_sampling=True, export_frame_step=2,
                          export_optimize_animation_size=True, export_skins=True, export_yup=True, export_apply=False,
                          export_def_bones=False, export_texcoords=True, export_normals=True, export_vertex_color='NONE',
                          export_reset_pose_bones=True, export_image_format='WEBP', export_image_quality=80, export_extras=True,
                          export_tangents=False, export_materials='EXPORT')
log('書き出し', OUT, os.path.getsize(OUT) // 1024, 'KB')

if RENDER:
    import studio
    fs = []
    for nm_, u, ang in firstlamp_anim.SHOTS:
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        bpy.context.view_layer.update()
        fs.append(studio.shoot(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, dist=7.0, h=1.7, tgt=1.25))
    studio.sheet(fs, 6, os.path.join(RENDER, 'anim.png'))
    arm.animation_data.action = acts['idle']
    scn.frame_set(0)
    log('絵（動き）')
