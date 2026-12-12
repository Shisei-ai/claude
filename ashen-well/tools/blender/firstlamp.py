"""宿敵その四「最初の灯持ち」を組み立てる：素体（背の高い、均整の取れた灯持ち）→ 主人公と同じ装い（胴着・外套・覆面・頭巾）を黒く焼いて
→ 焼け落ちた左の袖と、炭になった左腕（長い鉤爪）→ 頭巾ごと頭に食い込む鉄の冠 → 腰の黒い火の灯 → 主人公と同じ形の黒い長剣
→ 骨と重み → 質感 → GLB
使い方：python firstlamp.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（質感を作らない）。CLAY=1 で形の絵を撮る
  STAGE=tex  質感まで（骨の動きは作らない）
素体と体つきの差分は MakeHuman（CC0）。灯と長剣は主人公と同じ Poly Haven（CC0）の wooden_lantern_01 と antique_estoc（形だけ借り、色は描き直す）。
目指すところは DESIGN-boss-models.md の「最初の灯持ち」。

形の考え方
- 「同じ道を先に歩いた者」：装いの作り（長い革の外套・前の開き・裾の切れ込み・覆面・目深な頭巾と肩掛け・斜めの吊り帯・長靴の三本の留め帯）は
  主人公とまったく同じ。ただし全部が黒く焼け、縁は燃え残りの火で縁取られ、裾は炎の舌のような長さの違う帯に焼け裂けている
- 輪郭の目印：頭巾の上から頭に食い込んだ鉄の冠。長さの違う鍛えた棘が外へ開き、少し傾いている。暗い中でも棘の冠の影で分かる
- 人ならざる者のしるし：左の袖は肘の上で焼け落ち、その先の腕は炭になっている（前腕と指が長く、指先は黒い鉤爪。割れ目の奥に残り火）。
  頭巾の奥の闇に、残り火の目が二つ
- 持ち物：主人公の長剣と同じ形の黒い長剣（右手）。腰の左に、黒い火の灯
- 後半：灯の黒い火が左腕を呑み、腕そのものが火になる（燃える所の目印を ORM の R に入れる：左腕と、外套の燃え残りの縁）"""
import sys, os, math, time, random, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree
import human, fetch_mh, garment as G, skin, armor as A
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

# 体つき：背が高く、細身で均整の取れた男（主人公より頭身が高い）。筋肉は付けすぎない（外套の線をすっきりさせる）
MIX = {'caucasian-male-young': .8, 'asian-male-young': .2,
       'universal-male-young-averagemuscle-minweight': .6,
       'male-young-averagemuscle-averageweight-maxheight': .8,
       'male-young-averagemuscle-averageweight-idealproportions': 1.0}
reset()
fetch_mh.fetch()
H = human.load(fetch_mh.CACHE, MIX)
human.repose(H, arm_down=22)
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


def char_left_arm(K=1.13, R=.8, FS=.55):
    """左の前腕を肘から K 倍に伸ばし、骨の線へ寄せて R 倍に細くする（炭になって縮んだ筋と骨）。
    指は付け根から先を 1+FS 倍に伸ばす（鉤爪の指）。上腕の下半分も肘へ向けてなめらかに細くする"""
    V = H['V']
    el, wr, sh = Vector(J['l-elbow']), Vector(J['l-hand']), Vector(J['l-shoulder'])
    ax = (wr - el).normalized()
    ua = (el - sh).normalized()
    k1 = Vector(J['l-finger-3-2'])
    dh = (Vector(J['l-finger-3-4']) - wr).normalized()
    wr2 = el + (wr - el) * K
    for i in range(len(V)):
        p = Vector(V[i])
        if p.x < .1:
            continue
        k, t = G.classify(S, p)
        if k == 'farm.L':
            a = (p - el).dot(ax)
            r = p - el - ax * a
            q = el + ax * a * K + r * R
        elif k == 'hand.L':
            rel = p - wr
            a2 = rel.dot(dh) - (k1 - wr).dot(dh)
            if a2 > 0:
                rel = rel + dh * a2 * FS
            q = wr2 + rel * (1 - (1 - R) * .5)
        elif k == 'uarm.L':
            a = (p - sh).dot(ua)
            r = p - sh - ua * a
            f = 1 - (1 - R) * sstep(.45, 1, t)
            q = sh + ua * a + r * f
        else:
            continue
        V[i] = tuple(q)
    rejoint()


char_left_arm()
J = H['J']
S = G.skeleton(J)
shrink_head()
J = H['J']
S = G.skeleton(J)
HEIGHT = float(H['V'][:, 2].max())
log('素体', 'height', round(HEIGHT, 3))

