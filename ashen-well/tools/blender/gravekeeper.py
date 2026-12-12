"""墓守（はかもり）：灰の回廊を巡り、棺を数え続ける者を組み立てる：素体 → 左腕を伸ばす → 服と前掛け → 帽子と持ち物 → 骨と重み → 質感 → GLB
使い方：python gravekeeper.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（CLAY=1 で形の絵を撮る）。STAGE=tex 質感まで
素体は MakeHuman（CC0）、帽子・鋤・手提げ灯は Poly Haven の写真から起こした古道具（CC0）。骨は主人公と同じ並び（同じ動きの素材が使える）。

形の考え方（DESIGN-enemies.md「墓守」）
- 体：痩せた中年の男。背を丸め、首を前へ突き出す（姿勢は動きで付ける。形は真っすぐに作る）
- 人ならざる一点：灯を掲げる左腕だけが異様に長く細い（上腕 1.15 倍・前腕 1.5 倍・手と指 1.4 倍）。
  何十年も灯を掲げて棺を数え続けた腕。だらりと下げると、手が膝の下まで届く
- 顔：灰が固まって仮面のよう。目と口だけが黒い穴
- 服：毛織の長袖の上衣、粗い布のズボン、膝下までの長靴。肩までの短い肩掛け（頭巾は背に垂れる）。
  膝までの分厚い革の前掛け（胸当て付き、首と腰の紐で留める）
- 首から：鉄の鍵束と、棺の番号を刻んだ木札を何十枚も紐で下げる
- 持ち物：つばの垂れた古い帽子。右手に柄の長い墓掘りの鋤（柄に数えた棺の刻み目）。左手に火の消えた手提げ灯"""
import sys, os, math, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix, Quaternion, noise
from mathutils.bvhtree import BVHTree
import human, fetch_mh, garment as G, skin
from rig import reset, lin

OUT = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else (sys.argv[1] if len(sys.argv) > 1 else None)
RENDER = (sys.argv[sys.argv.index('--') + 2] if '--' in sys.argv and len(sys.argv) > sys.argv.index('--') + 2 else
          (sys.argv[2] if '--' not in sys.argv and len(sys.argv) > 2 else None))
STAGE = os.environ.get('STAGE', 'all')
T0 = time.time()


def log(*a):
    print(f'[{time.time() - T0:6.1f}s]', *a, flush=True)


up = lambda v: max(0.0, min(1.0, v))
sstep = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(up((v - a) / (b - a)))
rnd = random.Random(11)

# 体つき：痩せた中年の男（老いと若さの半ば、筋肉も脂肪も少ない）
MIX = {'caucasian-male-old': .5, 'asian-male-young': .5,
       'universal-male-old-minmuscle-minweight': .55, 'universal-male-young-averagemuscle-minweight': .45}
reset()
fetch_mh.fetch()
H = human.load(fetch_mh.CACHE, MIX)
human.repose(H)
J = H['J']
S = G.skeleton(J)


def rejoint():
    """関節の位置を、動かした箱から取り直す（human.repose と同じ）"""
    Jn = {}
    for (vs, _), gg in zip(H['F'], H['G']):
        if gg and gg.startswith('joint-'):
            Jn.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(H['V'][list(s)].mean(0)) for k, s in Jn.items()}
    return H['J']


# ---------- 人ならざる一点：左腕を伸ばし、細くする ----------
FU, FF, FH = 1.15, 1.5, 1.4
A_, E_, W_ = J['l-shoulder'].copy(), J['l-elbow'].copy(), J['l-hand'].copy()
dU, dF = (E_ - A_) * (FU - 1), (W_ - E_) * (FF - 1)
dh = (J['l-finger-3-4'] - W_).normalized()
V = H['V']
for i in range(len(V)):
    p = Vector(V[i])
    k, t = G.classify(S, p)
    if k == 'uarm.L':
        q = A_.lerp(E_, t)
        p = q + (p - q) * (1 - .18 * sstep(0, .3, t)) + dU * t
    elif k == 'farm.L':
        q = E_.lerp(W_, t)
        p = q + (p - q) * (1 - .3 * sstep(0, .25, t) * sstep(1, .8, t)) + dU + dF * t      # 手首と肘は細くしない（こぶ）
    elif k == 'hand.L':
        r = p - W_
        a = dh * r.dot(dh)
        p = W_ + dU + dF + a * FH + (r - a) * .95
    else:
        continue
    V[i] = tuple(p)
J = rejoint()
S = G.skeleton(J)
log('左腕', round((J['l-hand'] - J['l-shoulder']).length, 3), 'm（右', round((J['r-hand'] - J['r-shoulder']).length, 3), ')')


