"""主人公の質感の描き方（素材ごと）。texture.bake_maps が焼いた「位置・法線・素材・陰」から、
色（albedo）・高さ（→法線の絵）・粗さ・金属らしさを一画素ずつ決める。
寸法はすべてメートル。体の目印 J（目・口・肩など）の位置から顔や刺し子の向きを決める"""
import numpy as np
from texture import vnoise, fbm, srgb, lerp, smooth, edge_dist, blur

A = np.asarray


def paint(R, names, J, seed=1):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    J = {k: A(v, np.float32) for k, v in J.items()}
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    # 共通のむら（大・中・小）
    n_big = fbm(P, 5, 3, seed)
    n_mid = fbm(P, 38, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    # 糸の向きの細かい筋（UV の画素の向き＝織りの縦糸・横糸の代わり）
    t_, s_ = np.mgrid[0:H, 0:W].astype(np.float32)
    S3 = np.stack([s_ * .5, t_ * .06, np.zeros_like(s_)], -1)
    thread = vnoise(S3, 1, seed + 3)
    S3b = np.stack([s_ * .06, t_ * .5, np.zeros_like(s_)], -1)
    thread2 = vnoise(S3b, 1, seed + 4)
    weave = (thread + thread2) * .5
    # 灰：上を向いた面に薄く積もる（灰の井戸を旅してきた）
    ash = np.clip(N[..., 2], 0, 1) ** 2 * smooth(.45, .75, fbm(P, 14, 3, seed + 21))
    # 裾の汚れ：地面に近いほど、泥と灰
    low = smooth(.55, .08, z) * smooth(.25, .65, fbm(P * A([1, 1, 3.5]), 9, 3, seed + 22) + smooth(.55, .1, z) * .5)
    ASH, MUD = srgb(0x8a857c), srgb(0x3e3328)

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

    # ---------------- 綿入れ（刺し子の縦の畝。袖は輪の畝）----------------
    cy = J['spine-1'][1] + .01
    ang = np.arctan2(x, -(y - cy))
    arc = ang * .17
    pitch = .045
    f = np.mod(arc / pitch, 1)
    d_line = np.minimum(f, 1 - f) * pitch
    zline = z
    # 袖：肩→肘→手首の線に沿った長さで輪の畝
    arm = np.zeros_like(x, bool)
    along = np.zeros_like(x)
    for sd in ('l', 'r'):
        a, b, c = J[f'{sd}-shoulder'], J[f'{sd}-elbow'], J[f'{sd}-hand']
        best = np.full(x.shape, 9.0, np.float32)
        for p0, p1, off in ((a, b, 0.0), (b, c, float(np.linalg.norm(b - a)))):
            v = p1 - p0
            L = float(np.linalg.norm(v))
            t = np.clip(((P - p0) @ v) / (L * L), 0, 1)
            d = np.linalg.norm(P - (p0 + t[..., None] * v), axis=-1)
            nb = d < best
            best = np.where(nb, d, best)
            along = np.where(nb & (np.sign(x) == (1 if sd == 'l' else -1)), off + t * L, along)
        arm |= (best < .085) & (np.abs(x) > abs(a[0]) - .015) & (np.sign(x) == (1 if sd == 'l' else -1))
    fa = np.mod(along / .05, 1)
    d_arm = np.minimum(fa, 1 - fa) * .05
    d_q = np.where(arm, d_arm, d_line)
    along_q = np.where(arm, ang * .1, zline)
    fq = np.where(arm, fa, f)
    groove = smooth(.0045, .0005, d_q)
    puff = np.sqrt(np.clip(np.sin(np.pi * fq), 0, 1))
    thr = (d_q < .0011) * stitch_dash(along_q, .008)
    gk = M == ids.get('gam', -9)
    zmin_g = float(z[gk].min()) if gk.any() else 0
    hem = smooth(zmin_g + .022, zmin_g + .016, z)     # 裾の縁取り（濃い布を巻いてある）
    c = mottle(0x5e5240, 0x6a5c47) * (1 - .25 * groove[..., None]) * (.93 + .07 * puff[..., None])
    c = c * (.94 + .1 * weave[..., None])
    c = lerp(c, srgb(0x8c7c5c), thr * .8)
    c = lerp(c, srgb(0x2f2720) * (.8 + .4 * n_mid[..., None]), hem)
    c = lerp(c, c * .6 + MUD * .4, smooth(.95, .55, z) * smooth(.4, .7, n_big) * .5)   # 下ほど汚れ
    c = lerp(c, ASH, ash * .35)
    h = puff * .0016 - groove * .0012 + weave * .0002 + thr * .0003
    put('gam', c, h, .93 - .06 * puff)

    # ---------------- ズボン（毛織・綾織）----------------
    twill = np.mod((s_ + t_) / 3.0, 1)
    tw = np.abs(twill - .5) * 2
    knee = np.zeros_like(x)
    for sd in ('l', 'r'):
        kd = np.linalg.norm(P - J[f'{sd}-knee'] + A([0, .05, 0]), axis=-1)
        knee = np.maximum(knee, smooth(.07, .02, kd))
    c = mottle(0x2f2b27, 0x3a342e) * (.92 + .12 * tw[..., None])
    c = lerp(c, srgb(0x4b443b), knee * .5 * n_mid)
    c = lerp(c, c * .5 + MUD * .5, low * .8)
    c = lerp(c, ASH * .7, low * smooth(.5, .8, n_mid) * .5)
    put('trou', c, tw * .00025 + n_mid * .0003, .95)

    # ---------------- 革（肌理・擦れ・縫い目）----------------
    grain = fbm(P, 700, 3, seed + 31)
    crack = smooth(.42, .38, vnoise(P, 260, seed + 32))
    isle = cov.copy()
    ed = edge_dist(isle, 10)

    def leather(base, alt, rough0=.6, stitch=True, wear=1.0):
        c = mottle(base, alt) * (.92 + .1 * grain[..., None])
        burn = smooth(3, 0, ed)                     # へり：磨かれて濃い
        c = c * (1 - .3 * burn[..., None])
        sti = ((np.abs(ed - 4.5) < .8) * stitch_dash(x + y + z, .006)) if stitch else 0 * x
        c = lerp(c, srgb(0x9c8a6a), sti * .7)
        scuff = smooth(.62, .8, fbm(P, 60, 3, seed + 33)) * wear
        c = lerp(c, c * 1.5 + .02, scuff * .5)
        h = grain * .00035 - crack * .00015 - burn * .0003 - sti * .0002
        r = rough0 + .15 * grain - .15 * scuff
        return c, h, r

    # 長靴：足首のしわ・靴底・爪先の擦れ・泥
    c, h, r = leather(0x33241a, 0x3d2b1e, .62, stitch=False, wear=.35)
    crease = smooth(.16, .12, z) * smooth(.06, .09, z) * (np.sin(z * 2 * np.pi / .011 + 5 * n_mid) * .5 + .5)
    sole = smooth(.026, .02, z)
    welt = (np.abs(z - .03) < .0012) * stitch_dash(x + y, .006)
    toe = smooth(-.4, -.8, N[..., 1]) * smooth(.08, .03, z)
    bk = M == ids.get('boot', -9)
    ztop_b = float(z[bk].max()) if bk.any() else 1
    cuff = smooth(ztop_b - .03, ztop_b - .02, z)
    c = c * (1 - .25 * crease[..., None])
    c = lerp(c, c * 1.4 + .008, toe * smooth(.4, .7, n_mid) * .5)
    c = lerp(c, srgb(0x1a1512) * (.8 + .4 * n_mid[..., None]), sole)
    c = lerp(c, srgb(0x7a6a50), welt * .7)
    c = lerp(c, c * 1.3, cuff * .5)
    mud = smooth(.16, .03, z) * smooth(.3, .6, fbm(P * A([1, 1, 2.5]), 30, 3, seed + 40) + smooth(.1, .02, z) * .6)
    c = lerp(c, MUD * (.6 + .4 * n_mid[..., None]), mud * .7)
    c = lerp(c, ASH * .6, mud * smooth(.6, .85, n_fine) * .25)
    put('boot', c, h - crease * .0006 + sole * 0, r + mud * .25 + sole * .2)

    # 手袋：柔らかく、関節が擦れて白っぽい
    c, h, r = leather(0x35281e, 0x3f2f22, .58, stitch=False, wear=.4)
    kn = np.zeros_like(x)
    for sd in ('l', 'r'):
        for fi in range(2, 6):
            for jn in (1, 2):
                q = J.get(f'{sd}-finger-{fi}-{jn}')
                if q is not None:
                    kn = np.maximum(kn, smooth(.012, .004, np.linalg.norm(P - q, axis=-1)))
    c = lerp(c, c * 1.6 + .02, kn * .6)
    put('glove', c, h + kn * np.sin(z * 900) * .0002, r - kn * .1)

    c, h, r = leather(0x4a3626, 0x5a4230, .55)
    put('leather', c, h, r)
    c, h, r = leather(0x3a2a1d, 0x45321f, .5)
    put('belt', c, h, r)

    # 金具：黒ずんだ鉄、錆
    rust = smooth(.55, .75, fbm(P, 120, 3, seed + 50))
    c = lerp(srgb(0x5d5a54) * (.8 + .4 * n_fine[..., None]), srgb(0x6b3c22), rust * .8)
    put('metal', c, rust * .0003, .4 + .4 * rust, .85 - .7 * rust)

    # ---------------- 襟巻き（赤い毛糸の畝編み）----------------
    rib = np.abs(np.mod(s_ / 4.0, 1) - .5) * 2
    fuzz = vnoise(P, 1400, seed + 60)
    c = mottle(0x6e2420, 0x5a1d1b) * (.8 + .25 * rib[..., None]) * (.9 + .15 * fuzz[..., None])
    c = lerp(c, srgb(0x8a4a3c), smooth(.55, .8, n_big) * .35)        # 色あせ
    c = lerp(c, ASH, ash * .3)
    put('scarf', c, rib * .0008 + fuzz * .0002, .97)

    # ---------------- 外套（厚い毛織。雨筋、裾の泥と灰、継ぎ当て）----------------
    felt = fbm(P, 160, 3, seed + 70)
    streak = fbm(P * A([1, 1, .12]), 30, 3, seed + 71)
    c = mottle(0x3b3631, 0x332e2a) * (.9 + .14 * felt[..., None]) * (.94 + .1 * weave[..., None])
    c = c * (.88 + .24 * streak[..., None])
    hem_c = smooth(.42, .18, z) * smooth(.3, .62, fbm(P * A([1, 1, 2]), 10, 3, seed + 72) + smooth(.32, .18, z) * .7)
    c = lerp(c, c * .55 + MUD * .45, hem_c * .9)
    c = lerp(c, ASH * .85, hem_c * smooth(.5, .75, n_mid) * .45)
    # 継ぎ当て：背中の左下。少し色の違う布を、粗い糸で縫い付けてある
    pc = A([-.11, .2, .82])
    u_ = (x - pc[0]) * .97 + (z - pc[2]) * .24
    v_ = -(x - pc[0]) * .24 + (z - pc[2]) * .97
    back = (y > .05) & (N[..., 1] > -.2)
    inp = back & (np.abs(u_) < .075) & (np.abs(v_) < .06)
    bord = back & (np.abs(np.maximum(np.abs(u_) - .075, np.abs(v_) - .06)) < .0018)
    bstitch = back & (np.abs(np.maximum(np.abs(u_) - .068, np.abs(v_) - .053)) < .0012) & (stitch_dash(u_ + v_, .009) > 0)
    c = np.where(inp[..., None], mottle(0x4a4038, 0x3f372f) * (.9 + .14 * felt[..., None]), c)
    c = lerp(c, c * .5, bord.astype(np.float32))
    c = lerp(c, srgb(0x8a7c64), bstitch.astype(np.float32) * .8)
    c = lerp(c, ASH, ash * .5)
    put('cloak', c, felt * .0005 + weave * .00025 + inp * .0006 - bord * .0004, .95 - .05 * hem_c)

    # ---------------- 頭巾と肩掛け ----------------
    c = mottle(0x35302c, 0x3d3631) * (.9 + .14 * felt[..., None]) * (.94 + .1 * weave[..., None])
    c = lerp(c, c * 1.35 + .01, smooth(4, 0, ed) * .6)     # 縁の擦り切れ（明るい）
    c = lerp(c, ASH, ash * .55)
    put('hood', c, felt * .0005 + weave * .00025, .95)

    # ---------------- 肌（顔と首）----------------
    E = (J['l-eye'] + J['r-eye']) / 2
    ax = np.abs(x)
    fx = x                      # 横
    fz = z - E[2]               # 目の高さから上下
    fwd = -(y - E[1])           # 目の位置より前へ
    front = smooth(-.1, .5, -N[..., 1])
    skin = mottle(0xb08468, 0xa77a5f, .7)
    # 赤み：頬・鼻・耳。目の下の影。
    cheek = smooth(.03, .0, np.abs(np.hypot(ax - .036, fz + .028) - 0)) * front
    nose = smooth(.018, 0, np.hypot(fx, fz + .03)) * smooth(-.02, .0, fwd)
    ear = smooth(.02, .065, ax) * smooth(.06, .03, np.abs(fz + .01)) * smooth(.3, .7, np.abs(N[..., 0]))
    red = np.clip(cheek * .5 + nose * .7 + ear * .5, 0, 1) * (.7 + .5 * n_mid)
    skin = lerp(skin, srgb(0xa86452), red * .45)
    under = smooth(.016, .004, np.hypot(ax - .031, (fz + .013) * 1.6)) * front
    skin = lerp(skin, srgb(0x6e5048), under * .35)
    # 唇
    mz = J['mouth'][2] - .004
    lipw = .024
    lip = smooth(lipw, lipw - .004, ax) * smooth(.008, .004, np.abs(z - mz) + ax * ax * 3) * front * smooth(.008, .02, fwd)
    skin = lerp(skin, srgb(0x8e5248) * (.9 + .2 * n_fine[..., None]), lip * .75)
    # 無精ひげ：顎・頬の下・鼻の下（唇は除く）
    beard_zone = (smooth(E[2] - .035, E[2] - .05, z) * smooth(J['jaw'][2] - .03, J['jaw'][2] - .005, z)
                  * smooth(.075, .055, ax) * (1 - lip) * smooth(-.07, -.03, fwd))
    stub = smooth(.45, .8, vnoise(P, 2600, seed + 80)) * beard_zone
    skin = lerp(skin, srgb(0x3a2e28), beard_zone * .22 + stub * .45)
    # 眉：目の上。外へ向かって細くなる。毛の流れ（外向き）の筋
    bx = ax - .006
    bz = E[2] + .0165 + .0045 * np.clip(1 - ((ax - .03) / .03) ** 2, 0, 1)
    bth = .0055 * smooth(.064, .02, ax) + .0016
    strand = vnoise(np.stack([x * 900, (z - x * .3) * 4000 * 0 + z * 2600, y * 0], -1), 1, seed + 81)
    brow = smooth(bth, bth * .4, np.abs(z - bz)) * smooth(.004, .012, bx) * smooth(.064, .05, ax) * front
    brow *= .6 + .6 * strand
    HAIR = srgb(0x231a15)
    skin = lerp(skin, HAIR, np.clip(brow, 0, 1) * .97)
    # 髪の生え際（頭巾の下に見える前髪の付け根）。横は揉み上げ、後ろは襟足まで
    # 前髪：ゆるい房が少し垂れ、毛先は細い筋になってほどける
    lock = vnoise(np.stack([x * 60, x * 0, x * 0 + 3.3], -1), 1, seed + 84)
    wisp = vnoise(np.stack([x * 1800, z * 90, x * 0], -1), 1, seed + 85)
    zh = E[2] + .05 - 4 * x * x - .008 * lock
    hair_f = smooth(zh - .002 - .009 * wisp, zh + .006, z)
    side = smooth(.055, .07, ax) * smooth(E[2] - .02, E[2] + .0, z) * smooth(E[1] + .055, E[1] + .075, y)
    backh = smooth(E[1] + .08, E[1] + .1, y) * smooth(J['jaw'][2] - .02, J['jaw'][2], z)
    hairm = np.clip(np.maximum(np.maximum(hair_f, side), backh), 0, 1)
    hs = vnoise(np.stack([x * 1500, y * 1500, z * 200], -1), 1, seed + 82)
    hairc = HAIR * (.7 + .6 * hs[..., None])
    skin = lerp(skin, hairc, hairm * (.85 + .15 * n_fine))
    # 古い傷：右の頬に一筋
    sc_d = np.abs((fx + .045) * .8 - (fz + .03) * .6)
    scar = smooth(.0013, .0003, sc_d) * smooth(.016, .008, np.hypot(fx + .045, fz + .03)) * front * (x < 0)
    skin = lerp(skin, srgb(0xc49a88), scar * .45)
    pores = vnoise(P, 3200, seed + 83)
    skin = skin * (.96 + .06 * pores[..., None])
    hs_h = hairm * hs * .0004
    put('skin', skin, pores * .00008 - scar * .0002 + hs_h + brow * .0001,
        .55 - .1 * nose + .2 * hairm + .1 * beard_zone - .15 * lip)

    # ---------------- 目（白目・虹彩・瞳）----------------
    c = np.zeros_like(P)
    rr = np.zeros_like(x)
    for sd, sg in (('l', 1), ('r', -1)):
        ce = J[f'{sd}-eye']
        g = J[f'{sd}-eye-target'] - ce
        g = g / np.linalg.norm(g)
        d = P - ce
        dn = d / (np.linalg.norm(d, axis=-1, keepdims=True) + 1e-9)
        th = np.arccos(np.clip(dn @ g, -1, 1))
        side_ = np.sign(x) == sg
        ref = np.cross(g, A([0, 0, 1]))
        phi = np.arctan2((np.cross(g, dn)) @ A([0, 0, 1]), dn @ ref)
        rad = vnoise(np.stack([np.cos(phi) * 6, np.sin(phi) * 6, th * 30], -1), 4, seed + 90)
        sclera = lerp(srgb(0xd6cbbd), srgb(0xb98f80), smooth(.9, 1.4, th))
        iris = lerp(srgb(0x4a3a2a), srgb(0x6e5a3e), rad) * (1 - .5 * smooth(.38, .48, th))[..., None]
        e = lerp(sclera, iris, smooth(.5, .46, th))
        e = lerp(e, srgb(0x080706), smooth(.19, .16, th))
        c = np.where(side_[..., None], e, c)
    put('eyew', c, 0, .08)

    # 陰を色に焼き込む（携帯では陰の計算を省けるので、絵に描いておく）
    out = col * (.28 + .72 * ao[..., None])
    return out, hgt, rough, metal
