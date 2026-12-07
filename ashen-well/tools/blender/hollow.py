"""灰の井戸の亡者（灯を失った灯持ちのなれの果て）を組み立てる：素体 → 体を彫る → ぼろ布・縄・包帯 → 骨と重み → 質感 → GLB
使い方：python hollow.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo     形だけ（質感を作らない）。CLAY=1 で形の絵を撮る
素体と体つきの差分は MakeHuman（CC0）。fetch_mh.py が mh_cache/ に取ってくる。

形の考え方（主人公と同じ「灯持ち」だった者が、灯を失って灰に呑まれた姿）
- 体：老いて痩せこけた男。肋骨の籠が張り出し、腹はへこみ、頬はこけ、目は暗い穴。穴の奥に残り火がかすかに灯る
- 服：灯持ちの装いが朽ちた残り。肩に短い肩掛けのぼろ（主人公の頭巾と肩掛けの名残）、裂けた麻の胴衣、
      腰に巻いた縄、長さのふぞろいな布の帯を垂らした腰布。左の前腕と右の脛に包帯、足は布で巻いただけ
- 持ち物：右手に錆びた山刀。左の腰に、縄で吊るした割れた灯（火はもう無い）"""
import sys, os, math, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion, noise
from mathutils.bvhtree import BVHTree
import human, fetch_mh, garment as G, skin
from rig import reset, lin

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else None)
RENDER = sys.argv[2] if len(sys.argv) > 2 else None
STAGE = os.environ.get('STAGE', 'all')
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


up = lambda v: max(0.0, min(1.0, v))
sstep = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(up((v - a) / (b - a)))

# 体つき：老いた男、筋肉も脂肪も最小。背はやや低め
MIX = {'caucasian-male-old': .6, 'asian-male-young': .4,
       'universal-male-old-minmuscle-minweight': 1.0,
       'male-old-minmuscle-minweight-minheight': .25}
reset()
fetch_mh.fetch()
H = human.load(fetch_mh.CACHE, MIX)
human.repose(H)
J = H['J']
S = G.skeleton(J)
log('素体', 'height', round(float(H['V'][:, 2].max()), 3))


def thin_limbs():
    """手足と首を骨の線へ寄せて細くする（皮と骨だけ）。関節のまわりは細くしない＝肘・膝がこぶのように浮く。
    素体の全部の頂点（服の元になる tights も）を動かすので、服も細い手足に沿う"""
    K = {'uarm': .34, 'farm': .32, 'thigh': .3, 'shin': .28, 'neck': .22, 'hand': .12}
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


thin_limbs()
log('手足を細く')

C = {'skin': 0x6e655b, 'rag': 0x4b4338, 'cowl': 0x37332d, 'rope': 0x5b4b36, 'band': 0x857a66, 'wrap': 0x4f463a,
     'wood': 0x3a2c20, 'iron': 0x55504a, 'blade': 0x6b5a48}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
EMB = bpy.data.materials.new('glow')   # 目の奥の残り火（ゲームでは光る素材に差し替える）
EMB.use_nodes = True
_b = EMB.node_tree.nodes['Principled BSDF']
_b.inputs['Base Color'].default_value = (1, .3, .08, 1)
_b.inputs['Emission Color'].default_value = (1, .3, .06, 1)
_b.inputs['Emission Strength'].default_value = 6

# ---------- 骨組み：主人公と同じ骨（同じ動きの素材を使い回せる）----------
B, ROLLS = skin.bones(J)
arm = human.armature('hollow_rig', B, ROLLS)
wsrc = skin.weight_source(H, arm)
wsrc.hide_render = True
log('骨', len(B))

E = {s: J[f'{s}-eye'] for s in ('l', 'r')}
eye = (E['l'] + E['r']) / 2
neckz = J['neck'].z
waist = J['spine-3'].z - .01
chestz = J['spine-1'].z
TORSO = ('pelvis', 'spine', 'chest', 'neck')

# ---------- 体：まるごと見せる。彫って痩せこけさせる ----------
body = human.make(H, 'body', {'body'})
bv = body.data.vertices
yc = J['spine-1'].y                  # 胴の前後の中心


def carve(f):
    """頂点ごとに、法線の逆向き（内へ）f(位置, 法線) だけ動かす"""
    body.data.update()
    hy = J['head'].y

    def outward(p, n):   # 口の中・鼻の穴など内向きの面は彫らない（外へ突き抜けて黒い三角になる）
        c = Vector((0, hy if p.z > neckz else yc, p.z))
        return n.dot(p - c) > .3 * (p - c).length
    d = [f(v.co.copy(), v.normal.copy()) if outward(v.co, v.normal) else 0 for v in bv]
    for v, k in zip(bv, d):
        if k:
            v.co -= v.normal * k
    body.data.update()


