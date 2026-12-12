"""溺れた聖騎士の質感の描き方（素材ごと）。priest_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」から一画素ずつ描く。

- 鋼（鎧）：黒ずんだ鋼に、錆（くぼみから広がる赤茶）、水垢（上を向いた面の白っぽい石灰）、縦に垂れる塩の筋、くぼみの藻。
  縁は金の縁取り（擦れて地の鋼が出る）。胸の真ん中に、金で象嵌した灯の紋（主の紋）
- 金（羽根飾り・留め金）：くすんだ金。くぼみに青緑の緑青
- 肉（膨れた左腕・胸の破れ目・顔）：青ざめた灰緑の肌に、紫がかった網目の筋（溺れた体の大理石模様）、水ぶくれ。濡れて艶がある
- 陣羽織（白）：褪せた麻。水の跡の輪じみ、裾から這い上がる藻の緑、前に色の抜けた灯の紋
- 外套：水を吸った灰色の毛織。裾ほど藻と泥
- 海藻：オリーブから茶へ、先は黄ばんで透ける。濡れて艶がある
- 富士壺：白っぽい石灰に紫がかった縦の筋、口の奥は暗い。巻き貝：象牙色に茶の帯。珊瑚：骨のような白に薄い桃色、細かい穴
寸法はすべてメートル。返り値の 4 つめ（glow）は「後半に光る所」の目印（肉の網目の筋。ゲームが光らせる）"""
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


