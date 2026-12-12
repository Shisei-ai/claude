"""宿敵その二「溺れた聖騎士」を組み立てる：素体 → 板金の鎧（胴・草摺・喉当て・肩当て・腕・脚・兜）→ 膨れた左腕
→ 帯と吊り灯 → 陣羽織と外套（布の物理で垂らす）→ 海藻・富士壺・巻き貝 → 長柄の大刃 → 骨と重み → 質感 → 動き（paladin_anim.py）→ GLB
使い方：python paladin.py OUT.glb [確かめ用の絵の出力先]
  STAGE=geo  形だけ（質感を作らない）。CLAY=1 で形の絵を撮る
  STAGE=tex  質感まで（骨の動きは作らない）
  （何も付けなければ、動きまで作って GLB に書き出す。約13分）
素体と体つきの差分は MakeHuman（CC0）。巻き貝と吊り灯は Poly Haven（CC0）の lambis_shell と brass_diya_lantern。目指すところは DESIGN-boss-models.md の「溺れた聖騎士」。

形の考え方
- 輪郭の目印：兜の両脇から後ろへ反る、金属の羽根飾り。左は根元で折れて、右だけが高く残る（暗い中でも片翼の影で分かる）
- 重く、横に広い：分厚い胸当て、張り出した大きな肩当て（左は富士壺と巻き貝に覆われてさらに大きい）、裾の広がる草摺
- 人ならざる者のしるし：
    水を吸って膨れた左腕が、籠手を割って肉ごと溢れ出る。白く膨れた肉に、深海の生き物のような光の粒が並ぶ
    左の肩当てと兜に富士壺の群れと巻き貝が付く（大きいものの間を小さいものが埋める）
    面頬の覗き穴の奥が青白く光り、その下から黒い海藻の房が髪のように垂れる
- 布：藍の麻の陣羽織（金糸の縁と灯の紋）と、黒灰の毛織の外套。どちらも水を吸って重く垂れ、裾は溶けて裂け、縁から海藻の色に染まる。
  襞は布の物理で作り、布目と紋は垂らす前の広げた形の座標で描く（襞に沿って曲がる）
- 後半：兜の左半分が割れて落ち（別の骨 helm_break にのせ、ゲームが外す）、溺れて膨れた顔がのぞく
- 持ち物：背丈より長い長柄の大刃。刃は片刃で反り、峰に鉤。口金のあたりに富士壺"""
import sys, os, math, time, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion, noise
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

# 体つき：背が高く、肩が広く腰の締まった、見栄えのよい筋肉質の男（鎧の大きさと腕・脚の太さを決める）。
# 理想の頭身（idealproportions）を強めに混ぜて脚を長く、頭を小さく
MIX = {'caucasian-male-young': .7, 'asian-male-young': .3,
       'universal-male-young-maxmuscle-averageweight': 1.0,
       'male-young-maxmuscle-averageweight-maxheight': .6,
       'male-young-maxmuscle-averageweight-idealproportions': .9}
reset()
fetch_mh.fetch()
H = human.load(fetch_mh.CACHE, MIX)
human.repose(H, arm_down=20)
J = H['J']
S = G.skeleton(J)


def swell_left_arm(K=1.32, FS=.3):
    """左の前腕と手を、肘を中心に K 倍に（膨れて伸びた腕。掴みかかる手が膝の下まで届く）。指は付け根から先をさらに 1+FS 倍。
    素体の全部の頂点（関節の目印も）を動かし、関節の位置を取り直す"""
    V = H['V']
    el = Vector(J['l-elbow'])
    wr = Vector(J['l-hand'])
    k1 = Vector(J['l-finger-3-1'])
    dh = (Vector(J['l-finger-3-4']) - wr).normalized()
    for i in range(len(V)):
        p = Vector(V[i])
        if p.x < .12:
            continue
        k, t = G.classify(S, p)
        if k not in ('farm.L', 'hand.L'):
            continue
        q = el + (p - el) * K
        if k == 'hand.L':
            a2 = (p - wr).dot(dh) - (k1 - wr).dot(dh)
            if a2 > 0:
                q += dh * a2 * FS * K
        V[i] = tuple(q)
    Jn = {}
    for (vs, _), gg in zip(H['F'], H['G']):
        if gg and gg.startswith('joint-'):
            Jn.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(V[list(s)].mean(0)) for k, s in Jn.items()}


def rejoint():
    Jn = {}
    for (vs, _), gg in zip(H['F'], H['G']):
        if gg and gg.startswith('joint-'):
            Jn.setdefault(gg[6:], set()).update(vs)
    H['J'] = {k: Vector(H['V'][list(s)].mean(0)) for k, s in Jn.items()}


def shrink_head(K=.88):
    """頭を首の付け根（頭の骨の根元）を中心に K 倍へ。首の上半分はなめらかにつなぐ。
    兜は頭に沿って作るので、頭が小さいほど兜も小さくなり、頭身が上がる"""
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


swell_left_arm()
J = H['J']
S = G.skeleton(J)
shrink_head()
J = H['J']
S = G.skeleton(J)
log('素体', 'height', round(float(H['V'][:, 2].max()), 3))

C = {'skin': 0x8f9a98, 'flesh': 0xb8b8a8, 'steel': 0x5a5c58, 'dark': 0x2c2e2c, 'gold': 0x7a6a3a, 'cloth': 0xb0aa98,
     'cape': 0x8e8a7c, 'leather': 0x3a2e24, 'kelp': 0x2e3420, 'barn': 0xb8b0a0, 'shell': 0xc8b49a, 'coral': 0xc8bcae,
     'wood': 0x3a2c20, 'nail': 0x15120f, 'teeth': 0x8a7a5a, 'gaunt': 0x3e403c}
M = {k: G.mat(k, lin(v), .9) for k, v in C.items()}
for k in ('steel', 'dark', 'gold', 'gaunt'):
    M[k].node_tree.nodes['Principled BSDF'].inputs['Metallic'].default_value = .85
    M[k].node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = .45
EMB = bpy.data.materials.new('glow')   # 面頬の奥・光の粒（ゲームでは光る素材に差し替える）
EMB.use_nodes = True
_b = EMB.node_tree.nodes['Principled BSDF']
_b.inputs['Base Color'].default_value = (.5, .85, 1, 1)
_b.inputs['Emission Color'].default_value = (.45, .8, 1, 1)
_b.inputs['Emission Strength'].default_value = 8

# ---------- 骨組み：主人公と同じ骨（同じ動きの仕組みを使い回せる）----------
B, ROLLS = skin.bones(J)
arm = human.armature('paladin_rig', B, ROLLS)
wsrc = skin.weight_source(H, arm)
wsrc.hide_render = True
log('骨', len(B))

E = {s: J[f'{s}-eye'] for s in ('l', 'r')}
eye = (E['l'] + E['r']) / 2
neckz = J['neck'].z
waist = J['spine-3'].z
chestz = J['spine-1'].z
yc = J['spine-1'].y
shz = J['l-shoulder'].z
hipz = J['l-upper-leg'].z
rnd = random.Random(7)
PARTS = []        # (物, 重みの付け方)
EDGES = {}


def part(o, how, mat=None):
    if mat is not None:
        G.setmat(o, M[mat] if isinstance(mat, str) else mat)
    PARTS.append((o, how))
    return o


def region_tree(rules, extra=()):
    o = human.make(H, '_rt', {'body'}, G.region(S, rules), uv=False)
    ts = A.trees_of([o] + list(extra))
    bpy.data.objects.remove(o)
    return ts


def lathe(a, b, ref=None):
    """a→b の軸のまわりに光線を撃つ。v は角度（0 が ref の向き。ref を省くと前）"""
    ax = (b - a).normalized()
    u, v = A.frame(ax)
    if ref is not None:
        u = (ref - ax * ref.dot(ax)).normalized()
        v = ax.cross(u).normalized()
    return lambda t, ang: (a.lerp(b, t), u * math.cos(ang) + v * math.sin(ang)), u, v


def sph(c, pole, ref):
    """c を中心に、pole を極とする球の格子（θ：極からの角、φ：ref から回る角）"""
    pole = pole.normalized()
    u = (ref - pole * ref.dot(pole)).normalized()
    v = pole.cross(u)
    return lambda th, ph: (c, pole * math.cos(th) + (u * math.cos(ph) + v * math.sin(ph)) * math.sin(th))


lin_ = lambda a, b, n: [a + (b - a) * i / (n - 1) for i in range(n)]
CIRC = lambda n: [math.tau * j / n for j in range(n)]

# ================= 胴：胸当てと背当て =================
torso_t = region_tree({'pelvis': (0, 1), 'spine': (0, 1), 'chest': (0, 1), 'clav.*': (0, .55)})
armpit = shz - .15
yt = lambda z: J['spine-3'].y + (yc - J['spine-3'].y) * up((z - waist) / (chestz - waist))
Zc = lin_(waist - .05, neckz - .02, 34)


def ray_torso(z, ang):
    return Vector((0, yt(z), z)), Vector((math.sin(ang), -math.cos(ang), 0))