def thin_limbs():
    """手足と首を細く（痩せた体）。亡者ほどではない"""
    K = {'uarm': .16, 'farm': .14, 'thigh': .14, 'shin': .12, 'neck': .07}
    for i in range(len(V)):
        p = Vector(V[i])
        k, t = G.classify(S, p)
        base = k.split('.')[0]
        if base not in K or k == 'uarm.L' or k == 'farm.L':
            continue
        a, b = S[k]
        q = a.lerp(b, t)
        f = K[base] * (.3 + .7 * sstep(0, .2, t) * sstep(1, .8, t))
        V[i] = tuple(q + (p - q) * (1 - f))


thin_limbs()
log('素体', 'height', round(float(H['V'][:, 2].max()), 3))

C = {'skin': 0x6e6a62, 'shirt': 0x2e2b27, 'trou': 0x37322b, 'boot': 0x241e19, 'apron': 0x3a2a1e, 'cape': 0x34302a,
     'cord': 0x4a3d2c, 'tag': 0x5a4630, 'iron': 0x3a3532, 'notch': 0x1a1410}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}

# ---------- 骨組み：主人公と同じ骨＋手提げ灯の骨（左手の握りから。灯を下へ吊るす向きをゲームで保つ）----------
B, ROLLS = skin.bones(J)
gl_h = skin.hand_frame(J, 'l')['grip']
B['lantern'] = (gl_h, gl_h + Vector((0, 0, -.12)), 'hand.L', True)
arm = human.armature('gravekeeper_rig', B, ROLLS)
wsrc = skin.weight_source(H, arm)
wsrc.hide_render = True
log('骨', len(B))

E = {s: J[f'{s}-eye'] for s in ('l', 'r')}
neckz = J['neck'].z
waist = J['spine-3'].z - .01
chestz = J['spine-1'].z
yc = J['spine-1'].y

# ---------- 体 ----------
body = human.make(H, 'body', {'body'})
bv = body.data.vertices


def carve(f):
    body.data.update()
    d = [f(v.co.copy(), v.normal.copy()) for v in bv]
    for v, k in zip(bv, d):
        if k:
            v.co -= v.normal * k
    body.data.update()


eye = (E['l'] + E['r']) / 2


def f_face(p, n):
    """頬と こめかみがこけ、目の穴が深い"""
    k = 0
    if p.z > neckz:
        for s in ('l', 'r'):
            c = E[s] + Vector((0, .004, .002))
            d = ((p.x - c.x) / 1.15) ** 2 + ((p.z - c.z) / .9) ** 2
            if p.y < c.y + .02:
                k = max(k, .006 * sstep(.03 ** 2, .012 ** 2, d))
        if p.y < eye.y + .03 and abs(p.x) > .025:
            d = math.hypot(abs(p.x) - .046, (p.z - (eye.z - .062)) / 1.4)
            k = max(k, .008 * sstep(.04, .008, d))
    return k


carve(f_face)
# 目と口：穴は開けず、深くくぼませる（黒は質感で描く。面を減らしても縁がぎざぎざにならない）
teeth_ref = human.make(H, 'tref', {'helper-upper-teeth', 'helper-lower-teeth'}, uv=False)
MZ = sum(v.co.z for v in teeth_ref.data.vertices) / len(teeth_ref.data.vertices)
bpy.data.objects.remove(teeth_ref)
J['lips'] = Vector((0, J['mouth'].y, MZ))
for v in bv:
    p = v.co
    k = 0
    for s in ('l', 'r'):
        d2 = ((p.x - E[s].x) / .019) ** 2 + ((p.z - E[s].z - .001) / .013) ** 2
        if d2 < 1 and p.y < E[s].y + .008:
            k = max(k, .014 * (1 - d2) ** .5)
    d2 = (p.x / .022) ** 2 + ((p.z - MZ) / .01) ** 2
    if d2 < 1 and p.y < J['mouth'].y - .035:
        k = max(k, .012 * (1 - d2) ** .5)
    p.y += k
body.data.update()
G.setmat(body, M['skin'])
log('体')

# ---------- 上衣とズボンと長靴（素体の「下着」の形をふくらませる）----------
shirt = human.make(H, 'shirt', {'helper-tights'}, G.region(S, {'pelvis': (.45, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, 1),
                                                             'uarm.*': (0, 1), 'farm.*': (0, .93), 'neck': (0, .35)}))