# 目のくぼみ：眼窩が深く落ちくぼむ（目玉は無い。奥は暗い穴）
def f_eye(p, n):
    k = 0
    for s in ('l', 'r'):
        c = E[s] + Vector((0, .004, .002))
        d = ((p.x - c.x) / 1.15) ** 2 + ((p.z - c.z) / .9) ** 2
        if p.y < c.y + .02:
            k = max(k, .007 * sstep(.032 ** 2, .012 ** 2, d))
    return k


# 頬のこけ：頬骨の下から顎の角の手前まで
def f_cheek(p, n):
    if p.y > eye.y + .03 or abs(p.x) < .025:
        return 0
    zc = eye.z - .062
    d = math.hypot((abs(p.x) - .046) / 1.0, (p.z - zc) / 1.4)
    return .013 * sstep(.04, .008, d)          # 頬骨の下が深くえぐれる（頬骨・顎の骨が浮く）


# こめかみ：くぼむ
def f_temple(p, n):
    if abs(p.x) < .05:
        return 0
    d = math.hypot(abs(p.x) - .068, (p.z - (eye.z + .02)) / 1.2, (p.y - (eye.y + .03)) / 1.2)
    return .008 * sstep(.028, .005, d)


# 腹：肋骨の籠の下で大きくへこむ（籠が張り出して見える）
def f_belly(p, n):
    if p.y > yc - .02 or not (waist - .05 < p.z < chestz + .02):
        return 0
    rib_bot = chestz - .07 - .05 * up(abs(p.x) / .12)            # 籠の下の縁（脇へ行くほど下がる）
    k = sstep(rib_bot, rib_bot - .025, p.z) * sstep(waist - .07, waist + .0, p.z) * sstep(.18, .07, abs(p.x))
    return .065 * k                              # 異常なほど深く：背骨に張りつくほど


# 肋骨：胸の横から前へ、斜めに下る畝。間をへこませる（細かい畝は質感の法線の絵が足す）
def f_ribs(p, n):
    if not (chestz - .16 < p.z < chestz + .1) or p.y > yc + .06:
        return 0
    a = math.atan2(p.x, -(p.y - yc))                                     # 0 が正面
    if abs(a) < .25:
        return 0                                                         # 胸骨のところは平ら
    u = p.z + .05 * (1 - abs(a) / math.pi) - .03 * abs(a) / math.pi      # 前へ行くほど下がる
    w = .5 - .5 * math.cos(u / .034 * math.tau)
    zone = sstep(chestz + .09, chestz + .04, p.z) * sstep(chestz - .16, chestz - .1, p.z) * sstep(.25, .5, abs(a))
    return .009 * w * zone


# 鎖骨の下・肩の付け根：くぼむ（骨ばった肩）
def f_clav(p, n):
    k = 0
    for s in ('l', 'r'):
        c = J[f'{s}-clavicle'] * .45 + J[f'{s}-shoulder'] * .55 + Vector((0, -.04, -.035))
        k = max(k, .011 * sstep(.045, .01, (p - c).length))
    return k


# 首：のどの両脇の筋だけが残り、そのあいだと鎖骨の上がくぼむ
def f_neck(p, n):
    if not (neckz - .08 < p.z < neckz + .06) or p.y > J['neck'].y:
        return 0
    return .006 * sstep(.02, .0, abs(abs(p.x) - .028)) * sstep(neckz + .06, neckz + .02, p.z)


for f in (f_eye, f_cheek, f_temple, f_belly, f_ribs, f_clav, f_neck):
    carve(f)
G.smooth(body, 1, .25)
G.setmat(body, M['skin'])
log('体を彫る')

# 口：唇が干からびて縮み、歯がむき出し
teeth = human.make(H, 'teeth', {'helper-upper-teeth', 'helper-lower-teeth'})
MZ = sum(v.co.z for v in teeth.data.vertices) / len(teeth.data.vertices)      # 唇の高さ（素体の「口」の目印は鼻の下にずれている）
J['lips'] = Vector((0, J['mouth'].y, MZ))
G.delete_faces(body, lambda c: (c.x / .021) ** 2 + ((c.z - MZ) / .0085) ** 2 < 1 and c.y < J['mouth'].y - .04)
G.setmat(teeth, G.mat('teeth', lin(0x8a7a5a), .6))
# 目：まぶたごと無い。眼窩は黒い穴（奥に器の形の内張り）で、その奥に残り火の粒
G.delete_faces(body, lambda c: any(((c.x - E[s].x) / .018) ** 2 + ((c.z - E[s].z - .001) / .012) ** 2 < 1 and c.y < E[s].y + .006 for s in ('l', 'r')))
eyes = None
for s in ('l', 'r'):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1)
    c0 = E[s] + Vector((0, .014, .001))
    for v in bm.verts:
        v.co = c0 + Vector((v.co.x * .025, v.co.y * .028, v.co.z * .017))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < E[s].y - .004], context='VERTS')
    me = bpy.data.meshes.new('socket' + s)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new('socket' + s, me)
    bpy.context.scene.collection.objects.link(o)
    eyes = o if eyes is None else G.join([eyes, o], 'eyes')