def cuirass_extra(z, ang):
    fr = max(0, math.cos(ang))
    # 胸の高い所がわずかに前へ張り出す（腰は締まって見えるように控えめ）。真ん中に縦の稜線（鎬）
    pe = .026 * fr ** 1.5 * math.exp(-((z - (chestz - .02)) / .14) ** 2)
    keel = .024 * math.exp(-(math.sin(ang) / .12) ** 2) * fr * sstep(waist - .05, chestz, z)
    # 下腹から胸へ扇に開く溝（打ち出しの筋）：鋭い鎧の印象をつくる
    sa = math.sin(ang)
    flutes = sum(math.exp(-((sa - c * (1.2 - .5 * up((z - waist) / (chestz - waist)))) / .03) ** 2) for c in (-.42, -.24, .24, .42))
    fl = .007 * flutes * fr * sstep(waist - .05, waist + .05, z) * sstep(chestz + .05, chestz - .08, z)
    bk = .012 * max(0, -math.cos(ang)) * math.exp(-((z - chestz) / .2) ** 2)
    side = .012 * abs(sa) * math.exp(-((z - chestz) / .15) ** 2)      # 胸の幅を広く
    return pe + keel + bk + fl + side


AC = CIRC(112)


BREACH = (rad(30), chestz - .2)       # 胸当ての左下の破れ目（中から膨れた肉が溢れる）


def in_breach(z, ang, k=1.0):
    a = ((ang - BREACH[0]) + math.pi) % math.tau - math.pi
    return (a / .3) ** 2 + ((z - BREACH[1]) / .1) ** 2 < k * (1 + .45 * noise.noise(Vector((ang * 3, z * 9, 4))))


def cuir_keep(i, j):
    z, ang = Zc[i], AC[j]
    if in_breach((Zc[i] + Zc[i + 1]) / 2, (AC[j] + AC[(j + 1) % len(AC)]) / 2):
        return False
    if z > armpit:   # 脇の下より上は、胸と背の板だけ（腕の付け根を開ける）
        w = .62 - .22 * up((z - armpit) / (neckz - armpit))
        return abs(math.sin(ang)) < w + .02
    return True


def hull_rows(R, U, V, rayf):
    """胸当ては一枚の打ち出し板：輪切りの断面ごとに凸包（外側をゴムで包んだ形）を取り、胸筋の谷間や脇のくぼみを埋める"""
    import numpy as np
    R = R.copy()
    for i, u in enumerate(U):
        P2 = []
        for j, v in enumerate(V):
            c, d = rayf(u, v)
            P2.append((d.x * R[i, j], d.y * R[i, j]))
        P2 = np.array(P2)
        # 凸包（Andrew の方法）
        pts = sorted(map(tuple, P2))
        cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
        lo, hi = [], []
        for q in pts:
            while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
                lo.pop()
            lo.append(q)
        for q in reversed(pts):
            while len(hi) >= 2 and cr(hi[-2], hi[-1], q) <= 0:
                hi.pop()
            hi.append(q)
        hull = lo[:-1] + hi[:-1]
        for j, v in enumerate(V):
            c, d = rayf(u, v)
            best = R[i, j]
            for k in range(len(hull)):
                a, b = np.array(hull[k]), np.array(hull[(k + 1) % len(hull)])
                e = b - a
                den = d.x * (-e[1]) - d.y * (-e[0])
                if abs(den) < 1e-9:
                    continue
                t = (a[0] * (-e[1]) - a[1] * (-e[0])) / den
                sp = (d.x * a[1] - d.y * a[0]) / den
                if t > 0 and -1e-6 <= sp <= 1 + 1e-6:
                    best = max(best, t)
            R[i, j] = best
    return R


CR0 = A.radii(torso_t, ray_torso, Zc, AC, True, None, 6, 2, .9)
cuir, CP, CR = A.shell('cuirass', torso_t, ray_torso, Zc, AC, .03, wrap=True, extra=cuirass_extra, keep=cuir_keep, R=hull_rows(CR0, Zc, AC, ray_torso))
EDGES['cuirass'] = A.rims_of('cuir_rim', cuir, .008)
A.thicken(cuir, .008)
part(cuir, 'torso', 'steel')
part(EDGES['cuirass'], 'torso', 'steel')
# 破れ目から溢れる肉：瘤の寄り集まり
c_br, d_br = ray_torso(BREACH[1], BREACH[0])
r_br = A.cast(torso_t, c_br, d_br) or .15
flesh = []
rb_ = random.Random(3)
for k in range(9):
    a = BREACH[0] + rb_.uniform(-.22, .22)
    z = BREACH[1] + rb_.uniform(-.07, .07)
    c_, d_ = ray_torso(z, a)
    r = (A.cast(torso_t, c_, d_) or r_br) + rb_.uniform(.012, .04)
    flesh.append(A.blob('flesh', c_ + d_ * r, rb_.uniform(.035, .06), rb_.uniform(.03, .05), rb_.uniform(.03, .05), seg=(12, 8), wob=.3, seed=k))
BREACH_FLESH = G.join(flesh, 'breach')
part(BREACH_FLESH, 'chest', 'flesh')
log('胸当て')

# ================= 草摺（腰の重ね板）：三枚、下ほど外へ広がる =================
hip_t = region_tree({'pelvis': (0, 1), 'spine': (0, .3), 'thigh.*': (0, .35)})
fauld = []
for k in range(3):
    z1 = waist - .03 - k * .085
    z0 = z1 - .115
    Zf = lin_(z1, z0, 7)
    yf = J['pelvis'].y

    def rf(z, ang):
        return Vector((0, yf, z)), Vector((math.sin(ang) * 1.04, -math.cos(ang), 0)).normalized()
    o, _, _ = A.shell(f'fauld{k}', hip_t + A.trees_of([cuir]) if k == 0 else hip_t, rf, Zf, CIRC(96), .045 + .016 * k, wrap=True,
                      extra=lambda z, ang, z1=z1: .03 * (z1 - z) / .115 + .01 * max(0, math.cos(ang)), convex=10)
    rm = A.rims_of(f'fauld_rim{k}', o, .007)
    A.thicken(o, .007)
    fauld += [o, rm]
fauld = G.join(fauld, 'fauld')
part(fauld, 'hips', 'steel')
log('草摺')

# ================= 喉当て：首のまわりの三枚の輪 =================
neck_t = region_tree({'neck': (0, 1), 'chest': (.6, 1), 'head': (0, .3)})
gor = []
for k in range(3):
    a_, b_ = J['neck'] + Vector((0, .01, -.05)), J['head'] + Vector((0, .0, -.02))
    rf, _, _ = lathe(a_, b_)
    t0 = -.25 + k * .32
    o, _, _ = A.shell(f'gorget{k}', neck_t, rf, lin_(t0 + .38, t0, 6), CIRC(64), .02 + .008 * (2 - k), wrap=True,
                      extra=lambda t, ang, t0=t0: .014 * (t0 + .38 - t) / .38)
    rm = A.rims_of(f'gor_rim{k}', o, .006)
    A.thicken(o, .006)
    gor += [o, rm]
gor = G.join(gor, 'gorget')
part(gor, 'neck', 'steel')
log('喉当て')

# ================= 肩当て：大きな丸い板と、下へ三枚の重ね板。左は首の脇に立ち板（首を守る板）=================
dg = bpy.context.evaluated_depsgraph_get()
PAUL = {}
for s, sg in (('l', 1), ('r', -1)):
    L = 'L' if sg > 0 else 'R'
    sh_t = region_tree({f'clav.{L}': (0, 1), f'uarm.{L}': (0, .6), 'chest': (.4, 1)}, (cuir, gor))
    out = Vector((sg, 0, 0))
    big = 1.08 if sg > 0 else .98          # 左の肩当ては富士壺に覆われ、一回り大きい
    c = J[f'{s}-shoulder'] + Vector((sg * .015, .0, .03))
    pole = (out * .55 + Vector((0, 0, 1))).normalized()
    rf = sph(c, pole, Vector((0, -1, 0)))
    TH = [rad(x) for x in lin_(2, 112, 26)]
    PH = CIRC(72)

    def pk(i, j, rf=rf, out=out, TH=TH, PH=PH):
        th = (TH[i] + TH[i + 1]) / 2
        d = rf(th, (PH[j] + PH[(j + 1) % len(PH)]) / 2)[1]
        return d.dot(-out) < .3 and d.z > -.62

    o, _, _ = A.shell(f'paul{s}', sh_t, rf, TH, PH, .065 * big, wrap=True, keep=pk, convex=10, smooth=3,
                      extra=lambda th, ph: .035 * big * math.sin(min(th, rad(90))) + .02 * big * math.exp(-((th - rad(45)) / .5) ** 2)
                      + .03 * math.exp(-(math.sin(ph) / .09) ** 2) * sstep(rad(4), rad(35), th) * sstep(rad(100), rad(60), th)     # 前から後ろへ走る稜線
                      + .035 * max(0, -math.cos(ph)) * math.sin(th) * sstep(rad(30), rad(90), th))                                   # 背の側へ反り上がる
    rm = A.rims_of(f'paul_rim{s}', o, .01 * big)
    A.thicken(o, .009)
    ps = [o, rm]
    # 下の重ね板：上腕のまわり、外側だけ（脇の下は開ける）
    rf2, u2, v2 = lathe(J[f'{s}-shoulder'], J[f'{s}-elbow'])
    pts_t = A.trees_of([o])
    for k in range(3):
        t0 = .14 + k * .12
        Tk = lin_(t0, t0 + .16, 5)
        AK = CIRC(56)
        o2, _, _ = A.shell(f'paull{s}{k}', region_tree({f'uarm.{L}': (0, .8)}), rf2, Tk, AK, .065 * big + .014 * k, wrap=True,
                           keep=lambda i, j, AK=AK, rf2=rf2, Tk=Tk, out=out: rf2(Tk[i], AK[j])[1].dot(out) > -.35,
                           extra=lambda t, a, t0=t0: .02 * (t - t0) / .16)
        rm2 = A.rims_of(f'paull_rim{s}{k}', o2, .006)
        A.thicken(o2, .007)
        ps += [o2, rm2]
    if True:     # 首の脇の立ち板（首を守る。肩の輪郭を高く鋭く）
        P2 = []
        for r_ in range(2):
            row = []
            for j in range(16):
                a = rad(-70 + 140 * j / 15)
                d = Vector((-.35, -math.sin(a), 0)).normalized() * .0 + Vector((0, -math.sin(a), 0))
                base = c + Vector((-.06 * sg, 0, .0)) + Vector((0, -math.sin(a) * .12, .08 + .025 * math.cos(a)))
                row.append(base + Vector((.035 * r_ * sg, .02 * r_, .1 * r_ * (.5 + .5 * math.cos(a)))))
            P2.append(row)
        hp = A.grid_mesh('haute', P2)
        rm3 = A.rims_of('haute_rim', hp, .008)
        A.thicken(hp, .009)
        ps += [hp, rm3]
    PAUL[s] = G.join(ps, f'pauldron{s}')
    part(PAUL[s], ('pauldron', L), 'steel')
