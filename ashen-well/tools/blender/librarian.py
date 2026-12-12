"""宿敵その三「骨の書庫番」を組み立てる：素体（ひどく背の高い痩せた学者）→ 骨の角 → 額の鉄輪と顔を隠す頁の帯 → 紙を綴じた長衣
→ 外套と立ち襟 → 頁の肩掛け → 背に負う巨大な書物と、胸で交差する鎖 → 腰の鎖と吊った本 → 片手の開いた書物 → 鉄塊の大剣
→ 骨と重み → 質感 → GLB
使い方：python librarian.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（質感を作らない）。CLAY=1 で形の絵を撮る
  STAGE=tex  質感まで（骨の動きは作らない）
素体と体つきの差分は MakeHuman（CC0）。腰に吊る本と背の書物の形は Poly Haven（CC0）の book_encyclopedia_set_01（形だけ借り、色は描き直す）。
目指すところは DESIGN-boss-models.md の「骨の書庫番」。

形の考え方
- 輪郭の目印：こめかみから後ろへ長く反る二対の骨の角。暗い中でも、後ろへ流れる角の影と、背の四角い書物で「書庫番だ」と分かる
- 縦に長い：細い体に、床まで落ちる紙の長衣と、脛まで垂れる外套。高い立ち襟が頭を囲む
- 顔は見せない：額の鉄輪から、文字を書いた頁の帯が何本も垂れて顔を覆う。帯の隙間の奥で目が灯る
- 人ならざる者のしるし：伸びた前腕と、ペン先のように黒く尖った長い指。骨の角。肩は頁を重ねた肩掛けで不自然に張る
- 持ち物：鉄塊のような大剣（右手。床を引きずる）と、鎖でつないだ開いた書物（左手）。背には鎖で縛った巨大な書物
- 後半：角に火がつき、背の書物が開いて頁が舞う（燃える所の目印を ORM の R に入れる）"""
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

# 体つき：ひどく背が高く、骨と皮ばかりの老いた学者。理想の頭身を混ぜて脚を長く
MIX = {'caucasian-male-old': .8, 'asian-male-young': .2,
       'universal-male-old-minmuscle-minweight': 1.0,
       'male-young-averagemuscle-averageweight-maxheight': 1.0,
       'male-young-averagemuscle-averageweight-idealproportions': .8}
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


def thin_limbs():
    """手・前腕・上腕・首・脚を骨の線へ寄せて細くする（骨と皮ばかり）"""
    K = {'farm': .3, 'hand': .16, 'neck': .2, 'uarm': .22, 'thigh': .18, 'shin': .2}
    V = H['V']
    for i in range(len(V)):
        p = Vector(V[i])
        k, t = G.classify(S, p)
        base = k.split('.')[0]
        if base not in K:
            continue
        a, b = S[k]
        q = a.lerp(b, t)
        mid = 1.0 if base in ('hand', 'neck') else sstep(0, .2, t) * sstep(1, .8, t)
        f = K[base] * (.25 + .75 * mid)
        V[i] = tuple(q + (p - q) * (1 - f))


def elongate_arms(EXT=.14, FS=.9):
    """人ならざる者の腕：前腕を EXT だけ伸ばし、指を付け根から先で 1+FS 倍に（ペン先のような長い指）"""
    V = H['V']
    for s_, sg in (('l', 1), ('r', -1)):
        el, wr = Vector(J[f'{s_}-elbow']), Vector(J[f'{s_}-hand'])
        d = (wr - el).normalized()
        Lf = (wr - el).length
        k1 = Vector(J[f'{s_}-finger-3-1'])
        dh = (Vector(J[f'{s_}-finger-3-4']) - wr).normalized()
        a_k = (k1 - wr).dot(dh)
        for i in range(len(V)):
            p = Vector(V[i])
            if p.x * sg < .12:
                continue
            k, t = G.classify(S, p)
            if not k.startswith(('farm', 'hand')) or k[-1] != ('L' if sg > 0 else 'R'):
                continue
            al = (p - el).dot(d)
            off = d * EXT * up(al / Lf)
            a2 = (p - wr).dot(dh)
            if k.startswith('hand') and a2 > a_k:
                off += dh * (a2 - a_k) * FS
            V[i] = tuple(p + off)
    rejoint()


def head_neck(K=.9, NL=.035):
    """頭を首の付け根を中心に K 倍に小さくし、首を NL だけ伸ばす（細く長い首の上に小さな頭：背の高さが際立つ）"""
    V = H['V']
    piv = Vector(J['head'])
    for i in range(len(V)):
        p = Vector(V[i])
        k, t = G.classify(S, p)
        if k == 'head':
            V[i] = tuple(piv + (p - piv) * K + Vector((0, 0, NL)))
        elif k == 'neck':
            f = 1 + (K - 1) * sstep(.5, 1, t)
            V[i] = tuple(piv + (p - piv) * f + Vector((0, 0, NL * t)))
    rejoint()


thin_limbs()
elongate_arms()
J = H['J']
S = G.skeleton(J)
head_neck()
J = H['J']
S = G.skeleton(J)
log('素体', 'height', round(float(H['V'][:, 2].max()), 3))

C = {'skin': 0x6e685e, 'bone': 0xb0a58c, 'ink': 0x0e0c0b, 'robe': 0xa49676, 'coat': 0x2a2622, 'collar': 0x241c17,
     'leather': 0x3a2a1e, 'pages': 0xb4a684, 'paper': 0xa8987a, 'iron': 0x3c3a36, 'brass': 0x7a6638, 'wax': 0x4a1210,
     'bookcover': 0x3a2418, 'ghost': 0x121218}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
