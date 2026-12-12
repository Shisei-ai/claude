"""最初の灯持ちの質感の描き方（素材ごと）。texture.bake_maps が焼いた「位置・法線・素材・陰」から、
色（albedo）・高さ（→法線の絵）・粗さ・金属らしさ・燃え残りの火（burn）を一画素ずつ決める。

装いは主人公と同じ素材（革の外套・麻の頭巾・編み地の覆面・綾織のズボン・革の長靴と手袋）を、黒く焼いて描き直す：
- 焼け焦げ：布や革の縁・裾・左の袖ほど深く焦げる。焦げた所は炭のように黒く、乾いた泥のひび（写真）のように縮んで割れ、艶が消える
- 燃え残りの火：焼けた縁のすぐ内側と、焦げの割れ目の奥が赤く光る
- 炭の左腕：松の樹皮の写真で亀甲の板と割れ目を作り、板は銀灰の艶のある炭、割れ目の奥は残り火
- 鉄の冠：鎚で打った黒い鉄。食い込んだ所から頭巾へ、乾いた血と煤の筋が垂れる
写真の質感は Poly Haven（CC0。fetch_tex.py が取ってくる）。寸法はすべてメートル。

返り値の 5 つめ（burn。ORM の R に入れる）はゲームが光らせる目印：
  0.6〜1  いつも光る残り火（割れ目・焼けた縁。値が大きいほど明るい）
  0.3〜0.5  後半に黒い火に呑まれる所（左腕全体）
  0     光らない"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth, edge_dist

A = np.asarray


def paint(R, names, J, seed=31, tex=None, edges=None):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    J = {k: A(v, np.float32) for k, v in J.items()}
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    burn = np.zeros((H, W), np.float32)
    glow = np.zeros((H, W), np.float32)          # 残り火の明るさ（陰を焼き込んだあとに色を足す）
    ids = {n: i for i, n in enumerate(names)}
    sel = lambda *ns: np.isin(M, [ids[n] for n in ns if n in ids])
    n_big = fbm(P, 5, 3, seed)
    n_mid = fbm(P, 38, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    ash = np.clip(N[..., 2], 0, 1) ** 2 * smooth(.4, .7, fbm(P, 14, 3, seed + 21))
    ASH, SOOT, CHAR = srgb(0x77726b), srgb(0x0d0c0b), srgb(0x0a0908)
    ridged = lambda Q, f, sd: 1 - np.abs(2 * fbm(Q, f, 3, sd) - 1)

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

    def stitch_dash(along, pitch=.007, duty=.55):
        return (np.mod(along / pitch, 1) < duty).astype(np.float32)

    def edist(key, k):
        d = np.full(x.shape, 1.0, np.float32)
        if edges and edges.get(key) and k.any():
            from scipy.spatial import cKDTree
            d[k] = cKDTree(np.asarray(edges[key], np.float32)).query(P[k], k=1, workers=-1)[0]
        return d

    ALL = cov.copy()
    S1 = stain('stain1', ALL, 2.2, .05, .28)
    drip = smooth(.55, .8, fbm(P * A([1, 1, .08]), 26, 3, seed + 71))
    # 焼けの深さ：低い所（裾）、左の袖のまわり、大きなむら。縁の近さは素材ごとに足す
    lsl = np.exp(-np.sum((P - (J['l-shoulder'] * .45 + J['l-elbow'] * .55)) ** 2, -1) / .03)
    scorch_base = np.clip(smooth(.6, .15, z) * .55 + lsl * .8 + smooth(.62, .85, fbm(P, 4, 3, seed + 40)) * .5, 0, 1)

    def charred(c, k, de, depth=1.0, cr_scale=.35, edge_w=.035):
        """焼け焦げ：c を焦がし、ひび・縁の残り火を足す。返り値：色・高さ・粗さの差・焦げの度合い"""
        sc = np.clip(scorch_base * depth + smooth(edge_w, 0, de) * (.75 + .5 * vnoise(P, 40, seed + 41)), 0, 1)
        sc = smooth(.3, .8, sc + .25 * (n_mid - .5))
        crk = stain('mudcrack', k, cr_scale, .1, .35)                 # 乾いた泥のひび＝焼けて縮んだ割れ目
        flake = smooth(.45, .75, fbm(P, 60, 3, seed + 42))
        cc = lerp(c, CHAR * (.8 + .6 * flake[..., None]), sc * .92)
        cc = lerp(cc, srgb(0x3a3631) * (.8 + .4 * n_fine[..., None]), sc * flake * .45)   # 焦げの表の灰色の艶
        cc = cc * (1 - .6 * (crk * sc))[..., None]
        # 残り火：焼けた縁のすぐ内側（細い帯）と、焦げのひびの奥
        rim = (smooth(.006, .0015, de) * smooth(.0, .001, de) * smooth(.45, .75, vnoise(P, 45, seed + 45))
               * (.5 + .7 * vnoise(P, 160, seed + 43)))       # 途切れ途切れの細い火の線
        pockets = crk * smooth(.7, .95, sc) * smooth(.55, .8, fbm(P, 22, 2, seed + 44))
        em = np.clip(np.maximum(rim, pockets * .8), 0, 1) * sc
        h = -crk * sc * .0012 + flake * sc * .0003
        return cc, h, sc, em

    def ember_set(k, em, lo=.62):
        """残り火の目印と明るさ"""
        e = np.where(k, em, 0)
        glow[k] = np.maximum(glow[k], e[k])
        burn[k] = np.maximum(burn[k], np.where(e > .05, lo + (1 - lo) * e, 0)[k])

    # ---------------- 外套：焼け焦げた厚い革（主人公と同じ継ぎ目・縫い目）----------------
    ck = sel('coat')
    de = edist('coat', ck)
    ld = detail('leather', ck, .45, 1.0)
    lm = fbm(P, 11, 3, seed + 88)
    c = mottle(0x2b241f, 0x382d24) * ld[..., None] * (.7 + .7 * lm[..., None])
    rgh = .66 + .12 * (ld - 1) + .1 * (.5 - lm)
    hh = disp('leather', ck, .45) * .0006
    zb = J['coat-bot'][2]
    skirt = (z < zb + .01).astype(np.float32)
    cr_sk = ridged(P * A([1, 1, .18]), 16, seed + 81)
    crease = np.maximum(smooth(.9, .985, cr_sk) * skirt * .9, smooth(.93, .99, ridged(P, 24, seed + 83)) * (1 - skirt) * .55)
    edge_st = (np.abs(de - .0085) < .0007) * stitch_dash(x + y + z, .0065, .6)
    edge_gr = smooth(.0016, .0, np.abs(de - .0085))
    ang_sk = np.arctan2(x, -(y - J['skirt-c'][1]))
    rxy = np.hypot(x, y - J['skirt-c'][1])
    sd_ = np.full(x.shape, 9.0, np.float32)
    for a0 in np.radians([-115, -62, 62, 115]):
        sd_ = np.minimum(sd_, np.abs(np.angle(np.exp(1j * (ang_sk - a0)))) * rxy)
    sdist = np.where(skirt > 0, sd_, 9.0)
    seam_gr = smooth(.0022, .0, sdist)
    seam_st = (np.abs(sdist - .0055) < .0007) * stitch_dash(z, .0065, .6)
    pol = np.clip(smooth(.4, .85, N[..., 2]) * smooth(1.6, 1.8, z) + smooth(.006, 0, de) * .5, 0, 1)
    LIGHT = srgb(0x5a4c40)
    c = c * (1 - .55 * crease[..., None])
    c = lerp(c, c * 1.5 + LIGHT * .04, pol * .45)
    c = c * (1 - .5 * np.maximum(seam_gr, edge_gr)[..., None])
    c = lerp(c, srgb(0x3a332b), np.maximum(seam_st, edge_st).astype(np.float32) * .7)
    c, h2, sc, em = charred(c, ck, de, 1.0, .35)
    cav = smooth(.75, .35, ao)
    dust = np.clip(cav * .5 + crease * .3 + ash * 1.1, 0, 1) * smooth(.35, .65, fbm(P, 20, 3, seed + 87))
    c = lerp(c, ASH * .75, dust * .65)
    c = lerp(c, c * .6, drip * .3)
    rgh = rgh - .08 + .15 * crease + .15 * dust + .1 * sc - .15 * pol
    hh = hh - crease * .0009 - np.maximum(seam_gr, edge_gr) * .0007 + np.maximum(seam_st, edge_st) * .0003 + h2
    put('coat', c, hh, np.clip(rgh, .35, .85), .2 + .45 * sc)    # 焦げは反射を黒く沈める（白っぽい照り返しで灰色の粘土に見えないように）
    ember_set(ck, em)

    # ---------------- 頭巾と肩掛け：焼けた麻布。顔のまわりの内側は真っ黒。冠の食い込みから乾いた血と煤 ----------------
    hk = sel('hood')
    dh = edist('hood', hk)
    d1 = detail('hood', hk, .45, 1.0)
    c = mottle(0x302d29, 0x35312c) * d1[..., None] * detail('wool', hk, .9, .45)[..., None]
    fray = np.clip(smooth(.007, 0, dh) * (.5 + .7 * vnoise(P, 300, seed + 76)), 0, 1)
    c = lerp(c, c * 1.3 + .003, fray * .4)
    E0 = (J['l-eye'] + J['r-eye']) / 2
    hseam = smooth(.0025, .0, np.abs(x)) * (z > E0[2] + .03)
    hst = (np.abs(np.abs(x) - .005) < .0008) * (z > E0[2] + .03) * stitch_dash(y + z, .007)
    c = c * (1 - .45 * hseam[..., None])
    c = lerp(c, srgb(0x3a362f), hst * .5)
    c, h2, sc, em = charred(c, hk, dh, .7, .3, .05)
    c = lerp(c, ASH * .55, (ash * smooth(.4, .7, fbm(P, 20, 3, seed + 77))) * .4)
    # 冠：締めつけられた帯の上下に煤、食い込んだ歯から下へ乾いた血の筋
    CC, CN = J['crown-c'], J['crown-n']
    hcr = np.sum((P - CC) * CN, -1)
    rr_ = np.linalg.norm((P - CC) - hcr[..., None] * CN, axis=-1)
    near = smooth(.22, .14, rr_)
    soot = near * np.exp(-((hcr - .004) / .045) ** 2)
    c = lerp(c, SOOT, soot * .7)
    streak = smooth(.55, .85, fbm(P * A([1, 1, .07]), 70, 2, seed + 78)) * near * smooth(-.11, -.03, hcr) * smooth(-.01, -.03, hcr)
    c = lerp(c, srgb(0x23100b), streak * .75)
    E = E0
    hc = A([0, J['head'][1], E[2] - .02])
    to_c = hc - P
    dist = np.linalg.norm(to_c, axis=-1)
    inner = (np.sum(N * to_c, -1) > 0).astype(np.float32)
    dark = np.maximum(inner * smooth(.3, .12, dist), smooth(.13, .07, dist))
    c = c * (1 - .97 * dark[..., None])
    em = em * (1 - dark)
    put('hood', c, disp('hood', hk, .45) * .0016 + disp('wool', hk, .9) * .0006 - hseam * .0008 + h2, np.clip(.95 - .1 * streak, 0, 1),
        np.maximum(smooth(.5, .9, dark), .22 + .4 * sc))
    ember_set(hk, em)

    # ---------------- 覆面：焦げた編み地。顔の闇に溶ける ----------------
    mk = sel('mask')
    c = mottle(0x2c2a26, 0x34302a) * detail('mask', mk, .7, 1.2)[..., None]
    fd = np.linalg.norm(P - hc, axis=-1)
    md = np.maximum(smooth(.27, .15, fd), smooth(E[2] - .09, E[2] - .03, z))
    c = lerp(c, CHAR, smooth(.5, .8, fbm(P, 30, 3, seed + 50)) * .6)
    c = c * (1 - .97 * md)[..., None]
    put('mask', c, disp('mask', mk, .7) * .0012, .95, np.maximum(smooth(.5, .9, md), .25))

    # ---------------- 顔と目：真っ黒の闇 ----------------
    put('skin', srgb(0x020202), 0, 1.0, 1.0)
    put('eyew', srgb(0x010101), 0, 1.0, 1.0)

    # ---------------- 炭の左腕：亀甲に割れた炭。割れ目の奥に残り火 ----------------
    ak = sel('char')
    bk_ = detail('bark', ak, .5, 1.0)
    bd = disp('bark', ak, .5)
    plate = smooth(.75, 1.15, bk_)                                   # 板の表（明るい）
    gap = smooth(.88, .6, bk_) * smooth(.4, .6, fbm(P, 14, 2, seed + 53) + .25)   # 割れ目（暗い所）。ところどころ閉じる
    el, wr_, sh = J['l-elbow'], J['l-hand'], J['l-shoulder']
    along = np.clip(np.sum((P - sh) * (wr_ - sh), -1) / float(np.sum((wr_ - sh) ** 2)), 0, 1.3)   # 肩 0 → 手首 1
    hot = smooth(.3, .9, along)                                      # 手に近いほど熱い
    c = lerp(CHAR, srgb(0x4e4840), plate * .8) * (.85 + .3 * n_mid[..., None])
    c = lerp(c, srgb(0x7a746a), plate * smooth(.6, .9, fbm(P, 90, 2, seed + 51)) * .4)  # 炭の銀の艶
    em = np.clip(gap * (.35 + .65 * hot) * (.6 + .6 * fbm(P, 30, 2, seed + 52)), 0, 1)
    c = lerp(c, srgb(0x1a0703), gap * .8)
    put('char', c, bd * .006, np.clip(.62 - .2 * plate, .3, .9), .35 + .25 * plate)
    if ak.any():
        burn[ak] = .42
    ember_set(ak, em, .66)

    # 鉤爪：黒い角質。付け根に残り火
    kk = sel('claw')
    c = srgb(0x0c0a09) * (.8 + .4 * n_mid[..., None])
    put('claw', c, n_fine * .0002, .28, .1)
    if kk.any():
        burn[kk] = .42

    # ---------------- ズボン・胴着・覆面以外の布と革：主人公と同じ、黒く焼けて ----------------
    tk = sel('trou')
    c = mottle(0x34322e, 0x3a3733) * detail('trou', tk, .7, 1.3)[..., None]
    c, h2, sc, em = charred(c, tk, np.ones_like(x), .6, .3)
    put('trou', c, disp('trou', tk, .7) * .001 + h2, .9, .22 + .4 * sc)

    lk = sel('boot', 'glove', 'belt', 'leather')
    ldd = detail('leather', lk, .6, 1.4)
    lh = disp('leather', lk, .6)
    ed = edge_dist(cov.copy(), 12)
    scuff = smooth(.6, .8, fbm(P, 60, 3, seed + 33))

    def leather(base, alt, rough0=.62, wear=1.0, kk=None):
        c = mottle(base, alt) * ldd[..., None]
        burnish = smooth(4, 0, ed)
        c = c * (1 - .3 * burnish[..., None])
        c = lerp(c, c * 1.4 + .008, scuff * .3 * wear)
        c, h2, sc, em = charred(c, kk, np.ones_like(x), .55, .25)
        return c, lh * .0012 - burnish * .0003 + h2, rough0 - .15 * scuff * wear + .1 * sc, .2 + .4 * sc

    for nm, base, alt, r0 in (('boot', 0x2a1f18, 0x32251b, .6), ('glove', 0x2b2119, 0x33271d, .6),
                              ('leather', 0x2f241c, 0x372a21, .55), ('belt', 0x251c16, 0x2b211a, .58)):
        k = sel(nm)
        if not k.any():
            continue
        c, h, r, mt = leather(base, alt, r0, 1.0, k)
        c = lerp(c, ASH * .5, ash * .35)
        put(nm, c, h, r, mt)

    vk = sel('vest')
    c = mottle(0x3a2a20, 0x443127) * detail('oldleather', vk, .7, 1.3)[..., None]
    c, h2, sc, em = charred(c, vk, np.ones_like(x), .4, .3)
    put('vest', c, disp('oldleather', vk, .7) * .001 + h2, .62, .2 + .4 * sc)

    # ---------------- 金具・鉄の冠：鎚で打った黒い鉄、煤と錆 ----------------
    for nm, base in (('metal', 0x2c2a27), ('iron', 0x151413)):
        k = sel(nm)
        if not k.any():
            continue
        rp = ph('rust', 'Diffuse', k, .3, gray=False)
        rr = ph('rust', 'Rough', k, .3)
        rust = smooth(.5, .75, rr) * .7
        ham = smooth(.35, .75, vnoise(P, 160, seed + 60))           # 鎚の打ち跡のむら
        c = srgb(base) * (.75 + .4 * ham[..., None]) * (.85 + .3 * n_fine[..., None])
        c = lerp(c, rp * .12, rust * .6)
        worn = smooth(.006, .0, ed) * .25
        c = lerp(c, srgb(0x4a4844), worn)
        put(nm, c, disp('rust', k, .3) * .0007 - ham * .0003, .5 + .35 * rust, .75 - .5 * rust)

    # ---------------- 黒い長剣：黒い鋼。長い研ぎの筋 ----------------
    bk2 = sel('blade')
    if bk2.any():
        ax = J['sword-ax'] if 'sword-ax' in J else A([0, -1, 0], np.float32)
        al = np.sum(P * ax, -1)
        streaks = fbm(np.stack([al * .05, x * 6, y * 6 + z * 6], -1), 40, 2, seed + 61)
        c = srgb(0x0d0d0f) * (.8 + .35 * streaks[..., None]) * (.9 + .2 * n_fine[..., None])
        c = lerp(c, srgb(0x2a2724), smooth(.004, .0, ed) * .4)
        put('blade', c, streaks * .0002, .26 + .12 * streaks, .92)

    # ---------------- 灯：焼けた木の枠と黒い鉄。硝子は煤けて黒い ----------------
    lk2 = sel('lamp')
    if lk2.any():
        wd = detail('wood', lk2, .4, 1.2)
        c = mottle(0x2a2019, 0x30251c) * wd[..., None]
        c, h2, sc, em = charred(c, lk2, np.ones_like(x), .9, .2)
        c = lerp(c, ASH * .45, ash * .5)
        put('lamp', c, h2, .7, .25 + .4 * sc)
    put('glass', srgb(0x0b0a0d) * (.8 + .4 * n_mid[..., None]), 0, .45, .3)

    # 陰を色に焼き込む。残り火は陰の上から足す（光る物は陰に沈まない）
    out = col * (.2 + .8 * ao[..., None]) ** 1.15
    g = np.clip(glow, 0, 1)
    EC = lerp(lerp(srgb(0x2a0602), srgb(0x8a2a08), smooth(0, .55, g)), srgb(0xc8641e), smooth(.6, 1, g))
    out = lerp(out, EC, smooth(.05, .45, g) * .9)
    return out, hgt, rough, metal, burn