G.smooth(shirt, 6, .5)
G.inflate(shirt, .007)
G.push_from(shirt, body, .005)
G.noise_push(shirt, .003, 26, 2)
G.decimate(shirt, .55)
G.solidify(shirt, .003)
G.setmat(shirt, M['shirt'])
trou = human.make(H, 'trou', {'helper-tights'}, G.region(S, {'pelvis': (0, .5), 'thigh.*': (0, 1), 'shin.*': (0, .55)}))
G.smooth(trou, 6, .5)
G.inflate(trou, .009)
G.push_from(trou, body, .006)
G.noise_push(trou, .004, 18, 3)
G.decimate(trou, .6)
G.solidify(trou, .003)
G.setmat(trou, M['trou'])
boots = human.make(H, 'boots', {'helper-tights'}, G.region(S, {'shin.*': (.42, 1), 'foot.*': (0, 1)}))
G.smooth(boots, 4, .5)
G.inflate(boots, .009)
G.push_from(boots, trou, .004)
G.push_from(boots, body, .007)
G.noise_push(boots, .003, 30, 4)
G.decimate(boots, .6)
G.solidify(boots, .004)
G.setmat(boots, M['boot'])
log('上衣・ズボン・長靴')

# ---------- 革の前掛け：胸当てから膝まで。胸と腹の前に掛かり、腹から下はまっすぐ垂れる ----------
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
trees = [BVHTree.FromObject(o, dg) for o in (shirt, trou, body)]


def front_y(x, z):
    best = None
    for t in trees:
        h = t.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)), 2.0)
        if h[0] is not None and (best is None or h[0].y < best):
            best = h[0].y
    return best


ztop, zbot = chestz + .07, J['l-knee'].z - .03
NR, NC = 34, 22
grid = []
prev = None
for r in range(NR):
    t = r / (NR - 1)
    z = ztop - (ztop - zbot) * t
    hw = .1 + .085 * sstep(.15, .38, t) + .012 * t        # 胸当ては細く、腰から下は腰幅ほど（広げると裾の広い服に見える）
    row, base = [], []
    for c in range(NC):
        u = c / (NC - 1) * 2 - 1
        x = u * hw
        fy = front_y(x, z)
        y = (fy - .012) if fy is not None else (prev[c] if prev else -.15)
        if prev is not None:
            y = min(y, prev[c] + .004)                    # 下へはまっすぐ垂れる（体から離れていく）
        base.append(y)
        row.append(Vector((x, y + (u * u) * (.02 + .03 * sstep(.3, .6, t)), z)))     # 脇へ回り込む
    grid.append(row)
    prev = base
bm = bmesh.new()
vs = [[bm.verts.new(p) for p in row] for row in grid]
for r in range(NR - 1):
    for c in range(NC - 1):
        bm.faces.new((vs[r][c], vs[r][c + 1], vs[r + 1][c + 1], vs[r + 1][c]))
ame = bpy.data.meshes.new('apron')
bm.to_mesh(ame)
bm.free()
apron = bpy.data.objects.new('apron', ame)
bpy.context.scene.collection.objects.link(apron)
# 重い革のたわみ：裾が少し波打ち、縦に浅いしわ
for v in apron.data.vertices:
    t = up((ztop - v.co.z) / (ztop - zbot))
    v.co.y += .012 * math.sin(v.co.x * 28 + 1.2) * t ** 1.5 + .004 * noise.noise(v.co * 18)
    v.co.z += .01 * noise.noise(Vector((v.co.x * 9, 0, 3))) * sstep(.9, 1, t)
G.decimate(apron, .6)
G.solidify(apron, .007)
G.setmat(apron, M['apron'])
# 留め紐：胸当ての上の角から首の後ろへ、腰を一周して後ろで結ぶ
cords = []
top_l, top_r = grid[0][NC - 1], grid[0][0]
nb = J['neck'] + Vector((0, .05, -.015))
for s, tp in ((1, top_l), (-1, top_r)):
    pts = [tp + Vector((0, 0, .004)), tp.lerp(nb, .35) + Vector((.02 * s, -.02, .05)), tp.lerp(nb, .7) + Vector((.035 * s, .01, .05)),
           nb + Vector((.045 * s, 0, 0))]
    cords.append(G.tube(f'neckcord{s}', pts, .005, seg=6))
zw = waist + .02
wpts = []
for i in range(41):
    a = i / 40 * math.tau
    d = Vector((math.sin(a), -math.cos(a), 0))
    best = None
    c0 = Vector((0, yc, zw))
    for tr in (trees[0], trees[1], BVHTree.FromObject(apron, bpy.context.evaluated_depsgraph_get())):
        h = tr.ray_cast(c0, d, .4)                         # 内から外へ：最初に当たる胴の面（腕には当たらない）
        if h[0] is not None and (best is None or (h[0] - c0).length > (best - c0).length):
            best = h[0]
    wpts.append((best or Vector((0, yc, zw)) + d * .14) + d * .006)