for k in ('iron', 'brass'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .85
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .5
EMB = bpy.data.materials.new('glow')   # 目の火（ゲームでは光る素材に差し替える）
EMB.use_nodes = True
_b = EMB.node_tree.nodes['Principled BSDF']
_b.inputs['Base Color'].default_value = (1, .45, .12, 1)
_b.inputs['Emission Color'].default_value = (1, .42, .1, 1)
_b.inputs['Emission Strength'].default_value = 8

# ---------- 骨組み：主人公と同じ骨（同じ動きの仕組みを使い回せる）----------
B, ROLLS = skin.bones(J)
arm = human.armature('librarian_rig', B, ROLLS)
wsrc = skin.weight_source(H, arm)
wsrc.hide_render = True
log('骨', len(B))

E = {s: J[f'{s}-eye'] for s in ('l', 'r')}
eye = (E['l'] + E['r']) / 2
neckz = J['neck'].z
waist = J['spine-3'].z - .01
chestz = J['spine-1'].z
yc = J['spine-1'].y
shz = J['l-shoulder'].z
kz = J['l-knee'].z
hc = (J['head'] + J['head-2']) / 2
rnd = random.Random(17)
EDGES = {}
PARTS = []          # (物, 重みの付け方)


def link(name, me):
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def edge_pts(ob, step=.004):
    """布・紙の縁に沿って点を並べる（質感で、縁の焦げ・ほつれを描くのに使う）"""
    out = []
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if e.is_boundary:
            a, b = e.verts[0].co, e.verts[1].co
            n = max(1, int((b - a).length / step))
            out += [list(a.lerp(b, i / n)) for i in range(n)]
    bm.free()
    return out


def trees(objs):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    return [BVHTree.FromObject(o, dg) for o in objs]


def cast_r(trs, c, d, far=1.0):
    """c から d の向きの、いちばん外の面までの距離"""
    return A.cast(trs, c, d, far)


def push_out(p, trs, gap, it=4):
    """p が面の内側か、面に gap より近ければ、いちばん近い面の外へ gap だけ出す"""
    for _ in range(it):
        best = None
        for t in trs:
            loc, nrm, _, d = t.find_nearest(p)
            if loc is not None and (best is None or d < best[3]):
                best = (loc, nrm, 0, d)
        if best is None:
            return p
        loc, nrm, _, d = best
        s = (p - loc).dot(nrm)
        if s >= gap - 1e-4:
            break
        p = loc + nrm * gap
    return p


def resample(path, step):
    L = [0.0]
    for a, b in zip(path, path[1:]):
        L.append(L[-1] + (b - a).length)
    n = max(2, int(L[-1] / step) + 1)
    out, j = [], 0
    for i in range(n):
        s = L[-1] * i / (n - 1)
        while j < len(path) - 2 and L[j + 1] < s:
            j += 1
        seg = max(1e-9, L[j + 1] - L[j])
        out.append(path[j].lerp(path[j + 1], (s - L[j]) / seg))
    return out


def bezier(P, n=24):
    out = []
    for i in range(n):
        t = i / (n - 1)
        q = list(P)
        while len(q) > 1:
            q = [a.lerp(b, t) for a, b in zip(q, q[1:])]
        out.append(q[0])
    return out


def chain(name, path, step=.03, hl=.019, w=.0105, r=.0036, seg=4, npt=10):
    """鎖：path に沿って輪を並べ、一つおきに 90 度ひねる"""
    pts = resample(path, step)
    parts = []
    for i, c in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = t.orthogonal().normalized()
        b = t.cross(a)
        sd = a if i % 2 else b
        ring = [c + t * math.cos(u) * hl + sd * math.sin(u) * w for u in (j / npt * math.tau for j in range(npt + 1))]
        parts.append(G.tube(f'{name}{i}', ring, r, seg=seg, cap=False))
    return G.join(parts, name)


def sphere(name, c, r, sx=1, sy=1, sz=1, seg=(10, 7)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg[0], v_segments=seg[1], radius=1)
    for v in bm.verts:
        v.co = c + Vector((v.co.x * r * sx, v.co.y * r * sy, v.co.z * r * sz))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


def gm(o, mat):
    G.setmat(o, M[mat] if isinstance(mat, str) else mat)
    return o


def strip_mesh(name, rows, nrm_rows=None):
    """行×列の点から一枚の帯（紙・頁）"""
    return A.grid_mesh(name, rows)


# ---------- 体：見えるのは手と、頁の帯の隙間からのぞく顔と、頭の横・後ろ ----------
body = human.make(H, 'body', {'body'})
bv = body.data.vertices


def carve(f):
    body.data.update()
    hy = J['head'].y

    def outward(p, n):
        c = Vector((0, hy if p.z > neckz else yc, p.z))
        return n.dot(p - c) > .3 * (p - c).length
    d = [f(v.co.copy(), v.normal.copy()) if outward(v.co, v.normal) else 0 for v in bv]
    for v, k in zip(bv, d):
        if k:
            v.co -= v.normal * k
    body.data.update()


def f_face(p, n):
    """深く落ちくぼんだ眼窩、こけた頬、浮いたこめかみ"""
    k = 0
    for s, sg in (('l', 1), ('r', -1)):
        c = E[s] + Vector((0, .004, .002))
        d = ((p.x - c.x) / 1.15) ** 2 + ((p.z - c.z) / .9) ** 2
        if p.y < c.y + .02:
            k = max(k, .011 * sstep(.036 ** 2, .012 ** 2, d))
        c2 = E[s] + Vector((sg * .012, .0, -.05))           # 頬：頬骨の下が深くえぐれる
        d2 = ((p.x - c2.x) / 1.0) ** 2 + ((p.z - c2.z) / 1.3) ** 2
        if p.y < c2.y + .03:
            k = max(k, .008 * sstep(.03 ** 2, .008 ** 2, d2))
        c3 = E[s] + Vector((sg * .055, .03, .03))           # こめかみ
        d3 = ((p.y - c3.y) / 1.2) ** 2 + ((p.z - c3.z) / 1.0) ** 2
        if p.x * sg > abs(c3.x) - .02:
            k = max(k, .005 * sstep(.03 ** 2, .01 ** 2, d3))
    return k


carve(f_face)
G.smooth(body, 1, .25)
G.setmat(body, M['skin'])
G.delete_faces(body, lambda c: any(((c.x - E[s].x) / .017) ** 2 + ((c.z - E[s].z - .001) / .011) ** 2 < 1 and c.y < E[s].y + .006 for s in ('l', 'r')))
eyes = None
for s in ('l', 'r'):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1)
    c0 = E[s] + Vector((0, .014, .001))
    for v in bm.verts:
        v.co = c0 + Vector((v.co.x * .024, v.co.y * .028, v.co.z * .016))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < E[s].y - .004], context='VERTS')
    me = bpy.data.meshes.new('socket' + s)
    bm.to_mesh(me)
    bm.free()
    o = link('socket' + s, me)
    eyes = o if eyes is None else G.join([eyes, o], 'eyes')
eyes.name = 'eyes'
G.setmat(eyes, G.mat('eyew', lin(0x0a0908), .4))
embers = []
for s in ('l', 'r'):
    o = sphere('ember' + s, E[s] + Vector((0, .006, 0)), .0058, seg=(8, 6))
    G.setmat(o, EMB)
    embers.append(o)
log('体')

# ---------- 骨の角：こめかみの上から後ろへ長く反る大きな一対と、その内側の細い一対 ----------
horns = []
HORN_TIPS = []
for s, sg in (('l', 1), ('r', -1)):
    for big in (True, False):
        if big:
            r0 = E[s] + Vector((sg * .045, .045, .062))
            P = [r0, r0 + Vector((sg * .055, .08, .07)), r0 + Vector((sg * .13, .36, .0)), r0 + Vector((sg * .17, .64, .08))]
            R0, L = .03, .64
        else:
            r0 = E[s] + Vector((sg * .022, .07, .1))
            P = [r0, r0 + Vector((sg * .025, .06, .06)), r0 + Vector((sg * .06, .26, .07)), r0 + Vector((sg * .075, .44, .15))]
            R0, L = .019, .42
        pts = bezier(P, 30)
        rr = []
        for i in range(len(pts)):
            t = i / (len(pts) - 1)
            ring_ = 1 + .13 * max(0, math.sin(t * (46 if big else 34))) * (1 - t) ** .5     # 節の輪（年輪のような隆起）
            rr.append((R0 * (1 - t) ** .85 + .0018) * ring_)
        horns.append(G.tube(f'horn{s}{int(big)}', pts, rr, seg=10))
        HORN_TIPS.append(list(pts[-1]))
horn = G.join(horns, 'horns')
gm(horn, 'bone')
PARTS.append((horn, 'head'))
log('角')

# ---------- 額の鉄輪と、顔を覆う頁の帯 ----------
btr = trees([body])
band_z0, band_z1 = eye.z + .028, eye.z + .055
NA = 56
bpts = []
for zz in (band_z0, band_z1):
    row = []
    for i in range(NA):
        a = i / NA * math.tau
        d = Vector((math.sin(a), -math.cos(a), 0))
        c = Vector((0, hc.y, zz))
        r = cast_r(btr, c, d, .3) or .09
        row.append(c + d * (r + .007))
    bpts.append(row + row[:1])
circ = A.grid_mesh('circlet', bpts)
G.solidify(circ, .005)
gm(circ, 'iron')
studs = []
for i in range(0, NA, 4):
    p = (bpts[0][i] + bpts[1][i]) / 2
    d = (p - Vector((0, hc.y, p.z))).normalized()
    studs.append(sphere(f'stud{i}', p + d * .004, .0055, seg=(6, 4)))
stud = gm(G.join(studs, 'studs'), 'iron')
PARTS += [(circ, 'head'), (stud, 'head')]

# 頁の帯：鉄輪の前半分から垂れ、顔に沿って下り、顎より下はまっすぐ落ちる。帯と帯の間に隙間（目の火がのぞく）
strips = []
wax = []
chinz = eye.z - .12
ftr = trees([body])
NS_ = 13
for k in range(NS_):
    a0 = rad(-84 + 168 * k / (NS_ - 1) + rnd.uniform(-3, 3))
    wdt = rnd.uniform(.026, .036)
    Ls = .15 + .17 * math.cos(a0) ** 2 + rnd.uniform(-.02, .05)
    nz, nx = 16, 3
    rows = []
    prev = None
    tilt = rnd.uniform(-.06, .06)
    for i in range(nz):
        t = i / (nz - 1)
        z = band_z0 + .004 - Ls * t
        row = []
        rr_ = []
        for j in range(nx):
            off = (j / (nx - 1) - .5) * wdt
            c = Vector((0, hc.y, z))
            d0 = Vector((math.sin(a0), -math.cos(a0), 0))
            tn = Vector((math.cos(a0), math.sin(a0), 0))
            r = cast_r(ftr, c, d0, .4)
            r = (r if r is not None else .1) + .011 + .003 * t
            if prev is not None:
                r = max(r, prev[j] - .002 * (z > chinz))
            rr_.append(r)
            row.append(c + d0 * r + tn * (off + tilt * t * .5))
        prev = rr_
        rows.append(row)
    o = A.grid_mesh(f'strip{k}', [list(r) for r in zip(*rows)][::-1] if False else rows)
    # 紙の端は少し反る
    strips.append(o)
    if k % 4 == 1:
        p = rows[1][1]
        dn = (p - Vector((0, hc.y, p.z))).normalized()
        wax.append(sphere(f'wax{k}', p + dn * .006, .009, 1, .45, 1.1, seg=(8, 6)))
strp = G.join(strips, 'strips')
G.noise_push(strp, .002, 30, 3)
EDGES['paper'] = edge_pts(strp)
G.solidify(strp, .0014)
gm(strp, 'paper')
wx = gm(G.join(wax, 'seals'), 'wax')
PARTS += [(strp, 'head'), (wx, 'head')]
log('鉄輪と頁の帯')

# ---------- 長衣（上）：胴と袖。紙を綴じた硬い布。袖は手首で少し広がり、裂けた頁の端が垂れる ----------
robe_u = human.make(H, 'robe_u', {'helper-tights'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                               'uarm.*': (0, 1), 'farm.*': (0, .93), 'neck': (0, .3)}))
G.smooth(robe_u, 10, .6)
G.inflate(robe_u, .016)
G.push_from(robe_u, body, .012)
for v in robe_u.data.vertices:
    k, t = G.classify(S, v.co)
    if not k.startswith('farm'):
        continue
    a, b = S[k]
    q = a.lerp(b, t)
    r = v.co - q
    rl = r.length
    if rl < 1e-5:
        continue
    tn = min(1.0, t / .93)
    v.co = q + r / rl * (rl + .012 + .04 * tn ** 2) + (b - a).normalized() * .02 * tn ** 3
