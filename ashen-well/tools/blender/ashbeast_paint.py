"""灰喰らいの質感の描き方。hound_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」と、
形を彫ったときに頂点へ残した印（mk：R=灰の殻、G=殻の割れ目（板と板のあいだ）、B=皺の谷）から一画素ずつ描く。

- 皮：毛の抜けた、厚く深い皺の寄った灰色の皮（象やハダカデバネズミの皮）。腹・脚の内側・喉の袋は皮が薄く、桃色がかる
- 灰の殻：背に灰が固まってこびりついた白っぽい板。板と板のあいだの割れ目は煤で黒い。板の縁は欠けて明るい
- 灰：上を向いた面には、細かな灰が積もる。足先は灰と泥で黒い
- 鼻盤：湿った桃灰色。鼻孔の奥は黒い
- 門歯：ハダカデバネズミと同じ、橙の琺瑯（エナメル）。先は削れて白く、根元は茶色い
- 目：小さく、白く濁る
- 爪：黒い角質。先は削れて明るい。溝に灰
- 剛毛：黒褐色。先は灰で白い
- 尾の鱗：灰褐色の角質の板。縁は削れて明るく、重なりの陰は黒い
- 剣・槍：錆びた鉄。柄は古い木
光る部位（ゲームで別々に灯し、壊れると消える）は glow の三つの面に描く：
  R=喉の灰袋（火打ちの火：薄い皮の下の脈が透ける）、G=門歯の根（墓守の火）、B=尾の先の鱗の隙間（渡し守の火）
寸法はメートル"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth

A = np.asarray


def paint(R, names, seed=11, tex=None, eyes=(), sac=None, roots=(), tail=None, U=.72, tusk_roots=()):
    """sac：(中心, 半径xyz)。roots：門歯の根の点。tail：尾の先の光る所 (中心, 半径)"""
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    Q = np.clip(R['Q'], 0, 1)
    crust, crackl, fold = Q[..., 0], Q[..., 1], Q[..., 2]
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    glow = np.zeros((H, W, 3), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    ASH, MUD, SOOT = srgb(0xa8a196), srgb(0x2a221b), srgb(0x0d0b0a)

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

    def sel(*ns):
        return np.isin(M, [ids[n] for n in ns if n in ids])

    n_big = fbm(P, 1.2, 3, seed)
    n_mid = fbm(P, 9, 3, seed + 5)
    n_fine = vnoise(P, 260, seed + 9)
    upf = np.clip(N[..., 2], 0, 1)

    # ---------------- 皮 ----------------
    sk = sel('ash_skin')
    # 皮の薄い所：腹・脚の内側・喉の袋（桃色がかる）
    thin = smooth(-.1, -.7, N[..., 2]) * .7
    sacm = np.zeros_like(x)
    if sac is not None:
        c_, r_ = A(sac[0], np.float32), A(sac[1], np.float32)
        d = np.sqrt((((P - c_) / r_) ** 2).sum(-1))
        sacm = smooth(1.15, .7, d) * smooth(c_[2] + r_[2] * .5, c_[2] - r_[2] * .1, z)
    thin = np.maximum(thin, sacm)
    wr = detail('mudcrack', sk, .3, .9)                   # 象の皮のような、網の目の皺
    wr2 = detail('plaster', sk, .6, .5)                    # 細かな粒
    base = lerp(srgb(0x1e1b1a), srgb(0x36312e), smooth(.3, .75, n_big))    # 煤けた黒灰の皮
    base = lerp(base, srgb(0x3a2c29), thin)                # 薄い皮は赤黒い
    skin = base * (.86 + .24 * n_mid[..., None]) * wr[..., None] * wr2[..., None]
    scar = smooth(.74, .77, fbm(P, 3, 4, seed + 31) + .2 * (fbm(P, 20, 2, seed + 32) - .5))
    skin = lerp(skin, srgb(0x7a6c64), scar * .3)           # 古い傷の白い筋（掘るときの擦り傷）
    # 喉の袋：張りつめて艶があり、皮の下に脈が透ける
    vein = smooth(.9, .975, 1 - np.abs(2 * fbm(P * A([1, 1, 1.6], np.float32), 7, 4, seed + 35) - 1))
    skin = lerp(skin, srgb(0x3a1610), vein * sacm * .8)
    # 皺の谷は煤で黒く、山は灰で白っぽい
    skin = lerp(skin, SOOT, smooth(.15, .8, fold) * .7)
    # 灰の殻
    cl = detail('mudcrack', sk, .8, 1.2)
    cc = lerp(srgb(0x55504a), srgb(0x857f76), smooth(.3, .8, fbm(P, 5, 3, seed + 41))) * cl[..., None]
    cc = lerp(cc, srgb(0x9a948a), upf * .25)                 # 上を向いた板の面には新しい灰
    edge = smooth(.2, .6, crackl / np.maximum(crust, .05)) * smooth(.05, .3, crust)   # 板と板のあいだの割れ目
    cc = lerp(cc, srgb(0x26221e), edge * .85)
    cm = smooth(.15, .45, crust + .25 * (fbm(P, 6, 2, seed + 42) - .5))
    c = lerp(skin, cc, cm)
    c = lerp(c, c * .55, smooth(.05, .2, crust) * (1 - cm) * .7)   # 殻の縁のまわりは煤けて暗い
    # 陰と灰
    c = c * (.32 + .68 * ao[..., None])
    c = c * (.7 + .5 * fbm(P, 1.5, 3, seed + 23))[..., None]
    c = c * (.6 + .4 * smooth(-.6, .4, N[..., 2]))[..., None]
    dust = upf ** 1.5 * smooth(.35, .65, fbm(P, 4, 3, seed + 21)) * (1 - cm)
    c = lerp(c, ASH * .7, dust * .55)
    c = lerp(c, c * .45 + MUD * .5, smooth(.55, .05, z + .15 * n_big) * .9)   # 足先の灰と泥
    # 鼻盤
    if sac is not None:
        pass
    disc = smooth(-4.95 * U, -5.15 * U, y) * (np.abs(x) < .4) * .6
    dcol = srgb(0x2e2423) * (.8 + .3 * n_mid[..., None]) * (.4 + .6 * ao[..., None])
    c = lerp(c, dcol, disc * .9)
    # めくれた口：唇の内の歯茎は血の色で黒く濡れる。口のまわりと顎の下に、乾いた血と灰の汚れが垂れる
    yu, zu = y / U, z / U
    zl = 2.1 + .14 * smooth(-5.05, -4.15, yu)
    mz = smooth(-4.05, -4.3, yu) * smooth(.15, .28, np.abs(x) / U) * smooth(-5.2, -5.05, yu)
    gum = smooth(.09, .03, np.abs(zu - zl)) * mz
    c = lerp(c, lerp(srgb(0x3a0c08), srgb(0x120302), smooth(.03, .0, np.abs(zu - zl))), gum)
    drip = mz * smooth(.0, -.35, zu - zl) * smooth(.45, .7, fbm(P * A([4, 4, .6], np.float32), 6, 3, seed + 38))
    c = lerp(c, srgb(0x1a0604), np.clip(drip * 1.6, 0, 1) * .8)
    blood = smooth(.62, .75, fbm(P, 2.5, 4, seed + 39)) * smooth(-3.6 * U, -4.6 * U, y)
    c = lerp(c, srgb(0x200806), blood * .55)
    # 目のまわり：煤と、目やにの跡
    for e in eyes:
        e = A(e, np.float32)
        d = np.linalg.norm(P - e, axis=-1)
        c = lerp(c, SOOT, smooth(.12, .04, d) * .7)
    col[sk] = c[sk]
    h = disp('mudcrack', sk, .3) * .009 + disp('plaster', sk, .6) * .002
    h = h * (1 - cm) + cm * (disp('mudcrack', sk, .8) * .006 - edge * .004) + scar * .001
    hgt[sk] = h[sk]
    r_ = .88 - .25 * sacm - .3 * disc - .05 * thin + .08 * cm - .5 * gum
    rough[sk] = r_[sk]
    # 光る部位（皮）：喉の袋の脈と、尾の先の鱗の隙間
    gs = sacm * (.12 + .88 * vein) * (.6 + .4 * fbm(P, 3, 2, seed + 36))
    glow[..., 0] = np.where(sk, gs, 0)
    if tail is not None:
        tc, tr = A(tail[0], np.float32), tail[1]
        d = np.linalg.norm(P - tc, axis=-1)
        tg = smooth(tr, tr * .4, d) * (.5 + .5 * smooth(.3, .7, fbm(P, 14, 2, seed + 37)))
        glow[..., 2] = np.where(sk, tg, 0)
        col[sk] = lerp(col[sk], srgb(0x2a0e06), tg[sk] * .6)

    # ---------------- 門歯（橙の琺瑯）----------------
    k = sel('ash_tooth')
    rt = np.zeros_like(x)
    for r0 in roots:
        rt = np.maximum(rt, smooth(.07, .0, np.linalg.norm(P - A(r0, np.float32), axis=-1)))
    stri = fbm(P, 90, 2, seed + 51)
    dr = np.full_like(x, 9.0)
    for r0 in roots:
        dr = np.minimum(dr, np.linalg.norm(P - A(r0, np.float32), axis=-1))
    c = srgb(0x6a3a12) * (.8 + .3 * stri[..., None])                  # 汚れて黒ずんだ橙の琺瑯
    c = lerp(c, srgb(0xa89a7c), smooth(.2, .34, dr) * .6)              # 削れて白い先
    c = lerp(c, srgb(0x2a1008), smooth(.1, .0, dr) * .9)               # 根元は血と煤で黒い
    c = c * (.55 + .45 * ao[..., None])
    col[k] = c[k]
    rough[k] = .35
    hgt[k] = ((stri - .5) * .0008)[k]
    glow[..., 1] = np.where(k, rt ** 2 * .6, glow[..., 1])           # 根元だけ、ほの暗く

    # ---------------- 牙（象牙色。根元は血と煤、縦のひびと擦り傷）----------------
    k = sel('ash_tusk')
    if k.any():
        tb_ = np.full_like(x, 9.0)
        for r0 in tusk_roots:
            tb_ = np.minimum(tb_, np.linalg.norm(P - A(r0, np.float32), axis=-1))
        crk = smooth(.9, .97, 1 - np.abs(2 * fbm(P * A([1, 1, 3], np.float32), 25, 3, seed + 55) - 1))
        c = lerp(srgb(0x8a7a5e), srgb(0xc8b894), smooth(.15, .55, tb_))
        c = lerp(c, srgb(0x2a1a10), smooth(.25, .05, tb_) * .85)
        c = lerp(c, srgb(0x3a2a1c), crk * .7)
        c = lerp(c, srgb(0x250906), smooth(.6, .75, fbm(P, 9, 3, seed + 56)) * smooth(.4, .1, tb_) * .7)
        col[k] = (c * (.55 + .45 * ao[..., None]))[k]
        rough[k] = .4
        hgt[k] = (-crk * .0008)[k]
    # ---------------- 背の棘（固まった灰の板。根元は煤で黒く、先は白い）----------------
    k = sel('ash_spike')
    if k.any():
        cl2 = detail('mudcrack', k, .4, 1.0)
        c = lerp(srgb(0x2a2724), srgb(0x8e887e), smooth(.25, .9, ao)) * cl2[..., None]
        c = lerp(c, srgb(0xa49e94), upf * smooth(.5, .9, ao) * .4)
        col[k] = c[k]
        rough[k] = .92
        hgt[k] = (disp('mudcrack', k, .4) * .004)[k]
    # ---------------- 目 ----------------
    k = sel('ash_eye')
    c = lerp(srgb(0x9a9a92), srgb(0xd2d0c6), smooth(.3, .7, fbm(P, 60, 2, seed + 61)))     # 白く濁った目
    vein = smooth(.92, .98, 1 - np.abs(2 * fbm(P, 160, 3, seed + 63) - 1))
    c = lerp(c, srgb(0x5a0e0a), vein * .6)                                              # 血の筋
    col[k] = (c * (.75 + .25 * ao[..., None]))[k]
    rough[k] = .2

    # ---------------- 爪 ----------------
    k = sel('ash_claw')
    g_ = fbm(P * A([1, 1, 4], np.float32), 50, 2, seed + 71)
    c = lerp(srgb(0x1a1612), srgb(0x3a3028), g_)
    c = lerp(c, srgb(0x6a5e50), smooth(.09, .01, z) * .7)            # 地面に擦れる先は明るい
    c = lerp(c, srgb(0x1e0705), smooth(.55, .7, fbm(P, 8, 3, seed + 72)) * .6)   # 乾いた血
    col[k] = (c * (.6 + .4 * ao[..., None]))[k]
    rough[k] = .45
    hgt[k] = ((g_ - .5) * .0008)[k]

    # ---------------- 剛毛 ----------------
    k = sel('ash_bristle')
    c = lerp(srgb(0x161210), srgb(0x2a241e), fbm(P, 40, 2, seed + 81))
    c = lerp(c, ASH * .8, smooth(.0, .5, (z - 2.3)) * .6)
    col[k] = (c * (.5 + .5 * ao[..., None]))[k]
    rough[k] = .8

    # ---------------- 尾の鱗 ----------------
    k = sel('ash_scale')
    gl = fbm(P * A([1, 3, 1], np.float32), 30, 2, seed + 91)           # 伸びた筋
    c = lerp(srgb(0x3a322a), srgb(0x6a5c4c), smooth(.2, .8, gl))
    c = lerp(c, ASH * .75, upf * smooth(.4, .7, fbm(P, 8, 3, seed + 92)) * .6)
    c = c * (.35 + .65 * ao[..., None])
    col[k] = c[k]
    rough[k] = .6
    hgt[k] = ((gl - .5) * .0015)[k]

    # ---------------- 鉄と木 ----------------
    k = sel('ash_iron')
    if k.any():
        rl = ph('rust', 'Diffuse', k, .35, gray=False)
        rm = smooth(.4, .7, fbm(P, 25, 3, seed + 95) + (1 - ao) * .3)
        iron = srgb(0x2a2a2c) * (.8 + .4 * n_mid[..., None])
        rust = lerp(rl.mean(-1, keepdims=True), rl, .55) * A([.85, .62, .48], np.float32) * .3
        c = lerp(iron, rust, rm)
        col[k] = (c * (.5 + .5 * ao[..., None]))[k]
        rough[k] = (.45 + .45 * rm)[k]
        metal[k] = (.75 * (1 - rm))[k]
        hgt[k] = (disp('rust', k, .35) * .0008)[k]
    k = sel('ash_wood')
    if k.any():
        wl = ph('wood', 'Diffuse', k, .5, gray=False)
        col[k] = (wl * .35 * (.5 + .5 * ao[..., None]))[k]
        rough[k] = .8
    col *= (.96 + .08 * n_fine[..., None])
    return col, hgt, rough, metal, glow
