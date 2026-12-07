"""亡者の質感の描き方（素材ごと）。hero_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」から一画素ずつ描く。

- 肌：灰をかぶって乾ききった、灰褐色の肌。古い革の写真の「しわ」を借りて干からびた皺にし、
      細かいひび割れ（乾いた泥のような網目）、骨の出たところ（頬骨・鎖骨・肋骨・肘・膝）は白っぽく擦れ、
      くぼみ（眼窩・頬・肋骨のあいだ・腹）は煤で黒ずむ。手足の先ほど黒い
- 布：色あせた麻。泥と古い血のような茶色のしみ、ほつれた縁
- 縄・包帯・巻き布：撚りの筋、にじんだしみ
寸法はすべてメートル"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth

A = np.asarray


def paint(R, names, J, seed=3, tex=None, edges=None):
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
    n_big = fbm(P, 5, 3, seed)
    n_mid = fbm(P, 38, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    ash = np.clip(N[..., 2], 0, 1) ** 2 * smooth(.35, .65, fbm(P, 14, 3, seed + 21))
    ASH, MUD, GRIME, SOOT = srgb(0x8a857c), srgb(0x3b3026), srgb(0x1e1a14), srgb(0x0e0c0a)
    OLDBLOOD = srgb(0x3a2018)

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

    def near(name, r0, r1):
        """関節の近さ（0〜1）"""
        out = np.zeros_like(x)
        for s in ('l', 'r'):
            q = J.get(f'{s}-{name}')
            if q is not None:
                out = np.maximum(out, smooth(r1, r0, np.linalg.norm(P - q, axis=-1)))
        return out

    ALL = cov.copy()
    S1 = stain('stain1', ALL, 2.2, .05, .28)
    S2 = stain('stain2', ALL, 1.4, .02, .2, off=(.37, .11, .53))
    drip = smooth(.55, .8, fbm(P * A([1, 1, .08]), 26, 3, seed + 71))
    mud_band = smooth(.5, .2, z + .1 * fbm(P * A([1, 1, 2]), 8, 3, seed + 72))
    ridged = lambda Q, f, sd: 1 - np.abs(2 * fbm(Q, f, 3, sd) - 1)

    def dirty(c, k_mud=1.0, k_grime=1.0, k_ash=.5):
        c = lerp(c, c * .4 + GRIME * .3, S1 * .9 * k_grime)
        c = lerp(c, c * .8 + srgb(0x5a4a34) * .2, S2 * .5 * k_grime)
        c = lerp(c, c * .6 + GRIME * .2, drip * .4 * k_grime)
        c = lerp(c, c * .45 + MUD * .5, mud_band * .85 * k_mud)
        c = lerp(c, ASH * .6, ash * k_ash * .7)
        return c

    E = (J['l-eye'] + J['r-eye']) / 2
    yc = float(J['spine-1'][1])
    chestz = float(J['spine-1'][2])
    neckz = float(J['neck'][2])

    # ---------------- 肌 ----------------
    sk = sel('skin')
    wr = detail('oldleather', sk, .25, 1.1)                   # 干からびた細かい皺（古い革の写真を小さく）
    c = mottle(0x4b4843, 0x524c45) * wr[..., None]
    # 色のむら：死斑のような紫がかった灰と、黄ばんだ灰
    blot = smooth(.55, .75, fbm(P, 9, 3, seed + 31))
    c = lerp(c, c * A([.85, .8, .86], np.float32), blot * .6)
    c = lerp(c, c * A([1.06, 1.02, .88], np.float32), smooth(.5, .7, fbm(P, 6, 2, seed + 32)) * .4)
    # ひび割れ：乾いた泥のような網目（細い暗い線）。関節と顔は細かく
    cr1 = ridged(P, 55, seed + 33)
    cr2 = ridged(P * 1.7 + 2, 120, seed + 34)
    crack = np.maximum(smooth(.955, .99, cr1), smooth(.965, .995, cr2) * .7) * smooth(.3, .6, fbm(P, 7, 2, seed + 35))
    # 骨の出たところ：白っぽく、すべすべに擦れる
    bony = np.maximum.reduce([near('elbow', .02, .06), near('knee', .03, .08), near('shoulder', .02, .07) * .6,
                              near('clavicle', .01, .05) * .5 * (N[..., 2] > .2)])
    cheek_b = np.zeros_like(x)
    for s in (-1, 1):
        cheek_b = np.maximum(cheek_b, smooth(.022, .006, np.hypot(x - s * .048, z - (E[2] - .025))) * (y < E[1] + .02))
    bony = np.maximum(bony, cheek_b)
    # 肋骨：脇から前へ斜めに下る筋。間は黒ずむ（形の彫りと同じ式）
    ang = np.arctan2(x, -(y - yc))
    u_ = z + .05 * (1 - np.abs(ang) / np.pi) - .03 * np.abs(ang) / np.pi
    ribw = .5 - .5 * np.cos(u_ / .034 * 2 * np.pi)
    ribz = smooth(chestz + .09, chestz + .04, z) * smooth(chestz - .16, chestz - .1, z) * smooth(.25, .5, np.abs(ang)) * (y < yc + .06)
    ribbone = smooth(.2, 0, ribw) * ribz
    ribgap = smooth(.6, 1, ribw) * ribz
    bony = np.maximum(bony, ribbone * .7)
    # くぼみ：眼窩（真っ黒な穴へ溶ける）・頬の下・腹・陰になるところ
    eyehole = np.zeros_like(x)
    for s in ('l', 'r'):
        q = J[f'{s}-eye']
        d = np.hypot((x - q[0]) / 1.2, (z - q[2] + .002) / .95)
        eyehole = np.maximum(eyehole, smooth(.028, .009, d) * (y < q[1] + .03))
    mouth = smooth(.03, .012, np.hypot(x / 1.4, z - J['lips'][2])) * (y < J['mouth'][1] - .02)
    head = smooth(neckz + .02, neckz + .06, z)
    hollow_ = np.maximum.reduce([eyehole, mouth * .5, ribgap * .6, smooth(.75, .35, ao) * .5 * (1 - head)])
    # 手足の先：煤と泥で黒い
    ext = np.maximum(smooth(.06, 0, z) * 0 + smooth(.25, .05, z), 0)
    for s in ('l', 'r'):
        ext = np.maximum(ext, smooth(.1, .02, np.linalg.norm(P - J[f'{s}-hand'], axis=-1)) * .5
                         + smooth(.05, .0, np.linalg.norm(P - J[f'{s}-finger-3-4'], axis=-1)) * .5)
    # 血管：手の甲・前腕・首の横に、うっすら暗い筋
    vein = smooth(.97, .995, ridged(P * A([1.5, 1.5, .5]), 70, seed + 36)) * (near('hand', .02, .2) + smooth(.06, .03, np.abs(np.abs(x) - .04)) * (np.abs(z - neckz + .02) < .04))
    c = c * (1 - .7 * crack[..., None])
    grime = smooth(.45, .75, fbm(P, 16, 3, seed + 39)) * (1 - .6 * head)
    c = lerp(c, c * .55, grime * .6)
    c = lerp(c, c * 1.4 + .004, bony * .5)
    c = lerp(c, c * .55 + srgb(0x2a2230) * .15, vein * .35)
    c = lerp(c, SOOT, hollow_ * .85)
    c = lerp(c, SOOT * 1.6, np.clip(ext, 0, 1) * .6)
    c = lerp(c, c * .5 + GRIME * .3, S1 * .5 * (1 - .7 * head))
    c = lerp(c, c * .6, drip * .3)
    c = lerp(c, OLDBLOOD * (.7 + .5 * n_mid[..., None]), smooth(.74, .8, fbm(P, 11, 3, seed + 38)) * .3 * (z < neckz - .05))
    c = lerp(c, ASH * .6, ash * .45)
    hh = disp('oldleather', sk, .25) * .0008 - crack * .0006 + bony * .0003 - ribgap * .0012 + ribbone * .0005 - vein * -.00015
    rgh = .93 - .2 * bony + .05 * ash
    put('skin', c, hh, np.clip(rgh, .45, .95))
    put('eyew', SOOT * .15, 0, 1.0, 1.0)
    # 歯：黄ばんで茶色い、根元は黒い
    k = sel('teeth')
    c = mottle(0x8c7c5c, 0x7a6a4c) * (.85 + .3 * vnoise(P, 400, seed + 61)[..., None])
    c = lerp(c, SOOT * 2, smooth(.6, .2, ao) * .8)
    put('teeth', c, 0, .55)

    # ---------------- 布：胴衣と腰布（色あせた麻）・肩掛け（暗い毛織）----------------
    def fray_of(name, k):
        d = np.full(x.shape, 1.0, np.float32)
        if edges and edges.get(name):
            from scipy.spatial import cKDTree
            d[k] = cKDTree(np.asarray(edges[name], np.float32)).query(P[k], k=1, workers=-1)[0]
        return np.clip(smooth(.012, 0, d) * (.5 + .7 * vnoise(P, 300, seed + 76)), 0, 1), d

    for nm, base, alt, photo, sc_ in (('rag', 0x3b342c, 0x433a30, 'hood', .32), ('cowl', 0x302c28, 0x36312c, 'coat', .45)):
        k = sel(nm)
        if not k.any():
            continue
        d1 = detail(photo, k, sc_, .55 if nm == 'rag' else .9)
        c = mottle(base, alt) * d1[..., None]
        fr, de = fray_of(nm, k)
        c = lerp(c, c * 1.4 + .006, fr * .45)                       # ほつれた縁：糸が白っぽい
        c = c * (1 - .35 * smooth(.02, .0, de)[..., None] * smooth(.4, .7, n_mid)[..., None])  # 縁の焦げ
        bl = smooth(.62, .78, fbm(P, 7, 3, seed + 41 + len(nm))) * (1 - smooth(.3, 1.2, z) * .5)
        c = lerp(c, OLDBLOOD * (.8 + .4 * n_mid[..., None]), bl * .55)  # 古い血のような茶色のしみ
        c = dirty(c, k_mud=1.1 if nm == 'rag' else .4, k_grime=1.0, k_ash=.6)
        cr = smooth(.92, .99, ridged(P * A([1, 1, .25]), 30, seed + 42))
        c = c * (1 - .35 * cr[..., None])
        put(nm, c, disp(photo, k, sc_) * (.0018 if nm == 'rag' else .003) - cr * .0006, np.clip(.92 + .05 * bl, 0, 1))

    # ---------------- 縄：撚りの斜めの筋 ----------------
    k = sel('rope')
    tw = .5 + .5 * np.sin((x * 1.0 + y * .6 + z * 1.4) / .006 + 3 * n_mid)
    c = mottle(0x54452f, 0x5c4c35) * (.65 + .5 * tw[..., None])
    c = dirty(c, k_mud=.5, k_grime=.8, k_ash=.5)
    put('rope', c, tw * .0008, .95)

    # ---------------- 包帯：汚れた生成り。にじんだしみ ----------------
    k = sel('band')
    d1 = detail('hood', k, .3, .8)
    c = mottle(0x7a705a, 0x6c6450) * d1[..., None]
    seep = smooth(.55, .7, fbm(P, 22, 3, seed + 51))
    c = lerp(c, srgb(0x5a3f28) * (.8 + .4 * n_mid[..., None]), seep * .6)
    c = lerp(c, c * .55, smooth(.75, .35, ao) * .5)
    c = dirty(c, k_mud=1.0, k_grime=.8, k_ash=.6)
    put('band', c, disp('hood', k, .3) * .0008, .95)
    k = sel('wrap')
    c = mottle(0x40372c, 0x3a3229) * detail('hood', k, .3, .6)[..., None]
    c = dirty(c, k_mud=1.6, k_ash=.3)
    put('wrap', c, disp('coat', k, .35) * .001, .95)

    # 陰を色に焼き込む
    out = col * (.18 + .82 * ao[..., None]) ** 1.2
    return out, hgt, rough, metal