log('肩当て')

# ================= 腕：上腕筒・肘当て・前腕筒・籠手（左腕は膨れた肉が板を割る）=================
ARMS = {}
for s, sg in (('l', 1), ('r', -1)):
    L = 'L' if sg > 0 else 'R'
    out = Vector((sg, 0, 0))
    ps = []
    ua_t = region_tree({f'uarm.{L}': (0, 1), f'farm.{L}': (0, .15)})
    rf, _, _ = lathe(J[f'{s}-shoulder'], J[f'{s}-elbow'])
    AA = CIRC(48)
    burst = sg > 0
    o, _, _ = A.shell(f'rere{s}', ua_t, rf, lin_(.48, .9, 8), AA, .026, wrap=True,
                      keep=(lambda i, j: abs(((AA[j] - rad(110)) + math.pi) % math.tau - math.pi) > rad(40)) if burst else None)
    ps += [o, A.rims_of(f'rere_rim{s}', o, .006)]
    A.thicken(o, .007)
    # 肘当て：肘の後ろの丸い板と、外側の扇
    el = J[f'{s}-elbow']
    rfe = sph(el, (Vector((0, 1, 0)) * .7 + out * .7), Vector((0, 0, 1)))
    o, _, _ = A.shell(f'couter{s}', region_tree({f'uarm.{L}': (.7, 1), f'farm.{L}': (0, .3)}), rfe, [rad(x) for x in lin_(2, 72, 10)], CIRC(36), .036,
                      wrap=True, extra=lambda th, ph: .015 * math.cos(th))
    ps += [o, A.rims_of(f'couter_rim{s}', o, .007)]
    A.thicken(o, .008)
    pdir = (Vector((0, 1, 0)) * .75 + out * .5 + Vector((0, 0, -.2))).normalized()
    ps.append(G.tube(f'cspike{s}', [el + pdir * (.06 + .14 * t) for t in (0, .35, .7, 1)], [.026, .018, .008, .0015], seg=8))
    # 前腕筒（左は外側が裂けて、膨れた肉が溢れる）
    fa_t = region_tree({f'farm.{L}': (0, 1), f'hand.{L}': (0, .2)})
    rf, _, _ = lathe(J[f'{s}-elbow'], J[f'{s}-hand'])
    o, _, _ = A.shell(f'vamb{s}', fa_t, rf, lin_(.1, .9, 10), AA, .02 if not burst else .045, wrap=True,
                      extra=lambda t, a: .016 * t ** 3,
                      keep=(lambda i, j: abs(((AA[j] - rad(100) - .25 * i) + math.pi) % math.tau - math.pi) > rad(70 + 10 * math.sin(i * 1.7)) and not (i > 4 and abs(((AA[j] - rad(250)) + math.pi) % math.tau - math.pi) < rad(28 + 6 * i))) if burst else None)
    ps += [o, A.rims_of(f'vamb_rim{s}', o, .006)]
    A.thicken(o, .007)
    if not burst:   # 右手の籠手：手首から鐘の形に開く袖口
        wr, kn = J[f'{s}-hand'], J[f'{s}-finger-3-1']
        rf, _, _ = lathe(wr, kn)
        o, _, _ = A.shell(f'cuff{s}', region_tree({f'hand.{L}': (0, .5), f'farm.{L}': (.7, 1)}), rf, lin_(-.55, .25, 7), CIRC(40), .014, wrap=True,
                          extra=lambda t, a: .03 * sstep(.1, -.55, t))
        ps += [o, A.rims_of(f'cuff_rim{s}', o, .006)]
        A.thicken(o, .006)
    ARMS[s] = G.join([p_ for p_ in ps if p_], f'arm{s}')
    part(ARMS[s], ('arm', L), 'steel')
log('腕')

# ================= 脚：腿当て・膝当て・脛当て・鉄靴 =================
LEGS = {}
for s, sg in (('l', 1), ('r', -1)):
    L = 'L' if sg > 0 else 'R'
    out = Vector((sg, 0, 0))
    ps = []
    th_t = region_tree({f'thigh.{L}': (0, 1)})
    rf, _, _ = lathe(J[f'{s}-upper-leg'], J[f'{s}-knee'])
    AA = CIRC(56)
    o, _, _ = A.shell(f'cuisse{s}', th_t, rf, lin_(.2, .9, 12), AA, .032, wrap=True,
                      extra=lambda t, a: .014 * max(0, math.cos(a)) ** 6 * math.sin(math.pi * min(1, t * 1.2)),     # 正面の稜線
                      keep=lambda i, j, AA=AA, rf=rf: rf(.5, AA[j])[1].dot(Vector((0, 1, 0))) < .45)
    ps += [o, A.rims_of(f'cuisse_rim{s}', o, .007)]
    A.thicken(o, .008)
    kn = J[f'{s}-knee']
    rfk = sph(kn + Vector((0, .01, 0)), Vector((0, -1, 0)), Vector((0, 0, 1)))
    o, _, _ = A.shell(f'poleyn{s}', region_tree({f'thigh.{L}': (.75, 1), f'shin.{L}': (0, .25)}), rfk, [rad(x) for x in lin_(2, 78, 10)], CIRC(40), .062,
                      wrap=True, extra=lambda th, ph: .02 * math.cos(th) + .02 * max(0, math.cos(ph - (math.pi / 2 if sg > 0 else -math.pi / 2))) * math.sin(th))
    ps += [o, A.rims_of(f'poleyn_rim{s}', o, .008)]
    A.thicken(o, .009)
    kd_ = Vector((sg * .15, -1, .25)).normalized()
    ps.append(G.tube(f'kspike{s}', [kn + kd_ * (.08 + .1 * t) for t in (0, .4, 1)], [.022, .012, .0015], seg=8))
    sh_t = region_tree({f'shin.{L}': (0, 1), f'foot.{L}': (0, .15)})
    rf, _, _ = lathe(J[f'{s}-knee'], J[f'{s}-ankle'])
    o, _, _ = A.shell(f'greave{s}', sh_t, rf, lin_(.12, .97, 14), AA, .03, wrap=True,
                      extra=lambda t, a: .03 * sstep(.7, 1, t) + .016 * max(0, math.cos(a)) ** 5 * (1.1 - t) + .008 * math.sin(math.pi * t))
    ps += [o, A.rims_of(f'greave_rim{s}', o, .007)]
    A.thicken(o, .008)
    ft_t = region_tree({f'foot.{L}': (0, 1), f'shin.{L}': (.9, 1)})
    toe = J[f'{s}-foot-2'] * .5 + J[f'{s}-toe-3-3'] * .5 if f'{s}-toe-3-3' in J else J[f'{s}-foot-2']
    a_ = J[f'{s}-ankle'] + Vector((0, .02, -.02))
    rf, u_, v_ = lathe(a_, toe, ref=Vector((0, 0, 1)))
    for k in range(4):
        t0 = -.05 + k * .26
        Tk = lin_(t0, t0 + .3 if k < 3 else 1.3, 5 if k < 3 else 8)
        AK = CIRC(40)
        o, _, _ = A.shell(f'sab{s}{k}', ft_t, rf, Tk, AK, .034 + .006 * k, wrap=True,
                          keep=lambda i, j, AK=AK, rf=rf, Tk=Tk: rf(Tk[i], AK[j])[1].z > -.25,
                          extra=lambda t, a: -.05 * sstep(.9, 1.3, t) ** .7)
        ps += [o, A.rims_of(f'sab_rim{s}{k}', o, .005)]
        A.thicken(o, .006)
    LEGS[s] = G.join([p_ for p_ in ps if p_], f'leg{s}')
    part(LEGS[s], ('leg', L), 'steel')
log('脚')

# ================= 兜：鼻先の尖った面頬、細い覗き穴、頭頂の鎬。左の面頬は後半に割れて落ちる =================
hv = [Vector(H['V'][i]) for i in range(len(H['V']))]
headv = [p for p in (Vector(v) for v in H['V']) if p.z > neckz + .05 and abs(p.x) < .14 and abs(p.y - J['head'].y) < .16]
hz0, hz1 = min(p.z for p in headv), max(p.z for p in headv)
hy0, hy1 = min(p.y for p in headv), max(p.y for p in headv)
hc = Vector((0, (hy0 + hy1) / 2 + .005, hz1 - .1))
head_t = region_tree({'head': (0, 1), 'neck': (.3, 1)})
rfh = sph(hc, Vector((0, 0, 1)), Vector((0, -1, 0)))
d_eye = (eye - hc).normalized()
TH_E = math.acos(max(-1, min(1, d_eye.z)))
THH = [rad(x) for x in lin_(1.5, 146, 50)]
PHH = CIRC(96)