for v in robe_u.data.vertices:          # 上腕もゆったりと（細い腕が太い外套から棒のように出て見えないように）
    k, t = G.classify(S, v.co)
    if not k.startswith('uarm'):
        continue
    a, b = S[k]
    q = a.lerp(b, t)
    r = v.co - q
    if r.length > 1e-5:
        v.co = q + r.normalized() * (r.length + .016 * sstep(.05, .4, t))
G.smooth(robe_u, 2, .4)
EDGES['robe'] = edge_pts(robe_u)
G.solidify(robe_u, .005)
gm(robe_u, 'robe')
log('長衣（上）')

# ---------- 長衣（裾）：腰から床まで。輪を重ね、上の輪より狭くしない。裾は裂けた頁の帯になって床を引きずる ----------
legcol = human.make(H, 'legcol', {'body'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'thigh.*': (0, 1), 'shin.*': (0, 1), 'foot.*': (0, 1)}), uv=False)
G.inflate(legcol, .016)
ltr = trees([legcol])
NSK, NRK = 72, 44
topz, botz = waist + .02, .01
yc0 = J['pelvis'].y + .01


def r_in(z, a):
    d = Vector((math.sin(a), -math.cos(a), 0))
    return cast_r(ltr, Vector((0, yc0, z)), d, .7) or .12


ph = [rnd.uniform(0, 6.3) for _ in range(4)]
radl = []
for r in range(NRK):
    t = r / (NRK - 1)
    z = topz - (topz - botz) * t
    row = []
    for i in range(NSK):
        a = 2 * math.pi * i / NSK
        b0 = r_in(z, a) + .01
        if radl:
            b0 = max(b0, radl[-1][i])
        row.append(b0)
    for _ in range(2):
        rr = row[:]
        row = [(rr[i - 1] + 2 * rr[i] + rr[(i + 1) % NSK]) / 4 for i in range(NSK)]
    radl.append(row)
hem_ext = []
cur = 0
for i in range(NSK):
    if i % rnd.choice((2, 3, 3)) == 0:
        cur = rnd.uniform(0, 1) ** 1.4
    hem_ext.append(cur)
bm = bmesh.new()
V_ = []
for r, row in enumerate(radl):
    t = r / (NRK - 1)
    z = topz - (topz - botz) * t
    ring = []
    for i, b0 in enumerate(row):
        a = 2 * math.pi * i / NSK
        back = max(0.0, -math.cos(a))
        fold = (.5 * math.sin(a * 8 + ph[0] + .8 * math.sin(a * 3 + ph[1])) + .5 * math.sin(a * 5 + ph[2])) * (.02 + .012 * back)
        rr = b0 + (.1 + .06 * back) * t ** 1.6 + fold * min(1.0, t / .4) ** 1.2
        zz, yy = z, 0.0
        if t > .82:
            w = (t - .82) / .18
            zz += .13 * hem_ext[i] * w ** 1.5 * (1 - .5 * back)
            yy = .16 * back ** 2 * w ** 2
        ring.append(bm.verts.new((math.sin(a) * rr, -math.cos(a) * rr + yc0 + yy, max(.004, zz))))
    V_.append(ring)
for r in range(NRK - 1):
    for i in range(NSK):
        j = (i + 1) % NSK
        bm.faces.new((V_[r][i], V_[r][j], V_[r + 1][j], V_[r + 1][i]))
me = bpy.data.meshes.new('skirt')
bm.to_mesh(me)
bm.free()
sk = link('skirt', me)
bpy.data.objects.remove(legcol)
TEARS = [(rnd.uniform(0, math.tau), rnd.uniform(.1, .38), rnd.uniform(.01, .018)) for _ in range(14)]


def hem_tear(c):
    a = math.atan2(c.x, -(c.y - yc0))
    for a0, h_, w_ in TEARS:
        da = abs((a - a0 + math.pi) % math.tau - math.pi)
        if c.z < h_ and da * .3 < w_ * (1 - c.z / h_) ** .5:
            return True
    return False


G.delete_faces(sk, hem_tear)
A.relax_boundary(sk, 4, .5, .005, 2)
EDGES['robe'] += edge_pts(sk)
G.noise_push(sk, .005, 9, 5)
G.solidify(sk, .008)
gm(sk, 'robe')
log('長衣（裾）')

# ---------- 外套：首から脛まで。袖はなく、脇は腰まで大きく開く（腕は長衣の袖のまま出る）。前は腰から下が割れて開く ----------
colT = human.make(H, 'colT', {'helper-tights'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                           'uarm.*': (0, .32), 'neck': (0, .25)}), uv=False)
G.smooth(colT, 8, .6)
G.inflate(colT, .03)
coat = G.hood_mantle('coat', J, [colT, sk], neckz - .005, kz - .3, NZ=62, NA=96, cap=False,
                     off_head=.012, off_back=.022, off_low=.02, hug=.96, folds=.018, bridge=4,
                     tatter=.1, tatter_zone=.12, slits=7, holes=2, seed=23)
armz = shz - .1


def coat_cut(c):
    a = abs(math.atan2(c.x, -(c.y - yc)))          # 0＝正面、pi＝背中
    # 脇の開き：脇の下から腰まで、横の 62〜118 度
    w = sstep(armz + .07, armz - .05, c.z) * sstep(waist - .1, waist + .02, c.z)
    if w > 0 and rad(90) - rad(30) * w < a < rad(90) + rad(30) * w:
        return True
    # 前の割れ：胸の下から開き始め、裾で大きく
    o = rad(4) + rad(30) * sstep(waist - .04, kz - .3, c.z) ** .8
    return a < o and c.z < waist - .04


G.delete_faces(coat, coat_cut)
bpy.data.objects.remove(colT)
A.relax_boundary(coat, 6, .5, .003, 4)
EDGES['coat'] = edge_pts(coat)
G.noise_push(coat, .004, 12, 9)
G.solidify(coat, .008)
gm(coat, 'coat')
log('外套')

# ---------- 立ち襟：外套の首まわりから耳の高さまで。前は開き、後ろほど高く、上へ向かって外へ反る ----------
ctr = trees([coat])
z0c = neckz - .055
nI, nJ = 10, 60
PHs = [rad(44 + (316 - 44) * j / (nJ - 1)) for j in range(nJ)]
rows = []
for i in range(nI):
    s_ = i / (nI - 1)
    row = []
    for ph_ in PHs:
        d = Vector((math.sin(ph_), -math.cos(ph_), 0))
        back = (1 - math.cos(ph_)) / 2            # 0＝前の端、1＝真後ろ
        top = J['head'].z - .01 + .05 * back ** .7
        z = z0c + (top - z0c) * s_
        c = Vector((0, J['neck'].y + .01, z0c))
        r0 = cast_r(ctr, c, d, .5) or .09
        r = r0 + .004 + .03 * s_ ** 1.7 * (.6 + .4 * back)
        row.append(Vector((0, J['neck'].y + .01, z)) + d * r)
    rows.append(row)
col_ = A.grid_mesh('collar', rows)
EDGES['collar'] = edge_pts(col_)
G.solidify(col_, .01)
gm(col_, 'collar')
log('立ち襟')

# ---------- 頁の肩掛け：肩のまわりに、外した頁を三段に重ねて縫い留める（肩が不自然に張る） ----------
str_ = trees([coat, col_])
pages = []
for tier in range(2):
    zt = shz + .05 - .09 * tier
    gap = .007 + .008 * (1 - tier)
    a_ = rad(64 + tier * 6)
    while a_ < rad(296 - tier * 6):
        wp = rnd.uniform(.09, .12)
        hp = rnd.uniform(.17, .25) + .03 * tier
        d0 = Vector((math.sin(a_), -math.cos(a_), 0))
        c0 = Vector((0, yc, zt))
        r0 = cast_r(str_, c0, d0, .6) or .2
        tn = Vector((math.cos(a_), math.sin(a_), 0))
        tw = rnd.uniform(-.25, .25)
        nz_, nx_ = 5, 3
        grid_ = []
        prev = None
        for i in range(nz_):
            t = i / (nz_ - 1)
            z = zt - hp * t
            row = []
            rr_ = []
            for j in range(nx_):
                off = (j / (nx_ - 1) - .5) * wp
                dd = (d0 + tn * (off / max(r0, .1))).normalized()
                c = Vector((0, yc, z)) + tn * (tw * hp * t * .3)
                r = cast_r(str_, c, dd, .6)
                r = (r if r is not None else r0) + gap + .04 * t ** 1.3      # 下ほど外へ開く（肩が張る）
                if prev is not None:
                    r = max(r, prev[j])
                rr_.append(r)
                row.append(c + dd * r)
            prev = rr_
            grid_.append(row)
        pages.append(A.grid_mesh(f'pg{tier}_{len(pages)}', grid_))
        a_ += (wp * .78) / max(r0, .1)