# 色（形の絵で形が読める程度に。質感の段で焼け焦げた色に描き直す）
C = {'skin': 0x050505, 'char': 0x2a2420, 'claw': 0x0e0c0b, 'vest': 0x2e241d, 'trou': 0x2a2826, 'boot': 0x221b16, 'glove': 0x231c16,
     'leather': 0x30251d, 'belt': 0x281e16, 'metal': 0x55524c, 'iron': 0x3c3a37, 'mask': 0x262421, 'coat': 0x2c2a26, 'hood': 0x2a2825,
     'blade': 0x1c1c1e, 'lamp': 0x3a332b, 'glass': 0x1a1816}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
for k in ('metal', 'iron', 'blade'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .85
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .45
for k in ('boot', 'glove', 'leather', 'belt'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .6


def glow_mat(name, col, emit, k=8):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Emission Color'].default_value = (*emit, 1)
    b.inputs['Emission Strength'].default_value = k
    return m


EMB = glow_mat('glow', (1, .55, .2), (1, .5, .16))          # 残り火の目（ゲームでは光る素材に差し替える）
BFIRE = glow_mat('bfire', (.02, .015, .03), (.12, .05, .2), 3)   # 灯の黒い火（ゲームでは黒い炎の素材に差し替える）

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


# ---------- 体：頭と首（頭巾の奥の闇）----------
body = human.make(H, 'body', {'body'})
G.setmat(body, M['skin'])

# ---------- 炭になった左腕：上腕の半ばから指先まで。焦げて割れた樹皮のような表面 ----------
larm = human.make(H, 'larm', {'body'}, G.region(S, {'uarm.L': (.3, 1), 'farm.L': (0, 1), 'hand.L': (0, 1)}))
G.noise_push(larm, .0035, 34, 5)        # 焼けて縮んだ筋の凹凸
G.noise_push(larm, .0015, 120, 6)
G.setmat(larm, M['char'])
# 鉤爪：指の先から、黒く長く尖って前へ曲がる
claws = []
for f in range(1, 6):
    a3, a4 = J[f'l-finger-{f}-3'], J[f'l-finger-{f}-4']
    d = (a4 - a3).normalized()
    nrm = (J['l-finger-3-1'] - J['l-hand']).cross(J['l-finger-2-1'] - J['l-finger-5-1']).normalized()
    L = .05 if f == 1 else .065
    pts = [a4 - d * .006 + (d * L * t - nrm * .012 * t * t) for t in (i / 6 for i in range(7))]
    o = G.tube(f'claw{f}', pts, [.0062 * (1 - t) ** .8 + .0006 for t in (i / 6 for i in range(7))], seg=6)
    G.setmat(o, M['claw'])
    claws.append(o)
log('炭の腕')

# ---------- 胴着 ----------
vest = human.make(H, 'vest', {'helper-tights'}, G.region(S, {'pelvis': (.35, 1), 'spine': (0, 1), 'chest': (0, .92), 'clav.*': (0, .45)}))
G.smooth(vest, 8, .6)
G.inflate(vest, .012)
G.push_from(vest, body, .01)
G.solidify(vest, .004)
G.setmat(vest, M['vest'])
bt = human.make(H, 'belt', {'helper-tights'}, lambda p: abs(p.z - (waist - .045)) < .026 and G.classify(S, p)[0] in ('pelvis', 'spine'))
G.smooth(bt, 2, .5)
G.inflate(bt, .02)
G.push_from(bt, vest, .005)
G.solidify(bt, .008)
G.setmat(bt, M['belt'])
fy = min(v.co.y for v in bt.data.vertices if abs(v.co.x) < .02)
bk = G.box('buckle', Vector((0, fy - .004, waist - .045)), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)), .024, .004, .022)
G.setmat(bk, M['metal'], False)
log('胴着')