cords.append(G.tube('waistcord', wpts, .0055, seg=6, cap=False))
bk = wpts[20]
for j, (dx, L_) in enumerate(((.02, .22), (-.015, .17))):
    pts = [bk + Vector((dx * t, .01 + .02 * t, -L_ * t)) for t in (i / 6 for i in range(7))]
    cords.append(G.tube(f'tie{j}', pts, .005, seg=6))
for o in cords:
    G.setmat(o, M['cord'])
log('前掛け')

# ---------- 肩掛け：肩までの短い毛織。頭巾は背に垂れる ----------
cape = G.hood_mantle('cape', J, [body, shirt, apron], neckz - .005, neckz - .25, NZ=28, NA=64, cap=False,
                     open_top=neckz + .2, open_bot=neckz + .1, mantle_gap=40, off_head=.01, off_back=.025, off_low=.02,
                     tatter=.05, tatter_zone=.08, slits=8, holes=2, seed=5, folds=.014, hug=.6, bridge=3)
G.decimate(cape, .5)
G.solidify(cape, .006)
G.setmat(cape, M['cape'])
# 背に垂れた頭巾：首の後ろに重なる、つぶれた袋
bm = bmesh.new()
bmesh.ops.create_uvsphere(bm, u_segments=18, v_segments=10, radius=1)
hc = Vector((0, J['neck'].y + .09, neckz - .07))
for v in bm.verts:
    x, y, z = v.co
    sag = .02 * (1 - z)
    v.co = hc + Vector((x * .1 * (1 - .25 * max(-z, 0)), y * .035 + .012 * (z * z), z * .09 - sag))
bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < hc.y - .02], context='VERTS')
hme = bpy.data.meshes.new('hood')
bm.to_mesh(hme)
bm.free()
hood = bpy.data.objects.new('hood', hme)
bpy.context.scene.collection.objects.link(hood)
G.noise_push(hood, .006, 20, 7)
G.solidify(hood, .005)
G.setmat(hood, M['cape'])
log('肩掛け')

# ---------- 首から下げる物：鉄の鍵束と、棺の番号の木札 ----------
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
atree = BVHTree.FromObject(apron, dg)
ctree = BVHTree.FromObject(cape, dg)
FT = (atree, ctree, BVHTree.FromObject(shirt, dg), BVHTree.FromObject(body, dg))


def on_front(x, z, lift=.004):
    best = None
    for tr in FT:
        h = tr.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)), 2)
        if h[0] is not None and (best is None or h[0].y < best.y):
            best = h[0]
    return best + Vector((0, -lift, 0)) if best else Vector((x, -.2, z))


tags, irons = [], []
# 紐：首の両脇から胸の前で U 字に垂れる（二本：短い鍵の紐、長い札の紐）
for kname, depth, wid in (('keycord', .17, .085), ('tagcord', .3, .13)):
    pts = []
    for i in range(21):
        t = i / 20 * 2 - 1
        x = t * wid
        z = neckz - .01 - depth * (1 - t * t) - .03 * abs(t)
        p = on_front(x, z, .008)
        if abs(t) > .8:
            p = p.lerp(Vector((x * 1.05, J['neck'].y + .015, neckz - .015)), (abs(t) - .8) / .2)
        pts.append(p)
    cd = G.tube(kname, pts, .0035, seg=5, cap=False)
    G.setmat(cd, M['cord'])
    cords.append(cd)
    if kname == 'tagcord':
        # 木札：紐の U 字に沿って、短い紐で下がる。数十枚、重なり合う
        n_ = 30
        for j in range(n_):
            t = (j + .5) / n_ * 1.5 - .75
            x = t * wid
            z = neckz - .01 - depth * (1 - t * t) - .03 * abs(t)
            drop = rnd.uniform(.015, .06)
            p = on_front(x + rnd.uniform(-.006, .006), z - drop, .012 + .003 * (j % 3))
            w_, h_, th = rnd.uniform(.022, .03), rnd.uniform(.04, .058), .004
            ang = rnd.uniform(-.25, .25)
            ax = Vector((math.cos(ang), 0, math.sin(ang)))
            az = Vector((-math.sin(ang), 0, math.cos(ang)))
            tg = G.box(f'tag{j}', p - az * h_ * .5, ax, Vector((0, 1, 0)), az, w_ / 2, th / 2, h_ / 2)
            tags.append(tg)
            st = G.tube(f'tagstr{j}', [on_front(x, z, .009), p + az * .0 + Vector((0, -.001, 0))], .0018, seg=4)
            cords.append(st)
            G.setmat(st, M['cord'])
    else:
        # 鍵束：胸の前の鉄の輪に、大きな鍵が五本
        c = on_front(0, neckz - .01 - depth - .02, .016)
        R_, r_ = .028, .004
        ring_pts = [c + Vector((math.cos(a) * R_, 0, math.sin(a) * R_)) for a in (i / 20 * math.tau for i in range(21))]
        rg = G.tube('keyring', ring_pts, r_, seg=6, cap=False)
        irons.append(rg)
        for k in range(5):
            a = math.pi * 1.5 + (k - 2) * .32
            base = c + Vector((math.cos(a) * R_, -.003 * k, math.sin(a) * R_))
            d = Vector((math.cos(a), 0, math.sin(a)))
            L = rnd.uniform(.07, .1)
            bw = G.tube(f'keybow{k}', [base + d * .004 + d.cross(Vector((0, 1, 0))) * .006 * math.sin(q) + d * (.01 + .01 * math.cos(q))
                                       for q in (i / 10 * math.tau for i in range(11))], .0028, seg=4, cap=False)
            sh = G.tube(f'keyshaft{k}', [base + d * .02, base + d * (.02 + L)], .0035, seg=5)
            bit = G.box(f'keybit{k}', base + d * (.02 + L - .008) + d.cross(Vector((0, 1, 0))) * .008, d.cross(Vector((0, 1, 0))), Vector((0, 1, 0)), d,
                        .008, .002, .007)
            irons += [bw, sh, bit]