def th_max(ph):
    f = max(0, math.cos(ph))
    return rad(112 + 22 * f ** 1.5)


def helm_extra(th, ph):
    fr = max(0, math.cos(ph))
    snout = .034 * math.exp(-(math.sin(ph) / .42) ** 2) * fr * sstep(TH_E + rad(4), TH_E + rad(34), th)
    brow = .011 * fr * math.exp(-((th - (TH_E - rad(6))) / rad(5)) ** 2)        # 覗き穴の上のひさし
    comb = .013 * math.exp(-(math.sin(ph) / .08) ** 2) * sstep(rad(100), rad(20), th)  # 頭頂の鎬（前から後ろへ）
    return snout + brow + comb + .005 * math.sin(th)


SLIT = rad(2.3)


def in_slit(th, ph):
    return abs(th - TH_E) < SLIT and math.cos(ph) > .48


def shard(th, ph):    # 後半に割れて落ちる左の面頬
    a = (ph + math.pi) % math.tau - math.pi
    return rad(4) < a < rad(100) and th > TH_E - rad(18)


def hk(i, j, want_shard):
    th, ph = (THH[i] + THH[i + 1]) / 2, (PHH[j] + PHH[(j + 1) % len(PHH)]) / 2
    if th > th_max(ph) or in_slit(th, ph):
        return False
    return shard(th, ph) == want_shard


HR = A.radii(head_t, rfh, THH, PHH, wrap=True, convex=12, smooth=4)
HOFF = .02       # 頭の面から兜の面まで（頭に沿う、詰めたフルフェイス）
helm, HP, _ = A.shell('helm', head_t, rfh, THH, PHH, HOFF, wrap=True, extra=helm_extra, keep=lambda i, j: hk(i, j, False), R=HR)
shard_o, _, _ = A.shell('helm_shard', head_t, rfh, THH, PHH, HOFF, wrap=True, extra=helm_extra, keep=lambda i, j: hk(i, j, True), R=HR)
EDGES['helm'] = A.rims_of('helm_rim', helm, .006)
rim_sh = A.rims_of('shard_rim', shard_o, .006)
A.thicken(helm, .006)
A.thicken(shard_o, .006)
# 覗き穴の奥で光る帯
gi = [i for i, th in enumerate(THH) if abs(th - TH_E) < SLIT * 2.2]
gj = [j for j, ph in enumerate(PHH) if math.cos(ph) > .4]
GP = [[rfh(THH[i], PHH[j])[0] + rfh(THH[i], PHH[j])[1] * (HR[i, j] + HOFF - .012 + helm_extra(THH[i], PHH[j]) * .7) for j in sorted(gj, key=lambda j: (PHH[j] + math.pi) % math.tau)] for i in gi]
slit_glow = A.grid_mesh('slit_glow', GP)
part(helm, 'head', 'steel')
part(EDGES['helm'], 'head', 'steel')
part(G.join([shard_o, rim_sh], 'helm_shard'), 'helm_break', 'steel')
part(slit_glow, 'head', EMB)
log('兜', 'eye angle', round(math.degrees(TH_E), 1), 'z', round(min(v.co.z for v in helm.data.vertices), 3), round(max(v.co.z for v in helm.data.vertices), 3),
    'head', round(hz0, 3), round(hz1, 3))

# ---- 羽根飾り：兜の両脇から後ろへ反る金属の羽根。左は根元で折れ、右だけ高く残る ----


def feather(name, root, d, L, W, side, bend=.35, cut=1.0, seed=0):
    rnd_ = random.Random(seed)
    n = 16
    pts = []
    for k in range(n + 1):
        t = k / n * cut
        q = root + d * L * t + Vector((0, 1, 0)) * bend * L * t * t + Vector((0, 0, -1)) * .15 * L * t ** 3
        pts.append((q, t))
    P2 = []
    for k, (q, t) in enumerate(pts):
        tg = (pts[min(k + 1, n)][0] - pts[max(k - 1, 0)][0]).normalized()
        sd = tg.cross(side).normalized()
        w = W * math.sin(math.pi * min(1, t ** .55)) * (1 - .25 * t) + .004
        if cut < 1 and k == n:      # 折れ口：ぎざぎざ
            w *= .8
        jag = rnd_.uniform(-.25, .25) * W if (cut < 1 and k >= n - 1) else 0
        P2.append([q - sd * w * .35, q + tg * 0 + sd * w * .65 + tg * jag])
    rows = [[P2[k][0] for k in range(n + 1)], [P2[k][1] for k in range(n + 1)]]
    o = A.grid_mesh(name, rows)
    spine = A.rim(name + '_rib', [q for q, _ in pts], .0045)
    A.thicken(o, .005)
    return G.join([o, spine], name)


wings = []
for sg in (1, -1):
    side = Vector((sg, 0, 0))
    root = hc + Vector((sg * .095, .04, .05))
    for k in range(5):
        d = Vector((sg * (.48 + .07 * k), .22 + .16 * k, 1 - .13 * k)).normalized()
        Lk = (.62, .7, .62, .5, .38)[k] * 1.1
        cut = 1.0 if sg < 0 else (.22, .35, .12, .28, .5)[k]
        wings.append(feather(f'wing{sg}{k}', root + Vector((0, .02 * k, -.02 * k)), d, Lk, .105 - .01 * k, side, cut=cut, seed=k + 3 * sg))
wing = G.join(wings, 'wings')
part(wing, 'head', 'gold')
log('羽根飾り')
# ================= 体：見えるのは右の籠手の指・膨れた左腕・（後半に）溺れた顔 =================
body = human.make(H, 'body', {'body'})
G.delete_faces(body, lambda c: not (lambda k: k[0].startswith(('hand', 'head')) or (k[0] == 'farm.L') or (k[0] == 'uarm.L' and k[1] > .45)
                                    or (k[0] == 'neck' and k[1] > .5))(G.classify(S, c)))
body.data.update()
bv = body.data.vertices


def bloat(p):
    """水を吸って膨れた左腕：手首から肘へ太く、ところどころ瘤のように盛り上がる"""
    k, t = G.classify(S, p)
    if k == 'farm.L':
        base = .04 + .028 * math.sin(math.pi * t)
    elif k == 'uarm.L':
        base = .022 * sstep(.45, .8, t)
    elif k.startswith('hand') and p.x > 0:
        base = .014
    else:
        return 0
    lump = noise.noise(p * 16 + Vector((3, 1, 7)))
    return base * (1 + .55 * max(0, lump)) + .006 * max(0, noise.noise(p * 22))


G.inflate_fn(body, bloat)
G.smooth(body, 2, .4)
face_n = [v for v in bv if v.co.z > neckz + .02]
# 顔：膨れてたるんだ頬、落ちくぼんだ眼窩
for v in bv:
    p = v.co
    if p.z > neckz + .03 and p.y < J['head'].y:
        sw = .006 * max(0, noise.noise(p * 40)) + .004
        v.co = p + v.normal * sw
for s_ in ('l', 'r'):
    for v in bv:
        d = ((v.co.x - E[s_].x) / .022) ** 2 + ((v.co.z - E[s_].z) / .016) ** 2
        if d < 1 and v.co.y < E[s_].y + .02:
            v.co.y += .011 * (1 - d)
body.data.update()
G.setmat(body, M['flesh'])
# 右手は籠手（鉄の指）：手だけ鉄の素材に分け、少しふくらませる
gnt = human.make(H, 'gauntlet', {'body'}, lambda c: (lambda k: k[0] == 'hand.R')(G.classify(S, c)))
G.inflate(gnt, .006)
G.delete_faces(body, lambda c: (lambda k: k[0] == 'hand.R')(G.classify(S, c)))
part(body, 'body')
part(gnt, 'body', 'gaunt')
# 左手の長い黒い爪
nails = []
for f in range(1, 6):
    a3, a4 = J[f'l-finger-{f}-3'], J[f'l-finger-{f}-4']
    d = (a4 - a3).normalized()
    nrm = (J['l-finger-3-1'] - J['l-hand']).cross(J['l-finger-2-1'] - J['l-finger-5-1']).normalized()
    base = a4 + d * .006
    Ln = .075 if f > 1 else .05
    nails.append(G.tube(f'nail{f}', [base + d * Ln * t - nrm * .025 * t * t for t in (i / 5 for i in range(6))],
                        [.0095 * (1 - t) + .0008 for t in (i / 5 for i in range(6))], seg=6))
part(G.join(nails, 'nails'), 'body', 'nail')
# 光の粒：膨れた肉の、鎧の外に見えている所に並ぶ（深海の生き物の発光器のように）
dg = bpy.context.evaluated_depsgraph_get()
armor_t = A.trees_of([ARMS['l'], PAUL['l']])
pts = A.sample_surface(body, 60, lambda c, n: (lambda k: k[0] in ('farm.L', 'uarm.L') or (k[0] == 'hand.L'))(G.classify(S, c)), seed=4, min_d=.018)
dots = []
for p, n in pts:
    hid = any(t.ray_cast(p + n * .002, n, .1)[0] is not None for t in armor_t)
    if hid:
        continue
    dots.append(A.blob('dot', p + n * .002, .0055, .0055, .0055, seg=(8, 5)))