eyes.name = 'eyes'
G.setmat(eyes, G.mat('eyew', lin(0x0a0908), .4))
embers = []
for s in ('l', 'r'):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=.0035)
    me = bpy.data.meshes.new('ember' + s)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new('ember' + s, me)
    bpy.context.scene.collection.objects.link(o)
    o.data.transform(Matrix.Translation(E[s] + Vector((0, .006, 0))))
    G.setmat(o, EMB)
    embers.append(o)

# ---------- 肋骨：胸の皮の下に浮き出た骨。体の面に沿って、脇から前へ斜めに下る骨を左右 7 本ずつ ----------
_tor = body.copy()
_tor.data = body.data.copy()
bpy.context.scene.collection.objects.link(_tor)
G.delete_faces(_tor, lambda c: G.classify(S, c)[0] not in ('chest', 'spine', 'pelvis', 'clav.L', 'clav.R'))
bpy.context.view_layer.update()
_bt = BVHTree.FromObject(_tor, bpy.context.evaluated_depsgraph_get())
bpy.data.objects.remove(_tor)
ribs = []
for sgn in (1, -1):
    for n_ in range(-5, 3):
        pts, rr = [], []
        for i in range(16):
            a = .3 + (1.85 - .3) * i / 15
            z = n_ * .034 + chestz + .025 - .05 * (1 - a / math.pi) + .03 * a / math.pi
            if not (chestz - .17 < z < chestz + .085):
                continue
            d = Vector((sgn * math.sin(a), -math.cos(a), 0))
            c = Vector((0, yc - .075, z))     # 胴の前後の真ん中（背骨の関節は背中寄りにある）
            h = _bt.ray_cast(c, d, .4)          # 胴の内側から外へ：腕や服に邪魔されない
            if h[0] is None:
                continue
            nn = h[1] if h[1].dot(d) > 0 else -h[1]
            pts.append(h[0] + nn * .003)
            rr.append(.0075 * (.5 + .5 * math.sin(math.pi * i / 15)))
        if len(pts) > 3:
            rb = G.tube(f'rib{sgn}{n_}', pts, rr, seg=5)
            G.setmat(rb, M['skin'])
            ribs.append(rb)
log('肋骨', len(ribs))