for o in tags:
    G.setmat(o, M['tag'])
for o in irons:
    G.setmat(o, M['iron'])
log('鍵と木札', len(tags))


# ---------- 持ち物（Poly Haven、CC0）：帽子・鋤・手提げ灯 ----------
def import_pid(pid, ratio):
    import fetch_gear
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
    ob.name = pid
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


GEAR = []
# 帽子：つばを広げ、前と脇を垂らす。頭の上にかぶせる
hat = import_pid('fishermans_hat', .2)
co = np.array([v.co for v in hat.data.vertices])
hs = .19 / (co[:, 0].max() - co[:, 0].min()) * 2      # つばの幅を 38cm に
crown_r = .075 / hs
for v in hat.data.vertices:
    x, y, z = v.co
    r = math.hypot(x, y)
    a = math.atan2(y, x)
    if r > crown_r:
        k = (r - crown_r) / (co[:, 0].max() - crown_r)
        droop = .085 * k ** 1.3 * (1 + .45 * math.sin(a * 3 + .7) + .3 * math.cos(a))
        v.co.z -= droop / hs
hd = J['head']
htop = max(v.co.z for v in body.data.vertices if (Vector(v.co) - hd).length < .25)
hat.data.transform(Matrix.Translation(Vector((0, hd.y + .01, htop - .045))) @ Matrix.Rotation(math.radians(-8), 4, 'X') @
                   Matrix.Rotation(math.radians(20), 4, 'Z') @ Matrix.Diagonal((hs * 1.05, hs * 1.12, hs, 1)) @
                   Matrix.Translation((0, 0, -co[:, 2].min())))
hat['rigid'] = 'head'
GEAR.append(hat)


def socket(bone):
    h, t, _, _ = B[bone]
    fwd = (t - h).normalized()
    upv = ROLLS[bone].normalized()
    x = upv.cross(fwd).normalized()
    upv = fwd.cross(x)
    return h, x, fwd, upv


# 鋤：柄を 1.5 倍に伸ばした墓掘りの鋤。T の握りの近くを持ち、刃は親指の側（剣と同じ向き：剣の素材の振りで刃先が先に走る）
sp = import_pid('rusted_spade_01', .14)
co = np.array([v.co for v in sp.data.vertices])
blade_top = float(co[(np.abs(co[:, 0]) > .035) & (co[:, 2] < 0)][:, 2].max()) + .02     # 刃の上端（T の握りも幅があるので下半分だけで測る）
log('鋤の刃の上端', round(blade_top, 3), '長さ', round(float(co[:, 2].max() - co[:, 2].min()), 3))
for v in sp.data.vertices:
    if v.co.z > blade_top:
        v.co.z = blade_top + (v.co.z - blade_top) * 1.55