if dots:
    part(G.join(dots, 'photophores'), 'body', EMB)
log('体', '光の粒', len(dots))

# ================= 帯と、腰に吊るした消えた灯（主の灯）=================
belt_pts = []
for j in range(65):
    ang = math.tau * j / 64
    c_, d_ = Vector((0, yt(waist), waist - .035)), Vector((math.sin(ang), -math.cos(ang), 0))
    r = A.cast(A.trees_of([cuir, fauld]), c_, d_)
    belt_pts.append(c_ + d_ * ((r or .2) + .012))
belt = A.grid_mesh('belt', [[q + Vector((0, 0, .032)) for q in belt_pts[:-1]], [q + Vector((0, 0, -.032)) for q in belt_pts[:-1]]], wrap=True)
A.thicken(belt, .008)
buckle = G.box('buckle', belt_pts[0] + Vector((0, -.015, 0)), Vector((1, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, 1)), .04, .008, .036)
part(belt, 'hips', 'leather')
part(buckle, 'hips', 'gold')
lp0 = belt_pts[49] + Vector((0, 0, -.02))      # 右の腰（真横より少し前）
# 消えた灯：Poly Haven の真鍮の吊り灯（brass_diya_lantern、CC0）。鎖ごと帯から吊るす。炎は外す（消えている）
import fetch_gear
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=fetch_gear.fetch(['brass_diya_lantern'])['brass_diya_lantern'])
imp = [o for o in bpy.data.objects if o not in before]
lam_b, lam_g = [], []
for o in imp:
    if o.type != 'MESH':
        continue
    me = o.data.copy()
    me.transform(o.matrix_world)
    # 素材ごとに分ける：真鍮（本体・鎖）／硝子。炎は捨てる
    bm = bmesh.new()
    bm.from_mesh(me)
    names = [m.name if m else '' for m in me.materials]
    for kind, dst in (('glass', lam_g), ('brass', lam_b)):
        b2 = bm.copy()
        bmesh.ops.delete(b2, geom=[f for f in b2.faces if not ((kind in names[f.material_index]) if kind == 'glass' else
                                                              ('glass' not in names[f.material_index] and 'flame' not in names[f.material_index]))], context='FACES')
        if b2.faces:
            m2 = bpy.data.meshes.new(o.name + kind)
            b2.to_mesh(m2)
            dst.append(A.link(o.name + kind, m2))
        b2.free()
    bm.free()
    bpy.data.meshes.remove(me)
for o in imp:
    bpy.data.objects.remove(o)
lam_b, lam_g = G.join(lam_b, 'lamp'), G.join(lam_g, 'lamp_glass')
for o, r in ((lam_b, .1), (lam_g, .4)):      # 写真から起こした形は細かすぎる：ゲームに要る分まで減らす
    o.data.materials.clear()
    G.decimate(o, r)
zs = [v.co.z for v in lam_b.data.vertices]
LH = .34
scl = LH / (max(zs) - min(zs))
top = Vector((sum(v.co.x for v in lam_b.data.vertices) / len(zs), sum(v.co.y for v in lam_b.data.vertices) / len(zs), max(zs)))
# 草摺は帯の下で外へ広がる：まっすぐ吊るすと板に埋もれるので、灯の胴が草摺の外面に触れるまで外へ傾ける
dl = Vector((lp0.x, lp0.y - yt(waist), 0)).normalized()
zb = lp0.z - LH * .72                     # 灯の胴の高さ
rb_ = A.cast(A.trees_of([fauld, LEGS['l'], LEGS['r']]), Vector((0, yt(waist), zb)), dl) or .25
rl_ = (Vector((lp0.x, lp0.y - yt(waist), 0))).length
tilt = math.atan2(max(0, rb_ + .07 - rl_), LH * .72)
Rl = Matrix.Rotation(-tilt, 4, Vector((0, 0, 1)).cross(dl))    # 下向きを外（dl）へ倒す
for o in (lam_b, lam_g):
    o.data.transform(Matrix.Translation(lp0) @ Rl @ Matrix.Scale(scl, 4) @ Matrix.Translation(-top))
part(lam_b, 'hips', 'gold')
part(lam_g, 'hips', 'dark')
log('帯と灯')

if os.environ.get('CKPT') == 'cloth':     # 試し用：布の前で止めて保存
    import pickle
    bpy.ops.wm.save_as_mainfile(filepath=os.environ['CKPT_FILE'])
    pickle.dump({'J': {k: tuple(v) for k, v in J.items()}, 'waist': waist}, open(os.environ['CKPT_FILE'] + '.pkl', 'wb'))
    sys.exit(0)
# ================= 陣羽織：前と後ろに一枚ずつ、腰から脛まで（濡れて重い麻。裾は溶けて裂ける）=================
# 布の物理で垂らす（cloth.py）：上の二段を帯の下へ横に寄せて留め、重さで落とすと、余った布が縦の襞になる。
# 当たる相手は鎧そのものではなく、鎧の外側をなめらかに包む見えない面（脚の間や板の継ぎ目へ潜り込まないように）
import cloth as CL
low_t = A.trees_of([fauld, LEGS['l'], LEGS['r'], cuir])
kz = J['l-knee'].z
CLOTH_BEND = 12.0