# ---------- 外套の胴と袖。左の袖は肘の上で焼け落ちている ----------
coat = human.make(H, 'coat', {'helper-tights'}, G.region(S, {'pelvis': (.5, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                           'uarm.*': (0, 1), 'farm.R': (0, .8), 'neck': (0, .12)}))
G.smooth(coat, 10, .6)
G.inflate_steps(coat, lambda p: .028 if G.classify(S, p)[0] in TORSO + ('clav.L', 'clav.R') else .023)
G.push_from(coat, body, .022)
G.push_from(coat, larm, .02)
G.push_from(coat, bt, .007)
G.smooth(coat, 1, .3)


def burnt_sleeve(c):
    """左の袖の焼け落ちた縁：上腕の半ばあたりで、炎の舌のように長さが揃わない"""
    k, t = G.classify(S, c)
    if k == 'farm.L':
        return True
    if k != 'uarm.L':
        return False
    a = math.atan2(c.y - J['l-elbow'].y, c.z - J['l-elbow'].z)
    lim = .5 + .16 * math.sin(a * 3 + 1.3) + .1 * noise.noise(c * 22)
    return t > lim


G.delete_faces(coat, burnt_sleeve)
ycut = J['spine-1'].y - .03
zo_top, zo_bot = J['spine-1'].z + .05, waist - .06


def open_w(z):
    if z > zo_top:
        return -1
    return .08 * (zo_top - z) / (zo_top - zo_bot)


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


def edge_pts(ob, step=.003):
    """布の縁（焼け残りの縁）に沿って点を並べる。質感で「縁からの距離」を測る（燃え残りの火の縁取り）"""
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


EDGES = {'coat': edge_pts(coat)}
G.solidify(coat, .013)
G.setmat(coat, M['coat'])
coat_bot = min(v.co.z for v in coat.data.vertices if abs(v.co.x) < .2)
log('外套（胴）', round(coat_bot, 3))

# ---------- ズボン・長靴（主人公と同じ：折り返しと三本の留め帯）----------
tr = human.make(H, 'trousers', {'helper-tights'}, G.region(S, {'thigh.*': (0, 1), 'shin.*': (0, .55), 'pelvis': (0, .5)}))
G.smooth(tr, 3, .5)
G.inflate(tr, .009)
G.push_from(tr, body, .007)
G.setmat(tr, M['trou'])
bo = human.make(H, 'boots', {'helper-tights'}, G.region(S, {'shin.*': (.07, 1), 'foot.*': (0, 1)}))
G.smooth(bo, 6, .5)
G.inflate_fn(bo, lambda p: .017 if p.z > .12 else .012)
G.push_from(bo, body, .013)
G.push_from(bo, tr, .004)
top = max(v.co.z for v in bo.data.vertices)
for v in bo.data.vertices:
    if v.co.z < .022:
        v.co.z = max(0.0, v.co.z - .01)
G.solidify(bo, .006)
G.setmat(bo, M['boot'])
cf = human.make(H, 'bootcuff', {'helper-tights'}, G.region(S, {'shin.*': (.05, .2)}))
G.smooth(cf, 4, .5)
G.inflate(cf, .021)
G.push_from(cf, bo, .005)
for v in cf.data.vertices:
    kx = J['l-knee'] if v.co.x > 0 else J['r-knee']
    c = Vector((kx.x, kx.y, v.co.z))
    k = up((v.co.z - (top - .09)) / .09)
    v.co += (v.co - c).normalized() * .012 * k
G.solidify(cf, .006)
G.setmat(cf, M['boot'])
straps = []
for s, L in (('l', 'L'), ('r', 'R')):
    kn, an = J[f'{s}-knee'], J[f'{s}-ankle']
    for t in (.42, .6, .78):
        cc = kn.lerp(an, t)
        rb = G.ring_band(f'bstrap{L}{t}', bo, cc, kn - an, .022, lift=.003)
        G.solidify(rb, .004)
        G.setmat(rb, M['belt'])
        straps.append(rb)
        sx = 1 if s == 'l' else -1
        out = Vector((sx, -.35, 0)).normalized()
        tb = BVHTree.FromObject(bo, bpy.context.evaluated_depsgraph_get())
        h = tb.ray_cast(cc + out * .12, -out, .12)
        p = (h[0] if h[0] is not None else cc + out * .06) + out * .008
        ax_ = (kn - an).normalized()
        bb = G.box(f'bbuckle{L}{t}', p, out.cross(ax_).normalized(), out, ax_, .011, .003, .013)
        G.setmat(bb, M['metal'], False)
        straps.append(bb)
log('脚')

# ---------- 長手袋：右手だけ（左は炭の腕）----------
gl = human.make(H, 'gloves', {'body'}, G.region(S, {'hand.R': (0, 1), 'farm.R': (.92, 1)}))
G.inflate(gl, .0025)
G.setmat(gl, M['glove'])
gc = human.make(H, 'gauntlet', {'helper-tights'}, G.region(S, {'farm.R': (.42, .97)}))
G.smooth(gc, 4, .5)
G.inflate_fn(gc, lambda p: .011 + .03 * (1 - up((G.classify(S, p)[1] - .42) / .55)) ** 1.5)
G.push_from(gc, coat, .005)
G.solidify(gc, .005)
G.setmat(gc, M['glove'])
e_, h_ = J['r-elbow'], J['r-hand']
wr = G.ring_band('wstrapR', gc, e_.lerp(h_, .8), h_ - e_, .016, R=.09, lift=.003)
G.solidify(wr, .004)
G.setmat(wr, M['belt'])
# 左の上腕：焼け残った革紐が、炭の腕に食い込んで巻きついている
lb_ = J['l-shoulder'].lerp(J['l-elbow'], .78)
lwr = G.ring_band('lstrap', larm, lb_, J['l-elbow'] - J['l-shoulder'], .02, R=.1, lift=.002)
G.solidify(lwr, .004)
G.setmat(lwr, M['belt'])
log('手')

# ---------- 外套の裾：腰から脛まで（主人公より長い）。前は開き、後ろに切れ込み。裾は焼けて、炎の舌のような帯に裂ける ----------
dg = bpy.context.evaluated_depsgraph_get()
legcol = human.make(H, 'legcol', {'body'}, G.region(S, {'pelvis': (0, 1), 'thigh.*': (0, 1), 'shin.*': (0, 1), 'foot.*': (0, 1)}), uv=False)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
trees = [BVHTree.FromObject(o, dg) for o in (vest, bt, legcol)]
NS, NR = 64, 44
topz, botz = coat_bot + .04, .17
yc0 = J['pelvis'].y + .01


def r_in(z, a):
    d = Vector((math.sin(a), -math.cos(a), 0))
    c = Vector((0, yc0, z))
    best = 0
    for t in trees:
        h = t.ray_cast(c + d * .6, -d, .6)
        if h[0] is not None:
            best = max(best, (h[0] - c).length)
    return best or .12


rnd = random.Random(17)
ph = [rnd.uniform(0, 6.3) for _ in range(3)]
radr = []
for r in range(NR):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
    gap = math.radians(2 * math.degrees(math.atan2(open_w(min(z, zo_bot)) + .012, .17)) + 16 * t)
    row = []
    for i in range(NS):
        a = gap / 2 + (2 * math.pi - gap) * i / (NS - 1)
        b0 = r_in(z, a) + .022
        if radr:
            b0 = max(b0, radr[-1][i][1])
        row.append([a, b0])
    for _ in range(2):
        rr = [q[1] for q in row]
        for i in range(1, NS - 1):
            row[i][1] = (rr[i - 1] + 2 * rr[i] + rr[i + 1]) / 4
    radr.append(row)
# 焼け裂けた裾：列ごとに残る長さが違う（2〜4 列ずつの帯。帯の先は細る）
cut = []
i = 0
while i < NS:
    w = rnd.randint(2, 4)
    keep = NR - 1 - int(rnd.uniform(0, 1) ** 1.3 * 15)
    cut += [keep] * w
    i += w
cut = cut[:NS]
bm = bmesh.new()
V_ = []
for r, row in enumerate(radr):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
    ring = []
    for a, b0 in row:
        back = max(0.0, -math.cos(a))
        fold = (.5 * math.sin(a * 9 + ph[0] + .8 * math.sin(a * 3 + ph[1])) + .5 * math.sin(a * 5 + ph[2])) * (.032 + .012 * back)
        rr = b0 + .07 * t ** 1.4 + fold * min(1.0, t / .45) ** 1.2
        ring.append(bm.verts.new((math.sin(a) * rr, -math.cos(a) * rr + yc0, z + .01 * math.sin(a * 7 + ph[1]) * t)))
    V_.append(ring)
vent_z = J['pelvis'].z - .26
for r in range(NR - 1):
    zr = topz - (topz - botz) * (r + 1) / (NR - 1)
    for i in range(NS - 1):
        if i == (NS - 1) // 2 and zr < vent_z:
            continue
        if r >= min(cut[i], cut[i + 1]):
            continue
        # 焼け穴：裾の下半分に、まばらに
        if r > NR * .45 and noise.noise(Vector((i * .55, r * .5, 3.1))) > .42:
            continue
        bm.faces.new((V_[r][i], V_[r][i + 1], V_[r + 1][i + 1], V_[r + 1][i]))
me = bpy.data.meshes.new('skirt')
bm.to_mesh(me)
bm.free()
sk = link('skirt', me)
bpy.data.objects.remove(legcol)
scn = bpy.context.scene
# 鎖の骨は格子の番号（行×列）で重みをつけるので、焼け落ちて浮いた頂点を消すのはそのあと
CHAINS = skin.cloak_chains(arm, sk, NR, NS, rows=(.06, .36, .66, 1.0), parent='hips')
bm = bmesh.new()
bm.from_mesh(sk.data)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
bm.to_mesh(sk.data)
bm.free()
A.relax_boundary(sk, iters=4, fac=.4, jag=.006, seed=3)     # 焼け裂けた縁の階段をならし、少し乱す
G.decimate(sk, .45)
EDGES['coat'] += edge_pts(sk)
G.solidify(sk, .014)
G.setmat(sk, M['coat'])
log('外套（裾）')

# ---------- 覆面 ----------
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

# ---------- 斜めの吊り帯 ----------
pa, pb_ = J['r-clavicle'] * .3 + J['r-shoulder'] * .7 + Vector((0, 0, .05)), J['l-upper-leg'] + Vector((.06, 0, .05))
nrm = (pb_ - pa).cross(Vector((0, 1, 0))).normalized()
sp = G.ribbon('strap', [coat, vest], (pa + pb_) / 2, nrm, .045, lift=.008, bridge=4)
G.solidify(sp, .005)
G.setmat(sp, M['leather'])
log('帯')

# ---------- 目深な頭巾と肩掛け：主人公より長く、裾は焼けてさらにぼろぼろ ----------
headtop = max(v.co.z for v in body.data.vertices)
hm = G.hood_mantle('hood', J, [body, mk, sc, coat, vest, sp, larm], headtop + .045, neckz - .33, NZ=56, NA=72,
                   open_top=eye.z + .05, open_bot=J['jaw'].z - .045, open_half=44, mantle_gap=12, off_head=.04, off_back=.035,
                   brim=.045, brim_droop=.04, brim_pow=.3, brim_fall=.13, brim_side=.3, folds=.018, off_low=.022, tatter=.17, tatter_zone=.15,
                   slits=22, holes=0, seed=29, ridge=.05, ridge_w=.11, ridge_from=eye.z + .02, peak=.05, hug=.85, bridge=3)
A.relax_boundary(hm, iters=5, fac=.45, jag=.007, seed=8)      # 焼け裂けた裾の角をならし、少し乱す
G.decimate(hm, .45)

# ---------- 鉄の冠：頭巾の上から頭に食い込む ----------
# 冠の輪は少し傾く（左へ下がり、前へ下がる）。輪の高さで頭巾を内へ締めつけ、その上下は布が押し出されて膨らむ
CN = Matrix.Rotation(rad(-7), 3, 'Y') @ Matrix.Rotation(rad(5), 3, 'X') @ Vector((0, 0, 1))
CC = Vector((0, J['head'].y + .012, eye.z + .085))
cu = Vector((1, 0, 0)) - CN * CN.x
cu.normalize()
cv = CN.cross(cu).normalized()          # 輪の面の中で、cu と直角（おおよそ前 -Y の逆向き）
htree = BVHTree.FromObject(hm, bpy.context.evaluated_depsgraph_get())
NA_C = 64
cr = []
for j in range(NA_C):
    a = math.tau * j / NA_C
    d = cu * math.cos(a) + cv * math.sin(a)
    h = htree.ray_cast(CC + d * .5, -d, .5)
    cr.append((h[0] - CC).length if h[0] is not None else .13)
for _ in range(6):                      # 鍛えた鉄の輪：頭巾のしわを拾わず、なめらかに
    cr = [(cr[j - 1] + 2 * cr[j] + cr[(j + 1) % NA_C]) / 4 for j in range(NA_C)]
BAND_LO, BAND_HI, BITE = -.026, .034, .013


def crown_r(d):
    a = math.atan2(d.dot(cv), d.dot(cu)) % math.tau
    f = a / math.tau * NA_C
    j0 = int(f) % NA_C
    w = f - int(f)
    return cr[j0] * (1 - w) + cr[(j0 + 1) % NA_C] * w


for v in hm.data.vertices:
    p = v.co
    if p.z < eye.z - .02:
        continue
    hh = (p - CC).dot(CN)
    rv = p - CC - CN * hh
    if rv.length < 1e-4:
        continue
    d = rv.normalized()
    ring = crown_r(d)
    if rv.length < ring - .05:
        continue
    pinch = sstep(BAND_LO - .012, BAND_LO + .004, hh) * sstep(BAND_HI + .012, BAND_HI - .004, hh)
    bulge = (math.exp(-((hh - BAND_HI - .02) / .014) ** 2) + .7 * math.exp(-((hh - BAND_LO + .018) / .012) ** 2))
    v.co = p + d * (-BITE * pinch + .006 * bulge)
_bm = bmesh.new()
_bm.from_mesh(hm.data)
for e in _bm.edges:
    if (not e.is_boundary and all(abs(v.co.x) < .006 for v in e.verts) and min(v.co.z for v in e.verts) > eye.z + .04
            and e.calc_face_angle(0) > math.radians(14)):
        e.smooth = False
_bm.to_mesh(hm.data)
_bm.free()
EDGES['hood'] = edge_pts(hm)
G.solidify(hm, .007)
G.setmat(hm, M['hood'])

crown = []
rin = [r_ - BITE - .003 for r_ in cr]
rows = []
for hh, ro in ((BAND_LO, .0), (BAND_HI, .0), (BAND_HI + .004, .006), (BAND_HI, .019), (BAND_LO, .019), (BAND_LO - .003, .007), (BAND_LO, .0)):
    row = []
    for j in range(NA_C):
        a = math.tau * j / NA_C
        d = cu * math.cos(a) + cv * math.sin(a)
        dent = .0025 * noise.noise(Vector((math.cos(a) * 3, math.sin(a) * 3, hh * 40)))   # 鎚で打った歪み
        row.append(CC + CN * hh + d * (rin[j] + ro + dent))
    rows.append(row)
band = A.grid_mesh('crownband', rows, wrap=True)
crown.append(band)
# 棘：鍛えた四角い棘。長さはふぞろいで、外へ開き、先は少し外へ反る。一本は折れている
crnd = random.Random(41)
NSP = 9
SPL = [.2, .12, .17, .06, .15, .11, .16, .13, .18]   # 正面から時計回り。高い・低いが交互の冠の形。4 本目は折れている
for k in range(NSP):
    a = -math.pi / 2 + math.tau * k / NSP + crnd.uniform(-.08, .08)
    d = cu * math.cos(a) + cv * math.sin(a)
    d = Vector((d.x, d.y, d.z))
    front = max(0.0, -d.y)                       # 正面ほど 1
    Ls = SPL[k] * (1 + crnd.uniform(-.08, .08))
    r0 = crown_r(d) - BITE + .008
    base = CC + CN * (BAND_HI - .006) + d * r0
    lean = rad(18 + 14 * (1 - front) + crnd.uniform(-4, 4))
    dir0 = (CN * math.cos(lean) + d * math.sin(lean)).normalized()
    pts, rs = [], []
    for i in range(8):
        t = i / 7
        q = base + dir0 * Ls * t + d * .025 * t * t * Ls / .2
        pts.append(q)
        rs.append(.017 * (1 - t) ** 1.1 + .0009 if k != 3 or t < .9 else .011)
    o = G.tube(f'spike{k}', pts, rs, seg=4)
    crown.append(o)
# 鋲と、下の縁から頭巾へ打ち込まれた短い歯
for k in range(14):
    a = math.tau * k / 14 + .11
    d = cu * math.cos(a) + cv * math.sin(a)
    r0 = crown_r(d) - BITE + .011
    crown.append(sphere(f'rivet{k}', CC + CN * ((BAND_LO + BAND_HI) / 2) + d * r0, .0055, seg=(6, 4)))
    q0 = CC + CN * (BAND_LO + .004) + d * (r0 - .004)
    crown.append(G.tube(f'tooth{k}', [q0, q0 - CN * .016 - d * .004, q0 - CN * .03 - d * .01], [.0055, .003, .0005], seg=3))
crown = G.join(crown, 'crown')
G.setmat(crown, M['iron'])
log('頭巾と冠')

# ---------- 頭巾の奥：残り火の目 ----------
embers = []
for s in ('l', 'r'):
    E_ = J[f'{s}-eye']
    o = sphere('ember' + s, E_ + Vector((0, -.015, .001)), .0058, 1.6, .7, .65, seg=(10, 6))
    G.setmat(o, EMB)
    embers.append(o)
eyes = human.make(H, 'eyes', {'helper-l-eye', 'helper-r-eye'})
G.setmat(eyes, M['skin'])

# ---------- 腰の灯：主人公と同じ灯（wooden_lantern_01）。焼けて黒く、中で黒い火が燃える ----------
import fetch_gear
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=fetch_gear.fetch(['wooden_lantern_01'])['wooden_lantern_01'])
imp = [o for o in bpy.data.objects if o not in before]
lam_b, lam_g = [], []
for o in imp:
    if o.type != 'MESH':
        continue
    me = o.data.copy()
    me.transform(o.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(me)
    names = [m.name if m else '' for m in me.materials]
    for kind, dst in (('glass', lam_g), ('body', lam_b)):
        b2 = bm.copy()
        bmesh.ops.delete(b2, geom=[f for f in b2.faces if (('glass' in names[f.material_index]) != (kind == 'glass'))], context='FACES')
        if b2.faces:
            m2 = bpy.data.meshes.new(o.name + kind)
            b2.to_mesh(m2)
            dst.append(link(o.name + kind, m2))
        b2.free()
    bm.free()
    bpy.data.meshes.remove(me)
for o in imp:
    bpy.data.objects.remove(o)
lam_b = G.join(lam_b, 'lamp')
for o in lam_g:                      # 硝子は焼けて割れ落ちている（中の黒い火が枠のあいだから見える）
    bpy.data.objects.remove(o)
lam_b.data.materials.clear()
G.decimate(lam_b, .2)
zs = [v.co.z for v in lam_b.data.vertices]
LH = .3 * HEIGHT / 1.8
scl = LH / (max(zs) - min(zs))
ltop = Vector((sum(v.co.x for v in lam_b.data.vertices) / len(zs), sum(v.co.y for v in lam_b.data.vertices) / len(zs), max(zs)))
lcen = Vector((ltop.x, ltop.y, (max(zs) + min(zs)) / 2))
# 帯の左、少し前から短い鎖で吊るす。裾は下で外へ広がるので、灯の胴が裾の外面に触れるまで外へ傾ける
lp0 = None
btree = BVHTree.FromObject(bt, bpy.context.evaluated_depsgraph_get())
dl = Vector((math.sin(rad(58)), -math.cos(rad(58)), 0))
h = btree.ray_cast(Vector((0, yc0, waist - .06)) + dl * .6, -dl, .6)
lp0 = (h[0] if h[0] is not None else Vector((0, yc0, waist - .06)) + dl * .2) + dl * .01
sktree = BVHTree.FromObject(sk, bpy.context.evaluated_depsgraph_get())
zb_ = lp0.z - .06 - LH * .6
h = sktree.ray_cast(Vector((0, yc0, zb_)) + dl * .7, -dl, .7)
rb_ = (Vector((h[0].x, h[0].y - yc0, 0)).length if h[0] is not None else .3)
rl_ = Vector((lp0.x, lp0.y - yc0, 0)).length
tilt = math.atan2(max(0, rb_ + .085 - rl_), .06 + LH * .6)
Rl = Matrix.Rotation(-tilt, 4, Vector((0, 0, 1)).cross(dl))
hang = lp0 + (Rl @ Vector((0, 0, -.06)))
lam_b.data.transform(Matrix.Translation(hang) @ Rl @ Matrix.Scale(scl, 4) @ Matrix.Translation(-ltop))
G.setmat(lam_b, M['lamp'])
lchain = G.tube('lchain', [lp0, lp0.lerp(hang, .5) + dl * .004, hang], .005, seg=5)
G.setmat(lchain, M['iron'])
# 黒い火：灯の中で揺らめく、尖った炎の形
fc = hang + Rl.to_3x3() @ (Vector((0, 0, -LH * .52)))
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=8, radius=1)
for v in bm.verts:
    zz = v.co.z
    w = (1 - zz) * .5
    v.co = fc + Rl.to_3x3() @ Vector((v.co.x * LH * .13 * (.4 + w), v.co.y * LH * .13 * (.4 + w), (zz * .5 + .1 * zz * zz) * LH * .45))
