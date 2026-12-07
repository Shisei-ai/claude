"""主人公の質感の描き方（素材ごと）。texture.bake_maps が焼いた「位置・法線・素材・陰」から、
色（albedo）・高さ（→法線の絵）・粗さ・金属らしさを一画素ずつ決める。

写真の質感（Poly Haven、CC0。fetch_tex.py が取ってくる）を三方向から貼り、
- 色は写真の「明るさのむら」（織り目・しわ・毛羽）だけを借りて、主人公の色に染め直す
- 写真の高さ（displacement）は凹凸に足す
- しみのある漆喰・打ち放しの床の写真は、汚れ・しみの形の型として使う
その上に、裾の泥・雨筋・擦り切れ・焦げ穴・灰などを、体のどこにあるかから描き足す。
寸法はすべてメートル"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth, edge_dist

A = np.asarray


def paint(R, names, J, seed=1, tex=None, edges=None):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    J = {k: A(v, np.float32) for k, v in J.items()}
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    sel = lambda *ns: np.isin(M, [ids[n] for n in ns if n in ids])
    # 共通のむら（大・中・小）
    n_big = fbm(P, 5, 3, seed)
    n_mid = fbm(P, 38, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    ash = np.clip(N[..., 2], 0, 1) ** 2 * smooth(.4, .7, fbm(P, 14, 3, seed + 21))      # 上を向いた面に積もる灰
    ASH, MUD, GRIME = srgb(0x8a857c), srgb(0x3b3026), srgb(0x1e1a14)
    ed = edge_dist(cov.copy(), 12)                                                      # 島の縁からの距離（画素）

    # ---------- 写真の質感 ----------
    def ph(name, kind, k, scale=1.0, gray=True, off=(0, 0, 0)):
        size = json.load(open(tex[(name, 'info')]))['size_m'][0] * scale
        img = X.load_img(tex[(name, kind)], gray=gray)
        out = np.ones((H, W, 3) if not gray else (H, W), np.float32)
        out[k] = X.tri_sample(img, P[k], N[k], size, offset=off)
        return out

    def detail(name, k, scale=1.0, contrast=1.0):
        """写真の明るさのむら（平均 1）。色は捨てて、織り目・しわ・毛羽だけを使う"""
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
        """写真の中の、平均より暗いところ＝しみ"""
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

    ALL = cov.copy()
    # しみの型：大きなしみ（床の写真）と、まだらな色あせ（漆喰の写真）。場所ごとにずらして同じ形が並ばないように
    S1 = stain('stain1', ALL, 2.2, .05, .28)
    S2 = stain('stain2', ALL, 1.4, .02, .2, off=(.37, .11, .53))
    # 垂れた汚れの筋（雨・泥水）：縦に長いむら
    drip = smooth(.55, .8, fbm(P * A([1, 1, .08]), 26, 3, seed + 71))
    # 裾の泥：地面に近いほど濃く、上の縁は不揃い。少し上には泥はね
    mud_band = smooth(.62, .3, z + .12 * fbm(P * A([1, 1, 2]), 8, 3, seed + 72))
    splat = smooth(.8, .86, vnoise(P, 90, seed + 73)) * smooth(.9, .55, z)
    # 焦げ・擦り切れの穴のような黒い点（裾と肩掛けに）
    burn = smooth(.81, .85, vnoise(P, 22, seed + 74)) * smooth(.95, .2, z + .3 * (z > 1.2))

    def dirty(c, k_mud=1.0, k_grime=1.0, k_ash=.5):
        c = lerp(c, c * .35 + GRIME * .3, S1 * .95 * k_grime)
        c = lerp(c, c * .85 + srgb(0x5a4a34) * .2, S2 * .55 * k_grime)
        c = lerp(c, c * .55 + GRIME * .2, drip * .45 * k_grime)
        c = lerp(c, c * .4 + MUD * .55, mud_band * .9 * k_mud)
        c = lerp(c, MUD * (.7 + .4 * n_fine[..., None]), splat * .7 * k_mud)
        c = lerp(c, ASH * .9, ash * k_ash)
        return c

    # ---------------- 外套：使い込んだ厚い革 ----------------
    # 革らしさは「色」より「光り方」で決まる：擦れて磨かれたところは艶が出て明るく、しわの溝と縫い目は暗く艶がない。
    # 縁から少し内側に一本の縫い目（縁かがり）が走り、何枚かの革を縫い合わせた継ぎ目がある
    ck = sel('coat')
    ld = detail('leather', ck, .45, .55)
    # 革のむら：場所ごとに油の抜け方が違い、まだらに明るい・暗い
    lm = fbm(P, 11, 3, seed + 88)
    c = mottle(0x28221e, 0x2f261f) * ld[..., None] * (.8 + .45 * lm[..., None])
    rgh = .64 + .12 * (ld - 1) + .1 * (.5 - lm)
    hh = disp('leather', ck, .45) * .0006
    zb = J['coat-bot'][2]
    skirt = (z < zb + .01).astype(np.float32)                         # 裾の部分（腰から下）
    ridged = lambda Q, f, sd: 1 - np.abs(2 * fbm(Q, f, 3, sd) - 1)
    # しわ：裾は縦に長く、肘は横に、胴は細かく不揃いに
    cr_sk = ridged(P * A([1, 1, .18]), 16, seed + 81)
    elb = np.zeros_like(x)
    for sd in ('l', 'r'):
        elb = np.maximum(elb, smooth(.12, .03, np.linalg.norm(P - J[f'{sd}-elbow'], axis=-1)))
    cr_el = ridged(P * A([.3, .3, 1]), 45, seed + 82)
    cr_to = ridged(P, 24, seed + 83)
    crease = np.maximum.reduce([smooth(.9, .985, cr_sk) * skirt * .9, smooth(.86, .98, cr_el) * elb,
                                smooth(.93, .99, cr_to) * (1 - skirt) * .55])
    ridge_hi = np.maximum.reduce([smooth(.6, .85, cr_sk) * skirt, smooth(.6, .85, cr_el) * elb]) * (1 - crease)
    # 縁からの距離（実際の布の縁。UV の切れ目ではない）
    de = np.full(x.shape, 1.0, np.float32)
    if edges and edges.get('coat'):
        from scipy.spatial import cKDTree
        de[ck] = cKDTree(np.asarray(edges['coat'], np.float32)).query(P[ck], k=1, workers=-1)[0]
    edge_wear = smooth(.006, .0, de) * (.6 + .6 * vnoise(P, 160, seed + 84))
    edge_st = (np.abs(de - .0085) < .0007) * stitch_dash(x + y + z, .0065, .6)
    edge_gr = smooth(.0016, .0, np.abs(de - .0085))
    # 継ぎ目：裾は縦に（前の左右・脇・後ろ）、胴は脇と背中の真ん中。両側に縫い目が並ぶ
    ang_sk = np.arctan2(x, -(y - J['skirt-c'][1]))
    rxy = np.hypot(x, y - J['skirt-c'][1])
    sd_ = np.full(x.shape, 9.0, np.float32)
    for a0 in np.radians([-115, -62, 62, 115]):
        sd_ = np.minimum(sd_, np.abs(np.angle(np.exp(1j * (ang_sk - a0)))) * rxy)
    ang_to = np.arctan2(x, -(y - J['spine-1'][1]))
    rto = np.hypot(x, y - J['spine-1'][1])
    st_ = np.full(x.shape, 9.0, np.float32)
    for a0 in np.radians([-100, 100, 180]):
        st_ = np.minimum(st_, np.abs(np.angle(np.exp(1j * (ang_to - a0)))) * rto)
    arm_side = np.zeros_like(x)
    for sd in ('l', 'r'):
        arm_side = np.maximum(arm_side, smooth(-.02, .01, np.abs(x) - abs(float(J[f'{sd}-shoulder'][0]))))
    torso_ok = (1 - skirt) * (1 - arm_side) * (z > zb + .02)
    sdist = np.where(skirt > 0, sd_, np.where(torso_ok > 0, st_, 9.0))
    seam_gr = smooth(.0022, .0, sdist)
    seam_st = (np.abs(sdist - .0055) < .0007) * stitch_dash(z, .0065, .6)
    # 磨かれたところ：肩の上・肘・腰の前（手が触れる）・縁
    pol = np.clip(smooth(.4, .85, N[..., 2]) * smooth(1.25, 1.45, z) + elb * .7 * (1 - crease)
                  + smooth(.16, .05, np.hypot(np.abs(x) - .17, z - J['coat-bot'][2] + .06)) * .6 + edge_wear * .8, 0, 1)
    scr = smooth(.92, .97, ridged(P * A([1, 1, 3.5]) + 3, 70, seed + 85)) * smooth(.5, .8, fbm(P, 9, 2, seed + 86))  # 引っかき傷
    LIGHT = srgb(0x6b5a48)
    c = c * (1 - .55 * crease[..., None])
    c = lerp(c, c * 1.35 + LIGHT * .04, ridge_hi * .5)
    c = lerp(c, c * 1.6 + LIGHT * .05, pol * .55)
    c = lerp(c, LIGHT * .55, scr * .5)
    c = c * (1 - .5 * np.maximum(seam_gr, edge_gr)[..., None])
    c = lerp(c, srgb(0x4d4337), np.maximum(seam_st, edge_st).astype(np.float32) * .85)
    # 継ぎ当て：背中の左下。色の違う革を、太い糸で縫い付けてある
    pc = A([-.1, .2, .78])
    u_ = (x - pc[0]) * .97 + (z - pc[2]) * .24
    v_ = -(x - pc[0]) * .24 + (z - pc[2]) * .97
    back = (y > .08) & (N[..., 1] > .2)
    inp = back & (np.abs(u_) < .075) & (np.abs(v_) < .06)
    bord = back & (np.abs(np.maximum(np.abs(u_) - .075, np.abs(v_) - .06)) < .0015)
    bstitch = back & (np.abs(np.maximum(np.abs(u_) - .067, np.abs(v_) - .052)) < .0011) & (stitch_dash(u_ + v_, .008) > 0)
    c = np.where(inp[..., None], mottle(0x231d19, 0x2a221c) * ld[..., None], c)
    c = lerp(c, c * .4, bord.astype(np.float32))
    c = lerp(c, srgb(0x5a4f40), bstitch.astype(np.float32) * .85)
    # 汚れ：水じみ・垂れ筋・裾の泥。溝と陰には灰と埃がたまって白っぽく、艶が消える
    cav = smooth(.75, .35, ao) * (1 - pol)
    c = lerp(c, c * .55 + GRIME * .15, S1 * .7)
    c = lerp(c, c * .7, drip * .35)
    c = lerp(c, c * .45 + MUD * .5, mud_band * .85)
    c = lerp(c, MUD * (.7 + .4 * n_fine[..., None]), splat * .6)
    dust = np.clip(cav * .6 + crease * .35 + ash * .9, 0, 1) * smooth(.35, .65, fbm(P, 20, 3, seed + 87))
    c = lerp(c, ASH * .55, dust * .45)
    rgh = rgh + .2 * crease + .25 * dust + .2 * mud_band + .12 * S1 - .18 * pol - .06 * ridge_hi
    hh = (hh - crease * .0009 + ridge_hi * .0003 - np.maximum(seam_gr, edge_gr) * .0007
          + np.maximum(seam_st, edge_st) * .0003 + inp * .0012 - bord * .0006 - scr * .0002)
    put('coat', c, hh, np.clip(rgh, .4, .95))

    # ---------------- 頭巾と肩掛け：細かい麻布。顔のまわりの内側は真っ黒 ----------------
    hk = sel('hood')
    d1 = detail('hood', hk, .45, .6)
    c = mottle(0x2b2b28, 0x302e2a) * d1[..., None] * detail('wool', hk, .9, .45)[..., None]
    dh = np.full(x.shape, 1.0, np.float32)
    if edges and edges.get('hood'):
        from scipy.spatial import cKDTree
        dh[hk] = cKDTree(np.asarray(edges['hood'], np.float32)).query(P[hk], k=1, workers=-1)[0]
    fray = np.clip(smooth(.007, 0, dh) * (.5 + .7 * vnoise(P, 300, seed + 76)), 0, 1)
    c = lerp(c, c * 1.35 + .004, fray * .5)
    # 頭頂の縫い目（二枚の布を真ん中で縫い合わせた線）
    E0 = (J['l-eye'] + J['r-eye']) / 2
    hseam = smooth(.0025, .0, np.abs(x)) * (z > E0[2] + .03)
    hst = (np.abs(np.abs(x) - .005) < .0008) * (z > E0[2] + .03) * stitch_dash(y + z, .007)
    c = c * (1 - .45 * hseam[..., None])
    c = lerp(c, srgb(0x4a463d), hst * .6)
    c = dirty(c, k_mud=.3, k_grime=.35, k_ash=.15)   # 大きな雲のようなしみは、塊の陰に見えて粘土っぽくなるので控えめに
    c = lerp(c, srgb(0x0c0a08), burn * .6)
    E = (J['l-eye'] + J['r-eye']) / 2
    hc = A([0, J['head'][1], E[2] - .02])
    to_c = hc - P
    dist = np.linalg.norm(to_c, axis=-1)
    inner = (np.sum(N * to_c, -1) > 0).astype(np.float32)               # 法線が頭のほうを向く＝内側の面
    dark = inner * smooth(.3, .12, dist)
    dark = np.maximum(dark, smooth(.13, .07, dist))                     # 縁のすぐ内も
    c = c * (1 - .97 * dark[..., None])
    # 黒い色でも、光沢のない素材は斜めの光を 4% ほど返して灰色の卵のように浮く。
    # 「金属」扱いにすると、返す光の色＝素材の色（黒）になり、光をまったく返さない闇になる
    put('hood', c, disp('hood', hk, .45) * .0016 + disp('wool', hk, .9) * .0006 - hseam * .0008 + hst * .0003, .97, smooth(.5, .9, dark))

    # ---------------- 覆面：編み地。目のすぐ下は闇に溶ける ----------------
    mk = sel('mask')
    c = mottle(0x2c2a26, 0x34302a) * detail('mask', mk, .7, 1.2)[..., None]
    c = lerp(c, c * .7, smooth(.035, .0, np.hypot(x * .8, z - J['mouth'][2] + .008)) * .5)   # 口元：息で湿って濃い
    c = dirty(c, k_mud=0, k_grime=.6, k_ash=.3)
    fd = np.linalg.norm(P - hc, axis=-1)
    md = np.maximum(smooth(.27, .15, fd), smooth(E[2] - .09, E[2] - .03, z))
    c = c * (1 - .97 * md)[..., None]   # 頭巾の中は闇
    put('mask', c, disp('mask', mk, .7) * .0012, .98, smooth(.5, .9, md))

    # ---------------- 顔と目：真っ黒（頭巾の奥の闇。光も返さない）----------------
    put('skin', srgb(0x020202), 0, 1.0, 1.0)
    put('eyew', srgb(0x010101), 0, 1.0, 1.0)

    # ---------------- ズボン：厚い綾織 ----------------
    tk = sel('trou')
    knee = np.zeros_like(x)
    for sd in ('l', 'r'):
        kd = np.linalg.norm(P - J[f'{sd}-knee'] + A([0, .05, 0]), axis=-1)
        knee = np.maximum(knee, smooth(.08, .02, kd))
    c = mottle(0x35332f, 0x3b3731) * detail('trou', tk, .7, 1.3)[..., None]
    c = lerp(c, c * 1.4 + .01, knee * .5 * n_mid)
    c = dirty(c, k_mud=1.2)
    put('trou', c, disp('trou', tk, .7) * .001 + knee * n_mid * .0004, .95)

    # ---------------- 革：しわの写真＋擦れ・磨かれた縁・泥 ----------------
    lk = sel('boot', 'glove', 'belt', 'leather')
    ld = detail('leather', lk, .6, 1.4)
    lh = disp('leather', lk, .6)
    scuff = smooth(.6, .8, fbm(P, 60, 3, seed + 33))

    def leather(base, alt, rough0=.62, wear=1.0):
        c = mottle(base, alt) * ld[..., None]
        burnish = smooth(4, 0, ed)
        c = c * (1 - .3 * burnish[..., None])
        c = lerp(c, c * 1.45 + .012, scuff * .35 * wear)
        return c, lh * .0012 - burnish * .0003, rough0 - .2 * scuff * wear + .1 * (ld - 1)

    # 長靴：足首のしわ・靴底・爪先の擦れ・泥
    c, h, r = leather(0x2a1f18, 0x32251b, .6, .5)
    crease = smooth(.16, .12, z) * smooth(.06, .09, z) * (np.sin(z * 2 * np.pi / .011 + 5 * n_mid) * .5 + .5)
    sole = smooth(.026, .02, z)
    toe = smooth(-.4, -.8, N[..., 1]) * smooth(.08, .03, z)
    c = c * (1 - .3 * crease[..., None])
    c = lerp(c, c * 1.5 + .01, toe * .5)
    c = lerp(c, srgb(0x16120f) * (.8 + .4 * n_mid[..., None]), sole)
    c = dirty(c, k_mud=1.4, k_ash=.3)
    put('boot', c, h - crease * .0007, r + mud_band * .25)
    # 手袋：関節の擦れ
    c, h, r = leather(0x2b2119, 0x33271d, .6, .6)
    kn = np.zeros_like(x)
    for sd in ('l', 'r'):
        for fi in range(2, 6):
            for jn in (1, 2):
                q = J.get(f'{sd}-finger-{fi}-{jn}')
                if q is not None:
                    kn = np.maximum(kn, smooth(.012, .004, np.linalg.norm(P - q, axis=-1)))
    c = lerp(c, c * 1.7 + .02, kn * .6)
    c = dirty(c, k_mud=.2, k_ash=.2)
    put('glove', c, h, r)
    c, h, r = leather(0x2f241c, 0x372a21, .55)
    put('leather', dirty(c, k_mud=.3, k_ash=.3), h, r)
    c, h, r = leather(0x251c16, 0x2b211a, .58)
    put('belt', dirty(c, k_mud=.4, k_ash=.3), h, r)

    # ---------------- 胴着：古びた革。前に小さな金具のボタン ----------------
    vk = sel('vest')
    c = mottle(0x3a2a20, 0x443127) * detail('oldleather', vk, .7, 1.3)[..., None]
    front = (M == ids.get('vest', -9)) & (N[..., 1] < -.3)
    zs_ = z[front]
    btn = np.zeros_like(x)
    if zs_.size:
        for zb_ in np.arange(float(zs_.min()) + .05, float(zs_.max()) - .04, .052):
            btn = np.maximum(btn, smooth(.0075, .0055, np.hypot(x + .012, z - zb_)) * (N[..., 1] < -.3))
    plk = smooth(.0018, .0008, np.abs(x + .002)) * (N[..., 1] < -.3)
    c = lerp(c, c * .5, plk * .8)
    c = lerp(c, srgb(0x6a5a40) * (.8 + .4 * n_fine[..., None]), btn)
    c = dirty(c, k_mud=.2, k_ash=.2)
    put('vest', c, disp('oldleather', vk, .7) * .001 + btn * .0012 - plk * .0003, .7 - .4 * btn, btn * .7)

    # ---------------- 金具：錆の写真 ----------------
    mk2 = sel('metal')
    rp = ph('rust', 'Diffuse', mk2, .3, gray=False)
    rr = ph('rust', 'Rough', mk2, .3)
    rust = smooth(.45, .7, rr)
    c = lerp(srgb(0x4a4844) * (.8 + .4 * n_fine[..., None]), rp * .55, rust)
    put('metal', c, disp('rust', mk2, .3) * .0006, .35 + .5 * rust, .85 - .75 * rust)

    # 陰を色に焼き込む（携帯では陰の計算を省けるので、絵に描いておく）。厚い布の重なりが沈むよう、強めに
    out = col * (.2 + .8 * ao[..., None]) ** 1.15
    return out, hgt, rough, metal
