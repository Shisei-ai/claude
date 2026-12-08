"""宿敵その一「灰被りの司祭」を組み立てる：素体 → 衣（祭服・上衣・垂れ布・帯）→ 割れた冠帽 → 数珠の鎖 → 香炉の杖 → 骨と重み → 質感 → GLB
使い方：python priest.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（質感を作らない）。CLAY=1 で形の絵を撮る
  STAGE=tex  質感まで（骨の動きは作らない）
素体と体つきの差分は MakeHuman（CC0）。目指すところは DESIGN-boss-models.md の「灰被りの司祭」。

形の考え方（フロムのボスから借りる考え方を、この司祭の形に落とす）
- 輪郭の目印：頭の上の高い冠帽。前の板が上から縦に裂け、二本の角のように開いている。暗い中でも、この影だけで「司祭だ」と分かる
- 縦に長い：足もとまで落ちる重い祭服（裾は床を引きずり、焦げてぼろぼろ）。肩から膝まで前後に垂れる上衣。袖は鐘の形に広がる
- 顔は見せない：頭から胸まで、灰をかぶった垂れ布で包む。目の高さだけ細く裂け、その奥で目が残り火の色に灯る
- ボス自身が光る：目と、杖の先に吊るした香炉の火。構えたとき、どこから来るかが光で分かる
- 体は痩せ細った老人。見えるのは手だけ：骨ばった灰色の長い指
- 持ち物：背丈より長い杖。先は鉄の鉤で、鎖で吊った鉄の籠の香炉が揺れる"""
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

# 体つき：背の高い、痩せた老人
MIX = {'caucasian-male-old': .7, 'asian-male-young': .3,
       'universal-male-old-minmuscle-minweight': .8,
       'male-young-averagemuscle-averageweight-maxheight': .7}
reset()
fetch_mh.fetch()
H = human.load(fetch_mh.CACHE, MIX)
human.repose(H)
J = H['J']
S = G.skeleton(J)
log('素体', 'height', round(float(H['V'][:, 2].max()), 3))


def thin_limbs():
    """手と前腕と首を骨の線へ寄せて細くする（骨ばった老人の手）"""
    K = {'farm': .22, 'hand': .14, 'neck': .15}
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


def elongate_arms(EXT=.11, FS=.75):
    """人ならざる者の腕：前腕を EXT だけ伸ばし、指を（付け根から先を）1+FS 倍に。素体の全部の頂点（関節の目印も）を動かし、
    関節の位置を取り直す（骨も服も、伸びた腕に合う）"""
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
            if p.x * sg < .12:          # 体の幹・反対の腕は動かさない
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
    Jn = {}
    for (vs, _), gg in zip(H['F'], H['G']):
        if gg and gg.startswith('joint-'):
            Jn.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(V[list(s)].mean(0)) for k, s in Jn.items()}


elongate_arms()
J = H['J']
S = G.skeleton(J)
log('腕と指を伸ばす')

C = {'skin': 0x6a645c, 'alb': 0x8a8478, 'chas': 0x4a1f1c, 'veil': 0x6b665e, 'mitre': 0xb8ae98, 'gold': 0x8a6a36,
     'stole': 0x3a1a18, 'bead': 0x2a2520, 'wood': 0x3a2c20, 'iron': 0x45403a,
     'bone': 0xa89c84, 'claw': 0x15120f, 'paper': 0x9c8f72, 'wax': 0x5a1410, 'candle': 0xb3a88c, 'teeth': 0x8a7a5a}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
