"""骨の書庫番の質感の描き方（素材ごと）。priest_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」から一画素ずつ描く。

- 長衣（紙）：大きさのそろわない頁を縫い合わせた衣。頁ごとに黄ばみの色が違い、褪せた文字の行が並ぶ。継ぎ目は太い糸の縫い目。
  裾は床の煤と泥で黒ずみ、縁は破れて焦げる
- 外套：黒茶の厚い毛織。縁は擦れて革のように光り、その内側に写し取った文字の縁取り（褪せた朱）
- 立ち襟：黒い革。縁は擦り切れて明るい
- 頁（顔の帯・肩掛け・垂れ紙）：黄ばんだ紙に、黒と朱の文字。縁は焦げる
- 書物：赤黒い革の表紙に、型押しの枠。背の書物の表には褪せた金の灯の紋。頁の束は小口の細い縞
- 骨（角・ペン）：古い象牙色。節のくぼみに汚れ、根もとは乾いた血で黒い
- ペン先の指：黒い墨の艶。指は先ほど墨に染まり、手の甲へ垂れた跡
- 肌：灰色に乾いた薄い肌。頭の皮に、写し取った文字が刺青のように並ぶ
- 鉄：黒い鉄と錆。大剣の刃の縁だけ研がれて明るい
寸法はすべてメートル。返り値の 4 つめ（burn）は「後半に燃え上がる所」の目印（ゲームが光らせる）：角と背の書物の頁"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, smooth

A = np.asarray


def lerp(a, b, t):
    t = np.asarray(t, np.float32)
    if t.ndim == 2:
        t = t[..., None]
    return a + (b - a) * t


def paint(R, names, J, seed=23, tex=None, edges=None):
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
    MUD, GRIME, SOOT = srgb(0x3b3026), srgb(0x1e1a14), srgb(0x0c0a09)
    INK, CINN, GOLD = srgb(0x15110d), srgb(0x6a1c12), srgb(0x7c6030)
    DUST = srgb(0x77706a)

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
    S2 = stain('wallp', ALL, 1.2, .04, .25, off=(.37, .11, .53))
    drip = smooth(.55, .8, fbm(P * A([1, 1, .08]), 26, 3, seed + 71))
    low = smooth(.42, .04, z + .08 * fbm(P * A([1, 1, 2]), 8, 3, seed + 72))      # 床に近いほど 1
    ridged = lambda Q, f, sd: 1 - np.abs(2 * fbm(Q, f, 3, sd) - 1)
    up_ = np.clip(N[..., 2], 0, 1)
    dust = up_ ** 1.5 * smooth(.35, .65, fbm(P, 12, 3, seed + 21))

    def dirty(c, k_grime=1.0, k_low=1.0):
        c = lerp(c, c * .45 + GRIME * .3, S1 * .7 * k_grime)
        c = lerp(c, c * .75 + srgb(0x4a3a26) * .25, S2 * .6 * k_grime)
        c = lerp(c, c * .6 + GRIME * .2, drip * .3 * k_grime)
        c = lerp(c, c * .35 + MUD * .35 + SOOT * .3, low * .9 * k_low)
        c = lerp(c, DUST * (.85 + .3 * n_mid[..., None]), dust * .3)
        return c

    def scorch(c, d, w=.03, k=1.0):
        ch = smooth(w, 0, d) * (.6 + .5 * n_mid)
        br = smooth(w * 2.5, w * .5, d) * (1 - ch)
        c = lerp(c, c * .6 + srgb(0x4a2c18) * .3, np.clip(br, 0, 1)[..., None] * .7 * k)
        return lerp(c, SOOT * (.8 + .6 * n_fine[..., None]), np.clip(ch, 0, 1)[..., None] * .9 * k), np.clip(ch, 0, 1)

    def script(u, v, k, line=.011, size=.0035, sd=0, dens=.5):
        """文字の行：v の向きに行が並び、u の向きに字が続く。字は小さな縦横の筆の組み合わせ"""
        row_i = np.floor(v / line)
        fv = v / line - row_i
        in_row = smooth(.18, .3, fv) * smooth(.82, .7, fv)
        cu = u / size
        ci = np.floor(cu)
        g1 = vnoise(np.stack([ci, row_i, np.full_like(ci, sd)], -1), 1.0, sd)
        stroke = smooth(.55, .45, np.abs(cu - ci - .5) * 2) * (g1 > .3)
        hor = smooth(.12, .05, np.abs(fv - (.35 + .3 * g1)))
        word = smooth(dens - .05, dens + .05, vnoise(np.stack([u * 40, row_i * 3.1, np.full_like(u, sd)], -1), 1.0, sd + 1))
        line_end = smooth(.5, .7, vnoise(np.stack([row_i * 1.7, np.full_like(u, 3), np.full_like(u, sd)], -1), 1.0, sd + 2))
        t = np.clip(np.maximum(stroke * in_row, hor * .8), 0, 1) * word * (1 - line_end * smooth(.0, .4, (u % 1.0)))
        return t * k

    E = (J['l-eye'] + J['r-eye']) / 2
    neckz = float(J['neck'][2])
    kneez = float(J['l-knee'][2])
    yc = float(J['spine-1'][1])
    th = np.arctan2(x, -(y - yc))
    rr_ = np.hypot(x, y - yc)
    ucyl = th * .2                     # 体のまわりを測る弧の長さ（おおよそ）

    # ---------------- 長衣：頁を縫い合わせた衣 ----------------
    k = sel('robe')
    if k.any():
        pw, phh = .17, .22
        row = np.floor(z / phh)
        uu = ucyl / pw + .5 * (row % 2)
        cix = np.floor(uu)
        fu, fv = uu - cix, z / phh - row
        g = vnoise(np.stack([cix, row, np.zeros_like(cix)], -1), 1.0, seed + 3)          # 頁ごとの値（0〜1）
        g2 = vnoise(np.stack([cix, row, np.ones_like(cix)], -1), 1.0, seed + 4)
        tone = lerp(lerp(srgb(0x8a7c5e), srgb(0x6e6450), smooth(.3, .7, g)), srgb(0x4e4232), smooth(.75, .9, g2))
        d1 = detail('wallp', k, .4, .7)
        c = tone * d1[..., None] * (.92 + .16 * n_mid[..., None])
        # 頁の縁：細い影と、太い糸の縫い目（継ぎ目に沿って点線）
        de_u = np.minimum(fu, 1 - fu) * pw
        de_v = np.minimum(fv, 1 - fv) * phh
        seam = np.minimum(de_u, de_v)
        c = lerp(c, c * .55, smooth(.006, .001, seam)[..., None])
        st_u = smooth(.5, .3, np.abs(((z / .012) % 1) - .5) * 2) * smooth(.012, .007, de_u) * smooth(.004, .007, de_u)
        st_v = smooth(.5, .3, np.abs(((ucyl / .012) % 1) - .5) * 2) * smooth(.012, .007, de_v) * smooth(.004, .007, de_v)
        thread = np.clip(st_u + st_v, 0, 1)
        c = lerp(c, srgb(0x2a2018) * (.8 + .4 * n_fine[..., None]), thread * .9)
        # 文字：頁ごとに行の向きはそのまま、濃さが違う。朱の書き込みが時々
        tx = script(ucyl, z + g * .05, k, .013, .004, seed + 6, .45) * smooth(.012, .02, seam) * (.35 + .5 * g2)
        red = smooth(.82, .9, g) * smooth(.4, .6, fbm(P, 20, 2, seed + 8))
        c = lerp(c, lerp(INK, CINN, red), tx * .7)
        c = lerp(c, c * .6 + srgb(0x3a2c1c) * .2, smooth(.5, .8, fbm(P, 9, 3, seed + 45)) * .4)
        de = dist_to('robe', k)
        c = dirty(c, 1.0, 1.0)
        c, ch = scorch(c, de, .03)
        cr = smooth(.92, .99, ridged(P * A([1, 1, .25]), 26, seed + 42))
        c = c * (1 - .15 * cr[..., None])
        put('robe', c, disp('wallp', k, .4) * .001 - cr * .0008 + thread * .0005 - smooth(.004, .0, seam) * .0006, .88)

    # ---------------- 外套：黒茶の厚い毛織。縁は擦れ、内側に朱の文字の縁取り ----------------
    k = sel('coat')
    if k.any():
        d1 = detail('caban', k, .5, .8)
        d2 = detail('wool', k, .4, .5)
        c = mottle(0x2a221c, 0x1f1a16) * (d1 * d2)[..., None]
        de = dist_to('coat', k)
        trim = smooth(.016, .01, de)
        band = smooth(.045, .04, de) * smooth(.024, .03, de)
        bt = script(ucyl + z * .3, de * 3 + z * .0, k, .02, .006, seed + 11, .3) * band
        c = lerp(c, srgb(0x58261a) * (.8 + .4 * n_fine[..., None]), np.clip(band * .15 + bt * .55, 0, 1))
        c = lerp(c, c * 1.6 + srgb(0x1a1410) * .2, trim[..., None] * .5)
        c = dirty(c, .9, .8)
        c, ch = scorch(c, de, .02, .5)
        cr = smooth(.93, .99, ridged(P * A([1, 1, .3]), 22, seed + 43))
        c = c * (1 - .2 * cr[..., None])
        put('coat', c, disp('caban', k, .5) * .0018 - cr * .0008, np.clip(.85 - trim * .3, 0, 1))

    # ---------------- 立ち襟：黒い革 ----------------
    k = sel('collar')
    if k.any():
        d1 = detail('leather', k, .4, 1.0)
        c = mottle(0x221a15, 0x2c2019) * d1[..., None]
        de = dist_to('collar', k)
        c = lerp(c, c * 1.8, smooth(.012, .0, de)[..., None] * .6)
        stitch = smooth(.5, .3, np.abs(((th / .03) % 1) - .5) * 2) * smooth(.003, .0, np.abs(de - .012))
        c = lerp(c, srgb(0x6a5a44), stitch * .7)
        c = dirty(c, .6, 0)
        put('collar', c, disp('leather', k, .4) * .001 + stitch * .0003, .55 + .25 * smooth(.3, .7, n_mid))

    # ---------------- 頁（顔の帯・肩掛け・垂れ紙・剣の札）：黄ばんだ紙に文字。縁は焦げる ----------------
    k = sel('paper')
    if k.any():
        d1 = detail('wallp', k, .3, .5)
        g = smooth(.3, .7, fbm(P, 14, 2, seed + 31))
        c = lerp(srgb(0x9a8b6a), srgb(0x84765a), g) * d1[..., None] * (.92 + .16 * n_fine[..., None])
        de = dist_to('paper', k)
        nrm_h = np.abs(N[..., 2]) < .7
        uu = np.where(nrm_h, ucyl, x)
        vv = np.where(nrm_h, z, y)
        tx = script(uu, vv, k, .009, .0028, seed + 12, .4) * smooth(.006, .012, de)
        red = smooth(.6, .7, fbm(P, 6, 2, seed + 13))
        c = lerp(c, lerp(INK, CINN, red), tx * .8)
        c = dirty(c, .8, .5)
        c, ch = scorch(c, de, .012, 1.0)
        burn[k] = (ch * .5)[k]
        put('paper', c, -tx * .0002 + disp('wallp', k, .3) * .0005, .9)

    # ---------------- 書物の頁の束：小口の細い縞。背の書物の頁は後半に燃える ----------------
    k = sel('pages')
    if k.any():
        bc = J['book_c']
        big = np.linalg.norm(P - bc, axis=-1) < .55
        ax_ = np.argmax(np.abs(N), -1)
        coord = np.choose((ax_ + 1) % 3, [x, y, z])
        coord2 = np.choose((ax_ + 2) % 3, [x, y, z])
        lines = .5 + .5 * np.sin(coord / .0011)
        c = mottle(0xa89a78, 0x968862) * (.85 + .15 * lines[..., None]) * detail('wallp', k, .25, .4)[..., None]
        tx = script(coord2, coord, k, .01, .003, seed + 14, .5) * (~big)
        c = lerp(c, INK, tx * .6)
        c = lerp(c, c * .55 + srgb(0x3a2a18) * .3, smooth(.7, .3, ao)[..., None] * .6)
        c = dirty(c, .6, 0)
        burn[k] = (big * (.55 + .45 * fbm(P, 9, 2, seed + 15)) + (~big) * .25)[k]
        put('pages', c, lines * .0002, .9)

    # ---------------- 表紙：赤黒い革。型押しの枠。背の書物の表には褪せた金の灯の紋 ----------------
    k = sel('bookcover')
    if k.any():
        d1 = detail('oldleather', k, .35, 1.0)
        c = mottle(0x3a1a12, 0x2a120e) * d1[..., None]
        bc = J['book_c']
        q = P - bc
        big = np.linalg.norm(q, axis=-1) < .55
        back_face = big & (N[..., 1] > .6)
        u, v = q[..., 0], q[..., 2]
        frame = (smooth(.006, .002, np.abs(np.maximum(np.abs(u) / .24, np.abs(v) / .34) - 1) * .3)) * back_face
        r_ = np.hypot(u, v - .02)
        ring = smooth(.006, .002, np.abs(r_ - .12)) + smooth(.004, .0015, np.abs(r_ - .1))
        flame = smooth(1.05, .9, np.abs(u) / (.045 * np.clip(1 - (v + .06) / .16, 0, 1) ** .7 + 1e-4)) * (v > -.06) * (v < .1)
        emblem = np.clip(ring + flame, 0, 1) * back_face
        worn = smooth(.45, .7, fbm(P, 24, 3, seed + 44))
        gold = GOLD * (.7 + .4 * n_fine[..., None])
        g = np.clip((frame + emblem) * (1 - worn * .35), 0, 1)
        c = lerp(c, gold, g * .85)
        c = dirty(c, .7, .3)
        put('bookcover', c, disp('oldleather', k, .35) * .0012 - (frame + emblem) * .0006, np.clip(.75 - g * .35, 0, 1), g * .7)

    # ---------------- 骨：古い象牙色。節のくぼみに汚れ、根もとは乾いた血 ----------------
    k = sel('bone')
    if k.any():
        d1 = detail('plaster', k, .25, 1.6)
        c = mottle(0x9e927a, 0x8a7e66) * d1[..., None]
        c = lerp(c, c * .5 + srgb(0x3a2c1c) * .3, smooth(.75, .35, ao)[..., None] * .8)
        root = smooth(.09, .0, np.linalg.norm(P - E, axis=-1) - .08)
        c = lerp(c, srgb(0x2a1410) * (.7 + .5 * n_mid[..., None]), root * .8)
        cracks = smooth(.965, .995, ridged(P * A([1, 3, 1]), 60, seed + 101))
        c = c * (1 - .55 * cracks[..., None])
        c = dirty(c, .4, 0)
        head_ = np.linalg.norm(P - E, axis=-1) < .9
        burn[k] = (head_ * np.clip(.45 + .6 * fbm(P, 12, 3, seed + 85) + root * .3, 0, 1))[k]
        put('bone', c, disp('plaster', k, .25) * .0012 - cracks * .0006, .6)

    # ---------------- ペン先の指：黒い墨の艶 ----------------
    k = sel('ink')
    if k.any():
        c = mottle(0x0e0c0b, 0x15110e) * (.8 + .4 * vnoise(P, 400, seed + 102)[..., None])
        put('ink', c, 0, .22, .3)

    # ---------------- 肌：灰色に乾いた肌。指は先ほど墨に染まる。頭の皮に写し取った文字 ----------------
    k = sel('skin')
    if k.any():
        wr = detail('oldleather', k, .2, 1.1)
        c = mottle(0x5e5a52, 0x4e4a44) * wr[..., None]
        tips = np.zeros_like(x)
        for s in ('l', 'r'):
            for f in range(1, 6):
                a2 = J[f'{s}-finger-{f}-2']
                a4 = J[f'{s}-finger-{f}-4']
                L = np.linalg.norm(a4 - a2) + 1e-4
                t_ = np.clip(((P - a2) @ (a4 - a2)) / L ** 2, -1, 1.5)
                dd = np.linalg.norm(P - (a2 + np.clip(t_, 0, 1)[..., None] * (a4 - a2)), axis=-1)
                tips = np.maximum(tips, smooth(.03, .015, dd) * smooth(-.2, .6, t_))
        inkdrip = smooth(.6, .8, fbm(P * A([3, 3, .5]), 30, 2, seed + 33))
        hands = np.zeros_like(x)
        for s in ('l', 'r'):
            hands = np.maximum(hands, smooth(.12, .04, np.linalg.norm(P - J[f'{s}-hand'], axis=-1)))
        c = lerp(c, INK, np.clip(tips + hands * inkdrip * .7, 0, 1) * .92)
        crack = smooth(.96, .99, ridged(P, 70, seed + 34))
        c = c * (1 - .5 * crack[..., None])
        scalp = smooth(E[2] + .05, E[2] + .09, z)
        sx = np.arctan2(x, -(y - float(J['head'][1]))) * .09
        tx = script(sx, z, k, .008, .0026, seed + 35, .5) * scalp
        c = lerp(c, srgb(0x221a14), tx * .65)
        eyeh = np.zeros_like(x)
        for s in ('l', 'r'):
            q = J[f'{s}-eye']
            eyeh = np.maximum(eyeh, smooth(.034, .012, np.hypot((x - q[0]) / 1.2, (z - q[2]) / .95)) * (y < q[1] + .03))
        c = lerp(c, SOOT, eyeh[..., None] * .9)
        put('skin', c, disp('oldleather', k, .2) * .0008 - crack * .0004 - tx * .0002, .8)
    put('eyew', SOOT * .15, 0, 1.0, 0.0)

    # ---------------- 鉄：黒い鉄と錆。大剣の刃の縁は研がれて明るい ----------------
    k = sel('iron')
    if k.any():
        rp = ph('rmetal', 'Diffuse', k, .4, gray=False)
        rr = ph('rmetal', 'Rough', k, .4)
        rust = smooth(.5, .75, rr) * smooth(.3, .6, fbm(P, 8, 3, seed + 61))
        c = lerp(srgb(0x2c2b29) * (.8 + .4 * n_fine[..., None]) * detail('rust', k, .3, .5)[..., None], rp * .4, rust)
        so, sax, sx_ = J['sword_o'], J['sword_ax'], J['sword_x']
        along = (P - so) @ sax
        ex = (P - so) @ sx_
        edge = (along > .1) * smooth(.08, .12, ex)
        c = lerp(c, srgb(0x7a7670) * (.8 + .4 * vnoise(P * A([1, 1, 1]), 300, seed + 62)[..., None]), edge * .8)
        c = lerp(c, SOOT * 1.5, smooth(.7, .3, ao)[..., None] * .7)
        c = dirty(c, .5, .6)
        put('iron', c, disp('rust', k, .3) * .0007, np.clip(.45 + .4 * rust - edge * .2, 0, 1), np.clip(.85 - .7 * rust, 0, 1))

    # ---------------- 真鍮（帯の留め金）----------------
    k = sel('brass')
    if k.any():
        c = GOLD * (.75 + .35 * n_fine[..., None])
        c = lerp(c, c * .35, smooth(.75, .35, ao)[..., None] * .8)
        put('brass', c, 0, .4, .9)

    # ---------------- 革（帯・柄）----------------
    k = sel('leather')
    if k.any():
        d1 = detail('leather', k, .3, 1.0)
        c = mottle(0x3a2a1e, 0x2e2018) * d1[..., None]
        c = dirty(c, .7, .2)
        put('leather', c, disp('leather', k, .3) * .001, .65)

    # ---------------- 封蝋 ----------------
    k = sel('wax')
    if k.any():
        c = mottle(0x5a1410, 0x4a100c) * (.8 + .4 * vnoise(P, 300, seed + 104)[..., None])
        c = lerp(c, c * .5, smooth(.7, .3, ao)[..., None] * .6)
        put('wax', c, 0, .35)

    # ---------------- 写しの武器：墨で描き起こした影。表面に書き写した文字が走り、燃える印にもなる ----------------
    k = sel('ghost')
    if k.any():
        g = fbm(P, 9, 3, seed + 120)
        c = lerp(srgb(0x0c0c10), srgb(0x1c1a20), g)
        # 武器の長い向きに沿って文字の列が流れるよう、縦（z）と周り（ucyl）で書く
        tx = np.maximum(script(ucyl, z, k, .008, .0026, seed + 121, .55),
                        script(x, z, k, .011, .0032, seed + 122, .35))
        c = lerp(c, srgb(0x8a5a22), tx * .85)
        # 墨の溜まり（にじみ）
        blot = smooth(.62, .75, fbm(P, 22, 2, seed + 123))
        c = lerp(c, c * .55, blot * .6)
        burn[k] = np.clip(.3 + .7 * tx, 0, 1)[k]
        put('ghost', c, tx * .0002, .5)

    # 借りた本の形は表紙が薄い二重の面で、陰を焼くと表紙が本の中に埋もれたように真っ黒になる：本だけ陰に下限を付ける
    ao = np.where(sel('bookcover', 'pages'), np.maximum(ao, .7), ao)
    out = col * (.16 + .84 * ao[..., None]) ** 1.25
    return out, hgt, rough, metal, burn