co = np.array([v.co for v in sp.data.vertices])
ztop_ = float(co[:, 2].max())
zg = ztop_ - .28                                  # 握り：T の握りから 28cm 下（刃先まで長く取って間合いを稼ぐ）
log('鋤：握りから刃先', round(zg - float(co[:, 2].min()), 3), 'm')
h, x, fwd, upv = socket('grip.R')
Mw = Matrix(((x.x, upv.x, fwd.x, h.x), (x.y, upv.y, fwd.y, h.y), (x.z, upv.z, fwd.z, h.z), (0, 0, 0, 1))) @ Matrix.Rotation(math.pi, 4, 'X')
sp.data.transform(Mw @ Matrix.Translation((0, 0, -zg)))
sp['rigid'] = 'hand.R'
GEAR.append(sp)
# 柄の刻み目：数えた棺の数。握りの下から刃の上まで、横に並ぶ暗い切り込み
nb_ = bmesh.new()
shaft_r = .016
for i in range(30):
    zz = zg - .08 - i * .022 - (i // 5) * .012
    if zz < blade_top + .05:
        break
    c = Mw @ Vector((0, 0, zz - zg))
    a1 = (Mw.to_3x3() @ Vector((1, 0, 0))).normalized()
    a2 = (Mw.to_3x3() @ Vector((0, 1, 0))).normalized()
    a3 = (Mw.to_3x3() @ Vector((0, 0, 1))).normalized()
    bmesh.ops.create_cube(nb_, size=1, matrix=Matrix.Translation(c - a2 * shaft_r * .8) @
                          Matrix(((a1.x * .02, a2.x * .006, a3.x * .003, 0), (a1.y * .02, a2.y * .006, a3.y * .003, 0),
                                  (a1.z * .02, a2.z * .006, a3.z * .003, 0), (0, 0, 0, 1))))
notch = bpy.data.objects.new('notches', bpy.data.meshes.new('notches'))
nb_.to_mesh(notch.data)
nb_.free()
bpy.context.scene.collection.objects.link(notch)
G.setmat(notch, M['notch'], False)
# 手提げ灯：提げ手の上端を左手の握りに。硝子は煤けて黒い（火は無い）
ln = import_pid('wooden_lantern_01', .18)
co = np.array([v.co for v in ln.data.vertices])
ls = .36 / (co[:, 2].max() - co[:, 2].min())
ln.data.transform(Matrix.Translation(gl_h + Vector((0, 0, .012))) @ Matrix.Diagonal((ls, ls, ls, 1)) @
                  Matrix.Translation((-co[:, 0].mean(), -co[:, 1].mean(), -co[:, 2].max())))
ln['rigid'] = 'lantern'
GEAR.append(ln)
log('持ち物')

# ---------- 面を減らす：服の下に隠れる体の面は消す。墓守は群れで出るので、一体 2.5 万三角まで ----------
HID = {'chest': (0, .9), 'spine': (0, 1), 'pelvis': (0, 1), 'clav.L': (0, .8), 'clav.R': (0, .8), 'uarm.L': (.05, 1), 'uarm.R': (.05, 1),
       'farm.L': (0, .85), 'farm.R': (0, .85), 'thigh.L': (0, 1), 'thigh.R': (0, 1), 'shin.L': (0, 1), 'shin.R': (0, 1), 'foot.L': (0, 1), 'foot.R': (0, 1)}
G.delete_faces(body, G.region(S, HID))
G.decimate(body, .36)
G.decimate(cape, .75)

# ---------- 重み ----------
skin.copy(wsrc, body)
skin.copy(wsrc, shirt, smooth=1)
skin.copy(wsrc, trou, smooth=1)
skin.copy(wsrc, boots)
skin.copy(wsrc, apron, allow={'spine', 'chest', 'hips', 'thigh.L', 'thigh.R'}, smooth=4,
          scale=lambda co, ws: {b: w * (.35 if b.startswith('thigh') else 1) for b, w in ws.items()})
skin.copy(wsrc, cape, allow={'neck', 'chest', 'shoulder.L', 'shoulder.R'}, smooth=4)
skin.rigid(hood, 'chest')
for o in cords:
    if o.name.startswith(('waistcord', 'tie')):
        skin.rigid(o, 'hips' if o.name.startswith('tie') else 'spine')
    elif o.name.startswith('neckcord'):
        skin.rigid(o, 'chest')
    else:
        skin.copy(apron, o, fallback='chest')        # 前掛けの上に下がる物は、前掛けと同じに動く（めり込まない）
for o in tags + irons:
    skin.copy(apron, o, fallback='chest')
skin.rigid(notch, 'hand.R')
for o in GEAR:
    skin.rigid(o, o['rigid'])
MESHES = [body, shirt, trou, boots, apron, cape, hood] + cords + tags + irons + [notch] + GEAR
for o in MESHES:
    skin.finish(o)
bpy.data.objects.remove(wsrc)
bpy.context.view_layer.update()
arm['sockets'] = __import__('json').dumps(skin.sockets_extra(B, ROLLS))
log('重み')
tot = 0
for o in MESHES:
    tot += sum(len(p.vertices) - 2 for p in o.data.polygons)
print('TRIS total', tot, {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in [body, shirt, trou, boots, apron, cape] + GEAR})


def stance(on=True):
    """確かめ用の構え：背を丸め首を突き出し、右手で鋤を立て、長い左腕で灯を高く掲げる（灯は真下へ吊るす）"""
    for o in MESHES:
        if not o.modifiers.get('arm'):
            o.parent = arm
            m = o.modifiers.new('arm', 'ARMATURE')
            m.object = arm
    rot = {'spine': [((1, 0, 0), 14)], 'chest': [((1, 0, 0), 16)], 'neck': [((1, 0, 0), -2)], 'head': [((1, 0, 0), -14)],
           'upper_arm.R': [((1, 0, 0), -12), ((0, 1, 0), 6)], 'forearm.R': [((1, 0, 0), -30)],
           'upper_arm.L': [((1, 0, 0), -138), ((0, 1, 0), -18)], 'forearm.L': [((1, 0, 0), -22)],
           'thigh.L': [((1, 0, 0), 6)], 'shin.L': [((1, 0, 0), -10)], 'thigh.R': [((1, 0, 0), -8)], 'shin.R': [((1, 0, 0), -6)]}
    for k, rs in rot.items():
        pb = arm.pose.bones[k]
        if not on:
            pb.rotation_quaternion = (1, 0, 0, 0)
            continue
        q = Quaternion()
        for ax, deg in rs:
            q = Quaternion(ax, math.radians(deg)) @ q
        rest = arm.data.bones[k].matrix_local.to_quaternion()
        pb.rotation_quaternion = rest.inverted() @ q @ rest
    for pb in arm.pose.bones:        # 指を握る（右は鋤の柄、左は灯の提げ手）。手のひらは体の内側を向くので、前後の軸まわりに内へ曲げる
        nm_ = pb.name.split('.')
        if nm_[0] in ('index', 'middle', 'ring', 'pinky', 'thumb'):
            ang = (60 if nm_[0] != 'thumb' else 20) * (1 if nm_[-1] == 'L' else -1) if on else 0
            rest = arm.data.bones[pb.name].matrix_local.to_quaternion()
            pb.rotation_quaternion = rest.inverted() @ Quaternion((0, 1, 0), math.radians(ang)) @ rest
    pl = arm.pose.bones['lantern']
    pl.rotation_quaternion = (1, 0, 0, 0)
    bpy.context.view_layer.update()
    if on:   # 灯の骨を世界に対してまっすぐ（下向き）に戻す
        pl.matrix = Matrix.Translation(pl.matrix.translation) @ arm.data.bones['lantern'].matrix_local.to_3x3().to_4x4()
    bpy.context.view_layer.update()


def shoot_set(tag):
    import studio
    stance()
    fs = [studio.shoot(os.path.join(RENDER, f'{tag}_{a:03d}.png'), a, dist=4.2, h=1.25, tgt=1.0) for a in (0, 40, 90, 180, 270, 320)]
    fs.append(studio.shoot(os.path.join(RENDER, f'{tag}_face.png'), 20, dist=.8, h=1.3, tgt=1.38, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, f'{tag}_chest.png'), 25, dist=1.3, h=1.3, tgt=1.15, lens=60))
    stance(False)          # 腕を下ろした立ち姿：左腕の長さが分かる
    fs.append(studio.shoot(os.path.join(RENDER, f'{tag}_rest0.png'), 0, dist=4.2, h=1.1, tgt=.95))
    fs.append(studio.shoot(os.path.join(RENDER, f'{tag}_rest60.png'), 60, dist=4.2, h=1.1, tgt=.95))
    studio.sheet(fs, 5, os.path.join(RENDER, f'{tag}.png'))