def tabard(name, front, seed, GA=.66):
    d = Vector((0, 1, 0)) if front else Vector((0, -1, 0))      # 体へ向かう向き
    nI, nJ = 56, 25
    z0, z1 = waist - .045, kz - .42
    H = z0 - z1

    def front_y(x, z):
        q0 = Vector((x, J['pelvis'].y - d.y * .6, z))
        h = [t.ray_cast(q0, d, 1.2) for t in low_t]
        h = [hh for hh in h if hh[0] is not None]
        return min(h, key=lambda hh: hh[3])[0].y - d.y * .025 if h else J['pelvis'].y - d.y * .2
    # 広げた形：台形（上 ±.20、裾 ±.27）を体の前へまっすぐ下ろす（上の段より体へ近づかない）
    init = []
    for i in range(nI):
        t = i / (nI - 1)
        z = z0 - H * t
        hw = .20 + .07 * t
        init.append([Vector((s_ * hw, front_y(s_ * hw, z), z)) for s_ in (j / (nJ - 1) * 2 - 1 for j in range(nJ))])
    for i in range(1, nI):
        for j in range(nJ):
            y0 = init[i - 1][j].y
            init[i][j].y = min(init[i][j].y, y0) if front else max(init[i][j].y, y0)
    goal = [[Vector((q.x * GA, front_y(q.x * GA, q.z), q.z)) for q in row] for row in init[:2]]
    rt = random.Random(seed)
    hem = [nI - 1 - int(6 * max(0, noise.noise(Vector((j * .45, seed, 0))) + .25)) - (rt.random() < .25) * rt.randint(2, 8) for j in range(nJ)]
    keep = A.tatter_keep(range(nI), range(nJ), hem, [(rt.randint(2, nJ - 3), rt.randint(nI // 2, nI - 6)) for _ in range(3)],
                         [(rt.randint(nI // 2, nI - 10), rt.randint(3, nJ - 4), 1.2)])
    o, pin = CL.sheet(name, init, keep, goal, inward=d, seed=seed + 1)
    # 見えない当たり面：前（後ろ）の平面から体へ光を当てる
    X_, Z_ = lin_(-.42, .42, 43), lin_(waist + .03, .02, 60)
    px = CL.proxy(name + '_px', low_t, [(Vector((x, J['pelvis'].y - d.y * .7, z)), d) for z in Z_ for x in X_], len(Z_), len(X_),
                  open_=(3, 7), miss=.7)
    CL.drape(o, pin, [px], frames=60, gravity=(0, 1.8 * d.y, -9.81), mass=.6, stiff=15, bend=CLOTH_BEND, quality=8, coll_dist=.008, thick=.012)
    bpy.data.objects.remove(px)
    A.relax_boundary(o, 3, .5, .004, seed)
    return o


tab = G.join([tabard('tab_f', True, 3), tabard('tab_b', False, 9)], 'tabard')
EDGES['tabard'] = A.boundary_chains(tab)
G.solidify(tab, .004)
part(tab, 'tabard', 'cloth')
log('陣羽織')

# ================= 外套：肩当ての背から脛まで。水を吸って重く垂れ、裾は帯のように裂ける =================
# これも布の物理：上の二段を背骨の方へ寄せて留める（肩の後ろで留め金に絞られた形）。当たり面は円筒状に外から内へ測る
cape_t = A.trees_of([cuir, PAUL['l'], PAUL['r'], fauld, LEGS['l'], LEGS['r'], tab])
gor_t = A.trees_of([gor])[0]
PHc = [rad(x) for x in lin_(96, 264, 48)]
NZ = 56
rd_ = lambda ph: Vector((math.sin(ph), -math.cos(ph), 0))
cc_ = lambda z: Vector((0, yt(min(z, chestz)), z))
# 上の縁は弧：背の真ん中は首の付け根の高さ、両端は肩当ての下へ（肩当ての上を越えて掛かる）
ztop = lambda ph: shz + .07 - .12 * (abs(ph - math.pi) / rad(84)) ** 1.6
R_ = None
rows = []
for i in range(NZ):
    t = i / (NZ - 1)
    RR, zs = [], []
    for j, ph in enumerate(PHc):
        z = ztop(ph) + (.1 - ztop(ph)) * t
        r = A.cast(cape_t if z < shz - .12 else cape_t[:1] + cape_t[1:3] + [gor_t], cc_(z), rd_(ph), 1.0) or .2
        r += .03
        if R_ is not None:     # 上の段より体へ近づかない（まっすぐ垂れた形から始める）
            r = max(r, R_[j] - .004)
        RR.append(r)
        zs.append(z)
    R_ = RR
    rows.append([cc_(zs[j]) + rd_(ph) * RR[j] for j, ph in enumerate(PHc)])
GC = .86
goal = []
for i in range(2):
    row = []
    for j, ph in enumerate(PHc):
        z = rows[i][j].z
        ph2 = math.pi + (ph - math.pi) * GC
        r = A.cast(cape_t[:3] + [gor_t], cc_(z), rd_(ph2), 1.0) or .2
        row.append(cc_(z) + rd_(ph2) * (r + .012))
    goal.append(row)
Zk = [r[len(r) // 2].z for r in rows]
rc = random.Random(5)
nI, nJ = len(Zk), len(PHc)
hemc = [nI - 1 - int(6 * max(0, noise.noise(Vector((j * .31, 0, 5))) + .3)) - (rc.random() < .2) * rc.randint(2, 6) for j in range(nJ)]
slits = [(rc.randint(1, nJ - 2), rc.randint(nI // 2, nI - 6)) for _ in range(8)]
holes = [(rc.randint(nI // 3, nI - 8), rc.randint(3, nJ - 4), rc.uniform(.8, 1.5)) for _ in range(4)]
cape, pin = CL.sheet('cape', rows, A.tatter_keep(Zk, PHc, hemc, slits, holes), goal, inward=(0, -1, 0), seed=7)
ZP, PP = lin_(shz + .14, .03, 66), [rad(x) for x in lin_(80, 280, 50)]
px = CL.proxy('cape_px', cape_t + [gor_t], [(cc_(z) + rd_(ph) * .8, -rd_(ph)) for z in ZP for ph in PP], len(ZP), len(PP), open_=(3, 9), miss=.62)
CL.drape(cape, pin, [px], frames=70, gravity=(0, -1.2, -9.81), mass=.8, stiff=15, bend=CLOTH_BEND * 1.3, quality=8, coll_dist=.008, thick=.012)
bpy.data.objects.remove(px)
A.relax_boundary(cape, 3, .5, .005, 3)
EDGES['cape'] = A.boundary_chains(cape)
G.solidify(cape, .005)
part(cape, 'cape', 'cape')
log('外套')
# ================= 長柄の大刃：背丈より長い。片刃で反り、峰に鉤。口金のあたりに富士壺 =================
def socket_world(bone):
    h, t, _, _ = B[bone]
    fwd = (t - h).normalized()
    upv = ROLLS[bone].normalized()
    x = upv.cross(fwd).normalized()
    upv = fwd.cross(x)
    return h, x, fwd, upv


gh, gx, gf, gu = socket_world('grip.R')


def gm(o, mat, _=None):
    G.setmat(o, M[mat])
    return o

L_UP, L_DN, LB = 1.0, 1.12, .92
gl = []
gl.append(gm(G.tube('haft', [Vector((0, 0, -L_DN + (L_UP + L_DN) * i / 30)) for i in range(31)],
                      [.022 + .002 * math.sin(i * 1.9) for i in range(31)], seg=8), 'wood'))
for zf, r_, h_ in ((L_UP - .06, .03, .15), (-L_DN + .05, .026, .1), (.32, .026, .03), (-.45, .026, .03)):
    gl.append(gm(G.tube('ferrule', [Vector((0, 0, zf - h_ / 2)), Vector((0, 0, zf + h_ / 2))], [r_, r_ * 1.05], seg=10), 'dark'))
for zz, hh in ((0, .26), (-.62, .22)):           # 握りの革巻き
    gl.append(gm(G.tube('wrap', [Vector((0, 0, zz - hh / 2 + hh * i / 8)) for i in range(9)], [.026 + .002 * (i % 2) for i in range(9)], seg=8), 'leather'))
for sy in (1, -1):                               # 柄へ伸びる鉄の帯（口金を留める）
    gl.append(gm(G.box('langet', Vector((0, sy * .023, L_UP - .32)), Vector((1, 0, 0)), Vector((0, sy, 0)), Vector((0, 0, 1)), .011, .003, .2), 'dark'))
gl.append(gm(G.tube('butt', [Vector((0, 0, -L_DN + .02 - .17 * t)) for t in (0, .5, 1)], [.022, .014, .002], seg=7), 'dark'))


def blade():
    bm = bmesh.new()
    rings = []
    n = 34
    for k in range(n + 1):
        t = k / n
        z = L_UP + .03 + LB * t
        xs = -.02 - .07 * t * t
        w = (.075 + .15 * math.sin(math.pi * t * .88) ** .7) * (1 - t ** 5)
        th = .016 * (1 - t) + .002
        xe = xs + w
        ring = [(xs, th), (xs + w * .45, th * .7), (xe, 0), (xs + w * .45, -th * .7), (xs, -th)]
        rings.append([bm.verts.new(Vector((x_, y_, z + (.05 * t ** 3 if i_ == 2 else 0)))) for i_, (x_, y_) in enumerate(ring)])
    for k in range(n):
        for i in range(5):
            bm.faces.new((rings[k][i], rings[k][(i + 1) % 5], rings[k + 1][(i + 1) % 5], rings[k + 1][i]))
    bm.faces.new(rings[0][::-1])
    me = bpy.data.meshes.new('blade')
    bm.to_mesh(me)
    bm.free()
    o = A.link('blade', me)
    # 刃こぼれ：刃の縁をところどころ欠く
    for v in o.data.vertices:
        if abs(v.co.y) < 1e-4:
            v.co.x -= .007 * max(0, noise.noise(Vector((0, 0, v.co.z * 11))) + .2)
    return o


bl = blade()
gl.append(gm(bl, 'steel'))
hz = L_UP + .03 + LB * .2
gl.append(gm(G.tube('hook', [Vector((-.02 - .19 * t, 0, hz + .02 + .16 * t * t)) for t in (i / 8 for i in range(9))],
                      [.022 * (1 - t) + .002 for t in (i / 8 for i in range(9))], seg=6), 'steel'))
glaive = G.join([o for o in gl], 'glaive')
Mw = Matrix(((gx.x, -gu.x, gf.x, gh.x), (gx.y, -gu.y, gf.y, gh.y), (gx.z, -gu.z, gf.z, gh.z), (0, 0, 0, 1)))   # 刃は手の甲の側（外）へ向く
glaive.data.transform(Mw)
PARTS.append((glaive, 'glaive'))
log('長柄の大刃')

# ================= 海のもの：富士壺・巻き貝・珊瑚・海藻 =================
import fetch_gear


def outward(c0):
    return lambda p, n: n.dot(p - c0) > .25 * (p - c0).length


def clustered(f, sc=7, th=-.05, seed=0):
    off = Vector((seed * 3.7, seed * 1.3, seed * 2.9))
    return lambda p, n: f(p, n) and noise.noise(p * sc + off) > th


barn = []


def barnacles(ob, n, ok, rmin, rmax, seed):
    rb = random.Random(seed)
    # 本物の群れ：大きいものが少しと、その間を埋める小さいものがたくさん。互いに押し合うほど詰まる
    for k, (p, nr) in enumerate(A.sample_surface(ob, n, ok, seed=seed, min_d=rmin * 1.25)):
        r = rmin + (rmax - rmin) * rb.random() ** 2.2
        barn.append(A.barnacle('barn', p - nr * .002, nr, r, r * rb.uniform(.7, 1.1), seed=seed * 100 + k))


lsh = J['l-shoulder']
barnacles(PAUL['l'], 40, clustered(lambda p, n: outward(lsh)(p, n) and n.z > -.35 and p.y > lsh.y - .05, 5, .3, 1), .01, .034, 1)
barnacles(PAUL['r'], 6, clustered(lambda p, n: outward(J['r-shoulder'])(p, n) and n.z > -.2, 6, .1, 2), .009, .018, 2)
barnacles(helm, 8, clustered(lambda p, n: outward(hc)(p, n) and p.x > .03 and n.z > -.2 and p.y > hc.y - .06, 7, .05, 3), .007, .015, 3)
barnacles(cuir, 10, clustered(lambda p, n: n.y > .3 and p.z > chestz - .2, 5, .3, 4), .01, .02, 4)
barnacles(cuir, 8, lambda p, n: n.dot(d_br) > .2 and (p - (c_br + d_br * r_br)).length < .16, .008, .016, 8)
for s_ in ('l', 'r'):
    barnacles(LEGS[s_], 3, clustered(lambda p, n, s_=s_: (p - J[f'{s_}-knee']).length < .16 and n.y < -.2, 9, -.1, 5), .008, .016, 5 + (s_ == 'r'))
barnacles(glaive, 8, lambda p, n: (p - (Mw @ Vector((0, 0, L_UP - .05)))).length < .2, .007, .014, 7)
bo = G.join(barn, 'barnacles')
part(bo, 'auto', 'barn')
log('富士壺', len(barn))

# 巻き貝（Poly Haven の lambis_shell）：左の肩当てと、羽根の折れた兜の左、背中に
gp = fetch_gear.fetch(['lambis_shell'])['lambis_shell']
before = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=gp)
imp = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
for o in imp:
    o.data = o.data.copy()
    o.data.transform(o.matrix_world)
    o.parent = None
    o.matrix_world = Matrix()
for o in [o for o in bpy.data.objects if o not in before and o.type != 'MESH']:
    bpy.data.objects.remove(o)
shell0 = G.join(imp, 'shell0') if len(imp) > 1 else imp[0]
G.decimate(shell0, min(1, 700 / max(1, len(shell0.data.polygons))))
bb = [Vector(v.co) for v in shell0.data.vertices]
cen = sum(bb, Vector()) / len(bb)
ext = Vector((max(v.x for v in bb) - min(v.x for v in bb), max(v.y for v in bb) - min(v.y for v in bb), max(v.z for v in bb) - min(v.z for v in bb)))
log('巻き貝の大きさ', tuple(round(c, 3) for c in ext))
long_ax = max(range(3), key=lambda i: ext[i])
low_ax = min(range(3), key=lambda i: ext[i])
shells = []


def put_shell(p, n, L, along, seed):
    o = shell0.copy()
    o.data = shell0.data.copy()
    bpy.context.scene.collection.objects.link(o)
    # 長い軸を along へ、薄い軸を n（面の向き）へ。殻の底を面に当てる
    ax = [Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))]
    a_long, a_low = ax[long_ax], ax[low_ax]
    a_third = a_long.cross(a_low)
    Msrc = Matrix((a_long, a_third, a_low)).transposed().to_4x4()
    nn = n.normalized()
    al = (along - nn * along.dot(nn)).normalized()
    Mdst = Matrix((al, nn.cross(al), nn)).transposed().to_4x4()
    sc = L / ext[long_ax]
    lo = min(v.co.dot(a_low) for v in shell0.data.vertices) - cen.dot(a_low)
    o.data.transform(Matrix.Translation(p - nn * (lo * sc + .006)) @ Mdst @ Matrix.Diagonal((sc, sc, sc, 1)) @ Msrc.inverted() @ Matrix.Translation(-cen))
    shells.append(o)


rs_ = random.Random(9)
for k, (p, n) in enumerate(A.sample_surface(PAUL['l'], 2, lambda p, n: outward(lsh)(p, n) and n.z > .2, seed=21, min_d=.12)):
    put_shell(p, n, rs_.uniform(.13, .17), Vector((0, .3, -1)) if k % 2 else Vector((.3, 1, .4)), k)

bpy.data.objects.remove(shell0)
sho = G.join(shells, 'shells')
part(sho, 'auto', 'shell')
log('巻き貝', len(shells))



# 海藻：面頬の下から髪のように垂れる房、肩当て・草摺・肘・膝の縁から
kt = A.trees_of([cuir, gor, fauld, PAUL['l'], PAUL['r'], LEGS['l'], LEGS['r'], ARMS['l'], ARMS['r'], tab, cape])
kel = []
rk = random.Random(17)
fr_rows = []
for j, ph in enumerate(PHH):
    if math.cos(ph) > .55:
        i = max(i for i, th in enumerate(THH) if th <= th_max(ph)) - 1
        fr_rows.append(HP[i][j])
for k in range(16):
    p = rk.choice(fr_rows)
    kel.append(A.kelp('kelp', p + Vector((0, .005, 0)), rk.uniform(.35, .75), rk.uniform(.016, .03), kt, seed=k, sway=.02))


def edge_roots(ob, n, zmax, seed):
    ch = [q for c in A.boundary_chains(ob) for q in c if q.z < zmax]
    r_ = random.Random(seed)
    return [r_.choice(ch) for _ in range(n)] if ch else []


for ob, n, zmax, L0, L1, w0 in ((PAUL['l'], 14, shz - .05, .2, .5, .05), (PAUL['r'], 7, shz - .05, .15, .38, .045), (fauld, 8, waist - .1, .2, .45, .05),
                                 (ARMS['l'], 6, 2, .12, .3, .04), (ARMS['r'], 4, 2, .1, .25, .035), (cape, 10, .6, .15, .35, .05), (gor, 2, neckz, .12, .22, .03)):
    for p in edge_roots(ob, n, zmax, n * 7 + int(L0 * 100)):
        kel.append(A.kelp('kelp', p, rk.uniform(L0, L1), rk.uniform(w0 * .6, w0), kt, seed=rk.randint(0, 999)))
for s_ in ('l', 'r'):
    for _ in range(3):
        p = J[f'{s_}-knee'] + Vector((rk.uniform(-.08, .08), -.1, rk.uniform(-.02, .06)))
        h = A.trees_of([LEGS[s_]])[0].ray_cast(p + Vector((0, -.5, 0)), Vector((0, 1, 0)), 1)
        if h[0] is not None:
            kel.append(A.kelp('kelp', h[0] + Vector((0, -.01, 0)), rk.uniform(.12, .25), .03, kt, seed=rk.randint(0, 999)))
ke = G.join(kel, 'kelp')
part(ke, 'auto', 'kelp')
log('海藻', len(kel))

# ================= 面を減らす（スマートフォンで軽く。板金の丸みは法線の絵が受け持つ）=================
RATIO = {'cuirass': .3, 'fauld': .25, 'gorget': .22, 'pauldronl': .32, 'pauldronr': .28, 'arml': .35, 'armr': .3, 'legl': .3, 'legr': .3,
         'helm': .3, 'helm_rim': .45, 'cuir_rim': .4, 'helm_shard': .5, 'body': .8, 'gauntlet': .45, 'shells': .7,
         'cape': .42, 'tabard': .42, 'photophores': .4, 'breach': .6, 'wings': .6}
# 素体は鎧の下でほとんど見えない（見えるのは膨れた左腕と首だけ）。付着物は数が多いので粗く
RATIO.update(body=.55, barnacles=.6, pauldronl=.28, fauld=.22)
for o, how in PARTS:
    r_ = RATIO.get(o.name)
    if r_:
        G.decimate(o, r_)
log('面を減らす')

# ================= 骨を足す：割れて落ちる面頬（後半）=================
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb_ = arm.data.edit_bones.new('helm_break')
eb_.head, eb_.tail = hc + Vector((.06, -.06, -.04)), hc + Vector((.06, -.06, .08))
eb_.parent = arm.data.edit_bones['head']
eb_.use_deform = True
bpy.ops.object.mode_set(mode='OBJECT')
for pb in arm.pose.bones:
    pb.rotation_mode = 'QUATERNION'

# ================= 重み =================
G.delete_faces(body, lambda c: False)
skin.copy(wsrc, body)


def below_hips(co, ws, k0=.04, k1=-.12):
    k = sstep(waist + k0, waist + k1, co.z)
    tot = sum(ws.values())
    if tot <= 1e-6:
        return {'hips': 1.0}
    out = {b: w * (1 - k) for b, w in ws.items()}
    out['hips'] = out.get('hips', 0) + k * tot
    return out


def leg_soft(f):
    def sc(co, ws):
        ws = {b: w * (f if b.startswith(('thigh', 'shin')) else 1) for b, w in ws.items()}
        return ws
    return sc


AUTO = []
for o, how in PARTS:
    if how == 'auto':
        AUTO.append(o)
    elif how == 'body':
        skin.copy(wsrc, o)
    elif how == 'torso':
        skin.copy(wsrc, o, allow={'chest', 'spine', 'hips'}, smooth=3, scale=lambda co, ws: below_hips(co, ws, .0, -.06))
    elif how == 'hips':
        skin.rigid(o, 'hips')
    elif how == 'neck':
        skin.copy(wsrc, o, allow={'neck', 'chest'}, smooth=3)
    elif how in ('head', 'helm_break', 'chest', 'glaive'):
        skin.rigid(o, {'glaive': 'hand.R'}.get(how, how))
    elif how == 'tabard':
        skin.copy(wsrc, o, allow={'hips', 'thigh.L', 'thigh.R'}, smooth=4, scale=leg_soft(.55))
    elif how == 'cape':
        skin.copy(wsrc, o, allow={'chest', 'spine', 'hips', 'thigh.L', 'thigh.R', 'shoulder.L', 'shoulder.R'}, smooth=5,
                  scale=lambda co, ws: leg_soft(.3)(co, below_hips(co, ws)))
    elif how[0] == 'pauldron':
        L = how[1]
        skin.copy(wsrc, o, allow={f'shoulder.{L}', f'upper_arm.{L}', 'chest'}, smooth=4)
    elif how[0] == 'arm':
        L = how[1]
        skin.copy(wsrc, o, allow={f'upper_arm.{L}', f'forearm.{L}', f'hand.{L}'}, smooth=2)
    elif how[0] == 'leg':
        L = how[1]
        skin.copy(wsrc, o, allow={f'thigh.{L}', f'shin.{L}', f'foot.{L}', f'toe.{L}'}, smooth=2)


def island_weights(dst, srcs):
    """殻・海藻：一つひとつの塊を、根元（いちばん鎧に近い点）の重みのまま、ひとかたまりで動かす"""
    from mathutils import kdtree
    pts, wsl = [], []
    for s_ in srcs:
        nm = {g.index: g.name for g in s_.vertex_groups}
        for v in s_.data.vertices:
            pts.append(v.co.copy())
            wsl.append({nm[g.group]: g.weight for g in v.groups})
    kd = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    bm = bmesh.new()
    bm.from_mesh(dst.data)
    bm.verts.ensure_lookup_table()
    seen = set()
    groups = {}
    for v0 in bm.verts:
        if v0.index in seen:
            continue
        isl, stack = [], [v0]
        seen.add(v0.index)
        while stack:
            v = stack.pop()
            isl.append(v.index)
            for e in v.link_edges:
                u = e.other_vert(v)
                if u.index not in seen:
                    seen.add(u.index)
                    stack.append(u)
        best = min(isl, key=lambda i: kd.find(bm.verts[i].co)[2])
        ws = wsl[kd.find(bm.verts[best].co)[1]]
        for b, w in ws.items():
            vg = groups.get(b) or dst.vertex_groups.new(name=b)
            groups[b] = vg
            vg.add(isl, w, 'REPLACE')
    bm.free()


SRC = [o for o, how in PARTS if how != 'auto' and how != 'body']
for o in AUTO:
    for g in list(o.vertex_groups):
        o.vertex_groups.remove(g)
    island_weights(o, SRC)
MESHES = [o for o, _ in PARTS]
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

J['glaive_o'], J['glaive_ax'] = gh, gf
bpy.context.scene['J'] = {k: list(v) for k, v in J.items()}
EDGE_PTS = {k: [tuple(q) for ch in EDGES[k] for q in ch] for k in ('tabard', 'cape')}
if os.environ.get('SAVE'):
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(os.environ['SAVE']))
    log('保存', os.environ['SAVE'])

def stand(on=True):
    """確かめ用の姿勢：右手で長柄を立てて床に突き、左の膨れた腕は重く垂らす"""
    import pose as PZ
    for o, _ in PARTS:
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
    P = {'hips': {'r': (2, 0, 0), 'p': (0, 0, -.04)}, 'spine': (1, 0, -3), 'chest': (-3, 1, -4), 'neck': (8, 0, 3), 'head': (12, -9, 6),
         'leg.L': {'ankle': tuple(J['l-ankle'] + Vector((.1, -.08, 0)))}, 'leg.R': {'ankle': tuple(J['r-ankle'] + Vector((-.08, .08, 0)))},
         'arm.R': {'grip': (-.42, -.3, 1.16), 'fwd': (.03, -.06, 1), 'up': (0, -1, 0), 'elbow': (-.7, .4, -.3), 'elbow_local': False},
         'fist.R': 1.0, 'fist.L': .35}
    for n, (q, loc) in sol.solve(P).items():
        pb = arm.pose.bones[n]
        pb.rotation_quaternion = q
        if loc is not None:
            pb.location = loc
    bpy.context.view_layer.update()


SHOTS_GEO = [(a, dict(dist=6.2, h=1.6, tgt=1.3)) for a in (0, 40, 90, 180, 270)]
if RENDER and os.environ.get('CLAY'):
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'geo_{a:03d}.png'), a, **kw) for a, kw in SHOTS_GEO]
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_face.png'), 20, dist=1.7, h=2.0, tgt=1.95, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_back.png'), 160, dist=2.8, h=1.7, tgt=1.45, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'geo_torso.png'), 30, dist=2.4, h=1.5, tgt=1.35, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'geo.png'))
    stand(False)
    log('絵（形）')
if STAGE == 'geo':
    sys.exit(0)

# ---------- 質感：鎧・肉・布・海のものを一枚の絵に（面頬の奥と光の粒は別：ゲームで光らせる）----------
import numpy as np
import texture as X, paladin_paint, fetch_tex
TEX = int(os.environ.get('TEX', 2048))
GLOW = [o for o, _ in PARTS if o.name in ('slit_glow', 'photophores')]
CLOTH = [o for o, _ in PARTS if o not in GLOW]
DENS = {'body': 1.5, 'lamp': 1.2, 'helm': 1.3, 'helm_shard': 1.3, 'cuirass': 1.2, 'glaive': 1.2, 'barnacles': .8, 'kelp': .7, 'cape': .85, 'tabard': 1.0, 'wings': 1.1}
import cloth as CL
for o in CLOTH:
    if 'rest' not in o.data.attributes:     # 布（陣羽織・外套）だけが広げた形を持つ。他は今の形を入れておく
        CL.store_rest(o)
    X.unwrap(o, 'smart')
    X.absorb_slivers(o)
    X.set_density(o, DENS.get(o.name, 1.0))
    for p in o.data.polygons:
        p.use_smooth = True
for o in CLOTH:
    if not o.material_slots or any(ms.material is None for ms in o.material_slots):
        log('素材のない物', o.name)
pal = X.join(CLOTH, 'paladin')
X.pack(pal)
log('UV')
R = X.bake_maps(pal, TEX, ao_size=TEX // 2, rest='rest')
R['cov'] = R['M'] >= 0
names = [s_.material.name for s_ in pal.material_slots]
JJ = {k: list(v) for k, v in J.items()}
if os.environ.get('DUMP'):
    np.savez_compressed(os.environ['DUMP'], names=np.array(names), J=__import__('json').dumps(JJ), rims=np.array(A.RIMPTS, np.float32),
                        edges=__import__('json').dumps(EDGE_PTS), **{k: v for k, v in R.items() if isinstance(v, np.ndarray)})
col_, hgt, rough, metal, glow_m = paladin_paint.paint(R, names, JJ, tex=fetch_tex.fetch(), rims=A.RIMPTS, edges=EDGE_PTS)
log('描く')
import tempfile
TD = os.environ.get('TEXDIR') or tempfile.mkdtemp(prefix='paladin_tex_')
os.makedirs(TD, exist_ok=True)


def down(a, k):
    if k == 1:
        return a
    h, w = a.shape[:2]
    return a.reshape(h // k, k, w // k, k, *a.shape[2:]).mean((1, 3))


texel = 1.7e-3 * 2048 / TEX
f_alb = X.save(col_, os.path.join(TD, 'albedo.png'))
f_nrm = X.save(X.height_to_normal(hgt, texel), os.path.join(TD, 'normal.png'), srgb_=False)
# ORM の R（陰の欄）は使わない：後半に光る所（肉の網目の筋）の目印を入れる（ゲームが光らせる）
f_orm = X.save(down(np.stack([glow_m, rough, metal], -1), 2), os.path.join(TD, 'orm.png'), srgb_=False)
for i in range(len(pal.material_slots) - 1, 0, -1):
    pal.active_material_index = i
    bpy.context.view_layer.objects.active = pal
    bpy.ops.object.material_slot_remove()
for p in pal.data.polygons:
    p.material_index = 0
m = bpy.data.materials.new('paladin')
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
pal.material_slots[0].material = m
PARTS = [(pal, 'done')] + [(o, 'done') for o in GLOW]
MESHES = [pal] + GLOW
log('素材')

if RENDER:
    import studio
    os.makedirs(RENDER, exist_ok=True)
    stand()
    fs = [studio.shoot(os.path.join(RENDER, f'fin_{a:03d}.png'), a, **kw) for a, kw in SHOTS_GEO]
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_face.png'), 15, dist=1.5, h=2.0, tgt=1.95, lens=60))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_back.png'), 160, dist=2.8, h=1.7, tgt=1.45, lens=55))
    fs.append(studio.shoot(os.path.join(RENDER, 'fin_torso.png'), 25, dist=2.3, h=1.5, tgt=1.35, lens=60))
    studio.sheet(fs, 4, os.path.join(RENDER, 'final.png'))
    # 主人公の目の高さから見上げる（ゲームでは大きく描くので、主人公の目はこの絵の 0.9 m ほど）
    studio.shoot(os.path.join(RENDER, 'fin_low.png'), 18, dist=3.4, h=.9, tgt=1.7, lens=24, res=(900, 1200))
    for nm2, ang, d_, h_, t_ in (('detail_front', 20, 2.6, 1.6, 1.4), ('detail_back', 160, 2.8, 1.6, 1.35), ('detail_arm', 70, 1.8, 1.2, 1.05),
                                 ('detail_head', 340, 1.4, 2.0, 1.95), ('detail_hip', 305, 1.6, 1.1, .95)):
        studio.shoot(os.path.join(RENDER, f'fin_{nm2}.png'), ang, dist=d_, h=h_, tgt=t_, lens=55, res=(900, 1200))
    stand(False)
    log('絵')
if STAGE == 'tex':
    sys.exit(0)

# ---------- 骨に結び、動きを作る ----------
# ゲームは「骨入りの形」を一つだけ読むので、鎧・肉・布・長柄・光る物を一つにまとめる（素材は「paladin」と「glow」の二つ）
import pose as PZ, paladin_anim
for o in MESHES:
    for md in [m_ for m_ in o.modifiers if m_.type == 'ARMATURE']:
        o.modifiers.remove(md)
    o.parent = None
bpy.ops.object.select_all(action='DESELECT')
for o in MESHES:
    o.select_set(True)
bpy.context.view_layer.objects.active = pal
bpy.ops.object.join()
pal = bpy.context.view_layer.objects.active
pal.name = 'paladin'
skin.finish(pal)
skin.bind([pal], arm)
log('まとめ', [s_.material.name for s_ in pal.material_slots], sum(len(p.vertices) - 2 for p in pal.data.polygons))
scn = bpy.context.scene
scn.render.fps = 30
SOL = PZ.Solver(arm)
acts = paladin_anim.build(arm, SOL)
arm['loco'] = __import__('json').dumps({k: round(v, 3) for k, v in paladin_anim.LOCO.items()})
arm.animation_data.action = acts['idle']
log('動き', len(acts))

bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
pal.select_set(True)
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
    for nm_, u, ang in paladin_anim.SHOTS:
        a = acts[nm_]
        arm.animation_data.action = a
        scn.frame_set(int(round(u * a.frame_range[1])))
        fs.append(studio.shoot(os.path.join(RENDER, f'anim_{nm_}_{int(u * 100)}.png'), ang, dist=7.2, h=1.6, tgt=1.2))
    studio.sheet(fs, 6, os.path.join(RENDER, 'anim.png'))
    arm.animation_data.action = acts['idle']
    scn.frame_set(0)
    log('絵（動き）')