me = bpy.data.meshes.new('bflame')
bm.to_mesh(me)
bm.free()
bflame = link('bflame', me)
G.setmat(bflame, BFIRE)
LAMP_PIVOT = lp0.copy()
log('灯', round(tilt * 57.3, 1), '度')

# ---------- 黒い長剣：主人公の長剣（antique_estoc）と同じ形、一回り大きく ----------
gh, _gx, gf, gu = None, None, None, None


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

# ---------- 見えない体の面を消す ----------
G.decimate(gl, .32)
G.decimate(bo, .5)
G.decimate(larm, .55)
G.delete_faces(body, lambda c: G.classify(S, c)[0] not in ('head', 'neck') or (G.classify(S, c)[0] == 'neck' and c.z < neckz - .01))
G.decimate(body, .4)

# ---------- 重み ----------
skin.copy(wsrc, body)
skin.copy(wsrc, larm)
skin.copy(wsrc, vest, smooth=1)
skin.copy(wsrc, coat, smooth=1)
skin.copy(wsrc, tr)
skin.copy(wsrc, bo)
skin.copy(wsrc, cf, allow={'shin.L', 'shin.R'})
for o in straps:
    skin.copy(wsrc, o, allow={'shin.L', 'shin.R'})
skin.copy(wsrc, gl)
skin.copy(wsrc, gc, allow={'forearm.R', 'hand.R'}, smooth=1)
skin.copy(wsrc, wr, allow={'forearm.R'})
skin.copy(wsrc, lwr, allow={'upper_arm.L'})
for k, o in enumerate(claws):
    nm_ = human.FING[k + 1]
    skin.rigid(o, f'{nm_}.{4 if k == 0 else 3:02d}.L')