# ---------- 胴衣：裂けた麻の胴衣。右肩はちぎれて無い。左の脇腹が大きく裂け、肋骨が見える ----------
tu = human.make(H, 'tunic', {'helper-tights'}, G.region(S, {'pelvis': (.55, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.L': (0, 1), 'clav.R': (0, .55),
                                                          'uarm.L': (0, .4), 'neck': (0, .05)}))
G.smooth(tu, 8, .6)
G.subdiv(tu, 1)
G.inflate(tu, .006)
G.push_from(tu, body, .005)
rnd = random.Random(5)


def rip(c):
    # 左の脇腹の裂け目（体の左は +X）：ふちはぎざぎざ
    nz = noise.noise(c * 28) * .025
    e1 = ((c.x - .085) / .075) ** 2 + ((c.z - (chestz - .07)) / .085) ** 2 < (1 + nz * 8) and c.y < yc + .03
    # 首まわり：前が深く落ちる（襟ぐりが伸びきった）
    e2 = c.y < yc and c.z > neckz - .06 - .05 * sstep(.09, 0, abs(c.x))
    # 虫食いの穴
    e3 = noise.noise(c * 13 + Vector((3, 1, 2))) > .42
    # 裾：ふぞろいに破れる
    e4 = c.z < waist - .02 + .05 * (noise.noise(Vector((c.x * 9, c.y * 9, 1))) + .4)
    # 右の肩口：ちぎれたぎざぎざの縁
    e5 = c.x < -.12 and c.z > chestz - .02 + .03 * noise.noise(c * 30)
    # 前身ごろは朽ち落ちた：左肩から右の腰へ斜めに残る一本の帯だけ（肋骨と腹が見える）
    pa, pb = Vector((.11, 0, chestz + .13)), Vector((-.12, 0, waist + .01))
    ab = pb - pa
    tq = up(((c - pa).dot(ab)) / ab.length_squared)
    q = pa + ab * tq
    band = math.hypot(c.x - q.x, c.z - q.z) < .04 + .008 * noise.noise(c * 40)
    e6 = c.y < yc - .015 and not band
    return e1 or e2 or e3 or e4 or e5 or e6


G.delete_faces(tu, rip)


def relax_boundary(ob, iters=8, fac=.5):
    """破れ目の縁（面を消して階段状になった縁）を、縁に沿ってならす。そのあと少しだけぎざぎざに"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bv_ = [v for v in bm.verts if v.is_boundary]
    nb = {v: [e.other_vert(v) for e in v.link_edges if e.is_boundary] for v in bv_}
    for _ in range(iters):
        new = {v: v.co.lerp(sum((u.co for u in nb[v]), Vector()) / len(nb[v]), fac) for v in bv_ if len(nb[v]) == 2}
        for v, c in new.items():
            v.co = c
    for v in bv_:
        v.co += Vector((noise.noise(v.co * 90), noise.noise(v.co * 90 + Vector((5, 1, 3))), noise.noise(v.co * 90 + Vector((2, 7, 1))))) * .004
    bm.to_mesh(ob.data)
    bm.free()


relax_boundary(tu)


def edge_pts(ob, step=.003):
    """布の縁（穴の縁も）に沿って点を並べる。質感を描くとき「縁からの距離」を測る（ほつれ・焦げ）"""
    out = []
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        if e.is_boundary:
            a, b = e.verts[0].co, e.verts[1].co
            n = max(1, int((b - a).length / step))
            out += [tuple(a.lerp(b, i / n)) for i in range(n)]
    bm.free()
    return out


EDGES = {'rag': edge_pts(tu)}
G.noise_push(tu, .004, 22, 3)
G.solidify(tu, .003)
G.setmat(tu, M['rag'])
log('胴衣')

# ---------- 腰布：腰から膝の上まで、長さのふぞろいな布の帯の束。前と後ろの真ん中は長い ----------
legcol = human.make(H, 'legcol', {'body'}, G.region(S, {'pelvis': (0, 1), 'thigh.*': (0, 1)}), uv=False)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
trees = [BVHTree.FromObject(o, dg) for o in (legcol, tu)]
NS, NR = 56, 22
topz, botz = waist + .01, J['l-knee'].z + .02
yc0 = J['pelvis'].y + .01


def r_in(z, a):
    d = Vector((math.sin(a), -math.cos(a), 0))
    c = Vector((0, yc0, z))
    best = 0
    for t in trees:
        h = t.ray_cast(c + d * .6, -d, .6)
        if h[0] is not None:
            best = max(best, (h[0] - c).length)
    return best or .11


rad = []
for r in range(NR):
    z = topz - (topz - botz) * r / (NR - 1)
    row = []
    for i in range(NS):
        a = 2 * math.pi * i / NS
        b0 = r_in(z, a) + .012
        if rad:
            b0 = max(b0, rad[-1][i])
        row.append(b0)
    for _ in range(2):
        rr = row[:]
        row = [(rr[i - 1] + 2 * rr[i] + rr[(i + 1) % NS]) / 4 for i in range(NS)]
    rad.append(row)
# 帯：一本ずつ別の布として作る（裂け目で分かれる）。帯ごとに長さが違い、裾の端は少し尖る。前と後ろの真ん中は長い
NSTRIP = 13
bm = bmesh.new()
per = NS / NSTRIP
for k in range(NSTRIP):
    a_mid = 2 * math.pi * (k + .5) / NSTRIP
    front = max(math.cos(a_mid), 0) ** 4 + max(-math.cos(a_mid), 0) ** 6 * .8
    L = up(.4 + .45 * front + rnd.uniform(-.15, .15))
    i0, i1 = k * per - .25, (k + 1) * per + .25          # 隣とわずかに重ねる（上の方で隙間が見えない）
    nc = max(3, int(round(i1 - i0)) + 1)
    tip = rnd.uniform(-.06, .06)
    jag = [rnd.uniform(-.05, .05) for _ in range(nc)]
    grid = []
    for r in range(NR):
        t = r / (NR - 1)
        row = []
        for c in range(nc):
            fi = i0 + (i1 - i0) * c / (nc - 1)
            a = 2 * math.pi * fi / NS
            j = int(math.floor(fi)) % NS
            f_ = fi - math.floor(fi)
            rr_row = rad[min(NR - 1, int(t * L * (NR - 1)))]
            b0 = rr_row[j] * (1 - f_) + rr_row[(j + 1) % NS] * f_
            tl = t * (L - .08 * abs(c / (nc - 1) - .5 + tip) * 2 * t + jag[c] * t)   # 裾の端：真ん中が少し長く、ぎざぎざ
            z = topz - (topz - botz) * tl
            fold = .012 * math.sin(a * 11 + 1.3) * tl
            rr = b0 + .035 * tl ** 1.3 + fold + .004 * (k % 2)      # 隣の帯と少し前後にずれる
            row.append(bm.verts.new((math.sin(a) * rr, -math.cos(a) * rr + yc0, z)))
        grid.append(row)
    for r in range(NR - 1):
        for c in range(nc - 1):
            bm.faces.new((grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]))
me = bpy.data.meshes.new('loin')
bm.to_mesh(me)
bm.free()
lo = bpy.data.objects.new('loin', me)
bpy.context.scene.collection.objects.link(lo)
bpy.data.objects.remove(legcol)
G.noise_push(lo, .006, 14, 4)
EDGES['rag'] += edge_pts(lo)
G.solidify(lo, .004)
G.setmat(lo, M['rag'])
log('腰布')

# ---------- 縄：腰に二巻き。前で結び、端が垂れる。左の腰から割れた灯を吊るす ----------
dg = bpy.context.evaluated_depsgraph_get()
torso = human.make(H, 'torsocol', {'body'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'thigh.*': (0, .3)}), uv=False)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
rtrees = [BVHTree.FromObject(o, dg) for o in (lo, tu, torso)]


def wrap_pts(c, nrm, n=40, lift=.007):
    a1 = Vector((1, 0, 0)) if abs(nrm.x) < .9 else Vector((0, 1, 0))
    a1 = (a1 - nrm * a1.dot(nrm)).normalized()
    a2 = nrm.cross(a1).normalized()
    pts = []
    for i in range(n):
        t = i / n * math.tau
        d = a1 * math.cos(t) + a2 * math.sin(t)
        hs = [h for h in (tr.ray_cast(c + d * .6, -d, .6) for tr in rtrees) if h[0] is not None]
        if hs:
            h = min(hs, key=lambda h: h[3])
            pts.append(h[0] + h[1] * lift)
    return pts


ropes = []
for k, (dz, tilt) in enumerate(((-.0, .0), (-.03, .12))):
    nrm = Vector((tilt, .05, 1)).normalized()
    pts = wrap_pts(Vector((0, yc0, topz - .005 + dz)), nrm)
    pts.append(pts[0])
    rp = G.tube(f'rope{k}', pts, .0085, seg=6, cap=False)
    G.setmat(rp, M['rope'])
    ropes.append(rp)
# 結び目と垂れた端（前の右寄り）
fr = min(wrap_pts(Vector((0, yc0, topz - .02)), Vector((0, 0, 1))), key=lambda p: p.y + .3 * abs(p.x + .06))
kn = G.tube('knot', [fr + Vector((0, -.004, .012)), fr + Vector((0, -.016, 0)), fr + Vector((0, -.006, -.014))], [.012, .016, .011], seg=7)
G.setmat(kn, M['rope'])
ropes.append(kn)
for j, (dx, L_) in enumerate(((.012, .2), (-.01, .14))):
    p0 = fr + Vector((dx, -.012, -.01))
    pts = [p0 + Vector((.01 * math.sin(t * 3 + j), -.03 * t - .006 * t * t, -L_ * t)) for t in (i / 7 for i in range(8))]
    te = G.tube(f'rope_end{j}', pts, [.0075 * (1 - .4 * i / 7) for i in range(8)], seg=6)
    G.setmat(te, M['rope'])
    ropes.append(te)
bpy.data.objects.remove(torso)
log('縄')

# ---------- 包帯：左の前腕（手首から肘の下まで）と、右の脛。少しずつ傾けて巻き重ねる ----------
bands = []


def bandage(name, a, b, t0, t1, n, w, lift=.004):
    ax = (b - a).normalized()
    side = ax.orthogonal().normalized()
    for i in range(n):
        t = t0 + (t1 - t0) * (i + .5) / n
        q = Quaternion(side, math.radians(14 if i % 2 else -9))
        rb = G.ring_band(f'{name}{i}', body, a.lerp(b, t), q @ ax, w * rnd.uniform(.85, 1.1), R=.1, lift=lift + .0015 * (i % 2))
        G.solidify(rb, .0025)
        G.setmat(rb, M['band'])
        bands.append(rb)


bandage('bandL', J['l-elbow'], J['l-hand'], .18, .97, 10, .03, lift=.002)
bandage('bandR', J['r-knee'], J['r-ankle'], .12, .78, 9, .036, lift=.002)
# 足の巻き布：足の甲と踵を覆い、指先は出ている
fw = human.make(H, 'footwrap', {'helper-tights'}, G.region(S, {'foot.*': (0, .72), 'shin.*': (.86, 1)}))
G.smooth(fw, 3, .5)
G.inflate(fw, .006)
G.push_from(fw, body, .004)
G.noise_push(fw, .002, 40, 6)
G.solidify(fw, .003)
G.setmat(fw, M['wrap'])
log('包帯')

# ---------- 肩掛けのぼろ：灯持ちの肩掛けの名残。首まわりから胸の上まで、裂けて穴だらけ ----------
cw = G.hood_mantle('cowl', J, [body, tu], neckz - .01, neckz - .22, NZ=26, NA=60, cap=False,
                   open_top=neckz + .2, open_bot=neckz + .1, mantle_gap=120, off_head=.008, off_back=.02, off_low=.016,
                   tatter=.09, tatter_zone=.1, slits=12, holes=4, seed=21, folds=.012, hug=.45, bridge=3)
G.decimate(cw, .35)
relax_boundary(cw, 4)
EDGES['cowl'] = edge_pts(cw)
G.solidify(cw, .005)
G.setmat(cw, M['cowl'])
log('肩掛け')


# ---------- 持ち物：錆びた山刀（右手）・割れた灯（左の腰に縄で）。Poly Haven の古道具（CC0）----------
def import_gear(pid, length, ratio, kind, guard=.15):
    import fetch_gear, numpy as np
    path = fetch_gear.fetch([pid])[pid]
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    obs = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    for o in obs:
        o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world = Matrix()
    for o in [o for o in bpy.data.objects if o not in before and o.type != 'MESH']:
        bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    dm = ob.modifiers.new('dec', 'DECIMATE')
    dm.ratio = ratio
    dm.use_collapse_triangulate = True
    G.apply_mods(ob)
    co = np.array([v.co for v in ob.data.vertices])
    zr = co[:, 2].max() - co[:, 2].min()
    s = length / zr
    if kind == 'blade':     # gear.py と同じ決まり：刃は -Y（ゲームの +Z）、平たい面は +Z、鍔は y=-guard
        wide = co[np.argsort(-np.abs(co[:, 0]))[:20]]
        gz = float(np.median(wide[:, 2]))
        ob.data.transform(Matrix.Translation((0, -guard, 0)) @ Matrix.Rotation(math.radians(90), 4, 'X') @ Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation((0, 0, -gz)))
    else:                   # 提げ手の上端を原点に
        ob.data.transform(Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation((-co[:, 0].mean(), -co[:, 1].mean(), -co[:, 2].max())))
    ob.name = pid
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def socket_world(bone):
    """受け口の骨の頭・向き：x＝刃にも手のひらにも直角、y＝刃の向き、z＝手のひらの向き（ゲームの決まりと同じ）"""
    h, t, _, _ = B[bone]
    fwd = (t - h).normalized()
    upv = ROLLS[bone].normalized()
    x = upv.cross(fwd).normalized()
    upv = fwd.cross(x)
    return h, x, fwd, upv


GEAR = []
try:
    bl = import_gear('machete', .62, .35, 'blade', guard=.12)
    h, x, fwd, upv = socket_world('grip.R')
    # 物の座標（Blender）：x はそのまま、刃は -Y、平たい面は +Z → 世界：x、fwd、upv
    Mw = Matrix(((x.x, fwd.x * -1, upv.x, h.x), (x.y, -fwd.y, upv.y, h.y), (x.z, -fwd.z, upv.z, h.z), (0, 0, 0, 1)))
    bl.data.transform(Mw)
    bl['rigid'] = 'hand.R'
    GEAR.append(bl)
    ln = import_gear('Lantern_01', .2, .04, 'lamp')
    hang = Vector((.175, J['pelvis'].y - .02, topz - .004))      # 提げ手を腰の縄に直接ひっかける
    ln.data.transform(Matrix.Translation(hang) @ Matrix.Rotation(math.radians(-10), 4, 'Y') @ Matrix.Rotation(math.radians(6), 4, 'X'))
    ln['rigid'] = 'hips'
    # 割れた灯：硝子は無い（枠だけ）
    gl_ = [i for i, ms in enumerate(ln.material_slots) if ms.material and 'glass' in ms.material.name.lower()]
    if gl_:
        bm = bmesh.new()
        bm.from_mesh(ln.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in gl_], context='FACES')
        bm.to_mesh(ln.data)
        bm.free()
    GEAR.append(ln)
    log('持ち物')
except Exception as e:
    log('持ち物を作れなかった', e)

# ---------- 面を減らす ----------
# 亡者は一度に何体も出る：一体あたりを主人公より軽く（目安 2 万面以下）
def decimate_keep(ob, ratio, keep):
    """面を減らす。keep(位置) が 1 に近い所（顔・肋骨・腹）ほど細かさを残す"""
    vg = ob.vertex_groups.new(name='keep')
    for v in ob.data.vertices:
        vg.add([v.index], keep(v.co), 'REPLACE')
    m = ob.modifiers.new('dec', 'DECIMATE')
    m.ratio = ratio
    m.use_collapse_triangulate = True
    m.vertex_group = 'keep'
    m.vertex_group_factor = 1.5
    m.invert_vertex_group = True
    G.apply_mods(ob)
    if ob.vertex_groups.get('keep'):
        ob.vertex_groups.remove(ob.vertex_groups['keep'])


n0 = len(body.data.vertices)
face_n = lambda: sum(1 for v in body.data.vertices if v.co.z > neckz + .06)
log('頭（減らす前）', face_n())
decimate_keep(body, .3, lambda p: max(sstep(neckz + .02, neckz + .06, p.z) * sstep(.3, .1, abs(p.x)),
                                       sstep(waist - .08, waist - .02, p.z) * sstep(neckz + .02, neckz - .04, p.z) * sstep(.2, .1, abs(p.x))))
log('体の頂点', n0, '→', len(body.data.vertices), '頭', face_n())
G.decimate(fw, .5)
G.decimate(tu, .6)
G.decimate(lo, .35)
for o in bands:
    G.decimate(o, .5)

# ---------- 重み ----------
skin.copy(wsrc, body)
skin.copy(wsrc, tu, smooth=1)
skin.copy(wsrc, fw)
for o in bands:
    nm = o.name
    skin.copy(wsrc, o, allow={'forearm.L', 'hand.L'} if nm.startswith('bandL') else {'shin.R'})
skin.copy(wsrc, cw, allow={'neck', 'chest', 'shoulder.L', 'shoulder.R'}, smooth=4)
skin.copy(wsrc, lo, allow={'hips', 'thigh.L', 'thigh.R'}, smooth=3,
          scale=lambda co, ws: {b: w * (.5 if b.startswith('thigh') else 1) for b, w in ws.items()})
for o in ropes:
    skin.rigid(o, 'hips')
for o in embers:
    skin.rigid(o, 'head')
for o in GEAR:
    skin.rigid(o, o['rigid'])
skin.rigid(eyes, 'head')
skin.rigid(teeth, 'head')
for o in ribs:
    skin.copy(wsrc, o, allow={'chest', 'spine'}, smooth=1)
MESHES = [body, eyes, teeth, tu, lo, fw, cw] + ribs + bands + ropes + embers + GEAR
for o in MESHES:
    skin.finish(o)
bpy.data.objects.remove(wsrc)
bpy.context.view_layer.update()
arm['sockets'] = __import__('json').dumps(skin.sockets_extra(B, ROLLS))
log('重み')

bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}
if os.environ.get('SAVE'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])

tot = 0
for o in MESHES:
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    tot += n
    print('TRIS', o.name, n)
print('TRIS total', tot)


def hunch(on=True):
    """確かめ用の姿勢：背を丸め、首を前へ突き出し、左腕はだらりと、右手は山刀を下げる"""
    for o in MESHES:
        if not o.modifiers.get('arm'):
            o.parent = arm
            m = o.modifiers.new('arm', 'ARMATURE')
            m.object = arm
    rot = {'spine': ((1, 0, 0), 12), 'chest': ((1, 0, 0), 14), 'neck': ((1, 0, 0), -6), 'head': ((1, 0, 0), -10),
           'upper_arm.R': ((1, 0, 0), 14), 'forearm.R': ((1, 0, 0), 24), 'upper_arm.L': ((0, 1, 0), -6),
           'thigh.L': ((1, 0, 0), 8), 'shin.L': ((1, 0, 0), -10), 'thigh.R': ((1, 0, 0), -6), 'shin.R': ((1, 0, 0), -4)}
    for k, (ax, deg) in rot.items():
        pb = arm.pose.bones[k]
        if not on:
            pb.rotation_quaternion = (1, 0, 0, 0)
            continue
        rest = arm.data.bones[k].matrix_local.to_quaternion()
        pb.rotation_quaternion = rest.inverted() @ Quaternion(ax, math.radians(deg)) @ rest
    bpy.context.view_layer.update()


if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    hunch()
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, dist=4.0, h=1.15, tgt=.9) for a in (0, 40, 90, 180, 270)]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.2, h=1.55, tgt=1.5, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face2.png'), 75, dist=1.2, h=1.55, tgt=1.5, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_torso.png'), 30, dist=1.6, h=1.2, tgt=1.15, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
    hunch(False)
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：体と布を一枚の絵に（持ち物と残り火は別：持ち物は写真の絵のまま、残り火はゲームで光らせる）----------
import numpy as np
import texture as X, hollow_paint, fetch_tex
TEX = int(os.environ.get('TEX', 1024))
CLOTH = [o for o in MESHES if o not in GEAR and o not in embers]
DENS = {'body': 1.6, 'eyes': 1.0}
for o in CLOTH:
    # 体も開き直す（MakeHuman の UV は面を減らしたときに崩れ、頬に黒い三角が出た）
    # 小さな島を隣へ吸収させると、顔では色の平らな三角になる（布の厚みの縁の帯だけに使う）
    X.unwrap(o, 'smart')
    if o.name not in ('eyes', 'body'):
        X.absorb_slivers(o)
    X.set_density(o, DENS.get(o.name, 1.0))
    for p in o.data.polygons:
        p.use_smooth = True
for o in CLOTH:
    if not o.material_slots or any(ms.material is None for ms in o.material_slots):
        log('素材のない物', o.name, [ms.material for ms in o.material_slots])
hol = X.join(CLOTH, 'hollow')
X.pack(hol)
log('UV')
R = X.bake_maps(hol, TEX, ao_size=TEX // 2)
R['cov'] = R['M'] >= 0
names = [s_.material.name for s_ in hol.material_slots]
if os.environ.get('DUMP'):   # 焼いた下地を保存（色の描き方だけを速く試すため）
    np.savez_compressed(os.environ['DUMP'], names=np.array(names), J=__import__('json').dumps({k: list(v) for k, v in J.items()}),
                        edges=__import__('json').dumps(EDGES), **{k: v for k, v in R.items() if isinstance(v, np.ndarray)})
col_, hgt, rough, metal = hollow_paint.paint(R, names, {k: list(v) for k, v in J.items()}, tex=fetch_tex.fetch(), edges=EDGES)
log('描く')
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='hollow_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
f_orm = X.save(down(np.stack([np.ones_like(rough), rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
for i in range(len(hol.material_slots) - 1, 0, -1):
    hol.active_material_index = i
    bpy.context.view_layer.objects.active = hol
    bpy.ops.object.material_slot_remove()
for p in hol.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('hollow')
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
if not os.environ.get('NONRM'):
    nt.links.new(nm_.outputs['Normal'], bs.inputs['Normal'])
m.use_backface_culling = False
hol.material_slots[0].material = m


# 持ち物の絵：灰の世界に合わせて色を沈める（錆びて煤けた古道具）
def tint(img, sat, val):
    a = np.array(img.pixels[:], np.float32).reshape(-1, 4)
    g = a[:, :3].mean(1, keepdims=True)
    a[:, :3] = (g + (a[:, :3] - g) * sat) * val
    img.pixels[:] = a.ravel()


for o in GEAR:
    for ms in o.material_slots:
        for n in ms.material.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image and any(l.to_socket.name == 'Base Color' for l in n.outputs['Color'].links):
                n.image.scale(512, 512)
                tint(n.image, .45, .55 if o.name == 'machete' else .4)
MESHES = [hol] + embers + GEAR
log('素材')

if RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    hunch()
    fs = [studio.shoot(os.path.join(RENDER, f'fin_{a:03d}.png'), a, dist=3.6, h=1.15, tgt=.9) for a in (0, 40, 90, 180, 300)]
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 12, dist=.75, h=1.38, tgt=1.38, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face2.png'), 55, dist=.75, h=1.38, tgt=1.38, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_torso.png'), 25, dist=1.5, h=1.2, tgt=1.15, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    for nm2, ang, d_, h_, t_ in (('detail_front', 20, 1.6, 1.2, 1.05), ('detail_back', 160, 1.8, 1.25, 1.05)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    hunch(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ---------- 骨に結び、動きを作る ----------
# ゲームは「骨入りの形」を一つだけ読むので、体・残り火・持ち物を一つにまとめる（素材は別々のまま）
import pose as PZ, hollow_anim
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
    o.parent = None
bpy.ops.object.select_all(action='DESELECT')
for o in MESHES:
    o.select_set(True)
bpy.context.view_layer.objects.active = hol
bpy.ops.object.join()
hol = bpy.context.view_layer.objects.active
hol.name = 'hollow'
skin.finish(hol)
skin.bind([hol], arm)
log('まとめ', [s_.material.name for s_ in hol.material_slots], sum(len(p.vertices) - 2 for p in hol.data.polygons))
scn = bpy.context.scene
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = hollow_anim.build(arm, SOL)
arm['loco'] = __import__('json').dumps({k: round(v, 3) for k, v in hollow_anim.HA.LOCO.items()})
arm.animation_data.action = acts['idle']
log('動き', len(acts))

bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
hol.select_set(True)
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
    for nm_, u, ang in (('idle', 0, 20), ('walk', .25, 70), ('slash', .3, 30), ('slash', .4, 30), ('chop', .35, 80), ('thrust', .42, 80),
                        ('stun', .9, 40), ('death', 1, 60)):
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        fs.append(studio.shoot(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, dist=3.8, h=1.1, tgt=.85))
    studio.sheet(fs, 4, os.path.join(RENDER, 'anim.png'))
    arm.animation_data.action = acts['idle']
    scn.frame_set(0)
    log('絵（動き）')