for k in ('gold', 'iron'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .85
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .5
EMB = bpy.data.materials.new('glow')   # 目と香炉の火（ゲームでは光る素材に差し替える）
EMB.use_nodes = True
_b = EMB.node_tree.nodes['Principled BSDF']
_b.inputs['Base Color'].default_value = (1, .35, .08, 1)
_b.inputs['Emission Color'].default_value = (1, .32, .06, 1)
_b.inputs['Emission Strength'].default_value = 8

# ---------- 骨組み：主人公と同じ骨（同じ動きの仕組みを使い回せる）----------
B, ROLLS = skin.bones(J)
arm = human.armature('priest_rig', B, ROLLS)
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
TORSO = ('pelvis', 'spine', 'chest', 'neck')
rnd = random.Random(7)


def edge_pts(ob, step=.004):
    """布の縁に沿って点を並べる（質感で、縁の焦げ・ほつれ・金の縁取りを描くのに使う）"""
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


def relax_boundary(ob, iters=6, fac=.5, jag=.004):
    """面を消してできた階段状の縁を、縁に沿ってならす。そのあと少しだけ乱す"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bv_ = [v for v in bm.verts if v.is_boundary]
    nb = {v: [e.other_vert(v) for e in v.link_edges if e.is_boundary] for v in bv_}
    for _ in range(iters):
        new = {v: v.co.lerp(sum((u.co for u in nb[v]), Vector()) / len(nb[v]), fac) for v in bv_ if len(nb[v]) == 2}
        for v, c in new.items():
            v.co = c
    if jag:
        for v in bv_:
            v.co += Vector((noise.noise(v.co * 90), noise.noise(v.co * 90 + Vector((5, 1, 3))), noise.noise(v.co * 90 + Vector((2, 7, 1))))) * jag
    bm.to_mesh(ob.data)
    bm.free()


EDGES = {}

# ---------- 体：見えるのは手と、垂れ布の裂け目の奥の目だけ ----------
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


def f_eye(p, n):   # 深く落ちくぼんだ眼窩（外側にもう一つずつ）
    k = 0
    for s, sg in (('l', 1), ('r', -1)):
        c = E[s] + Vector((sg * .024, .01, -.006))
        d = ((p.x - c.x) / 1.0) ** 2 + ((p.z - c.z) / .9) ** 2
        if p.y < c.y + .02:
            k = max(k, .009 * sstep(.018 ** 2, .006 ** 2, d))
    for s in ('l', 'r'):
        c = E[s] + Vector((0, .004, .002))
        d = ((p.x - c.x) / 1.15) ** 2 + ((p.z - c.z) / .9) ** 2
        if p.y < c.y + .02:
            k = max(k, .008 * sstep(.034 ** 2, .012 ** 2, d))
    return k


carve(f_eye)
G.smooth(body, 1, .25)
G.setmat(body, M['skin'])
# 目：眼窩は黒い穴。奥に残り火の粒（亡者より大きく、明るい）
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
# 目の外側に、もう一対の小さな目（四つの目が闇に灯る）
for s, sg in (('l', 1), ('r', -1)):
    c2 = E[s] + Vector((sg * .024, .012, -.006))
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=.0036)
    me = bpy.data.meshes.new('ember2' + s)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new('ember2' + s, me)
    bpy.context.scene.collection.objects.link(o)
    o.data.transform(Matrix.Translation(c2))
    G.setmat(o, EMB)
    embers.append(o)
for s in ('l', 'r'):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=.0052)
    me = bpy.data.meshes.new('ember' + s)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new('ember' + s, me)
    bpy.context.scene.collection.objects.link(o)
    o.data.transform(Matrix.Translation(E[s] + Vector((0, .004, 0))))
    G.setmat(o, EMB)
    embers.append(o)
log('体')

# ---------- 祭服（上）：胴と袖。袖は手首へ向かって鐘の形に大きく広がり、下側が重く垂れる ----------
alb = human.make(H, 'alb', {'helper-tights'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                         'uarm.*': (0, 1), 'farm.*': (0, .9), 'neck': (0, .25)}))
G.smooth(alb, 10, .6)
G.inflate(alb, .02)
G.push_from(alb, body, .016)
# 鐘の形の袖：肘から先を、腕の芯から外へ押し広げる。手首では大きく口が開き、袖口は手の甲を半ば覆う
for v in alb.data.vertices:
    k, t = G.classify(S, v.co)
    if not k.startswith(('farm', 'uarm')):
        continue
    a, b = S[k]
    tt = t if k.startswith('farm') else 0.0
    if k.startswith('uarm'):
        continue
    q = a.lerp(b, tt)
    r = (v.co - q)
    rl = r.length
    if rl < 1e-5:
        continue
    tn = min(1.0, tt / .9)
    f = .075 * tn ** 1.7
    v.co = q + r / rl * (rl + f) + (b - a).normalized() * .04 * tn ** 3
G.smooth(alb, 2, .4)
EDGES['alb'] = edge_pts(alb)

G.solidify(alb, .006)
G.setmat(alb, M['alb'])
log('祭服（上）')

# ---------- 祭服（裾）：腰から床まで。輪を重ね、上の輪より狭くしない＝尻と腿から布がまっすぐ落ちる ----------
legcol = human.make(H, 'legcol', {'body'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'thigh.*': (0, 1), 'shin.*': (0, 1), 'foot.*': (0, 1)}), uv=False)
G.inflate(legcol, .018)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
trees = [BVHTree.FromObject(o, dg) for o in (legcol,)]   # 腕は入れない（垂らした腕まで包むと、箱のような輪郭になる）
NS, NR = 72, 44
topz, botz = waist + .02, .012
yc0 = J['pelvis'].y + .01


def r_in(z, a):
    d = Vector((math.sin(a), -math.cos(a), 0))
    c = Vector((0, yc0, z))
    best = 0
    for t in trees:
        h = t.ray_cast(c + d * .7, -d, .7)
        if h[0] is not None:
            best = max(best, (h[0] - c).length)
    return best or .12


ph = [rnd.uniform(0, 6.3) for _ in range(4)]
rad = []
for r in range(NR):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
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
bm = bmesh.new()
V_ = []
hem_ext = []          # 裾の列ごとの「床に引きずる長さ」（焦げて裂けた帯）
cur = 0
for i in range(NS):
    if i % rnd.choice((2, 3, 3, 4)) == 0:
        cur = rnd.uniform(0, 1) ** 1.6
    hem_ext.append(cur)
for r, row in enumerate(rad):
    t = r / (NR - 1)
    z = topz - (topz - botz) * t
    ring = []
    for i, b0 in enumerate(row):
        a = 2 * math.pi * i / NS
        back = max(0.0, -math.cos(a))
        fold = (.5 * math.sin(a * 9 + ph[0] + .8 * math.sin(a * 3 + ph[1])) + .5 * math.sin(a * 5 + ph[2])) * (.028 + .014 * back)
        rr = b0 + (.15 + .06 * back) * t ** 1.6 + fold * min(1.0, t / .4) ** 1.2
        zz = z
        yy = 0.0
        if t > .8:    # 裾：焦げて長さがふぞろい（列ごとに短い）。後ろは床に引きずって後ろへ流れる
            w = (t - .8) / .2
            zz += .16 * hem_ext[i] * w ** 1.5 * (1 - .5 * back)
            yy = .14 * back ** 2 * w ** 2
        if r == NR - 1:
            zz += .012 * math.sin(a * 4 + ph[3]) + rnd.uniform(0, .015)
        ring.append(bm.verts.new((math.sin(a) * rr, -math.cos(a) * rr + yc0 + yy, max(.004, zz))))
    V_.append(ring)
for r in range(NR - 1):
    for i in range(NS):
        j = (i + 1) % NS
        bm.faces.new((V_[r][i], V_[r][j], V_[r + 1][j], V_[r + 1][i]))
me = bpy.data.meshes.new('skirt')
bm.to_mesh(me)
bm.free()
sk = bpy.data.objects.new('skirt', me)
bpy.context.scene.collection.objects.link(sk)
bpy.data.objects.remove(legcol)


# 裾の裂け目：縦に裂けた筋（下から上へ、長さはふぞろい）と、焦げた小さな穴がいくつか
TEARS = [(rnd.uniform(0, math.tau), rnd.uniform(.12, .42), rnd.uniform(.012, .02)) for _ in range(11)]


def hem_tear(c):
    a = math.atan2(c.x, -(c.y - yc0))
    for a0, h_, w_ in TEARS:
        da = abs((a - a0 + math.pi) % math.tau - math.pi)
        if c.z < h_ and da * .3 < w_ * (1 - c.z / h_) ** .5:
            return True
    return noise.noise(c * 14 + Vector((7, 3, 1))) > .7 and .2 < c.z < .8


G.delete_faces(sk, hem_tear)
relax_boundary(sk, 4, jag=.006)
EDGES['alb'] += edge_pts(sk)
G.noise_push(sk, .006, 9, 5)
G.solidify(sk, .01)
G.setmat(sk, M['alb'])
log('祭服（裾）')

# ---------- 上衣：肩から膝の下まで、前と後ろに一枚ずつ垂れる（脇は開いている）。裾は裂けて焦げる ----------
# 当たりの形：胴と肩だけ（腕を入れると、腕の上で布がふくらむ）
colT = human.make(H, 'colT', {'helper-tights'}, G.region(S, {'pelvis': (0, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                           'uarm.*': (0, .3), 'neck': (0, .25)}), uv=False)
G.smooth(colT, 8, .6)
G.inflate(colT, .03)
chas = G.hood_mantle('chas', J, [colT, sk], neckz + .01, J['l-knee'].z - .1, NZ=56, NA=84, cap=False,
                     off_head=.012, off_back=.02, off_low=.022, hug=.97, folds=.016, bridge=4,
                     tatter=.12, tatter_zone=.14, slits=9, holes=3, seed=31)
armz = shz - .13


def side_cut(c):
    a = abs(math.atan2(c.x, -(c.y - yc)))          # 0＝正面、pi＝背中
    lim = math.radians(48 + 4 * sstep(armz, J['l-knee'].z, c.z))
    w = sstep(armz + .06, armz - .08, c.z)            # 脇の下より下だけ切る（肩の上はつながったまま）
    if w <= 0:
        return False
    open_ = math.radians(90) - (math.radians(90) - lim) * w
    return open_ < a < math.pi - open_
G.delete_faces(chas, side_cut)
bpy.data.objects.remove(colT)
relax_boundary(chas, 6, jag=.003)
EDGES['chas'] = edge_pts(chas)
G.noise_push(chas, .004, 12, 9)
G.solidify(chas, .009)
G.setmat(chas, M['chas'])
log('上衣')

# ---------- 垂れ布：頭から胸まで包む。目の高さだけ細く裂けている ----------
headtop = max(v.co.z for v in body.data.vertices)
veil = G.hood_mantle('veil', J, [body, chas, alb], headtop + .012, neckz - .16, NZ=44, NA=64, cap=True,
                     open_top=eye.z + .028, open_bot=eye.z - .019, open_half=54, mantle_gap=0,
                     off_head=.01, off_back=.016, off_low=.012, drape=.985, folds=.016, bridge=3, hug=.9,
                     tatter=.07, tatter_zone=.09, slits=7, holes=0, seed=13)
G.smooth(veil, 1, .3)
# 布の下の長い顎：垂れ布の口から下を前へ押し出す（布の下に、人より長い何かの顔がある）
hy_ = J['head'].y
for v in veil.data.vertices:
    c = v.co
    if c.y > hy_ - .02 or c.z > eye.z - .025 or c.z < neckz - .1:
        continue
    fr = sstep(.1, .0, abs(c.x)) ** 1.5 * sstep(hy_ - .02, hy_ - .08, c.y)
    zk = sstep(eye.z - .025, eye.z - .06, c.z) * sstep(neckz - .1, neckz - .02, c.z)
    c.y -= .06 * fr * zk
    c.z -= .025 * fr * zk * sstep(eye.z - .06, neckz, c.z)
G.smooth(veil, 3, .4)
EDGES['veil'] = edge_pts(veil)
G.noise_push(veil, .003, 20, 4)
G.solidify(veil, .004)
G.setmat(veil, M['veil'])
log('垂れ布')

# ---------- 冠帽：額の鉢巻と、前後二枚の尖った板。前の板は上から縦に裂け、二本の角のように開く ----------
dg = bpy.context.evaluated_depsgraph_get()
vtree = BVHTree.FromObject(veil, dg)
hc = (J['head'] + J['head-2']) / 2
band_lo, band_hi = eye.z + .036, eye.z + .085


def head_r(z, a):
    d = Vector((math.sin(a), -math.cos(a), 0))
    c = Vector((hc.x, hc.y, z))
    h = vtree.ray_cast(c + d * .4, -d, .4)
    return (h[0] - c).length if h[0] is not None else .1


NAB = 64
bm = bmesh.new()
rows = []
for k, z in enumerate((band_lo, (band_lo + band_hi) / 2, band_hi)):
    rr = [max(head_r(band_lo, 2 * math.pi * i / NAB), head_r(band_hi, 2 * math.pi * i / NAB)) + .008 for i in range(NAB)]
    rows.append([bm.verts.new((hc.x + math.sin(2 * math.pi * i / NAB) * rr[i], hc.y - math.cos(2 * math.pi * i / NAB) * rr[i], z)) for i in range(NAB)])
for k in range(2):
    for i in range(NAB):
        j = (i + 1) % NAB
        bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
me = bpy.data.meshes.new('mband')
bm.to_mesh(me)
bm.free()
mband = bpy.data.objects.new('mband', me)
bpy.context.scene.collection.objects.link(mband)
G.solidify(mband, .006)
NU, NV = 30, 36
CRACK = []        # 裂け目の縁の点（質感で、焦げた割れ口を描く）
WB = head_r(band_hi, math.pi / 2) + .011      # 鉢巻の半分の幅


def plate(name, front, split, MH):
    """尖った板。下の縁は鉢巻の上の輪に沿い、上へ行くほど平らな板になって、いったん広がってから尖る（正面から見ると尖った弓形）。
    横から見ると、前の板は後ろへ、後ろの板は前へ寄る（上で二枚のあいだが開いている）。
    split：前の板の裂け目。上から縦に裂け、二つに分かれた先が左右へ開き、角のように外へ反る"""
    bm = bmesh.new()
    grid = []
    span = math.radians(80)
    sg = 1 if front else -1
    yb0 = hc.y - sg * (head_r(band_hi, 0 if front else math.pi) + .011)
    for iv in range(NV):
        v = iv / (NV - 1)
        row = []
        for iu in range(NU):
            u = -1 + 2 * iu / (NU - 1)
            a = u * span + (0 if front else math.pi)
            r0 = head_r(band_hi, a) + .011
            bx, by = hc.x + math.sin(a) * r0, hc.y - math.cos(a) * r0
            hw = WB * (1 + .7 * v) * (1 - v) ** .75 * (1 + .25 * v * (1 - v))   # 板の半分の幅（少し広がってから鋭く尖る）
            k = sstep(0, .3, v)
            x = bx * (1 - k) + (hc.x + u * hw * sg) * k
            yp = yb0 * (1 - .5 * v) + hc.y * .5 * v - sg * .022 * (1 - u * u) * math.sin(math.pi * v)   # 前へふくらむ
            y = by * (1 - k) + yp * k
            z = band_hi - .006 + MH * v
            if split and v > .34:
                s = (v - .34) / .66
                side = 1 if u >= 0 else -1
                x += side * (.13 * s ** 1.6 + .05 * s ** 4)     # 先ほど強く外へ反る（角）
                y -= sg * .06 * s ** 2.2
                z -= .03 * s ** 2.2
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for iv in range(NV - 1):
        for iu in range(NU - 1):
            if split:
                um = -1 + 2 * (iu + .5) / (NU - 1)
                vm = (iv + .5) / (NV - 1)
                gap = .09 + .05 * noise.noise(Vector((vm * 9, 1.3, 0)))
                if abs(um) < gap * sstep(.3, .42, vm):
                    CRACK.extend(tuple(q.co) for q in (grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
                    continue
            bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.0015)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


pf = plate('mitre_f', True, True, .5)
pb_ = plate('mitre_b', False, False, .42)
mit = G.join([pf, pb_], 'mitre')
relax_boundary(mit, 2, jag=.002)
EDGES['mitre'] = edge_pts(mit) + edge_pts(mband)
EDGES['crack'] = CRACK
G.solidify(mit, .01)
G.setmat(mit, M['mitre'])
G.setmat(mband, M['gold'])


# 冠帽の後ろから垂れる二本の帯（垂れ布の背に沿って肩甲骨の下まで）
def strip(name, pts, nrms, widths):
    bm = bmesh.new()
    L, R = [], []
    for i, (p, nr) in enumerate(zip(pts, nrms)):
        tg = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        sv = tg.cross(nr).normalized() * widths[i] / 2
        L.append(bm.verts.new(p + sv))
        R.append(bm.verts.new(p - sv))
    for i in range(len(L) - 1):
        bm.faces.new((L[i], L[i + 1], R[i + 1], R[i]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def on_surface(trees_, p, d, lift):
    """p を d の向きから撃って、いちばん外の面の上（lift だけ浮かせる）へ"""
    hs = [h for h in (t.ray_cast(p - d * .6, d, 1.2) for t in trees_) if h[0] is not None]
    if not hs:
        return p, -d
    h = min(hs, key=lambda h: h[3])
    nr = h[1] if h[1].dot(d) < 0 else -h[1]
    return h[0] + nr * lift, nr


dg = bpy.context.evaluated_depsgraph_get()
btrees = [BVHTree.FromObject(o, dg) for o in (veil, chas)]
laps = []
for s in (1, -1):
    pts, nrs, ws = [], [], []
    for i in range(18):
        t = i / 17
        z = band_lo + .005 - .5 * t
        p0 = Vector((s * (.035 + .02 * t), hc.y + .3, z))
        p, nr = on_surface(btrees, p0, Vector((0, -1, 0)), .006 + .004 * t)
        pts.append(p)
        nrs.append(nr)
        ws.append(.045 + .02 * t ** 2)
    lp = strip(f'lappet{s}', pts, nrs, ws)
    laps.append(lp)
lap = G.join(laps, 'lappets')
EDGES['stole'] = edge_pts(lap)
G.solidify(lap, .004)
G.setmat(lap, M['stole'])
log('冠帽')

# ---------- 首から垂れる長い帯（上衣の前に二本。膝の下まで。端は広がって房になる）----------
dg = bpy.context.evaluated_depsgraph_get()
ftrees = [BVHTree.FromObject(o, dg) for o in (chas,)]
stoles = []
z0s, z1s = neckz - .08, J['l-knee'].z - .2
for s in (1, -1):
    pts, nrs, ws = [], [], []
    n = 30
    for i in range(n):
        t = i / (n - 1)
        z = z0s + (z1s - z0s) * t
        p0 = Vector((s * (.07 + .025 * t), yc - .5, z))
        p, nr = on_surface(ftrees, p0, Vector((0, 1, 0)), .006)
        if t > .6:   # 上衣の裾より下は、まっすぐ垂れる（前の点から真下へ）
            p = Vector((p.x, min(p.y, pts[-1].y), p.z))
        pts.append(p)
        nrs.append(nr)
        ws.append(.07 + .045 * sstep(.82, 1, t))
    stoles.append(strip(f'stole{s}', pts, nrs, ws))
sto = G.join(stoles, 'stole')
EDGES['stole'] += edge_pts(sto)
G.solidify(sto, .005)
G.setmat(sto, M['stole'])
log('帯')

# ---------- 数珠の鎖：首の後ろから胸の前へ、腹の上まで U の字に垂れる。先に鉄の印（割れた輪）----------
dg = bpy.context.evaluated_depsgraph_get()
ftrees = [BVHTree.FromObject(o, dg) for o in (sto, chas)]
beads = []
loop = []
zb_ = waist + .06
for i in range(41):
    t = i / 40
    xx = .14 * math.cos(math.pi * t)
    zz = (neckz - .12) - (neckz - .12 - zb_) * math.sin(math.pi * t) ** .8
    p, nr = on_surface(ftrees, Vector((xx, yc - .5, zz)), Vector((0, 1, 0)), .014)
    loop.append(p)
chain = G.tube('beadcord', loop, .0025, seg=4)
G.setmat(chain, M['bead'])
beads.append(chain)
k = 0
for i in range(0, 41):
    if i in (19, 20, 21) or loop[i].z > neckz - .2:    # 垂れ布の下に隠れる所は紐だけ
        continue
    bmb = bmesh.new()
    r = .0125 if i % 5 else .017
    bmesh.ops.create_uvsphere(bmb, u_segments=8, v_segments=6, radius=r)
    me = bpy.data.meshes.new(f'bead{i}')
    bmb.to_mesh(me)
    bmb.free()
    o = bpy.data.objects.new(f'bead{i}', me)
    bpy.context.scene.collection.objects.link(o)
    o.data.transform(Matrix.Translation(loop[i]))
    G.setmat(o, M['bead'] if i % 5 else M['gold'])
    beads.append(o)
# 印：割れた鉄の輪（井戸の口）と、その中を貫く縦の棒（灯の芯）
pc = loop[20] + Vector((0, -.006, -.07))
ring_pts = [pc + Vector((math.cos(a) * .045, 0, math.sin(a) * .045)) for a in (math.radians(100 + 340 * i / 24) for i in range(25))]
emb = [G.tube('emb_ring', ring_pts, .006, seg=6)]
emb.append(G.tube('emb_bar', [pc + Vector((0, 0, .075)), pc + Vector((0, 0, -.06))], [.005, .005], seg=6))
for o in emb:
    G.setmat(o, M['iron'])
    beads.append(o)
log('数珠', len(beads))


# ---------- 香炉の杖：背丈より長い木の杖。先は鉄の鉤、鎖で鉄の籠の香炉を吊るす ----------
def socket_world(bone):
    h, t, _, _ = B[bone]
    fwd = (t - h).normalized()
    upv = ROLLS[bone].normalized()
    x = upv.cross(fwd).normalized()
    upv = fwd.cross(x)
    return h, x, fwd, upv


gh, gx, gf, gu = socket_world('grip.R')
log('握り', tuple(round(c, 3) for c in gh), 'fwd', tuple(round(c, 2) for c in gf), 'up', tuple(round(c, 2) for c in gu))
# 杖は「刃の向き」（握りの fwd）へ伸びる。物の座標で組み立て、握りの座標へ移す：
#   物の座標：+Z が杖の先、+X が鉤の曲がる向き、握りは原点
L_UP, L_DN = 1.42, .62
staff_parts = []


def tz(pts):
    return [Vector(p) for p in pts]


shaft = G.tube('shaft', tz([(0, 0, -L_DN + (L_UP + L_DN) * i / 24) for i in range(25)]),
               [.019 + .003 * math.sin(i * 1.7) for i in range(25)], seg=8)
G.setmat(shaft, M['wood'])
staff_parts.append(shaft)
for zf, r_, h_ in ((-L_DN + .02, .024, .05), (L_UP - .06, .026, .07), (.2, .023, .03), (-.12, .023, .03)):     # 鉄の口金と巻き金
    o = G.tube('ferrule', tz([(0, 0, zf - h_ / 2), (0, 0, zf + h_ / 2)]), [r_, r_], seg=10)
    G.setmat(o, M['iron'])
    staff_parts.append(o)
# 鉤：杖の先から上へ伸び、前へ大きく巻いて下を向く。外側に三本の棘
hook = []
for i in range(26):
    t = i / 25
    ang = math.pi * 1.15 * t
    R_ = .11 * (1 - .25 * t)
    hook.append(Vector((R_ - R_ * math.cos(ang), 0, L_UP + .08 + R_ * math.sin(ang) + .1 * (1 - t) * 0)))
hook = [Vector((0, 0, L_UP - .02))] + hook
hk = G.tube('hook', hook, [.021 - .009 * i / len(hook) for i in range(len(hook))], seg=7)
G.setmat(hk, M['iron'])
staff_parts.append(hk)
for t in (.25, .48, .7):
    i = int(t * 25) + 1
    p = hook[i]
    out = (p - Vector((.11, 0, L_UP + .08))).normalized()
    sp = G.tube('spike', [p, p + out * .065], [.011, .0015], seg=5)
    G.setmat(sp, M['iron'])
    staff_parts.append(sp)
tip = hook[-1]
# 鎖：鉤の先から真下（物の座標の -Z）へ。輪を交互に 90 度ひねってつなぐ
links = []
CH_L = .3
nlk = 11
for i in range(nlk):
    c = tip + Vector((0, 0, -.012 - CH_L * (i + .5) / nlk))
    rot = i % 2
    pts = []
    for j in range(13):
        a = j / 12 * math.tau
        q = Vector((math.cos(a) * .011, 0, math.sin(a) * .019))
        if rot:
            q = Vector((0, q.x, q.z))
        pts.append(c + q)
    o = G.tube(f'link{i}', pts, .0035, seg=4, cap=False)
    G.setmat(o, M['iron'])
    links.append(o)
# 香炉：鉄の籠。上は尖った蓋、真ん中はふくらんだ八本の肋、下は鉢。中に火
cz = tip.z - .012 - CH_L - .02
cc = Vector((tip.x, tip.y, cz))
cens = []
RC, HC = .085, .2
cap_pts = [cc + Vector((0, 0, -(.0 + .07 * t))) for t in (0, 1)]
o = G.tube('cens_cap', cap_pts, [.012, RC * .82], seg=10)
cens.append(o)
for k_ in range(8):
    a = k_ / 8 * math.tau
    pts = []
    for j in range(9):
        t = j / 8
        rr = RC * (.82 + .25 * math.sin(math.pi * t))
        pts.append(cc + Vector((math.cos(a) * rr, math.sin(a) * rr, -.07 - (HC - .1) * t)))
    cens.append(G.tube(f'rib{k_}', pts, .0055, seg=5))
for zr, rr in ((-.07, RC * .84), (-.07 - (HC - .1) * .5, RC * 1.07), (-.07 - (HC - .1), RC * .84)):
    pts = [cc + Vector((math.cos(a) * rr, math.sin(a) * rr, zr)) for a in (j / 24 * math.tau for j in range(25))]
    cens.append(G.tube('hoop', pts, .007, seg=5, cap=False))
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=1)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z > .05], context='VERTS')
for v in bm.verts:
    v.co = cc + Vector((v.co.x * RC * .86, v.co.y * RC * .86, -.07 - (HC - .1) + v.co.z * .06))
me = bpy.data.meshes.new('bowl')
bm.to_mesh(me)
bm.free()
bowl = bpy.data.objects.new('bowl', me)
bpy.context.scene.collection.objects.link(bowl)
G.solidify(bowl, .005)
cens.append(bowl)
for o in cens:
    G.setmat(o, M['iron'])
bm = bmesh.new()
bmesh.ops.create_icosphere(bm, subdivisions=2, radius=RC * .62)
for v in bm.verts:
    v.co = v.co * (1 + .25 * noise.noise(v.co * 40)) + cc + Vector((0, 0, -.07 - (HC - .1) * .55))
me = bpy.data.meshes.new('coal')
bm.to_mesh(me)
bm.free()
coal = bpy.data.objects.new('coal', me)
bpy.context.scene.collection.objects.link(coal)
G.setmat(coal, EMB)
staff = G.join(staff_parts, 'staff')
censer = G.join(links + cens, 'censer')
# 握りの座標へ：物の (x, y, z) → 世界 x 軸＝gu（手のひらの向きへ鉤が曲がる）、y＝gx、z＝gf（杖の先）
Mw = Matrix(((gu.x, gx.x, gf.x, gh.x), (gu.y, gx.y, gf.y, gh.y), (gu.z, gx.z, gf.z, gh.z), (0, 0, 0, 1)))
for o in (staff, censer, coal):
    o.data.transform(Mw)
CENSER_PIVOT = Mw @ tip
# 香炉の骨：鉤の先（鎖の吊り元）から鎖の向きへ。右手の子。ゲームが振り子として揺らす（振ると遅れて弧を描く）
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb_ = arm.data.edit_bones.new('censer')
eb_.head, eb_.tail = CENSER_PIVOT, CENSER_PIVOT - gf * (CH_L + .1)
eb_.parent = arm.data.edit_bones['hand.R']
eb_.use_deform = True
eb_.align_roll(gu)
bpy.ops.object.mode_set(mode='OBJECT')
for pb in arm.pose.bones:
    pb.rotation_mode = 'QUATERNION'
log('杖と香炉')


# ================= 人ならざる者のしるし・飾り =================
dg = bpy.context.evaluated_depsgraph_get()
vtree2 = BVHTree.FromObject(veil, dg)
ctrees = [BVHTree.FromObject(o, dg) for o in (veil, chas, alb, sk)]
CRE = []          # (物, 付ける骨)
GLOW_X = []       # 光る物（蝋燭の火）


def sphere(name, c, r, sx=1, sy=1, sz=1, seg=(10, 7)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg[0], v_segments=seg[1], radius=1)
    for v in bm.verts:
        v.co = c + Vector((v.co.x * r * sx, v.co.y * r * sy, v.co.z * r * sz))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


# ---- 1) 骨の棘：背骨から突き破って、頭の後ろへ扇のように広がる（壊れた光輪）----
bones_ = []
for i, (ang, L) in enumerate(((-58, .58), (-24, .78), (8, .9), (34, .7), (64, .52))):
    a = math.radians(ang)
    p0, nr = on_surface(ctrees, Vector((.1 * math.sin(a), yc, neckz - .12 - .06 * abs(math.sin(a)))), Vector((0, -1, 0)), -.015)
    dirn = Vector((math.sin(a) * .75, .85, .55)).normalized()      # まず後ろ・外へ突き出し
    pts, rr = [], []
    for j in range(18):
        t = j / 17
        # それから上へ反り、先は前（頭の上）へ鉤のように曲がる
        q = p0 + dirn * L * t + Vector((-math.sin(a) * .1 * L * t ** 2.5, -.75 * L * t ** 2.3, .55 * L * t ** 1.6))
        pts.append(q)
        rr.append((.04 * (1 - t) ** .9 + .0015) * (1 + .22 * math.sin(t * 23 + i * 1.7)))
    bones_.append(G.tube(f'spine{i}', pts, rr, seg=7))
    for t in (.1, .26, .45):     # 節のこぶ
        bones_.append(sphere(f'knob{i}', pts[int(t * 17)], .04 * (1 - t) + .006, 1, 1, .8, (8, 6)))
for j in range(5):          # 首の付け根から背の中ほどへ、衣を突き上げる背骨の節
    z = neckz - .06 - .07 * j
    p, nr = on_surface(ctrees, Vector((0, yc, z)), Vector((0, -1, 0)), -.004)
    bones_.append(sphere(f'vert{j}', p, .028 - .003 * j, 1.3, 1, .8, (8, 6)))
bn = G.join(bones_, 'bones')
G.setmat(bn, M['bone'])
CRE.append((bn, 'chest'))

# ---- 2) 長い爪：伸びた指の先から、黒く鉤のように曲がる ----
claws = []
for s_ in ('l', 'r'):
    nrm = (J[f'{s_}-finger-3-1'] - J[f'{s_}-hand']).cross(J[f'{s_}-finger-2-1'] - J[f'{s_}-finger-5-1']).normalized()
    for f in range(1, 6):
        a3, a4 = J[f'{s_}-finger-{f}-3'], J[f'{s_}-finger-{f}-4']
        d = (a4 - a3).normalized()
        base = a4 + d * .006
        L = .055 if f > 1 else .04
        pts = [base + d * L * t + (-nrm if s_ == 'l' else nrm) * .018 * t * t for t in (i / 6 for i in range(7))]
        claws.append(G.tube(f'claw{s_}{f}', pts, [.0055 * (1 - t) + .0006 for t in (i / 6 for i in range(7))], seg=6))
cl = G.join(claws, 'claws')
G.setmat(cl, M['claw'])

# ---- 3) 胸から生えた、ひからびた小さな二本の腕。胸の前で祈りの形に手を合わせる ----
dg = bpy.context.evaluated_depsgraph_get()
ftr = [BVHTree.FromObject(o, dg) for o in (chas,)]
parts = []
for sg in (1, -1):
    root, _ = on_surface(ftr, Vector((sg * .075, yc, chestz - .04)), Vector((0, 1, 0)), -.01)
    elbow = root + Vector((sg * .085, -.08, -.11))
    wrist = Vector((sg * .016, root.y - .19, chestz - .05))
    parts.append(G.tube('cua', [root, root.lerp(elbow, .5), elbow], [.02, .014, .016], seg=7))
    parts.append(sphere('celb', elbow, .019, 1, 1, 1, (8, 6)))
    parts.append(G.tube('cfa', [elbow, elbow.lerp(wrist, .5), wrist], [.016, .011, .012], seg=7))
    palm_top = wrist + Vector((-sg * .004, -.012, .055))
    parts.append(G.tube('cpalm', [wrist, wrist.lerp(palm_top, .5), palm_top], [(.012, .02), (.008, .022), (.006, .018)], seg=7))
    for k in range(4):           # 指：合わせた手から上へ、細く長い（先は爪）
        b0 = palm_top + Vector((0, .012 - .008 * k, -.006 * k))
        pts = [b0 + Vector((-sg * .002 * t, -.004 * t * t, (.075 - .012 * abs(k - 1.2)) * t)) for t in (i / 5 for i in range(6))]
        parts.append(G.tube('cfin', pts, [.005 * (1 - .5 * t) for t in (i / 5 for i in range(6))], seg=5))
car = G.join(parts, 'charms_arms')
G.setmat(car, M['skin'])
CRE.append((car, 'chest'))

# ---- 4) 蝋燭：両肩（首寄り）に立てた燃えさしの蝋燭。蝋が垂れ布に流れて固まる ----
cands, flames = [], []
CANDLE = ((.13, -.02, .12, .022), (.17, .03, .08, .019), (.2, -.0, .05, .017), (-.14, .0, .1, .021), (-.185, .04, .065, .018), (.0, .12, .09, .02))
for i, (cx, cy, h, r) in enumerate(CANDLE):
    top = Vector((cx, yc + cy, neckz + .3))
    hit = vtree2.ray_cast(top, Vector((0, 0, -1)), 1.0)
    if hit[0] is None:
        continue
    b = hit[0] - Vector((0, 0, .01))
    tilt = Vector((rnd.uniform(-.15, .15), rnd.uniform(-.1, .1), 1)).normalized()
    t1 = b + tilt * h
    cands.append(G.tube(f'cand{i}', [b, b.lerp(t1, .5), t1], [r * 1.05, r, r * .95], seg=10))
    cands.append(sphere(f'pool{i}', b + Vector((0, 0, .004)), r * 2.0, 1, 1, .22, (12, 5)))
    for k in range(3):           # 垂れた蝋：蝋燭の側面を下り、布の上を流れる
        ang = rnd.uniform(0, math.tau)
        side = Vector((math.cos(ang), math.sin(ang), 0))
        pts = [t1 - tilt * .01 + side * r * 1.02 - tilt * h * .8 * u for u in (0, .5, 1)]
        dirh = Vector((pts[-1].x, pts[-1].y - yc, 0)).normalized()
        zc = pts[-1].z
        for j in range(rnd.randint(3, 8)):
            zc -= .012
            q, _ = on_surface([vtree2], Vector((0, yc, zc)) + dirh * .0, -dirh, .002)
            pts.append(q + side * .01 * j * .3)
        cands.append(G.tube(f'drip{i}{k}', pts, [.0045 + .002 * math.sin(j) for j in range(len(pts))], seg=5))
    cands.append(G.tube(f'wick{i}', [t1, t1 + tilt * .012], [.0015, .001], seg=4))
    fl = sphere(f'flame{i}', t1 + tilt * .026, .009, 1, 1, 2.2, (8, 6))
    G.setmat(fl, EMB)
    flames.append(fl)
cnd = G.join(cands, 'candles')
G.setmat(cnd, M['candle'])
CRE.append((cnd, 'chest'))
for fl in flames:
    GLOW_X.append((fl, 'chest'))

# ---- 5) 冠帽の飾り：角の先から鎖で吊った小さな鈴。鉢巻の前に金の鋲と赤い石 ----
orn = []
mv = [mit.matrix_world @ v.co for v in mit.data.vertices]
for sg in (1, -1):
    tip = max((v for v in mv if v.x * sg > .02 and v.y < hc.y), key=lambda v: v.z)
    pts = [tip + Vector((0, 0, -.012 * i)) for i in range(9)]
    for i in range(8):
        c = tip + Vector((0, 0, -.006 - .012 * (i + .5)))
        lp = [c + (Vector((math.cos(a) * .004, 0, math.sin(a) * .007)) if i % 2 else Vector((0, math.cos(a) * .004, math.sin(a) * .007)))
              for a in (j / 10 * math.tau for j in range(11))]
        orn.append(G.tube('mlink', lp, .0016, seg=4, cap=False))
    bc = tip + Vector((0, 0, -.11))
    orn.append(G.tube('bell', [bc + Vector((0, 0, .02)), bc + Vector((0, 0, .008)), bc - Vector((0, 0, .018))], [.006, .014, .02], seg=10))
    orn.append(sphere('clap', bc - Vector((0, 0, .02)), .005))
for k in range(7):
    a = math.radians(-60 + 20 * k)
    r0 = head_r((band_lo + band_hi) / 2, a) + .016
    c = Vector((hc.x + math.sin(a) * r0, hc.y - math.cos(a) * r0, (band_lo + band_hi) / 2))
    orn.append(sphere('stud', c, .009 if k != 3 else .016, 1, .6, 1, (8, 6)))
gem = orn.pop()   # （最後のは鋲のまま）
orn.append(gem)
mo = G.join(orn, 'mitre_orn')
G.setmat(mo, M['gold'])
r0 = head_r((band_lo + band_hi) / 2, 0) + .026
jewel = sphere('jewel', Vector((hc.x, hc.y - r0, (band_lo + band_hi) / 2)), .014, 1, .7, 1.3, (10, 7))
G.setmat(jewel, M['wax'])
CRE += [(mo, 'head'), (jewel, 'head')]

# ---- 6) 胸の留め金：垂れ布の合わせの上に、金の大きな円盤 ----
p, nr = on_surface([vtree2], Vector((0, yc, neckz - .145)), Vector((0, 1, 0)), .004)
ax2 = Vector((1, 0, 0))
ring = [p + (ax2 * math.cos(a) + Vector((0, 0, 1)) * math.sin(a)) * .042 for a in (j / 24 * math.tau for j in range(25))]
brs = [G.tube('morse_ring', ring, .007, seg=6, cap=False), sphere('morse', p + Vector((0, -.002, 0)), .036, 1, .3, 1, (16, 8))]
brs.append(G.tube('morse_bar', [p + Vector((0, -.012, .03)), p + Vector((0, -.014, -.03))], [.006, .006], seg=6))
br = G.join(brs, 'morse')
G.setmat(br, M['gold'])
CRE.append((br, 'chest'))

# ---- 7) 腰の鎖：上衣と祭服の上から腰に巻く鉄の鎖。小さな檻・封蝋の祈り札・鍵を吊るす ----
dg = bpy.context.evaluated_depsgraph_get()
wtr = [BVHTree.FromObject(o, dg) for o in (chas, sk)]      # 袖（腕）は入れない


def around(z, tilt, lift, n=80):
    nrm = Vector((tilt, .04, 1)).normalized()
    a1 = Vector((1, 0, 0))
    a1 = (a1 - nrm * a1.dot(nrm)).normalized()
    a2 = nrm.cross(a1).normalized()
    c = Vector((0, yc0, z))
    out = []
    for i in range(n):
        t = i / n * math.tau
        d = a1 * math.cos(t) + a2 * math.sin(t)
        hs = [h for h in (tr.ray_cast(c + d * .7, -d, .7) for tr in wtr) if h[0] is not None]
        if hs:
            h = min(hs, key=lambda h: h[3])
            out.append(h[0] + d * lift)
    return out


path = around(waist - .03, .1, .012)
path.append(path[0])
links, step, acc = [], .028, 0.0
seg_pts = []
for i in range(len(path) - 1):          # 道のりに沿って、一定の間隔で輪を置く
    a, b = path[i], path[i + 1]
    L = (b - a).length
    while acc <= L:
        seg_pts.append((a.lerp(b, acc / L), (b - a).normalized()))
        acc += step
    acc -= L
for k, (c, tg) in enumerate(seg_pts):
    side = tg.cross(Vector((0, 0, 1))).normalized() if k % 2 else Vector((0, 0, 1))
    lp = [c + tg * math.cos(a) * .017 + side * math.sin(a) * .009 for a in (j / 12 * math.tau for j in range(13))]
    links.append(G.tube(f'wl{k}', lp, .0035, seg=4, cap=False))
hang = []
paper = []
seals = []


def hang_strip(top, L, w, name):
    pts, nrs, ws = [], [], []
    dirh = Vector((top.x, top.y - yc0, 0)).normalized()
    for j in range(12):
        t = j / 11
        z = top.z - L * t
        q, nr = on_surface(wtr, Vector((top.x * .2, yc0 + (top.y - yc0) * .2, z)), -dirh, .008 + .004 * t)
        pts.append(q)
        nrs.append(nr)
        ws.append(w * (1 - .15 * t))
    o = strip(name, pts, nrs, ws)
    paper.append(o)
    seals.append(sphere('seal', top + nrs[0] * .004, .016, 1, 1, 1, (10, 6)))
    seals[-1].scale = (1, 1, 1)
    return o


def pick(ang):
    """腰の鎖の上で、角度 ang（0＝正面、+＝体の左）にいちばん近い点"""
    return min(path, key=lambda p: abs(((math.atan2(p.x, -(p.y - yc0)) - math.radians(ang)) + math.pi) % math.tau - math.pi))


for ang, L in ((-38, .28), (-28, .2), (150, .3), (205, .24)):
    hang_strip(pick(ang) + Vector((0, 0, -.01)), L, .048, f'paper{ang}')
# 小さな檻（香炉のひな形）：左の腰の前
c0 = pick(42) + Vector((0, 0, -.02))
dirh = Vector((c0.x, c0.y - yc0, 0)).normalized()
cc2 = c0 + dirh * .045 + Vector((0, 0, -.09))
hang.append(G.tube('cage_ch', [c0, c0.lerp(cc2, .5) + dirh * .01, cc2 + Vector((0, 0, .045))], .003, seg=4))
for k_ in range(6):
    a = k_ / 6 * math.tau
    pts = [cc2 + Vector((math.cos(a) * .03 * math.sin(math.pi * t) + math.cos(a) * .006, math.sin(a) * .03 * math.sin(math.pi * t) + math.sin(a) * .006,
                         .045 - .09 * t)) for t in (i / 6 for i in range(7))]
    hang.append(G.tube('cage', pts, .003, seg=4))
# 鍵：右の腰の後ろ
k0 = pick(-120) + Vector((0, 0, -.015))
dirh = Vector((k0.x, k0.y - yc0, 0)).normalized()
kp = [k0 + dirh * .01 + Vector((0, 0, -.11 * t)) for t in (0, .5, 1)]
hang.append(G.tube('key', kp, .0045, seg=6))
hang.append(G.tube('keybow', [kp[0] + Vector((math.cos(a) * .018, 0, math.sin(a) * .018 - .005)) for a in (j / 12 * math.tau for j in range(13))], .004, seg=5, cap=False))
hang.append(G.box('keybit', kp[-1] + Vector((.012, 0, .01)), Vector((1, 0, 0)), dirh, Vector((0, 0, 1)), .012, .003, .008))
ironx = G.join(links + hang, 'waist_chain')
G.setmat(ironx, M['iron'])
CRE.append((ironx, 'hips'))
# 上衣に縫い留めた祈り札（前に二枚、背に二枚）
dg = bpy.context.evaluated_depsgraph_get()
ctr2 = [BVHTree.FromObject(o, dg) for o in (chas,)]
for sx, front, z0, L in ((.13, True, waist - .1, .22), (-.12, True, waist - .2, .17), (.1, False, chestz - .12, .26), (-.06, False, waist - .05, .2)):
    d = Vector((0, 1, 0)) if front else Vector((0, -1, 0))
    pts, nrs, ws = [], [], []
    for j in range(10):
        t = j / 9
        q, nr = on_surface(ctr2, Vector((sx + .01 * math.sin(t * 3), yc, z0 - L * t)), d, .006)
        pts.append(q)
        nrs.append(nr)
        ws.append(.05)
    paper.append(strip(f'pin{sx}', pts, nrs, ws))
    seals.append(sphere('seal', pts[0] + nrs[0] * .004, .017, 1, 1, 1, (10, 6)))
pp = G.join(paper, 'papers')
EDGES['paper'] = edge_pts(pp)
G.solidify(pp, .002)
G.setmat(pp, M['paper'])
sl = G.join(seals, 'seals')
for v in sl.data.vertices:      # 封蝋：平たく潰れた円盤
    pass
G.setmat(sl, M['wax'])

log('人ならざる者のしるし・飾り')

# ---------- 見えない体の面を消す（服の下で動いて突き抜けないように、面の数も減らす）----------
def keep_body(c):
    k, t = G.classify(S, c)
    return k.startswith('hand') or (k.startswith('farm') and t > .55) or c.z > neckz + .02


G.delete_faces(body, lambda c: not keep_body(c))
G.decimate(sk, .55)
G.decimate(chas, .6)
# 垂れ布は減らさない（顎を押し出した所で細い三角が裏返り、黒い穴に見えた）
G.decimate(alb, .7)
G.decimate(mit, .5)
G.decimate(body, .55)

# ---------- 重み ----------
skin.copy(wsrc, body)
skin.copy(wsrc, alb, smooth=1)
def below_hips(co, ws):
    """腰より下に垂れた布は腰についてくる（胸につけると、前へかがんだとき裾が後ろへ振れて体にめり込む）"""
    k = sstep(waist + .04, waist - .12, co.z)
    tot = sum(ws.values())
    if tot <= 1e-6:                 # 近くに脚しかない（脚の骨は使わない）：腰につける
        return {'hips': 1.0}
    out = {b: w * (1 - k) for b, w in ws.items()}
    out['hips'] = out.get('hips', 0) + k * tot
    return out


skin.copy(wsrc, chas, allow={'chest', 'spine', 'hips', 'neck', 'shoulder.L', 'shoulder.R'}, smooth=4, scale=below_hips)
skin.copy(wsrc, veil, allow={'head', 'neck', 'chest', 'shoulder.L', 'shoulder.R'}, smooth=3,
          scale=lambda co, ws: {b: w * (sstep(neckz - .03, neckz + .05, co.z) if b == 'head' else 1) for b, w in ws.items()})
for o in (mit, mband):
    skin.rigid(o, 'head')
skin.copy(wsrc, lap, allow={'head', 'neck', 'chest'}, smooth=3,
          scale=lambda co, ws: {b: w * (sstep(neckz - .02, band_lo, co.z) if b == 'head' else 1) for b, w in ws.items()})
skin.copy(wsrc, sto, allow={'chest', 'spine', 'hips'}, smooth=3, scale=below_hips)
for o in beads:
    skin.copy(wsrc, o, allow={'chest', 'spine'}, smooth=2)
def sk_scale(co, ws):
    """裾：脚の重みを弱め、下ほど半分を腰へ移す（脛だけにつくと、膝を曲げたとき脛と一緒に裾の前が持ち上がり、宙に浮いて見える）"""
    ws = {b: w * (.35 if b.startswith('shin') else .6 if b.startswith('thigh') else 1) for b, w in ws.items()}
    t = sum(ws.values()) or 1
    ws = {b: w / t for b, w in ws.items()}
    k = .5 * min(1, max(0, (.7 - co.z) / .6))
    leg = sum(w for b, w in ws.items() if b.startswith(('shin', 'thigh')))
    out = {b: (w * (1 - k) if b.startswith(('shin', 'thigh')) else w) for b, w in ws.items()}
    out['hips'] = out.get('hips', 0) + leg * k
    return out


skin.copy(wsrc, sk, allow={'hips', 'thigh.L', 'thigh.R', 'shin.L', 'shin.R'}, smooth=4, scale=sk_scale)
for o in embers + [eyes]:
    skin.rigid(o, 'head')
for o, b_ in CRE + GLOW_X:
    skin.rigid(o, b_)
skin.copy(wsrc, cl)
# 上衣に縫い留めた札・封蝋は、上衣と同じく腰より下は腰、上は胸につく
for o in (pp, sl):
    skin.copy(wsrc, o, allow={'chest', 'spine', 'hips'}, smooth=1, scale=below_hips)
skin.rigid(staff, 'hand.R')
for o in (censer, coal):
    skin.rigid(o, 'censer')
MESHES = [body, eyes, alb, sk, chas, veil, mit, mband, lap, sto, cl, pp, sl] + [o for o, _ in CRE] + beads + embers + [o for o, _ in GLOW_X] + [staff, censer, coal]
for o in MESHES:
    skin.finish(o)
bpy.data.objects.remove(wsrc)
bpy.context.view_layer.update()
arm['sockets'] = __import__('json').dumps(skin.sockets_extra(B, ROLLS))
log('重み')

tot = 0
for o in MESHES:
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    tot += n
    print('TRIS', o.name, n)
print('TRIS total', tot)
J['staff_o'], J['staff_ax'] = gh, gf
bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}
if os.environ.get('SAVE'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])


def stand(on=True):
    """確かめ用の姿勢：右手で杖を立て、胸の前に握る。左手は体の脇に垂らす"""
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
    # 背を少し丸め、頭を下げて見下ろす。右手は杖を前へ突き立て、左手は胸の前で指を開く（呪いを唱える手）
    P = {'hips': {'r': (3, 0, 0)}, 'spine': (6, 0, 0), 'chest': (6, 0, 0), 'neck': (4, 0, 0), 'head': (10, 0, 0),
         'arm.R': {'grip': (-.3, -.3, 1.22), 'fwd': (.05, -.12, 1), 'up': (0, -1, 0), 'elbow': (-.7, .3, -.4), 'elbow_local': False},
         'arm.L': {'grip': (.16, -.32, 1.12), 'fwd': (-.3, -.6, .75), 'up': (0, -.6, -.8), 'elbow': (.6, .3, -.6), 'elbow_local': False},
         'fist.R': 1.0, 'fist.L': .12}
    for n, (q, loc) in sol.solve(P).items():
        pb = arm.pose.bones[n]
        pb.rotation_quaternion = q
        if loc is not None:
            pb.location = loc
    bpy.context.view_layer.update()


if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, dist=5.4, h=1.3, tgt=1.1) for a in (0, 40, 90, 180, 270)]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.6, h=1.85, tgt=1.85, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face2.png'), 75, dist=1.6, h=1.85, tgt=1.85, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_torso.png'), 30, dist=2.2, h=1.3, tgt=1.2, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
    stand(False)
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：衣・肌・金具を一枚の絵に（目と香炉の火は別：ゲームで光らせる）----------
import numpy as np
import texture as X, priest_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
GLOW = embers + [coal] + [o for o, _ in GLOW_X]
CLOTH = [o for o in MESHES if o not in GLOW]
DENS = {'body': 1.4, 'eyes': .8, 'mitre': 1.3, 'mband': 1.2, 'veil': 1.2, 'censer': 1.1}
for o in CLOTH:
    X.unwrap(o, 'smart')
    if o.name not in ('eyes', 'body'):
        X.absorb_slivers(o)
    X.set_density(o, DENS.get(o.name, 1.0))
    for p in o.data.polygons:
        p.use_smooth = True
for o in CLOTH:
    if not o.material_slots or any(ms.material is None for ms in o.material_slots):
        log('素材のない物', o.name)
pr = X.join(CLOTH, 'priest')
X.pack(pr)
log('UV')
R = X.bake_maps(pr, TEX, ao_size=TEX // 2)
R['cov'] = R['M'] >= 0
names = [s_.material.name for s_ in pr.material_slots]
JJ = {k: list(v) for k, v in J.items()}
if os.environ.get('DUMP'):
    np.savez_compressed(os.environ['DUMP'], names=np.array(names), J=__import__('json').dumps(JJ),
                        edges=__import__('json').dumps(EDGES), **{k: v for k, v in R.items() if isinstance(v, np.ndarray)})
col_, hgt, rough, metal, burn = priest_paint.paint(R, names, JJ, tex=fetch_tex.fetch(), edges=EDGES)
log('描く')
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='priest_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
# ORM の R（陰の欄）は使わない：後半に燃え上がる所の目印を入れる（ゲームが光らせる）
f_orm = X.save(down(np.stack([burn, rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
for i in range(len(pr.material_slots) - 1, 0, -1):
    pr.active_material_index = i
    bpy.context.view_layer.objects.active = pr
    bpy.ops.object.material_slot_remove()
for p in pr.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('priest')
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
pr.material_slots[0].material = m
MESHES = [pr] + GLOW
log('素材')

if RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'fin_{a:03d}.png'), a, dist=5.2, h=1.3, tgt=1.1) for a in (0, 40, 90, 180, 300)]
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 15, dist=1.4, h=1.85, tgt=1.85, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face2.png'), 60, dist=1.4, h=1.85, tgt=1.85, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_torso.png'), 25, dist=2.0, h=1.3, tgt=1.2, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    # 主人公の目の高さから見上げる（ゲームでは 1.75 倍ほどに描くので、主人公の目はこの絵の 1 m ほど）
    studio.shoot(os.path.join(RENDER, 'fin_low.png'), 18, dist=3.0, h=.95, tgt=1.75, lens=26, res=(900, 1200))
    for nm2, ang, d_, h_, t_ in (('detail_front', 20, 2.4, 1.5, 1.3), ('detail_back', 160, 2.6, 1.5, 1.2), ('detail_staff', 330, 1.5, 1.9, 1.85)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    stand(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ---------- 骨に結び、動きを作る ----------
# ゲームは「骨入りの形」を一つだけ読むので、衣・肌・杖・光る物を一つにまとめる（素材は「priest」と「glow」の二つ）
import pose as PZ, priest_anim
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
    o.parent = None
bpy.ops.object.select_all(action='DESELECT')
for o in MESHES:
    o.select_set(True)
bpy.context.view_layer.objects.active = pr
bpy.ops.object.join()
pr = bpy.context.view_layer.objects.active
pr.name = 'priest'
skin.finish(pr)
skin.bind([pr], arm)
log('まとめ', [s_.material.name for s_ in pr.material_slots], sum(len(p.vertices) - 2 for p in pr.data.polygons))
scn = bpy.context.scene
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = priest_anim.build(arm, SOL)
# 香炉の鎖の向き（glTF の座標：Blender の (x, y, z) は (x, z, -y)）。ゲームの振り子が使う
cd_ = -gf
priest_anim.LOCO.update(cdx=cd_.x, cdy=cd_.z, cdz=-cd_.y)
arm['loco'] = __import__('json').dumps({k: round(v, 3) for k, v in priest_anim.LOCO.items()})
arm.animation_data.action = acts['idle']
log('動き', len(acts))

bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
pr.select_set(True)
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
    for nm_, u, ang in priest_anim.SHOTS:
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        fs.append(studio.shoot(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, dist=5.6, h=1.5, tgt=1.15))
    studio.sheet(fs, 4, os.path.join(RENDER, 'anim.png'))
    arm.animation_data.action = acts['idle']
    scn.frame_set(0)
    log('絵（動き）')