def paint(R, names, J, seed=23, tex=None, rims=None, edges=None):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    J = {k: A(v, np.float32) for k, v in J.items()}
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    glow = np.zeros((H, W), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    sel = lambda *ns: np.isin(M, [ids[n] for n in ns if n in ids])
    n_big = fbm(P, 4, 3, seed)
    n_mid = fbm(P, 30, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    up_ = np.clip(N[..., 2], 0, 1)
    ridged = lambda Q, f, sd: 1 - np.abs(2 * fbm(Q, f, 3, sd) - 1)
    crev = smooth(.8, .35, ao)                       # くぼみ（陰の深い所）ほど 1
    drip = smooth(.55, .8, fbm(P * A([1, 1, .07]), 24, 3, seed + 71))      # 縦に垂れる筋
    low = smooth(.55, .05, z + .1 * fbm(P * A([1, 1, 2]), 8, 3, seed + 72))   # 床に近いほど 1
    SALT, ALGAE, MUD, RUST = srgb(0x8e958a), srgb(0x27301f), srgb(0x2e2a1e), srgb(0x5a3420)
    GOLD, VERD = srgb(0x7a6634), srgb(0x3f6a5a)

    def ph(name, kind, k, scale=1.0, gray=True, off=(0, 0, 0)):
        size = json.load(open(tex[(name, 'info')]))['size_m'][0] * scale
        img = X.load_img(tex[(name, kind)], gray=gray)
        out = np.ones((H, W, 3) if not gray else (H, W), np.float32)
        out[k] = X.tri_sample(img, P[k], N[k], size, offset=off)
        return out

    def detail(name, k, scale=1.0, contrast=1.0, kind='Diffuse'):
        L = ph(name, kind, k, scale)
        d = np.ones((H, W), np.float32)
        d[k] = L[k] / max(1e-4, float(L[k].mean()))
        return np.clip(1 + contrast * (d - 1), .2, 2.2)

    def disp(name, k, scale=1.0):
        D = ph(name, 'Displacement', k, scale)
        D[k] -= float(D[k].mean())
        D[~k] = 0
        return D

    def put(name, c, h=None, r=None, m=None, g=None):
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
        if g is not None:
            glow[k] = g[k] if np.ndim(g) == 2 else g

    def mottle(base, alt, amt=1.0):
        c = lerp(srgb(base), srgb(alt), smooth(.3, .7, n_big) * amt)
        return c * (.9 + .2 * n_mid[..., None]) * (.96 + .08 * n_fine[..., None])

    def dist_pts(pts, k, cap=1.0):
        d = np.full(x.shape, cap, np.float32)
        if pts and k.any():
            from scipy.spatial import cKDTree
            d[k] = np.minimum(cap, cKDTree(np.asarray(pts, np.float32)).query(P[k], k=1, workers=-1)[0])
        return d

    def sea(c, k_salt=1.0, k_alg=1.0, k_drip=1.0):
        """水の底にいた物：上を向いた面の水垢、縦の塩の筋、くぼみと下の方の藻"""
        crust = np.clip(up_ ** 1.1 * smooth(.42, .66, fbm(P, 13, 3, seed + 21)) + smooth(.62, .8, fbm(P, 30, 2, seed + 24)) * .35, 0, 1)
        c = lerp(c, SALT * (.7 + .35 * n_fine[..., None]), crust * .75 * k_salt)
        c = lerp(c, c * .6 + SALT * .4, drip * .45 * k_drip)
        alg = np.clip(crev * .8 + low * .6, 0, 1) * smooth(.35, .65, fbm(P, 9, 3, seed + 23))
        c = lerp(c, ALGAE * (.8 + .5 * n_mid[..., None]), alg * .75 * k_alg)
        return c, crust, alg

    E = (J['l-eye'] + J['r-eye']) / 2
    neckz = float(J['neck'][2])
    chestz = float(J['spine-1'][2])
    yc = float(J['spine-1'][1])

    # ---------------- 鋼（鎧）と、籠手 ----------------
    for name, base, alt, dk in (('steel', 0x2a2f33, 0x24292c, 1.0), ('gaunt', 0x222527, 0x1e2022, 1.0), ('dark', 0x262422, 0x2a2622, .9)):
        k = sel(name)
        if not k.any():
            continue
        d1 = detail('rmetal', k, .45, .55)
        rp = ph('rmetal', 'Diffuse', k, .45, gray=False)
        rr = ph('rmetal', 'Rough', k, .45)
        gr = ph('gmetal', 'Diffuse', k, .6, gray=False, off=(.3, .7, .1))
        c = mottle(base, alt) * d1[..., None] * dk
        rust = np.clip(smooth(.5, .78, rr) * (.15 + 1.0 * crev) + smooth(.62, .8, fbm(P, 6, 3, seed + 31)) * .35, 0, 1)
        if name == 'dark':
            rust = np.clip(rust * 1.5, 0, 1)
        c = lerp(c, rp * .4 + RUST * .2, rust * .7)
        pat = np.clip(crev * .7 + smooth(.55, .75, fbm(P, 5, 3, seed + 37)) * .4, 0, 1)
        c = lerp(c, srgb(0x2c4c48) * (.8 + .4 * n_mid[..., None]), pat * .55)      # 青緑の水の錆（くぼみに）
        c, crust, alg = sea(c, .45, .5, .5)
        # 縁：金の縁取り（擦れて地の鋼が出る）と、角の擦れた光り
        dr = dist_pts(rims, k, .05)
        trim = smooth(.015, .009, dr) * (name == 'steel')
        worn = smooth(.55, .8, fbm(P, 40, 2, seed + 41))
        gcol = lerp(GOLD * (.85 + .4 * n_fine[..., None]), VERD, np.clip(crev * .7 + smooth(.55, .75, fbm(P, 20, 2, seed + 42)) * .4, 0, 1))
        c = lerp(c, lerp(gcol, c * 1.6, worn * .4), trim * (1 - crust * .6))
        # 胸の灯の紋：輪と、中の炎（金の象嵌）
        emb = np.zeros_like(x)
        if name == 'steel':
            zc = chestz - .03
            front = (y < yc - .08) & (np.abs(x) < .2) & (np.abs(z - zc) < .2)
            r_ = np.hypot(x, (z - zc))
            ring = smooth(.006, .002, np.abs(r_ - .085))
            fl_h = (z - (zc - .055)) / .12
            fl_w = .034 * np.sqrt(np.clip(fl_h, 0, 1)) * np.clip(1 - fl_h, 0, 1) ** .7 * 1.6
            flame = smooth(.003, -.002, np.abs(x) - fl_w) * (fl_h > 0) * (fl_h < 1)
            rays = smooth(.004, .001, np.abs(np.abs(np.arctan2(x, z - zc)) % (np.pi / 6) - np.pi / 12) * r_) * (r_ > .095) * (r_ < .135)
            emb = np.clip(ring + flame + rays * .8, 0, 1) * front
            c = lerp(c, lerp(GOLD * 1.1, VERD * .9, smooth(.5, .7, fbm(P, 50, 2, seed + 43)) * .5), emb * (1 - crust * .5) * .9)
        c = lerp(c, c * .5, crev * .5)
        m_ = np.clip((.85 - .7 * rust - .8 * crust - .7 * alg) * (1 - trim * .1), 0, 1)
        r_out = np.clip(.3 + .45 * rust + .45 * crust + .3 * alg - .08 * trim + .12 * n_mid, 0, 1)      # 濡れた艶
        h_ = disp('rmetal', k, .45) * .0012 * (.3 + rust) + crust * .0008 + emb * .0004 - trim * .0002
        put(name, c, h_, r_out, m_)

    # ---------------- 金（羽根飾り・留め金）----------------
    k = sel('gold')
    if k.any():
        rr = ph('rmetal', 'Rough', k, .3)
        pat = .5 + .5 * np.sin((z + .3 * x) / .006)            # 羽根の羽枝のような細い筋
        c = GOLD * (.75 + .35 * pat[..., None]) * (.8 + .4 * n_fine[..., None])
        c = lerp(c, VERD * (.8 + .4 * n_mid[..., None]), np.clip(crev * .9 + smooth(.55, .75, rr) * .5, 0, 1) * .8)
        c, crust, alg = sea(c, .8, .5, .6)
        dk = smooth(.5, .8, rr)
        put('gold', c, pat * .0003, .35 + .4 * dk + .4 * crust, np.clip(.95 - .5 * dk - .8 * crust, 0, 1))

    # ---------------- 肉：膨れた左腕・胸の破れ目・溺れた顔 ----------------
    k = sel('flesh')
    if k.any():
        c = mottle(0x5c6668, 0x525a66)
        marble = smooth(.9, .985, ridged(P, 22, seed + 51)) + .6 * smooth(.93, .99, ridged(P, 55, seed + 52))
        marble = np.clip(marble, 0, 1)
        c = lerp(c, srgb(0x262a38) * (.8 + .4 * n_mid[..., None]), marble * .7)
        blist = smooth(.74, .86, vnoise(P, 60, seed + 53))
        c = lerp(c, srgb(0x948e70), blist * .45)
        bruise = smooth(.45, .75, fbm(P, 7, 3, seed + 54))
        c = lerp(c, srgb(0x5a4858), bruise * .35)
        c = lerp(c, c * .45 + srgb(0x1e1a20) * .3, crev * .8)
        eyeh = np.zeros_like(x)
        for s in ('l', 'r'):
            q = J[f'{s}-eye']
            eyeh = np.maximum(eyeh, smooth(.03, .01, np.hypot((x - q[0]) / 1.2, (z - q[2]) / .95)) * (y < q[1] + .03))
        c = lerp(c, srgb(0x0c0c10), eyeh * .9)
        put('flesh', c, blist * .0012 - marble * .0004 + fbm(P, 40, 2, seed + 55) * .001, np.clip(.42 - .1 * blist, 0, 1), 0,
            np.clip(marble * .9 * (z < neckz), 0, 1))

    # ---------------- 陣羽織：褪せた麻、輪じみ、裾の藻、前の灯の紋 ----------------
    k = sel('cloth')
    if k.any():
        d1 = detail('hood', k, .3, .55)
        c = mottle(0x252c3c, 0x1f2534) * d1[..., None]
        tide = smooth(.03, .0, np.abs(((z + .05 * fbm(P, 6, 2, seed + 61)) / .085) % 1 - .5) - .44)    # 水の跡の輪じみ
        c = lerp(c, c * .8 + srgb(0x5a6268) * .3, tide * .5)
        fr = (y < 0) & (np.abs(x) < .12)
        zc = float(J['pelvis'][2]) - .12
        r_ = np.hypot(x, (z - zc) * .9)
        ring = smooth(.008, .003, np.abs(r_ - .075))
        fl_h = (z - (zc - .05)) / .11
        fl_w = .03 * np.sqrt(np.clip(fl_h, 0, 1)) * np.clip(1 - fl_h, 0, 1) ** .7 * 1.6
        flame = smooth(.004, -.002, np.abs(x) - fl_w) * (fl_h > 0) * (fl_h < 1)
        emb = np.clip(ring + flame, 0, 1) * fr * smooth(.3, .6, fbm(P, 12, 3, seed + 63) + .25)
        c = lerp(c, GOLD * (.8 + .4 * n_mid[..., None]), emb * .8)
        gbord = smooth(.012, .004, np.abs(np.abs(x) - .15)) * (z > float(J['pelvis'][2]) - .6)
        c = lerp(c, GOLD * .8, gbord * .6)
        de = dist_pts(edges.get('tabard'), k, .2)
        rot = smooth(.06, .0, de) * (.6 + .6 * n_mid)
        c = lerp(c, ALGAE * 1.4, np.clip(rot, 0, 1) * .8)
        c, crust, alg = sea(c, .3, .9, .5)
        c = lerp(c, MUD, low * .4)
        put('cloth', c, disp('hood', k, .3) * .0012, .85, emb * .6)

    # ---------------- 外套：水を吸った灰色の毛織 ----------------
    k = sel('cape')
    if k.any():
        d1 = detail('wool', k, .45, .8)
        c = mottle(0x23262c, 0x1e2126) * d1[..., None]
        tide = smooth(.03, .0, np.abs(((z + .05 * fbm(P, 5, 2, seed + 71)) / .11) % 1 - .5) - .44)
        c = lerp(c, c * .65, tide * .6)
        de = dist_pts(edges.get('cape'), k, .2)
        c = lerp(c, ALGAE * 1.3, np.clip(smooth(.08, .0, de) * (.6 + .6 * n_mid), 0, 1) * .75)
        c, crust, alg = sea(c, .25, .9, .6)
        c = lerp(c, MUD, low * .45)
        put('cape', c, disp('wool', k, .45) * .0016, .88)

    # ---------------- 革（帯・握り）----------------
    k = sel('leather')
    if k.any():
        d1 = detail('leather', k, .3, .8)
        c = mottle(0x2e241c, 0x262019) * d1[..., None]
        c, _, _ = sea(c, .5, .8, .3)
        put('leather', c, disp('leather', k, .3) * .0008, .5)

    # ---------------- 海藻 ----------------
    k = sel('kelp')
    if k.any():
        t_ = smooth(.2, .8, fbm(P, 3, 2, seed + 81))
        c = lerp(srgb(0x323a1a), srgb(0x3e2a14), t_) * (.8 + .4 * n_mid[..., None])
        ribs = smooth(.92, .99, ridged(P * A([1, 1, .15]), 40, seed + 82))
        c = lerp(c, c * 1.6 + srgb(0x30280c) * .3, ribs * .4)
        put('kelp', c, ribs * .0004, .3)

    # ---------------- 富士壺・巻き貝・珊瑚 ----------------
    k = sel('barn')
    if k.any():
        c = mottle(0xb2aa98, 0x9c9282)
        st = .5 + .5 * np.sin(np.arctan2(x - x.mean(), y) * 0 + vnoise(P, 140, seed + 91) * 12)
        c = lerp(c, srgb(0x5a4a52), smooth(.6, .9, st) * .45)
        c = lerp(c, srgb(0x2a241e), smooth(.55, .2, ao) * .85)
        c = lerp(c, ALGAE, smooth(.55, .75, fbm(P, 20, 2, seed + 92)) * .35)
        put('barn', c, vnoise(P, 300, seed + 93) * .0006, .92)
    k = sel('shell')
    if k.any():
        bands = .5 + .5 * np.sin(fbm(P, 6, 2, seed + 95) * 40)
        c = lerp(srgb(0xc4ae8c), srgb(0x6a4a30), smooth(.55, .85, bands) * .8) * (.85 + .3 * n_fine[..., None])
        c = lerp(c, srgb(0x2a2018), crev * .7)
        c, _, _ = sea(c, .3, .7, .2)
        put('shell', c, bands * .0004, .55)
    k = sel('coral')
    if k.any():
        c = mottle(0x9a9284, 0x8a8070)
        pores = smooth(.7, .85, vnoise(P, 700, seed + 97))
        c = c * (1 - .45 * pores[..., None])
        base = smooth(chestz + .1, chestz - .15, z)
        c = lerp(c, srgb(0x3a3428), base * .7)
        tip = smooth(.6, .9, fbm(P, 4, 2, seed + 98))
        c = lerp(c, srgb(0xc4bcae), tip * .4)
        c, _, _ = sea(c, .4, 1.0, .3)
        c = lerp(c, c * .5, crev * .5)
        put('coral', c, -pores * .0006, .9)

    # ---------------- 木の柄・爪 ----------------
    k = sel('wood')
    if k.any():
        d1 = detail('wood', k, .4, 1.0)
        c = mottle(0x2e2218, 0x261c14) * d1[..., None]
        c, _, _ = sea(c, .4, .8, .5)
        put('wood', c, (d1 - 1) * .0005 * k, .5)
    k = sel('nail')
    if k.any():
        put('nail', mottle(0x15120f, 0x1d1712), 0, .3)

    out = col * (.18 + .82 * ao[..., None]) ** 1.2
    return out, hgt, rough, metal, glow