for o in (bt, bk):
    skin.rigid(o, 'hips')
for o in (lam_b, lchain, bflame):
    skin.rigid(o, 'lamp')
skin.rigid(sword, 'blade')
skin.copy(wsrc, sp, allow={'chest', 'spine', 'hips', 'shoulder.L', 'shoulder.R'}, smooth=2)
skin.copy(wsrc, mk, allow={'head', 'neck'}, smooth=1)
skin.copy(wsrc, sc, allow={'neck', 'chest', 'head', 'shoulder.L', 'shoulder.R'}, smooth=2, scale=lambda co, ws: {b: w * (.3 if b == 'head' else 1) for b, w in ws.items()})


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


skin.copy(wsrc, hm, allow={'head', 'neck', 'chest', 'shoulder.L', 'shoulder.R', 'upper_arm.L', 'upper_arm.R'}, smooth=6, scale=hood_w)
MANTLE = skin.mantle_chains(arm, hm, J['spine-1'].y + .02,
                            [(40, 'chest'), (80, 'shoulder.L'), (112, 'shoulder.L'), (145, 'chest'), (180, 'chest'),
                             (215, 'chest'), (248, 'shoulder.R'), (280, 'shoulder.R'), (320, 'chest')],
                            J['l-shoulder'].z - .01, neckz - .33)
