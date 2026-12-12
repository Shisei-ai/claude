"""屍犬の質感の描き方。hollow_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」と、
形を彫ったときに頂点へ残した印（mk：R=毛の量、G=骨の浮き、B=口のめくれ）から一画素ずつ描く。

- 皮：毛の抜けたところは、灰褐色の乾いた皮。古い革の皺、紫がかった死斑、ただれた傷。浮いた骨の上は白っぽく張りつめ、
      骨のあいだは煤で黒い
- 毛：首まわり・背筋・腿・尾の先に残る房。毛は体の流れ（背では後ろへ、脇では下へ）に沿って筋になり、灰で固まって先が白っぽい
- 口：めくれた唇の内側は黒ずんだ血の色の歯茎（濡れて光る）。歯は黄ばみ、根元ほど茶色い
- 目：白く濁った眼球に細い血の筋。目のまわりは煤けて、涙の跡のような黒い筋が垂れる
- 鼻：乾いてひび割れた黒
- 首輪：錆びた鉄。こすれる縁だけ地金が出る
- 脇腹の裂け目：まわりの皮は焼け焦げて黒い（光は別の形がゲームで灯す）
寸法はメートル"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth

A = np.asarray


def paint(R, names, seed=5, tex=None, rift=((.0, -.27, .67), (.0, -.22, .7), (.0, -.31, .65)), eyes=()):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    Q = np.clip(R['Q'], 0, 1)
    fur, bone, mouth = Q[..., 0], Q[..., 1], Q[..., 2]
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    ASH, MUD, SOOT = srgb(0x8a857c), srgb(0x2c241c), srgb(0x0e0c0a)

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

    n_big = fbm(P, 4, 3, seed)
    n_mid = fbm(P, 30, 3, seed + 5)
    n_fine = vnoise(P, 700, seed + 9)

    # ---------------- 皮と毛 ----------------
    sk = sel('hide', 'hide2')
    # 毛の流れ：背の上では後ろへ、脇と脚では下へ（少し後ろへ）
    up = smooth(.3, .85, N[..., 2])
    F = lerp(np.broadcast_to(A([0, .45, -.89], np.float32), P.shape), np.broadcast_to(A([0, 1, 0], np.float32), P.shape), up)
    F /= np.linalg.norm(F, axis=-1, keepdims=True) + 1e-6
    along = (P * F).sum(-1, keepdims=True)
    S_ = P - F * along * .9                     # 流れの向きにだけ引き伸ばす
    strand = fbm(S_ * 1.0 + F * along * .1, 160, 3, seed + 11)
    lock = fbm(S_ + F * along * .1, 28, 2, seed + 12)
    fur_s = smooth(.15, .55, fur + (lock - .5) * .5)
    # 皮（毛の抜けたところ）
    wr = detail('oldleather', sk, .22, 1.0)
    skin = lerp(srgb(0x2c2521), srgb(0x3a2f29), smooth(.3, .7, n_big)) * (.9 + .2 * n_mid[..., None]) * wr[..., None]
    blot = smooth(.55, .72, fbm(P, 8, 3, seed + 31))
    skin = lerp(skin, skin * A([.82, .76, .84], np.float32), blot * .7)             # 死斑
    skin = lerp(skin, skin * 1.2 + srgb(0x5a5048) * .25, np.clip(bone * 1.6, 0, 1) * .55)   # 浮いた骨の上は張りつめて白っぽい
    sn = fbm(P, 16, 4, seed + 33) + .25 * (fbm(P, 60, 2, seed + 34) - .5)
    sore = smooth(.7, .74, sn) * (1 - fur_s)
    skin = lerp(skin, lerp(srgb(0x2a120d), srgb(0x120807), smooth(.73, .8, sn)), sore * .85)   # ただれ
    # 毛
    fc = lerp(srgb(0x1c1916), srgb(0x4f4b45), smooth(.35, .75, strand))
    fc = lerp(fc, srgb(0x2e261f), smooth(.5, .7, fbm(P, 6, 2, seed + 41)) * .5)    # 茶の混じる房
    fc = lerp(fc, ASH * .75, smooth(.6, .85, strand) * up * .4)                     # 灰の積もった毛先
    c = lerp(skin, fc, fur_s)
    # 陰：くぼみ（骨のあいだ・脇の下・目と口のまわり）は煤で黒い
    c = c * (.35 + .65 * ao[..., None])
    c = c * (.65 + .6 * fbm(P, 5, 3, seed + 23))[..., None]                            # 大きな明暗のむら
    c = c * (.65 + .35 * smooth(-.6, .4, N[..., 2]))[..., None]                       # 腹の下は暗い
    grime = smooth(.45, .75, X.fbm(P, 3, 3, seed + 22))
    c = lerp(c, c * .55 + MUD * .3, grime * .5)
    c = lerp(c, ASH * .55, np.clip(N[..., 2], 0, 1) ** 2 * smooth(.4, .7, fbm(P, 12, 3, seed + 21)) * .45)   # 灰
    c = lerp(c, c * .5 + MUD * .5, smooth(.28, .04, z + .05 * n_big) * .85)        # 脚の泥（足先ほど濃い）
    # 目のまわりの煤と、涙の跡
    for e in eyes:
        e = A(e, np.float32)
        d = np.linalg.norm(P - e, axis=-1)
        c = lerp(c, SOOT, smooth(.07, .02, d) * .75)
        tear = smooth(.012, .0, np.abs(x - e[0] * .98) - .0) * (z < e[2]) * smooth(e[2] - .12, e[2] - .01, z) * \
            smooth(.03, .0, np.abs(y - e[1] + .01 + (e[2] - z) * .25))
        c = lerp(c, SOOT, tear * .6)
    # 脇腹の裂け目のまわり：焼け焦げ
    char = np.zeros_like(x)
    for r in rift:                       # 裂け目の筋に沿った点（メートル）。筋のすぐ脇だけ焦げる
        r = A(r, np.float32)
        d = np.sqrt((x - r[0]) ** 2 + (y - r[1]) ** 2 + (z - r[2]) ** 2)
        char = np.maximum(char, smooth(.03, .006, d) * (x > .02))
    char = smooth(.25, .6, char * (.55 + .9 * fbm(P, 45, 3, seed + 51)))
    c = lerp(c, lerp(srgb(0x3a1a0c), SOOT, smooth(.3, .8, char)), np.clip(char * 1.4, 0, 1))
    # 口：めくれた唇の内側の歯茎
    gum = lerp(srgb(0x341210), srgb(0x0c0605), smooth(.55, .95, mouth) * (1 - ao * .4))
    c = lerp(c, SOOT, smooth(.08, .35, mouth) * .7)                                      # 唇のふちは黒ずむ
    mk = smooth(.35, .65, mouth)
    c = lerp(c, gum, mk)
    col[sk] = c[sk]
    h = fur_s * (.55 * strand + .45 * lock) * .0022 + (1 - fur_s) * disp('oldleather', sk, .18) * .0026 - sore * .0006
    h += bone * .0008 - char * .0005
    hgt[sk] = h[sk]
    r_ = .93 - .06 * (1 - fur_s) * (1 - n_mid) - .5 * mk - .35 * sore
    rough[sk] = r_[sk]

    # ---------------- 鼻 ----------------
    k = sel('nose')
    cr = 1 - np.abs(2 * fbm(P, 160, 3, seed + 61) - 1)
    c = srgb(0x1d1917) * (.8 + .3 * n_mid[..., None])
    c = lerp(c, srgb(0x4a423b), smooth(.9, .97, cr) * .6)
    col[k] = c[k]
    hgt[k] = (-smooth(.9, .97, cr) * .0006)[k]
    rough[k] = .55

    # ---------------- 目 ----------------
    k = sel('eye')
    vein = smooth(.93, .985, 1 - np.abs(2 * fbm(P, 220, 3, seed + 71) - 1))
    c = lerp(srgb(0x30302c), srgb(0x5d605a), smooth(.3, .7, fbm(P, 90, 2, seed + 72)))
    c = lerp(c, srgb(0x6a1d16), vein * .7)
    c = c * (.6 + .4 * ao[..., None])
    col[k] = c[k]
    rough[k] = .32

    # ---------------- 歯 ----------------
    k = sel('tooth')
    c = lerp(srgb(0x33261a), srgb(0x9a8860), smooth(.25, .85, ao) * (.8 + .4 * n_mid))
    c = lerp(c, srgb(0x2a1a10), smooth(.6, .75, fbm(P, 120, 2, seed + 81)) * .5)
    col[k] = c[k]
    rough[k] = .45

    # ---------------- 首輪（錆びた鉄）----------------
    k = sel('iron')
    if k.any():
        rl = ph('rust', 'Diffuse', k, .35, gray=False)
        rm = smooth(.45, .7, fbm(P, 35, 3, seed + 91) + (1 - ao) * .3)
        iron = srgb(0x1f1d1c) * (.8 + .4 * n_mid[..., None])
        rust = lerp(rl.mean(-1, keepdims=True), rl, .55) * A([.85, .62, .48], np.float32) * .28
        c = lerp(iron, rust, rm)
        c = c * (.5 + .5 * ao[..., None])
        col[k] = c[k]
        rough[k] = (.5 + .45 * rm)[k]
        metal[k] = (.7 * (1 - rm))[k]
        hgt[k] = (disp('rust', k, .35) * .0008)[k]
    col *= (.97 + .06 * n_fine[..., None])
    return col, hgt, rough, metal