pg = G.join(pages, 'shpages')
G.noise_push(pg, .003, 25, 11)
EDGES['paper'] += edge_pts(pg)
G.solidify(pg, .0016)
gm(pg, 'paper')
log('頁の肩掛け', len(pages))


# ---------- 書物（Poly Haven の百科事典の一冊の形を借りる。表紙・頁の二つの素材は、こちらの素材に付け替える） ----------
import fetch_gear
BOOKS_GLTF = fetch_gear.fetch(['book_encyclopedia_set_01'])['book_encyclopedia_set_01']


def load_books():
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=BOOKS_GLTF)
    new = [o for o in bpy.data.objects if o not in before]
    out = {}
    for o in new:
        if o.type == 'MESH':
            bpy.context.view_layer.update()
            me = o.data.copy()
            me.transform(o.matrix_world)
            out[o.name.split('_')[-1]] = me
    for o in new:
        bpy.data.objects.remove(o)
    return out


BOOK_ME = load_books()
log('本の形', sorted(BOOK_ME)[:3], len(BOOK_ME))


def book(name, key, size, Mw, ratio=.35):
    """size = (厚み, 幅, 高さ)。元の本は x が厚み・y が幅・z が高さ。Mw で置く（本の中心が原点）"""
    me = BOOK_ME[key].copy()
    o = link(name, me)
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    c = Vector(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2))
    dim = Vector((max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
    S_ = Matrix.Diagonal((size[0] / dim.x, size[1] / dim.y, size[2] / dim.z, 1))
    me.transform(Mw @ S_ @ Matrix.Translation(-c))
    for ms in o.material_slots:
        ms.material = M['pages'] if 'paper' in ms.material.name else M['bookcover']
    G.decimate(o, ratio)
    return o


# ---------- 背の巨大な書物：鎖で縛って背負う。鉄の角金と錠前。胸の前で鎖が交差する ----------
btr2 = trees([coat, col_, pg])
bk_th, bk_w, bk_h = .22, .56, .8
back_y = max(cast_r(btr2, Vector((0, yc, z)), Vector((0, 1, 0)), .6) or .15 for z in (chestz - .05, chestz + .05, shz - .1)) + yc
bc = Vector((-.02, back_y + bk_th / 2 + .02, shz - .1))
tilt = Matrix.Rotation(rad(-9), 4, 'Y') @ Matrix.Rotation(rad(-8), 4, 'X')
# 本の x（厚み）を世界の +Y（背から外）へ、y（幅）を世界の X、z（高さ）を Z へ
Mb = Matrix.Translation(bc) @ tilt @ Matrix(((0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
bigb = book('bigbook', 'book01', (bk_th, bk_w, bk_h), Mb, .5)
bkp = [bigb]
loc_ = lambda x, y, z: Mb @ Vector((x, y, z))         # 本の座標（x 厚み、y 幅、z 高さ）→ 世界
# 角金：四隅の表と裏に三角の鉄板
for sy in (1, -1):
    for sz in (1, -1):
        for sx in (1, -1):
            p = loc_(sx * (bk_th / 2 + .004), sy * (bk_w / 2 - .05), sz * (bk_h / 2 - .06))
            ax = (loc_(sx, 0, 0) - loc_(0, 0, 0)).normalized()
            ay = (loc_(0, sy, 0) - loc_(0, 0, 0)).normalized()
            az = (loc_(0, 0, sz) - loc_(0, 0, 0)).normalized()
            bkp.append(gm(G.box('corner', p, ay, az, ax, .052, .062, .005), 'iron'))
# 帯金：中ほどを一周する鉄の帯と、表の錠前
for zf in (-.18, .2):
    ring = [loc_(*q) for q in ((bk_th / 2 + .007, -bk_w / 2 - .007, zf), (bk_th / 2 + .007, bk_w / 2 + .007, zf), (-bk_th / 2 - .007, bk_w / 2 + .007, zf),
                               (-bk_th / 2 - .007, -bk_w / 2 - .007, zf), (bk_th / 2 + .007, -bk_w / 2 - .007, zf))]
    bkp.append(gm(G.tube('bband', resample(ring, .02), .007, seg=4, cap=False), 'iron'))
lockc = loc_(bk_th / 2 + .03, 0, .01)
bkp.append(gm(G.box('lock', lockc, (loc_(0, 1, 0) - loc_(0, 0, 0)).normalized(), (loc_(0, 0, 1) - loc_(0, 0, 0)).normalized(),
                    (loc_(1, 0, 0) - loc_(0, 0, 0)).normalized(), .06, .075, .025), 'iron'))
shk = [lockc + (loc_(0, math.cos(u) * .04, .075 + math.sin(u) * .045) - loc_(0, 0, 0)) for u in (rad(x) for x in range(0, 181, 15))]
bkp.append(gm(G.tube('shackle', shk, .009, seg=6), 'iron'))
bigbook = G.join(bkp, 'bigbook')
PARTS.append((bigbook, 'chest'))
BOOK_C = bc
log('背の書物')

# 鎖：本の上の二隅から肩を越えて胸で交差し、反対の脇腹を回って本の下へ
ctrs = trees([coat, col_, pg, bigbook])
front_y = lambda z: J['spine-1'].y - (cast_r(ctrs[:1], Vector((0, yc, z)), Vector((0, -1, 0)), .6) or .15)
chains_ = []
for sg in (1, -1):
    c0 = loc_(0, sg * (bk_w / 2 - .06), bk_h / 2 - .1)
    P = [c0,
         Vector((sg * .2, J['l-shoulder'].y + .12, shz + .1)),
         Vector((sg * .17, J['l-shoulder'].y - .02, shz + .07)),
         Vector((sg * .11, front_y(shz - .08) - .03, shz - .08)),
         Vector((0, front_y(chestz) - .04, chestz - .02)),
         Vector((-sg * .14, front_y(waist + .06) - .03, waist + .06)),
         Vector((-sg * .25, J['pelvis'].y, waist + .06)),
         Vector((-sg * .2, back_y + .03, waist + .1)),
         loc_(0, -sg * (bk_w / 2 - .06), -bk_h / 2 + .1)]
    path = resample(P, .02)
    for _ in range(6):
        path = [push_out(p, ctrs, .016) for p in path]
        path = [path[0]] + [(path[i - 1] + path[i] * 2 + path[i + 1]) / 4 for i in range(1, len(path) - 1)] + [path[-1]]
    path = [push_out(p, ctrs, .016) for p in path]
    chains_.append(chain(f'bchain{sg}', path))
bch = gm(G.join(chains_, 'bchains'), 'iron')
PARTS.append((bch, 'chains'))
log('鎖')

# ---------- 腰：革の帯と鎖。吊った小さな本・墨壺・鍵束・垂れ紙 ----------
wtr = trees([coat, sk])
belt_z = waist - .02
belt = []
bel_pts = []
for zz in (belt_z - .03, belt_z + .03):
    row = []
    for i in range(65):
        a = i / 64 * math.tau
        d = Vector((math.sin(a), -math.cos(a), 0))
        c = Vector((0, yc0, zz))
        row.append(c + d * ((cast_r(wtr, c, d, .7) or .18) + .006))
    bel_pts.append(row)
bl_ = A.grid_mesh('belt', bel_pts)
G.solidify(bl_, .006)
gm(bl_, 'leather')
bkl = gm(G.box('buckle', bel_pts[0][0].lerp(bel_pts[1][0], .5) + Vector((0, -.008, 0)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, -1, 0)), .035, .045, .006), 'brass')
hang = []
small_books = []
belt_at = lambda a, dz=0: (lambda d: Vector((0, yc0, belt_z + dz)) + d * ((cast_r(wtr, Vector((0, yc0, belt_z + dz)), d, .7) or .18) + .012))(Vector((math.sin(a), -math.cos(a), 0)))
for k, (ang, key, L_) in enumerate(((58, 'book02', .16), (128, 'book05', .1), (-112, 'book09', .2))):
    a = rad(ang)
    p0 = belt_at(a)
    d = Vector((math.sin(a), -math.cos(a), 0))
    top = p0 + d * .03 + Vector((0, 0, -L_))
    sz_ = (.045, .15, .2)
    Mk = Matrix.Translation(top + Vector((0, 0, -sz_[2] / 2 - .01))) @ Matrix.Rotation(a + rad(rnd.uniform(-20, 20)), 4, 'Z') @ Matrix.Rotation(rad(rnd.uniform(-8, 8)), 4, 'X')
    # 本の厚みを体の外向き（d）へ
    Mk = Mk @ Matrix.Rotation(rad(-90), 4, 'Z')
    small_books.append(book(f'sbook{k}', key, sz_, Mk, .3))
    hang.append(chain(f'hch{k}', [p0, p0.lerp(top, .5) + d * .02, top], step=.022, hl=.013, w=.0075, r=.0026))
# 墨壺：右の腰。ふくらんだ鉄の壺と、差したペン（羽根のない骨の軸）
ip = belt_at(rad(-60), -.1)
ink = [G.tube('inkpot', [ip + Vector((0, 0, -.06 + .12 * t)) for t in (0, .15, .45, .7, .85, 1)], [.018, .036, .04, .03, .014, .016], seg=12)]
for k in range(3):
    q0 = ip + Vector((0, 0, .05))
    dd = Vector((rnd.uniform(-.25, .25), rnd.uniform(-.25, .25), 1)).normalized()
    ink.append(G.tube(f'pen{k}', [q0, q0 + dd * .2], [.004, .0015], seg=5))
hang.append(gm(G.join(ink[:1], 'inkpot'), 'iron'))
pens = gm(G.join(ink[1:], 'pens'), 'bone')
hang.append(chain('inkch', [belt_at(rad(-60)), ip + Vector((0, 0, .06))], step=.022, hl=.013, w=.0075, r=.0026))
hch_ = [o for o in hang if o.name.startswith(('hch', 'inkch'))]
hang = [o for o in hang if o not in hch_]
hchains = gm(G.join(hch_, 'hchains'), 'iron')
# 鍵束：左の後ろ
kp = belt_at(rad(150), -.02)
keys = []
for k in range(4):
    a = rad(-30 + 20 * k)
    dd = Vector((math.sin(a) * .5, -.2, -1)).normalized()
    keys.append(G.tube(f'key{k}', [kp, kp + dd * .12], [.004, .004], seg=5))
    e = kp + dd * .12
    keys.append(G.box(f'bit{k}', e, dd.cross(Vector((0, 1, 0))).normalized(), Vector((0, 1, 0)), dd, .012, .003, .006))
keys.append(G.tube('keyring', [kp + Vector((math.cos(u) * .025, 0, math.sin(u) * .025)) for u in (j / 12 * math.tau for j in range(13))], .003, seg=4, cap=False))
hang.append(gm(G.join(keys, 'keys'), 'iron'))
# 垂れ紙：帯の前と脇から、膝の下まで垂れる長い頁の帯
tags = []
for k, ang in enumerate((-18, 14, 92, -150)):
    a = rad(ang + rnd.uniform(-4, 4))
    d0 = Vector((math.sin(a), -math.cos(a), 0))
    tn = Vector((math.cos(a), math.sin(a), 0))
    L_ = rnd.uniform(.45, .7)
    rows = []
    prev = None
    for i in range(14):
        t = i / 13
        z = belt_z - .02 - L_ * t
        row, rr_ = [], []
        for j in range(3):
            off = (j / 2 - .5) * .05
            c = Vector((0, yc0, z))
            r = (cast_r(wtr, c, d0, .7) or .2) + .016
            if prev is not None:
                r = max(r, prev[j])
            rr_.append(r)
            row.append(c + d0 * r + tn * off)
        prev = rr_
        rows.append(row)
    tags.append(A.grid_mesh(f'tag{k}', rows))
tg = G.join(tags, 'tags')
G.noise_push(tg, .004, 14, 21)
EDGES['paper'] += edge_pts(tg)
G.solidify(tg, .0016)
gm(tg, 'paper')
hng = gm(G.join(hang, 'hang'), 'iron')
PARTS += [(bl_, 'belt'), (bkl, 'hips'), (hng, 'hips'), (hchains, 'hips'), (pens, 'hips'), (tg, 'tags')] + [(o, 'hips') for o in small_books]
log('腰')


# ---------- 手：ペン先のように黒く尖った長い指 ----------
def nib(name, base, d, nrm, L, W):
    """ペン先：平たく尖り、先へ向かって手のひらの側へ少し曲がる"""
    side = d.cross(nrm).normalized()
    bm = bmesh.new()
    rings = []
    n = 7
    for i in range(n + 1):
        t = i / n
        c = base + d * L * t - nrm * .007 * t * t
        w = W * (1 - t) ** .75 + .0006
        th = .0042 * (1 - t) + .0007
        rings.append([bm.verts.new(c + side * w), bm.verts.new(c + nrm * th), bm.verts.new(c - side * w), bm.verts.new(c - nrm * th)])
    for i in range(n):
        for k in range(4):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % 4], rings[i + 1][(k + 1) % 4], rings[i + 1][k]))
    bm.faces.new(rings[0][::-1])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


nibs = []
for s_ in ('l', 'r'):
    nrm = (J[f'{s_}-finger-3-1'] - J[f'{s_}-hand']).cross(J[f'{s_}-finger-2-1'] - J[f'{s_}-finger-5-1']).normalized()
    nrm = -nrm if s_ == 'l' else nrm          # 手の甲の向き
    for f in range(1, 6):
        a3, a4 = J[f'{s_}-finger-{f}-3'], J[f'{s_}-finger-{f}-4']
        d = (a4 - a3).normalized()
        L = .06 if f > 1 else .045
        nibs.append(nib(f'nib{s_}{f}', a4 - d * .004, d, nrm, L, .0068))
nb_ = gm(G.join(nibs, 'nibs'), 'ink')
log('ペン先の指')


# ---------- 受け口（握り）の向き ----------
def socket_world(bone):
    h, t, _, _ = B[bone]
    fwd = (t - h).normalized()
    upv = ROLLS[bone].normalized()
    x = upv.cross(fwd).normalized()
    upv = fwd.cross(x)
    return h, x, fwd, upv


# ---------- 左手の開いた書物：手のひらの上に開き、背から手首の枷へ鎖が垂れる ----------
lh, lx, lf, lu = socket_world('grip.L')
HB_W, HB_H, HB_T = .2, .3, .012          # 片側の幅・背の長さ・表紙の厚み
hb = []


def page_block(name, sgn):
    """片側の頁の束：背のそばで落ち込み、外へ向かって盛り上がる面"""
    bm = bmesh.new()
    nx, ny = 12, 2
    top, bot = [], []
    for i in range(nx + 1):
        u = i / nx
        x = sgn * (.006 + (HB_W - .012) * u)
        zt = HB_T + .006 + .03 * math.sin(math.pi * min(1, u * 1.15)) ** .6 * (1 - .3 * u)
        zt += math.tan(rad(10)) * abs(x)
        zb = HB_T + math.tan(rad(10)) * abs(x)
        top.append([bm.verts.new((x, -HB_H / 2 + .012 + (HB_H - .024) * j / ny, zt)) for j in range(ny + 1)])
        bot.append([bm.verts.new((x, -HB_H / 2 + .012 + (HB_H - .024) * j / ny, zb)) for j in range(ny + 1)])
    for i in range(nx):
        for j in range(ny):
            f = bm.faces.new((top[i][j], top[i + 1][j], top[i + 1][j + 1], top[i][j + 1]))
            bm.faces.new((bot[i][j + 1], bot[i + 1][j + 1], bot[i + 1][j], bot[i][j]))
    for i in range(nx):
        bm.faces.new((bot[i][0], bot[i + 1][0], top[i + 1][0], top[i][0]))
        bm.faces.new((top[i][ny], top[i + 1][ny], bot[i + 1][ny], bot[i][ny]))
    for j in range(ny):
        bm.faces.new((top[nx][j], bot[nx][j], bot[nx][j + 1], top[nx][j + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link(name, me)


for sgn in (1, -1):
    cv = G.box('hcover', Vector((sgn * (HB_W / 2 + .004), 0, HB_T / 2 + math.tan(rad(10)) * (HB_W / 2))), Vector((math.cos(rad(10)), 0, sgn * math.sin(rad(10)))),
               Vector((0, 1, 0)), Vector((-sgn * math.sin(rad(10)), 0, math.cos(rad(10)))), HB_W / 2 + .006, HB_H / 2 + .006, HB_T / 2)
    hb.append(gm(cv, 'bookcover'))
    hb.append(gm(page_block('hpages', sgn), 'pages'))
    for sy in (1, -1):                    # 角金
        hb.append(gm(G.box('hcorner', Vector((sgn * (HB_W - .02), sy * (HB_H / 2 - .02), .002)), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)),
                           .026, .026, .008), 'iron'))
hb.append(gm(G.tube('hspine', [Vector((0, -HB_H / 2 - .004, -.002)), Vector((0, HB_H / 2 + .004, -.002))], .014, seg=8), 'bookcover'))
# めくれて立ち上がる頁（術を唱えると燃えて飛ぶ）
fl = []
for k, (ang, sgn) in enumerate(((35, 1), (62, 1), (80, -1), (55, -1))):
    rows = []
    for i in range(7):
        u = i / 6
        a = rad(ang) * (1 - .35 * u)
        x = sgn * math.cos(a) * (HB_W - .02) * u
        z = HB_T + .02 + math.sin(a) * (HB_W - .02) * u
        rows.append([Vector((x, -HB_H / 2 + .02 + (HB_H - .04) * j / 2, z)) for j in range(3)])
    fl.append(A.grid_mesh(f'flpage{k}', rows))
flp = G.join(fl, 'flpages')
G.solidify(flp, .0012)
hb.append(gm(flp, 'pages'))
hbook = G.join(hb, 'handbook')
# 捲る頁：背を軸に回る一枚（骨 page。ゲームが回して、書き写した誰かの頁へ捲る）
rows = []
for i in range(9):
    u = i / 8
    x = .006 + (HB_W - .016) * u
    z = HB_T + .044 + .012 * math.sin(math.pi * u) + math.tan(rad(10)) * x
    rows.append([Vector((x, -HB_H / 2 + .014 + (HB_H - .028) * j / 3, z)) for j in range(4)])
fpage = A.grid_mesh('fpage', rows)
G.solidify(fpage, .0012)
gm(fpage, 'pages')
# 置き方：本の x（開く向き）＝握りの fwd、y（背）＝握りの x、z（頁の面）＝手のひらの向き。手のひらの少し上に浮かせる
# lu は手の甲の向き：頁の面は手のひらの向き（-lu）。右手系にそろえるため背は -lx
Mh = Matrix(((lf.x, -lx.x, -lu.x, 0), (lf.y, -lx.y, -lu.y, 0), (lf.z, -lx.z, -lu.z, 0), (0, 0, 0, 1)))
Mh = Matrix.Translation(lh - lu * .035) @ Mh
hbook.data.transform(Mh)
fpage.data.transform(Mh)
PAGE_AX = (Mh @ Vector((0, -HB_H / 2, HB_T + .04)), Mh @ Vector((0, HB_H / 2, HB_T + .04)))
# 手首の枷と、本の背から垂れる鎖
wr_ = J['l-hand'] * .8 + J['l-elbow'] * .2
fa = (J['l-hand'] - J['l-elbow']).normalized()
cuffo = G.ring_band('cuff', robe_u, wr_ - fa * .05, fa, .045, R=.1, lift=.006, n=24)
G.solidify(cuffo, .006)
gm(cuffo, 'iron')
sp0 = Mh @ Vector((0, -HB_H / 2 - .01, -.01))
sp1 = wr_ - fa * .05 + (sp0 - wr_).normalized() * .04
mid_ = (sp0 + sp1) / 2 + Vector((0, 0, -.12))
hbc = gm(chain('hbchain', bezier([sp0, mid_, sp1], 16), step=.024, hl=.015, w=.0085, r=.003), 'iron')
PARTS += [(hbook, 'hand.L'), (hbc, 'hand.L'), (cuffo, 'forearm.L'), (fpage, 'page')]
log('手の書物')

# ---------- 鉄塊の大剣：分厚く幅広の刃。先は斜めに断ち落とした四角。刃こぼれ、根もとに鋲の補強板と巻いた鎖 ----------
gh, gx, gf, gu = socket_world('grip.R')
LB, GL = 1.42, .44          # 刃の長さ、柄の長さ
sw = []


def slab():
    bm = bmesh.new()
    rings = []
    n = 40
    for k in range(n + 1):
        t = k / n
        z = .09 + LB * t
        w = .135 - .02 * t            # 刃の半分の幅
        th = .03 - .008 * t          # 峰の中ほどの厚み（半分）
        # 先：刃（+x）の側を長く、峰（-x）の側を短く斜めに断つ
        cut = .17
        tt = max(0.0, (t - (1 - cut / LB)) / (cut / LB))
        xe, xs = w, -w + 2 * w * tt * .85
        ring = [(xs, th * .7), (0, th), (xe * .55, th * .8), (xe, .002), (xe * .55, -th * .8), (0, -th), (xs, -th * .7)]
        if tt > 0:
            z = .09 + LB * (1 - cut / LB) + cut * tt
        rings.append([bm.verts.new(Vector((x_ if i_ else xs, y_, z + (0 if i_ != 3 else .0)))) for i_, (x_, y_) in enumerate(ring)])
    for k in range(n):
        for i in range(7):
            bm.faces.new((rings[k][i], rings[k][(i + 1) % 7], rings[k + 1][(i + 1) % 7], rings[k + 1][i]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new('slab')
    bm.to_mesh(me)
    bm.free()
    o = link('slab', me)
    for v in o.data.vertices:        # 刃こぼれ：刃（+x の縁）をところどころ深く欠く
        if abs(v.co.y) < .003 and v.co.x > .05:
            v.co.x -= .014 * max(0, noise.noise(Vector((0, 0, v.co.z * 9))) + .15) + .006 * max(0, noise.noise(Vector((3, 0, v.co.z * 31))))
    return o


sw.append(gm(slab(), 'iron'))
# 補強板と鋲
for sy in (1, -1):
    sw.append(gm(G.box('plate', Vector((0, sy * .027, .2)), Vector((1, 0, 0)), Vector((0, sy, 0)), Vector((0, 0, 1)), .095, .004, .11), 'iron'))
    for zx in ((-.06, .13), (.06, .13), (-.06, .27), (.06, .27), (0, .2)):
        sw.append(gm(sphere('rivet', Vector((zx[0], sy * .032, zx[1])), .009, 1, .6, 1, seg=(6, 4)), 'iron'))
# 鍔：厚い鉄の棒、両端は下へ曲がる
gp = [Vector((-.2 + .4 * t, 0, .07 - .05 * (2 * t - 1) ** 4)) for t in (i / 12 for i in range(13))]
sw.append(gm(G.tube('guard', gp, [.022 if 2 < i < 10 else .017 for i in range(13)], seg=8), 'iron'))
# 柄：長い革巻き。柄頭は重い鉄の輪
sw.append(gm(G.tube('hilt', [Vector((0, 0, .05 - GL * t)) for t in (i / 16 for i in range(17))], [.021 + .002 * (i % 2) for i in range(17)], seg=8), 'leather'))
pz = .05 - GL - .03
sw.append(gm(G.tube('pommel', [Vector((0, math.cos(u) * .045, pz + math.sin(u) * .045)) for u in (j / 16 * math.tau for j in range(17))], .014, seg=6, cap=False), 'iron'))
# 根もとに巻いた鎖と、釘で打ちつけた頁（書庫番の所蔵印）
wrap = [Vector((math.cos(u) * .125, math.sin(u) * .035, .33 + .05 * u / math.tau)) for u in (j / 40 * math.tau * 2 for j in range(41))]
swchain = gm(chain('swchain', wrap, step=.022, hl=.013, w=.0075, r=.0028), 'iron')
tagp = []
for k, (zc, xc, tl) in enumerate(((.5, -.03, .2), (.62, .04, .16))):
    rows = [[Vector((xc + (j / 2 - .5) * .05 + .02 * i / 6, .03, zc - tl * i / 6)) for j in range(3)] for i in range(7)]
    tagp.append(A.grid_mesh(f'swtag{k}', rows))
    sw.append(gm(sphere('nail', Vector((xc, .033, zc)), .006, 1, .5, 1, seg=(6, 4)), 'iron'))
swt = G.join(tagp, 'swtags')
G.noise_push(swt, .002, 30, 4)
G.solidify(swt, .0012)
sw.append(gm(swt, 'paper'))
sword = G.join(sw, 'sword')
# 握りの座標へ：物の x（刃の向き）→ gx、y（刃の厚み）→ -gu、z（刃の先）→ gf
Mw = Matrix(((gx.x, -gu.x, gf.x, gh.x), (gx.y, -gu.y, gf.y, gh.y), (gx.z, -gu.z, gf.z, gh.z), (0, 0, 0, 1)))
sword.data.transform(Mw)
swchain.data.transform(Mw)
PARTS += [(sword, 'gsword'), (swchain, 'gsword')]
log('大剣')


# ================= 写しの武器：書物を捲ると、墨が大剣を書き換えて、書き写した誰かの得物になる =================
# どれも墨と頁でできた幻（黒い墨の芯に、光る文字。まわりに剥がれた頁の切れ端が浮く）。それぞれ別の骨にのせ、ゲームが見せ分ける
def frags(name, z0, z1, r0, n, seed):
    rr = random.Random(seed)
    out = []
    for i in range(n):
        z = rr.uniform(z0, z1)
        a = rr.uniform(0, math.tau)
        rad_ = r0 * rr.uniform(1.3, 2.4)
        c = Vector((math.cos(a) * rad_, math.sin(a) * rad_, z))
        u = Vector((-math.sin(a), math.cos(a), 0))
        v = Vector((0, 0, 1)).lerp(Vector((math.cos(a), math.sin(a), 0)), rr.uniform(0, .5)).normalized()
        w, h = rr.uniform(.03, .06), rr.uniform(.05, .09)
        out.append(A.grid_mesh(f'{name}{i}', [[c + u * (j - .5) * w + v * (k - .5) * h for j in (0, 1)] for k in (0, 1)]))
    return G.join(out, name)


def ph_staff():
    """司祭の写し：香炉を吊るした長い杖"""
    L_UP, L_DN = 1.7, .75
    ps = [G.tube('pst', [Vector((0, 0, -L_DN + (L_UP + L_DN) * i / 20)) for i in range(21)], [.022 + .003 * math.sin(i * 1.7) for i in range(21)], seg=8)]
    hook = [Vector((0, 0, L_UP - .02))] + [Vector((.13 - .13 * math.cos(math.pi * 1.15 * t), 0, L_UP + .1 + .13 * math.sin(math.pi * 1.15 * t))) for t in (i / 16 for i in range(17))]
    ps.append(G.tube('phk', hook, [.024 - .012 * i / len(hook) for i in range(len(hook))], seg=7))
    tip = hook[-1]
    ps.append(G.tube('pch', [tip, tip + Vector((0, 0, -.32))], .006, seg=4))
    cc = tip + Vector((0, 0, -.36))
    for k_ in range(8):
        a = k_ / 8 * math.tau
        ps.append(G.tube(f'prib{k_}', [cc + Vector((math.cos(a) * .1 * (.8 + .3 * math.sin(math.pi * t)), math.sin(a) * .1 * (.8 + .3 * math.sin(math.pi * t)), -.2 * t)) for t in (j / 6 for j in range(7))], .006, seg=4))
    ps.append(frags('pfr', -.3, L_UP, .03, 14, 3))
    return G.join(ps, 'ph_staff')


def ph_glaive():
    """聖騎士の写し：反った片刃の長柄"""
    L_UP, L_DN, LB = 1.15, 1.2, 1.0
    ps = [G.tube('pgh', [Vector((0, 0, -L_DN + (L_UP + L_DN) * i / 24)) for i in range(25)], .024, seg=8)]
    bm = bmesh.new()
    rings = []
    for k in range(25):
        t = k / 24
        z = L_UP + .03 + LB * t
        xs = -.02 - .08 * t * t
        w = (.085 + .17 * math.sin(math.pi * t * .88) ** .7) * (1 - t ** 5)
        th = .018 * (1 - t) + .002
        ring = [(xs, th), (xs + w * .45, th * .7), (xs + w, 0), (xs + w * .45, -th * .7), (xs, -th)]
        rings.append([bm.verts.new(Vector((x_, y_, z + (.05 * t ** 3 if i_ == 2 else 0)))) for i_, (x_, y_) in enumerate(ring)])
    for k in range(24):
        for i in range(5):
            bm.faces.new((rings[k][i], rings[k][(i + 1) % 5], rings[k + 1][(i + 1) % 5], rings[k + 1][i]))
    bm.faces.new(rings[0][::-1])
    me = bpy.data.meshes.new('pgb')
    bm.to_mesh(me)
    bm.free()
    ps.append(link('pgb', me))
    ps.append(frags('pgf', -.6, L_UP + LB, .03, 16, 5))
    return G.join(ps, 'ph_glaive')


def ph_sword():
    """灯持ち（主人公）の写し：まっすぐな長剣"""
    LB = 1.25
    bm = bmesh.new()
    rings = []
    for k in range(13):
        t = k / 12
        z = .1 + LB * t
        w = .036 * (1 - t ** 3) + .002
        th = .009 * (1 - t) + .0015
        rings.append([bm.verts.new(Vector(q)) for q in ((w, 0, z), (0, th, z), (-w, 0, z), (0, -th, z))])
    tipv = bm.verts.new(Vector((0, 0, .1 + LB + .06)))
    for k in range(12):
        for i in range(4):
            bm.faces.new((rings[k][i], rings[k][(i + 1) % 4], rings[k + 1][(i + 1) % 4], rings[k + 1][i]))
    for i in range(4):
        bm.faces.new((rings[-1][i], rings[-1][(i + 1) % 4], tipv))
    bm.faces.new(rings[0][::-1])
    me = bpy.data.meshes.new('psb')
    bm.to_mesh(me)
    bm.free()
    ps = [link('psb', me)]
    ps.append(G.tube('psg', [Vector((-.16 + .32 * t, 0, .08 - .02 * (2 * t - 1) ** 2)) for t in (i / 8 for i in range(9))], .013, seg=6))
    ps.append(G.tube('psh', [Vector((0, 0, .07 - .3 * t)) for t in (i / 6 for i in range(7))], .017, seg=7))
    ps.append(sphere('psp', Vector((0, 0, -.25)), .032, seg=(8, 6)))
    ps.append(frags('psf', -.1, LB, .03, 12, 7))
    return G.join(ps, 'ph_sword')


PHANTOMS = {'ph_staff': ph_staff(), 'ph_glaive': ph_glaive(), 'ph_sword': ph_sword()}
for nm_, o in PHANTOMS.items():
    o.data.transform(Mw)
    gm(o, 'ghost')
    PARTS.append((o, nm_))
# 骨：大剣と写しの武器はそれぞれ右手の子の骨にのる（ゲームが大きさ 0 で隠し、捲るたびに入れ替える）。捲る頁は左手の子
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
for nm_ in ('gsword',) + tuple(PHANTOMS):
    eb_ = arm.data.edit_bones.new(nm_)
    eb_.head, eb_.tail = gh, gh + gf * .15
    eb_.parent = arm.data.edit_bones['hand.R']
    eb_.use_deform = True
    eb_.align_roll(gu)
eb_ = arm.data.edit_bones.new('page')
eb_.head, eb_.tail = PAGE_AX
eb_.parent = arm.data.edit_bones['hand.L']
eb_.use_deform = True
eb_.align_roll(-lu)
bpy.ops.object.mode_set(mode='OBJECT')
for pb in arm.pose.bones:
    pb.rotation_mode = 'QUATERNION'
log('写しの武器')

# ---------- 見えない体の面を消す ----------
def keep_body(c):
    k, t = G.classify(S, c)
    return k.startswith('hand') or (k.startswith('farm') and t > .7) or c.z > neckz - .02


G.delete_faces(body, lambda c: not keep_body(c))
G.decimate(sk, .5)
G.decimate(coat, .55)
G.decimate(robe_u, .65)
G.decimate(body, .6)

# ---------- 重み ----------
skin.copy(wsrc, body)
skin.copy(wsrc, robe_u, smooth=1)


def below_hips(co, ws, k0=.04, k1=-.12):
    k = sstep(waist + k0, waist + k1, co.z)
    tot = sum(ws.values())
    if tot <= 1e-6:
        return {'hips': 1.0}
    out = {b: w * (1 - k) for b, w in ws.items()}
    out['hips'] = out.get('hips', 0) + k * tot
    return out


def sk_scale(co, ws):
    """裾：脚の重みを弱め、下ほど半分を腰へ移す"""
    ws = {b: w * (.35 if b.startswith('shin') else .6 if b.startswith('thigh') else 1) for b, w in ws.items()}
    t = sum(ws.values()) or 1
    ws = {b: w / t for b, w in ws.items()}
    k = .5 * min(1, max(0, (.7 - co.z) / .6))
    leg = sum(w for b, w in ws.items() if b.startswith(('shin', 'thigh')))
    out = {b: (w * (1 - k) if b.startswith(('shin', 'thigh')) else w) for b, w in ws.items()}
    out['hips'] = out.get('hips', 0) + leg * k
    return out


FOOT2SHIN = {f'{b}.{L}': f'shin.{L}' for b in ('foot', 'toe') for L in 'LR'}
LEG2THIGH = {f'{b}.{L}': f'thigh.{L}' for b in ('shin', 'foot', 'toe') for L in 'LR'}
skin.copy(wsrc, sk, allow={'hips', 'thigh.L', 'thigh.R', 'shin.L', 'shin.R'}, smooth=4, scale=sk_scale, remap=FOOT2SHIN)
skin.copy(wsrc, coat, allow={'chest', 'spine', 'hips', 'neck', 'shoulder.L', 'shoulder.R', 'thigh.L', 'thigh.R'}, smooth=4, remap=LEG2THIGH,
          scale=lambda co, ws: below_hips(co, {b: w * (.4 if b.startswith('thigh') else 1) for b, w in ws.items()}))
skin.copy(wsrc, col_, allow={'chest', 'neck', 'shoulder.L', 'shoulder.R'}, smooth=3)
skin.copy(wsrc, pg, allow={'chest', 'neck', 'shoulder.L', 'shoulder.R'}, smooth=3)
skin.copy(wsrc, nb_)
for o, how in PARTS:
    if how == 'chains':
        skin.copy(wsrc, o, allow={'chest', 'spine', 'hips', 'shoulder.L', 'shoulder.R'}, smooth=3, scale=below_hips)
    elif how == 'belt':
        skin.copy(wsrc, o, allow={'hips', 'spine'}, smooth=3)
    elif how == 'tags':
        skin.copy(wsrc, o, allow={'hips', 'thigh.L', 'thigh.R'}, smooth=4, remap=LEG2THIGH,
                  scale=lambda co, ws: {b: w * (.4 if b.startswith('thigh') else 1) for b, w in ws.items()})
    else:
        skin.rigid(o, how)
for o in embers + [eyes]:
    skin.rigid(o, 'head')
MESHES = [body, eyes, robe_u, sk, coat, col_, pg, nb_] + [o for o, _ in PARTS] + embers
for o in MESHES:
    skin.finish(o)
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
J['sword_o'], J['sword_ax'], J['sword_x'] = gh, gf, gx
J['book_c'] = BOOK_C
bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}
if os.environ.get('SAVE'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])


RARM = {   # 得物ごとの右腕（確かめ用）
    'gsword': None,
    'ph_staff': {'grip': (-.36, -.3, 1.3), 'fwd': (.05, -.12, 1), 'up': (0, -1, 0), 'elbow': (-.7, .3, -.4), 'elbow_local': False},
    'ph_glaive': {'grip': (-.44, -.26, 1.22), 'fwd': (.1, -.45, .88), 'up': (0, -1, 0), 'elbow': (-.7, .4, -.3), 'elbow_local': False},
    'ph_sword': {'grip': (-.36, -.42, 1.25), 'fwd': (.25, -.85, .45), 'up': (-.3, -.2, 1), 'elbow': (-.6, .3, -.6), 'elbow_local': False},
}


def show(mode):
    """見せる得物だけ大きさ 1、ほかは 0（ゲームと同じ隠し方）"""
    for nm_ in RARM:
        arm.pose.bones[nm_].scale = (1, 1, 1) if nm_ == mode else (1e-3, 1e-3, 1e-3)
    bpy.context.view_layer.update()


def stand(on=True, mode='gsword'):
    """確かめ用の姿勢：右手は大剣を下げて切っ先を床へ（引きずる構え）。左手は開いた書物を胸の前に掲げる。首を突き出して見下ろす"""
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
            pb.scale = (1, 1, 1)
        bpy.context.view_layer.update()
        return
    sol = PZ.Solver(arm)
    gR = Vector((-.4, -.2, J['r-hand'].z + .04))         # 腕を自然に垂らした手の位置（腰へ引き寄せると肘が鋭く折れる）
    tip = Vector((-.62, -1.3, .03))
    fR = (tip - gR).normalized()
    P = {'hips': {'r': (0, 0, 0)}, 'spine': (2, 0, 0), 'chest': (4, 0, 0), 'neck': (9, 0, 0), 'head': (-5, 0, 0),
         'arm.R': RARM[mode] or {'grip': tuple(gR), 'fwd': tuple(fR), 'up': (-1, -.1, .25), 'elbow': (-.5, .7, -.3), 'elbow_local': False},
         'arm.L': {'grip': (.3, -.34, chestz - .02), 'fwd': (-.6, -.75, .1), 'up': (0, -.4, -.92), 'elbow': (.8, .2, -.5), 'elbow_local': False},
         'fist.R': 1.0, 'fist.L': .15}
    for n, (q, loc) in sol.solve(P).items():
        pb = arm.pose.bones[n]
        pb.rotation_quaternion = q
        if loc is not None:
            pb.location = loc
    show(mode)


def mode_sheet(prefix):
    """書き写した誰かの得物を、一つずつ持たせて撮る"""
    import studio
    fs = []
    for md in RARM:
        stand(mode=md)
        fs.append(studio.shoot(os.path.join(RENDER, f'{prefix}_mode_{md}.png'), 25, dist=5.0, h=1.6, tgt=1.4))
    studio.sheet(fs, 4, os.path.join(RENDER, f'{prefix}_modes.png'))


if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, dist=6.4, h=1.5, tgt=1.25) for a in (0, 40, 90, 180, 270)]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.7, h=2.05, tgt=1.95, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_back.png'), 150, dist=2.8, h=1.9, tgt=1.55, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_torso.png'), 30, dist=2.4, h=1.5, tgt=1.3, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
    mode_sheet('geo')
    stand(False)
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：衣・肌・骨・紙・書物・鉄を一枚の絵に（目の火は別：ゲームで光らせる）----------
import numpy as np
import texture as X, librarian_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
GLOW = embers
CLOTH = [o for o in MESHES if o not in GLOW]
DENS = {'ph_staff': .7, 'ph_glaive': .7, 'ph_sword': .7, 'body': 1.4, 'eyes': .8, 'horns': 1.2, 'strips': 1.3, 'bigbook': 1.1, 'handbook': 1.2, 'sword': 1.0, 'collar': 1.1}
CHAINS = ('bchains', 'hchains', 'hbchain', 'swchain')
for i, o in enumerate(CLOTH):
    if o.name in CHAINS:          # 鎖：どの輪も同じ小さな絵の場所（千を超える輪が、それぞれ絵の場所と余白を取らないように）
        X.chain_uv(o)
    else:
        X.unwrap(o, 'smart')
        if o.name not in ('eyes', 'body'):
            X.absorb_slivers(o)
        X.set_density(o, DENS.get(o.name, 1.0))
    X.offset_uv(o, 50.0 * i)      # 物ごとに離して置き、重なりをまとめるのは同じ物の中だけにする
    for p in o.data.polygons:
        p.use_smooth = True