skin.blend_copy(wsrc, sk, lambda co: .7 * up((yc0 - .02 - co.y) / .1) * up((topz - .08 - co.z) / .2),
                {'hips', 'thigh.L', 'thigh.R'})
skin.blend_copy(wsrc, sk, lambda co: .35 * up((abs(co.x) - .1) / .08) * up((.08 - abs(co.y - yc0)) / .08) * up((topz - .08 - co.z) / .2),
                {'hips', 'thigh.L', 'thigh.R'})
for o in [eyes, crown] + embers:
    skin.rigid(o, 'head')
GLOW = embers + [bflame]
MESHES = [body, larm, vest, bt, bk, coat, tr, bo, cf] + straps + [gl, gc, wr, lwr] + claws + [sk, mk, sc, hm, sp, eyes, crown,
                                                                                             lam_b, lchain, sword] + GLOW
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
J['crown-c'], J['crown-n'] = CC, CN
J['lamp-c'] = fc
J['sword-ax'] = gf
bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}
if os.environ.get('SAVE'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])


def stand(on=True):
    """確かめ用の姿勢：右手は黒い長剣を下げて切っ先を前の床へ。炭の左腕は鉤爪を開いて垂らす。わずかに首を垂れて見下ろす"""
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
    gR = Vector((-.34, -.2, J['r-hand'].z + .1))
    tip = Vector((-.5, -1.45, .12))
    fR = (tip - gR).normalized()
    P = {'hips': {'r': (0, 0, -6)}, 'spine': (2, 0, 2), 'chest': (3, 0, 3), 'neck': (6, 0, 0), 'head': (6, -4, 0),
         'arm.R': {'grip': tuple(gR), 'fwd': tuple(fR), 'up': (-1, -.15, .3), 'elbow': (-.5, .7, -.3), 'elbow_local': False},
         'arm.L': {'grip': (.27, -.16, J['l-hand'].z - .04), 'fwd': (-.1, -1, -.35), 'up': (1, -.1, .1),
                   'elbow': (.5, .8, -.1), 'elbow_local': False},
         'fist.R': 1.0, 'fist.L': .35}
    for n, (q, loc) in sol.solve(P).items():
        pb = arm.pose.bones[n]
        pb.rotation_quaternion = q
        if loc is not None:
            pb.location = loc
    bpy.context.view_layer.update()