if RENDER and os.environ.get('CLAY'):
    os.makedirs(RENDER, exist_ok=True)
    shoot_set('geo')
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：体・服・紐・木札・鍵を一枚の絵に。持ち物（帽子・鋤・灯）は写真の絵のまま、灰の色に沈める ----------
import tempfile
import texture as X, gravekeeper_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
stance(False)
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
CLOTH = [o for o in MESHES if o not in GEAR]
DENS = {'body': 1.7, 'apron': 1.1}
for o in CLOTH:
    X.unwrap(o, 'smart')
    if o.name in ('shirt', 'trou', 'boots', 'apron', 'cape'):
        X.absorb_slivers(o)
    X.set_density(o, DENS.get(o.name, 1.0))
    for p in o.data.polygons:
        p.use_smooth = o.name != 'notches'
gk = X.join(CLOTH, 'gravekeeper')
X.pack(gk)
log('UV')
R = X.bake_maps(gk, TEX, ao_size=TEX // 2)
R['cov'] = R['M'] >= 0
names = [s_.material.name for s_ in gk.material_slots]
col_, hgt, rough, metal = gravekeeper_paint.paint(R, names, {k: list(v) for k, v in J.items()}, tex=fetch_tex.fetch())
log('描く', names)
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='gk_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
f_orm = X.save(down(np.stack([np.ones_like(rough), rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
for i in range(len(gk.material_slots) - 1, 0, -1):
    gk.active_material_index = i
    bpy.context.view_layer.objects.active = gk
    bpy.ops.object.material_slot_remove()
for p in gk.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('gravekeeper')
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
gk.material_slots[0].material = m


def tint(img, mul, sat):
    a = np.array(img.pixels[:], np.float32).reshape(-1, 4)
    g = a[:, :3].mean(1, keepdims=True)
    a[:, :3] = (g + (a[:, :3] - g) * sat) * np.array(mul, np.float32)
    img.pixels[:] = a.ravel()


# 帽子：明るい布の帽子 → 煤けて脂じみた焦げ茶の古帽子。灯：硝子は煤で黒い
GT = {'fishermans_hat': ((.32, .25, .19), .5), 'rusted_spade_01': ((.6, .56, .52), .55), 'wooden_lantern_01': ((.42, .38, .34), .45)}
for o in GEAR:
    for ms in o.material_slots:
        mt = ms.material
        if not mt:
            continue
        if 'glass' in mt.name.lower():
            b_ = mt.node_tree.nodes.get('Principled BSDF')
            if b_:
                b_.inputs['Base Color'].default_value = (.01, .01, .01, 1)
                b_.inputs['Roughness'].default_value = .35
                if 'Transmission Weight' in b_.inputs:
                    b_.inputs['Transmission Weight'].default_value = 0
                b_.inputs['Alpha'].default_value = 1
            mt.blend_method = 'OPAQUE' if hasattr(mt, 'blend_method') else None
            continue
        for n in mt.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image and any(l.to_socket.name == 'Base Color' for l in n.outputs['Color'].links):
                n.image.scale(512, 512)
                tint(n.image, *GT[o.name])
MESHES = [gk] + GEAR
log('素材')

if RENDER and STAGE == 'tex':
    os.makedirs(RENDER, exist_ok=True)
    shoot_set('fin')
    for nm2, ang, d_, h_, t_ in (('detail_front', 15, 1.7, 1.25, 1.0), ('detail_back', 165, 1.9, 1.3, 1.05)):
        stance()
        import studio
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    stance(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ---------- 一つにまとめ、骨に結び、動きを作って書き出す ----------
import pose as PZ, gravekeeper_anim
stance(False)
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
    o.parent = None
bpy.ops.object.select_all(action='DESELECT')
for o in MESHES:
    o.select_set(True)
bpy.context.view_layer.objects.active = gk
bpy.ops.object.join()
gk = bpy.context.view_layer.objects.active
gk.name = 'gravekeeper'
skin.finish(gk)
skin.bind([gk], arm)
log('まとめ', [s_.material.name for s_ in gk.material_slots], sum(len(p.vertices) - 2 for p in gk.data.polygons))
for pb in arm.pose.bones:
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
scn = bpy.context.scene
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = gravekeeper_anim.build(arm, SOL)
arm['loco'] = __import__('json').dumps({k: round(v, 3) for k, v in gravekeeper_anim.HA.LOCO.items()})
arm.animation_data.action = acts['idle']
if hasattr(arm.animation_data, 'action_slot') and arm.animation_data.action_slot is None and len(acts['idle'].slots):
    arm.animation_data.action_slot = acts['idle'].slots[0]
log('動き', len(acts))
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
gk.select_set(True)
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


    def at(nm_, u):
        a = acts[nm_]
        arm.animation_data.action = a
        if hasattr(arm.animation_data, 'action_slot') and len(a.slots):
            arm.animation_data.action_slot = a.slots[0]
        scn.frame_set(int(round(u * a.frame_range[1])))
        bpy.context.view_layer.update()
    fs = []
    for nm_, u, ang in (('idle', 0, 20), ('walk', .25, 70), ('sweep', .3, 30), ('sweep', .4, 30), ('sweep_b', .4, 330), ('slam', .3, 80),
                        ('slam', .42, 80), ('scoop', .26, 60), ('scoop', .45, 60), ('raise', .45, 30), ('stun', .9, 40), ('death', 1, 60)):
        at(nm_, u)
        fs.append(studio.shoot(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, dist=4.4, h=1.2, tgt=.95))
    studio.sheet(fs, 4, os.path.join(RENDER, 'anim.png'))
    at('idle', 0)
    fs = [studio.shoot(os.path.join(RENDER, f'turn_{a:03d}.png'), a, dist=4.4, h=1.25, tgt=1.0) for a in (0, 45, 90, 135, 180, 225, 270, 315)]
    fs.append(studio.shoot(os.path.join(RENDER, 'turn_face.png'), 15, dist=.9, h=1.35, tgt=1.35, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'turn_chest.png'), 25, dist=1.4, h=1.25, tgt=1.1, lens=60))
    studio.sheet(fs, 5, os.path.join(RENDER, 'turn.png'))
    log('絵（動き）')