for o in CLOTH:
    if not o.material_slots or any(ms.material is None for ms in o.material_slots):
        log('素材のない物', o.name)
lb = X.join(CLOTH, 'librarian')
X.pack(lb, merge=True)
log('UV')
R = X.bake_maps(lb, TEX, ao_size=TEX // 2)
R['cov'] = R['M'] >= 0
names = [s_.material.name for s_ in lb.material_slots]
JJ = {k: list(v) for k, v in J.items()}
if os.environ.get('DUMP'):
    np.savez_compressed(os.environ['DUMP'], names=np.array(names), J=json.dumps(JJ),
                        edges=json.dumps(EDGES), **{k: v for k, v in R.items() if isinstance(v, np.ndarray)})
col_c, hgt, rough, metal, burn = librarian_paint.paint(R, names, JJ, tex=fetch_tex.fetch(), edges=EDGES)
log('描く')
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='librarian_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_c, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
# ORM の R（陰の欄）は使わない：後半に燃え上がる所の目印（角と背の書物の頁）を入れる（ゲームが光らせる）
f_orm = X.save(down(np.stack([burn, rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
for i in range(len(lb.material_slots) - 1, 0, -1):
    lb.active_material_index = i
    bpy.context.view_layer.objects.active = lb
    bpy.ops.object.material_slot_remove()
for p in lb.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('librarian')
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
tn = timg(f_nrm, 'Non-Color')
nm_ = nt.nodes.new('ShaderNodeNormalMap')
nt.links.new(tn.outputs['Color'], nm_.inputs['Color'])
nt.links.new(nm_.outputs['Normal'], bs.inputs['Normal'])
m.use_backface_culling = False
lb.material_slots[0].material = m
MESHES = [lb] + GLOW
log('素材')

if RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'fin_{a:03d}.png'), a, dist=6.2, h=1.5, tgt=1.25) for a in (0, 40, 90, 180, 300)]
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 20, dist=1.5, h=2.1, tgt=2.0, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_back.png'), 150, dist=2.8, h=1.9, tgt=1.55, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_torso.png'), 25, dist=2.2, h=1.5, tgt=1.4, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    # 主人公の目の高さから見上げる
    studio.shoot(os.path.join(RENDER, 'fin_low.png'), 18, dist=2.7, h=.95, tgt=1.6, lens=24, res=(900, 1200))
    for nm2, ang, d_, h_, t_ in (('detail_front', 20, 2.4, 1.6, 1.4), ('detail_back', 165, 2.4, 1.9, 1.6), ('detail_sword', 330, 2.0, 1.0, .7)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    mode_sheet('fin')
    stand(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ---------- 骨に結び、動きを作る ----------
# ゲームは「骨入りの形」を一つだけ読むので、衣・肌・骨・書物・大剣・写しの武器・目の火を一つにまとめる（素材は「librarian」と「glow」の二つ）
import pose as PZ, librarian_anim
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
bpy.context.view_layer.objects.active = lb
bpy.ops.object.join()
lb = bpy.context.view_layer.objects.active
lb.name = 'librarian'
skin.finish(lb)
skin.bind([lb], arm)
log('まとめ', [s_.material.name for s_ in lb.material_slots], sum(len(p.vertices) - 2 for p in lb.data.polygons))
scn = bpy.context.scene
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = librarian_anim.build(arm, SOL)
arm['loco'] = json.dumps({k: round(v, 3) for k, v in librarian_anim.LOCO.items()})
arm.animation_data.action = acts['idle_gs']
log('動き', len(acts))

bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
lb.select_set(True)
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
    for nm_, u, ang, wp in librarian_anim.SHOTS:
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        for w_ in librarian_anim.WEAPONS:
            arm.pose.bones[w_].scale = (1, 1, 1) if w_ == wp else (1e-3,) * 3
        bpy.context.view_layer.update()
        fs.append(studio.shoot(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, dist=8.0, h=1.8, tgt=1.4))
    studio.sheet(fs, 6, os.path.join(RENDER, 'anim.png'))
    for w_ in librarian_anim.WEAPONS:
        arm.pose.bones[w_].scale = (1, 1, 1)
    arm.animation_data.action = acts['idle_gs']
    scn.frame_set(0)
    log('絵（動き）')