SH = dict(dist=5.0, h=1.35, tgt=1.08)
if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, **SH) for a in (0, 40, 90, 180, 270)]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.6, h=eye.z + .08, tgt=eye.z + .02, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_arm.png'), 100, dist=1.9, h=1.25, tgt=1.1, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_back.png'), 160, dist=2.6, h=1.6, tgt=1.4, lens=55))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
    stand(False)
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：衣・炭の腕・鉄・剣・灯を一枚の絵に（目の火と黒い火は別：ゲームで光らせる）----------
import numpy as np
import texture as X, firstlamp_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
CLOTH = [o for o in MESHES if o not in GLOW]
DENS = {'body': .5, 'eyes': .5, 'larm': 1.5, 'crown': 1.3, 'sword': 1.1, 'lamp': 1.2}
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
col_c, hgt, rough, metal, burn = firstlamp_paint.paint(R, names, JJ, tex=fetch_tex.fetch(), edges=EDGES)
log('描く')
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='firstlamp_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_c, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
# ORM の R（陰の欄）は使わない：燃え残りの火の目印（左腕の割れ目・外套の焼けた縁）を入れる（ゲームが光らせ、後半は左腕を火にする）
f_orm = X.save(np.stack([burn, rough, metal], -1), os.path.join(TD, 'orm.png'), srgb_=False)   # 縮めない（残り火の細い線が階段にならないように）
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
# 確かめ用の絵では、燃え残りの火を少し光らせて見せる（ゲームでは自前の光らせ方をする）
em = nt.nodes.new('ShaderNodeMapRange')      # 0.55 より下（後半だけ燃える所）は光らせない
em.inputs['From Min'].default_value = .55
em.inputs['From Max'].default_value = 1.0
em.inputs['To Min'].default_value = 0
em.inputs['To Max'].default_value = 2.0
nt.links.new(spc.outputs[0], em.inputs['Value'])
nt.links.new(em.outputs['Result'], bs.inputs['Emission Strength'])
bs.inputs['Emission Color'].default_value = (1, .35, .08, 1)
tn = timg(f_nrm, 'Non-Color')
nm_ = nt.nodes.new('ShaderNodeNormalMap')
nt.links.new(tn.outputs['Color'], nm_.inputs['Color'])
nt.links.new(nm_.outputs['Normal'], bs.inputs['Normal'])
m.use_backface_culling = False
fl.material_slots[0].material = m
MESHES = [fl] + GLOW
log('素材')

if RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    if os.environ.get('SAVETEX'):     # 試し用：質感を貼って姿勢を付けた状態を保存（描き直した絵を読み直して撮るだけで確かめられる）
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVETEX']))
    fs = [studio.shoot(os.path.join(RENDER, f'fin_{a:03d}.png'), a, **SH) for a in (0, 40, 90, 180, 300)]
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 20, dist=1.4, h=eye.z + .08, tgt=eye.z + .02, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_arm.png'), 100, dist=1.9, h=1.25, tgt=1.1, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_back.png'), 160, dist=2.6, h=1.6, tgt=1.4, lens=55))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    studio.shoot(os.path.join(RENDER, 'fin_low.png'), 18, dist=2.6, h=.85, tgt=1.5, lens=24, res=(900, 1200))
    for nm2, ang, d_, h_, t_ in (('detail_front', 20, 2.2, 1.45, 1.3), ('detail_lamp', 70, 1.4, .9, .85), ('detail_crown', 30, 1.0, eye.z + .2, eye.z + .08)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    stand(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)
raise SystemExit('動き（firstlamp_anim.py）はまだ：形と質感の確認のあと')
