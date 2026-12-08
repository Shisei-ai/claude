"""灰被りの司祭の質感の描き方（素材ごと）。hollow_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」から一画素ずつ描く。

- 祭服（白）：汚れた生成りの麻。上を向いた面ほど灰が厚く積もって白く固まる。裾は焦げて黒く、床に近いほど煤と泥
- 上衣（赤）：深い赤黒の厚い毛織。前と背の真ん中に金の刺繍の帯（背は Y の字）。縁は擦り切れて黒ずむ
- 垂れ布：灰をかぶった薄い布。目の裂け目の下に、煤の涙のような黒い筋が垂れる
- 冠帽：黄ばんだ白。縁に金の縁取り。前の裂け目の口は焦げて黒い
- 金：くすんだ金（くぼみは黒ずむ）。帯：赤黒に金の縁。鉄：錆。杖：古い木。手：灰色の乾いた肌、指先は煤で黒い
寸法はすべてメートル。返り値の 4 つめ（burn）は「後半に燃え上がる所」の目印（ゲームが光らせる）"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth

A = np.asarray


def lerp(a, b, t):
    """t は (高さ, 幅) でも (高さ, 幅, 1) でもよい"""
    t = np.asarray(t, np.float32)
    if t.ndim == 2:
        t = t[..., None]
    return a + (b - a) * t


def paint(R, names, J, seed=11, tex=None, edges=None):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    J = {k: A(v, np.float32) for k, v in J.items()}
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    burn = np.zeros((H, W), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    sel = lambda *ns: np.isin(M, [ids[n] for n in ns if n in ids])
    n_big = fbm(P, 4, 3, seed)
    n_mid = fbm(P, 30, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    # 灰：上を向いた面に積もる。まだらに厚く固まった所は白く盛り上がる
    up_ = np.clip(N[..., 2], 0, 1)
    ash = up_ ** 1.5 * smooth(.3, .62, fbm(P, 10, 3, seed + 21))
    crust = up_ ** 2 * smooth(.55, .75, fbm(P, 22, 3, seed + 22))
    ASH, CRUST, MUD, GRIME, SOOT = srgb(0x7a766e), srgb(0x948f86), srgb(0x3b3026), srgb(0x1e1a14), srgb(0x0c0a09)
    GOLD = srgb(0x7c6030)

    def ph(name, kind, k, scale=1.0, gray=True, off=(0, 0, 0)):
        size = json.load(open(tex[(name, 'info')]))['size_m'][0] * scale
        img = X.load_img(tex[(name, kind)], gray=gray)
        out = np.ones((H, W, 3) if not gray else (H, W), np.float32)
        out[k] = X.tri_sample(img, P[k], N[k], size, offset=off)
        return out

    def detail(name, k, scale=1.0, contrast=1.0):
        L = ph(name, 'Diffuse', k, scale)
        d = np.ones((H, W), np.float32)
        d[k] = L[k] / max(1e-4, float(L[k].mean()))
        return np.clip(1 + contrast * (d - 1), .2, 2.2)

    def disp(name, k, scale=1.0):
        D = ph(name, 'Displacement', k, scale)
        D[k] -= float(D[k].mean())
        D[~k] = 0
        return D

    def stain(name, k, scale, lo=.06, hi=.3, off=(0, 0, 0)):
        L = ph(name, 'Diffuse', k, scale, off=off)
        s = np.zeros((H, W), np.float32)
        m = float(L[k].mean())
        s[k] = smooth(lo, hi, (m - L[k]) / m)
        return s

    def put(name, c, h=None, r=None, m=None):
        if name not in ids:
            return
        k = M == ids[name]
        col[k] = c[k] if np.ndim(c) == 3 else c
        if h is not None:
            hgt[k] = h[k] if np.ndim(h) == 2 else h
        if r is not None:
            rough[k] = r[k] if np.ndim(r) == 2 else r
        if m is not None:
            metal[k] = m[k] if np.ndim(m) == 2 else m

    def mottle(base, alt, amt=1.0):
        c = lerp(srgb(base), srgb(alt), smooth(.3, .7, n_big) * amt)
        return c * (.9 + .2 * n_mid[..., None]) * (.96 + .08 * n_fine[..., None])

    def dist_to(name, k):
        d = np.full(x.shape, 1.0, np.float32)
        if edges and edges.get(name) and k.any():
            from scipy.spatial import cKDTree
            d[k] = cKDTree(np.asarray(edges[name], np.float32)).query(P[k], k=1, workers=-1)[0]
        return d

    ALL = cov.copy()
    S1 = stain('stain1', ALL, 2.2, .05, .28)
    S2 = stain('stain2', ALL, 1.4, .02, .2, off=(.37, .11, .53))
    drip = smooth(.55, .8, fbm(P * A([1, 1, .08]), 26, 3, seed + 71))
    low = smooth(.45, .05, z + .08 * fbm(P * A([1, 1, 2]), 8, 3, seed + 72))      # 床に近いほど 1
    ridged = lambda Q, f, sd: 1 - np.abs(2 * fbm(Q, f, 3, sd) - 1)

    def ashen(c, k_ash=1.0, k_crust=1.0):
        c = lerp(c, ASH * (.85 + .3 * n_mid[..., None]), ash * .6 * k_ash)
        c = lerp(c, CRUST * (.9 + .2 * n_fine[..., None]), crust * .55 * k_crust)
        return c

    def dirty(c, k_grime=1.0, k_low=1.0):
        c = lerp(c, c * .45 + GRIME * .3, S1 * .8 * k_grime)
        c = lerp(c, c * .8 + srgb(0x5a4a34) * .2, S2 * .5 * k_grime)
        c = lerp(c, c * .6 + GRIME * .2, drip * .35 * k_grime)
        c = lerp(c, c * .35 + MUD * .35 + SOOT * .3, low * .9 * k_low)
        return c

    def scorch(c, d, w=.03, k=1.0):
        """縁の焦げ：縁ほど黒く、その内側に茶色い焼け"""
        ch = smooth(w, 0, d) * (.6 + .5 * n_mid)
        br = smooth(w * 2.5, w * .5, d) * (1 - ch)
        c = lerp(c, c * .6 + srgb(0x4a2c18) * .3, np.clip(br, 0, 1)[..., None] * .7 * k)
        return lerp(c, SOOT * (.8 + .6 * n_fine[..., None]), np.clip(ch, 0, 1)[..., None] * .9 * k), np.clip(ch, 0, 1)

    E = (J['l-eye'] + J['r-eye']) / 2
    neckz = float(J['neck'][2])
    kneez = float(J['l-knee'][2])

    # ---------------- 祭服（白）：袖と裾 ----------------
    k = sel('alb')
    if k.any():
        d1 = detail('hood', k, .3, .4)
        c = mottle(0x6c665a, 0x5e5749) * d1[..., None]
        c = lerp(c, c * .7 + GRIME * .15, smooth(.4, .7, fbm(P, 9, 3, seed + 45)) * .6)
        de = dist_to('alb', k)
        c = dirty(c, 1.0, 1.0)
        c, ch = scorch(c, de, .035)
        cr = smooth(.92, .99, ridged(P * A([1, 1, .25]), 26, seed + 42))       # 縦のしわの陰
        c = c * (1 - .15 * cr[..., None])
        c = ashen(c, .9, .7)
        # 後半に燃え上がる所：裾（床に近いほど）と焦げた縁
        burn[k] = np.clip(smooth(.55, .1, z) * (.5 + .7 * fbm(P, 7, 3, seed + 81)) + ch * .6, 0, 1)[k]
        put('alb', c, disp('hood', k, .3) * .0015 - cr * .0008 + crust * .0012, np.clip(.93 - .05 * crust, 0, 1))

    # ---------------- 上衣（赤黒）：金の刺繍の帯 ----------------
    k = sel('chas')
    if k.any():
        d1 = detail('wool', k, .5, .9)
        c = mottle(0x34120f, 0x2a0f0d) * d1[..., None]
        back = y > float(J['spine-1'][1])
        ax = np.abs(x)
        chz = float(J['spine-1'][2])
        # 前：縦の帯。背：Y の字（胸の高さから両肩へ分かれる）
        band_v = smooth(.042, .034, ax) * (z < chz + .05 + (~back) * .3)
        yarm = back & (z > chz - .02)
        dy = np.abs(ax - (z - (chz - .02)) * .9)
        band_y = smooth(.04, .03, dy) * yarm
        band = np.maximum(band_v, band_y)
        # 刺繍：細い横の筋と、菱形の連なり
        st = .5 + .5 * np.sin(z / .004)
        dia = smooth(.3, .1, np.abs(((z / .05) % 1) - .5) + ax / .05 * .6)
        emb = np.clip(.6 + .3 * st + .5 * dia, 0, 1.3)
        gold = GOLD * emb[..., None] * (.75 + .4 * n_fine[..., None])
        worn = smooth(.45, .7, fbm(P, 18, 3, seed + 44))           # 金糸が擦り切れて下地が見える
        c = lerp(c, lerp(gold * .85, c * .7, worn * .8), band)
        # 縁取り：細い黒い縁と、擦り切れ
        de = dist_to('chas', k)
        c = lerp(c, c * .45, smooth(.012, .004, de)[..., None])
        c = dirty(c, .9, .6)
        c, ch = scorch(c, de, .03, .8)
        c = ashen(c, 1.0, .9)
        burn[k] = np.clip(smooth(kneez + .25, kneez - .15, z) * (.4 + .8 * fbm(P, 6, 3, seed + 82)) * (.5 + .5 * back) + ch * .7, 0, 1)[k]
        put('chas', c, disp('wool', k, .5) * .0022 + band * (st * .0005 + .0006) + crust * .0012,
            np.clip(.9 - band * .4 * (1 - worn), 0, 1), band * .7 * (1 - worn))

    # ---------------- 垂れ布：灰をかぶった薄い布。目の下に煤の涙 ----------------
    k = sel('veil')
    if k.any():
        d1 = detail('mask', k, .35, .6)
        c = mottle(0x58544d, 0x4c4843) * d1[..., None]
        de = dist_to('veil', k)
        tears = np.zeros_like(x)
        for s in ('l', 'r'):
            q = J[f'{s}-eye']
            wob = .006 * np.sin(z / .02 + (1 if s == 'l' else 2))
            tear = smooth(.012, .003, np.abs(x - q[0] - wob)) * smooth(q[2] - .02, q[2] - .03, z) * smooth(q[2] - .2, q[2] - .07, z) * (y < q[1] + .03)
            tears = np.maximum(tears, tear * (.6 + .5 * fbm(P, 14, 2, seed + 91)))
        slit = smooth(.03, .0, np.abs(z - E[2] - .006)) * smooth(.09, .05, np.abs(x)) * (y < E[1] + .02)
        c = lerp(c, SOOT, np.clip(tears * .9 + slit * .7, 0, 1)[..., None])
        c = dirty(c, .7, 0)
        c, ch = scorch(c, de, .025, .6)
        c = ashen(c, 1.0, .5)
        burn[k] = (ch * .5)[k]
        put('veil', c, disp('mask', k, .35) * .001 + crust * .0015, .95)

    # ---------------- 冠帽：黄ばんだ白、金の縁取り、焦げた裂け目 ----------------
    k = sel('mitre')
    if k.any():
        d1 = detail('oldleather', k, .5, .5)
        c = mottle(0x9e9480, 0x8c816c) * d1[..., None]
        dt = dist_to('mitre', k)
        dc = dist_to('crack', k)
        trim = smooth(.022, .014, dt) * (dc > .02)
        line = smooth(.004, .0, np.abs(dt - .03)) * (dc > .03)       # 縁取りの内側の細い金の線
        g = np.maximum(trim, line * .8)
        c = lerp(c, GOLD * (.8 + .4 * n_fine[..., None]) * (.8 + .3 * vnoise(P, 300, seed + 51)[..., None]), g[..., None])
        # 裂け目：焦げて黒い口と、そこから広がるひび
        cr = smooth(.03, .0, dc)
        cracks = smooth(.97, .995, ridged(P, 60, seed + 52)) * smooth(.12, .02, dc)
        c = lerp(c, SOOT, np.clip(cr * .95 + cracks * .8, 0, 1)[..., None])
        c = lerp(c, c * .6, drip * .5)
        c = dirty(c, .8, 0)
        c = ashen(c, .6, .5)
        put('mitre', c, disp('oldleather', k, .5) * .0008 - cracks * .0008 + g * .0006, np.clip(.8 - g * .4, 0, 1), g * .8)

    # ---------------- 金（鉢巻）：くすんだ金 ----------------
    k = sel('gold')
    if k.any():
        rp = ph('rust', 'Diffuse', k, .25, gray=False)
        rr = ph('rust', 'Rough', k, .25)
        dark = smooth(.45, .75, rr)
        pat = .5 + .5 * np.sin(np.arctan2(x, y) * 48)                   # 打ち出しの縦の筋
        c = GOLD * (.75 + .35 * pat[..., None]) * (.8 + .4 * n_fine[..., None])
        c = lerp(c, rp * .25, dark * .6)
        c = lerp(c, c * .35, smooth(.75, .35, ao)[..., None] * .8)
        c = ashen(c, .5, .3)
        put('gold', c, pat * .0004 + disp('rust', k, .25) * .0003, .38 + .4 * dark, .95 - .5 * dark)

    # ---------------- 帯と垂れ帯：赤黒に金の縁 ----------------
    k = sel('stole')
    if k.any():
        d1 = detail('wool', k, .35, .8)
        c = mottle(0x2c1210, 0x220e0c) * d1[..., None]
        de = dist_to('stole', k)
        g = smooth(.011, .007, de) * (de > .002)
        cross = np.zeros_like(x)
        for zc in (kneez - .12, kneez + .05):          # 帯の先の金の十字（祈りの印）
            cross = np.maximum(cross, (smooth(.006, .003, np.abs(np.abs(x) - .085 - .02)) * (np.abs(z - zc) < .035)
                                       + smooth(.006, .003, np.abs(z - zc)) * (np.abs(np.abs(x) - .105) < .028)) * (y < 0))
        g = np.clip(g + cross, 0, 1)
        c = lerp(c, GOLD * (.8 + .4 * n_fine[..., None]), g[..., None] * .9)
        c = dirty(c, .8, .6)
        c, ch = scorch(c, de, .015, .5)
        c = ashen(c, .8, .6)
        put('stole', c, disp('wool', k, .35) * .0012 + g * .0005, .9 - g * .4, g * .7)

    # ---------------- 数珠：黒ずんだ木の玉 ----------------
    k = sel('bead')
    if k.any():
        c = mottle(0x2a2520, 0x332a22) * (.8 + .4 * vnoise(P, 200, seed + 61)[..., None])
        c = ashen(c, .25, 0)
        put('bead', c, 0, .55)

    # ---------------- 鉄：錆びて煤けた鉄（杖の鉤・口金・香炉・印）----------------
    k = sel('iron')
    if k.any():
        rp = ph('rust', 'Diffuse', k, .3, gray=False)
        rr = ph('rust', 'Rough', k, .3)
        rust = smooth(.45, .7, rr)
        c = lerp(srgb(0x3a3834) * (.8 + .4 * n_fine[..., None]), rp * .45, rust)
        c = lerp(c, SOOT * 1.5, smooth(.7, .3, ao)[..., None] * .7)
        c = ashen(c, .5, .3)
        put('iron', c, disp('rust', k, .3) * .0006, .4 + .5 * rust, .8 - .7 * rust)

    # ---------------- 杖：古い木。手の擦れた所は黒く艶がある ----------------
    k = sel('wood')
    if k.any():
        d1 = detail('wood', k, .4, 1.0)
        c = mottle(0x4a3624, 0x3c2b1d) * d1[..., None]
        o, axv = J['staff_o'], J['staff_ax']
        along = (P - o) @ axv
        grip = smooth(.25, .05, np.abs(along - .0)) + smooth(.15, .03, np.abs(along - .45)) * .7
        c = lerp(c, c * .5, grip[..., None])
        c = lerp(c, c * .4 + SOOT * .3, smooth(.9, 1.3, along)[..., None] * .7)   # 先ほど煤ける（香炉の火）
        c = ashen(c, .15, 0)
        put('wood', c, (d1 - 1) * .0006 * k, np.clip(.75 - .3 * grip, 0, 1))

    # ---------------- 手：灰色の乾いた肌。指先は煤で黒い ----------------
    k = sel('skin')
    if k.any():
        wr = detail('oldleather', k, .22, 1.1)
        c = mottle(0x58534c, 0x4c4842) * wr[..., None]
        tips = np.zeros_like(x)
        for s in ('l', 'r'):
            tips = np.maximum(tips, smooth(.07, .0, np.linalg.norm(P - J[f'{s}-finger-3-4'], axis=-1)))
            tips = np.maximum(tips, smooth(.06, .0, np.linalg.norm(P - J[f'{s}-finger-2-4'], axis=-1)))
            tips = np.maximum(tips, smooth(.06, .0, np.linalg.norm(P - J[f'{s}-finger-4-4'], axis=-1)))
        crack = smooth(.96, .99, ridged(P, 70, seed + 33))
        c = c * (1 - .6 * crack[..., None])
        c = lerp(c, SOOT * 1.5, tips[..., None] * .75)
        eyeh = np.zeros_like(x)
        for s in ('l', 'r'):
            q = J[f'{s}-eye']
            eyeh = np.maximum(eyeh, smooth(.032, .01, np.hypot((x - q[0]) / 1.2, (z - q[2]) / .95)))
        c = lerp(c, SOOT, eyeh[..., None] * .9)
        c = ashen(c, .4, .2)
        put('skin', c, disp('oldleather', k, .22) * .0008 - crack * .0005, .9)
    put('eyew', SOOT * .15, 0, 1.0, 0.0)

    # ---------------- 骨の棘：灰にまみれた古い骨。根もとは煤と乾いた血で黒い ----------------
    k = sel('bone')
    if k.any():
        d1 = detail('oldleather', k, .4, .7)
        c = mottle(0x8f846e, 0x7a6e58) * d1[..., None]
        rings = smooth(.6, .95, .5 + .5 * np.sin(np.linalg.norm(P - A([0, P[..., 1][k].mean() if k.any() else 0, neckz]), axis=-1) / .012))
        c = c * (1 - .25 * rings[..., None])
        root = smooth(neckz + .05, neckz - .12, z)
        c = lerp(c, srgb(0x2a1410) * (.7 + .5 * n_mid[..., None]), root * .8)
        cracks = smooth(.965, .995, ridged(P, 80, seed + 101))
        c = c * (1 - .6 * cracks[..., None])
        c = lerp(c, c * .55, smooth(.7, .3, ao) * .6)
        c = ashen(c, .8, .6)
        put('bone', c, disp('oldleather', k, .4) * .001 - cracks * .0006, .75 - .1 * (1 - root))

    # ---------------- 爪：黒く、先ほど艶がある ----------------
    k = sel('claw')
    if k.any():
        c = mottle(0x15120f, 0x1d1712) * (.8 + .4 * vnoise(P, 400, seed + 102)[..., None])
        put('claw', c, 0, .35)

    # ---------------- 祈り札：黄ばんだ紙に、煤けた文字の列。縁は焦げる ----------------
    k = sel('paper')
    if k.any():
        c = mottle(0x9c8f72, 0x8a7c5e) * detail('oldleather', k, .3, .4)[..., None]
        de = dist_to('paper', k)
        row = smooth(.35, .15, np.abs(((z / .011) % 1) - .5))
        word = smooth(.55, .45, vnoise(P * A([1, 1, .2]), 160, seed + 103))
        text = row * word * (de > .008)
        c = lerp(c, srgb(0x1a1410), text * .8)
        c = dirty(c, .8, .4)
        c, ch = scorch(c, de, .012, 1.0)
        burn[k] = (ch * .8)[k]
        put('paper', c, -text * .0002, .9)

    # ---------------- 封蝋・冠帽の赤い石：暗い赤。石は艶 ----------------
    k = sel('wax')
    if k.any():
        c = mottle(0x5a1410, 0x4a100c) * (.8 + .4 * vnoise(P, 300, seed + 104)[..., None])
        c = lerp(c, c * .5, smooth(.7, .3, ao) * .6)
        put('wax', c, 0, .35)

    # ---------------- 蝋燭：黄ばんだ蝋。垂れた先と根もとは灰と煤 ----------------
    k = sel('candle')
    if k.any():
        c = mottle(0xb3a88c, 0xa09474) * (.85 + .3 * vnoise(P, 250, seed + 105)[..., None])
        c = lerp(c, c * .6 + SOOT * .2, smooth(.75, .3, ao) * .7)
        c = ashen(c, .4, .2)
        put('candle', c, 0, .45)

    # 陰を色に焼き込む
    out = col * (.16 + .84 * ao[..., None]) ** 1.25
    return out, hgt, rough, metal, burn
