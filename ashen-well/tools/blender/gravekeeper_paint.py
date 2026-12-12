"""墓守の質感の描き方（素材ごと）。hollow_paint.py と同じ仕組み：焼いた「位置・法線・素材・陰」から一画素ずつ描く。

- 肌（顔・首・手）：灰が固まった殻。乾いた泥のようにひび割れ、割れ目は黒い。目と口の穴のまわりは煤で黒くにじむ。
      手は灰が擦れて落ち、指先ほど黒い
- 上衣：煤けた毛織。肩に灰が積もり、袖口は擦り切れて黒い
- ズボン：粗い綾織。膝は墓穴に跪いた泥が厚くこびりつき、裾は泥はね
- 長靴：ひび割れた革。足先から足首まで乾いた墓土の殻
- 前掛け：分厚い古革。下半分は墓土と灰で白茶け、引っかき傷。縁は黒く擦れる。上は灰がうっすら
- 肩掛け：目の粗い麻。灰をかぶり、裂けた縁は黒い
- 紐：撚りの筋のある麻紐。木札：古い木に、番号を刻んだ黒い線。鍵：錆びた鉄
寸法はメートル"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth

A = np.asarray


def paint(R, names, J, seed=7, tex=None):
    P, N, M, ao, cov = R['P'], R['N'], R['M'], R['ao'], R['cov']
    H, W = M.shape
    x, y, z = P[..., 0], P[..., 1], P[..., 2]
    J = {k: A(v, np.float32) for k, v in J.items()}
    col = np.zeros((H, W, 3), np.float32)
    hgt = np.zeros((H, W), np.float32)
    rough = np.full((H, W), .9, np.float32)
    metal = np.zeros((H, W), np.float32)
    ids = {n: i for i, n in enumerate(names)}
    ASH, MUD, EARTH, SOOT = srgb(0x8a857c), srgb(0x2c241c), srgb(0x5a4c3a), srgb(0x0e0c0a)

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
        m = float(L[k].mean()) if k.any() else 1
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

    sel = lambda *ns: np.isin(M, [ids[n] for n in ns if n in ids])
    n_big = fbm(P, 5, 3, seed)
    n_mid = fbm(P, 38, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    ALL = cov.copy()
    S1 = stain('stain1', ALL, 2.2, .05, .28)
    S2 = stain('stain2', ALL, 1.4, .02, .2, off=(.37, .11, .53))
    ash = np.clip(N[..., 2], 0, 1) ** 2 * smooth(.35, .65, fbm(P, 14, 3, seed + 21))
    knee = np.zeros_like(x)
    for s in ('l', 'r'):
        q = J[f'{s}-knee'] + A([0, -.05, 0], np.float32)
        knee = np.maximum(knee, smooth(.13, .04, np.linalg.norm((P - q) * A([1, 1, .7], np.float32), axis=-1)))
    low = smooth(.45, .08, z + .06 * n_big)

    def dirty(c, k_mud=1.0, k_grime=1.0, k_ash=.6):
        c = lerp(c, c * .4 + SOOT * .3, S1 * .8 * k_grime)
        c = lerp(c, c * .8 + srgb(0x5a4a34) * .2, S2 * .5 * k_grime)
        c = lerp(c, c * .45 + MUD * .5, low * .85 * k_mud)
        c = lerp(c, ASH * .6, ash * k_ash * .7)
        return c * (.55 + .45 * ao[..., None])

    # ---------------- 肌：灰の殻 ----------------
    k = sel('skin')
    if k.any():
        crk = ph('mudcrack', 'Displacement', k, .12)      # 割れ目は高さの絵の低い所（色の絵では割れ目が薄すぎる）
        cm = float(crk[k].mean())
        crack = np.zeros_like(x)
        crack[k] = smooth(.3, .6, (cm - crk[k]) / cm)
        plate = np.zeros_like(x)
        plate[k] = smooth(0, .3, (crk[k] - cm) / cm)         # 殻の盛り上がった所は白っぽく
        c = lerp(srgb(0x5e5a53), srgb(0x857f74), smooth(.3, .7, n_big)) * (.85 + .3 * n_mid[..., None])
        c = lerp(c, c * 1.18 + .02, plate * .6)
        c = lerp(c, srgb(0x161310), crack * .9)
        E = (J['l-eye'] + J['r-eye']) / 2
        for s in ('l', 'r'):
            d = np.linalg.norm((P - J[f'{s}-eye']) * A([1, .6, 1.2], np.float32), axis=-1)
            c = lerp(c, SOOT, smooth(.04, .012, d) * .9)
            run = smooth(.012, 0, np.abs(x - J[f'{s}-eye'][0] - .004 * np.sin(z * 90))) * (z < J[f'{s}-eye'][2]) * \
                smooth(J[f'{s}-eye'][2] - .1, J[f'{s}-eye'][2] - .02, z) * (y < E[1] + .02)
            c = lerp(c, SOOT, run * .7)                                    # 目から垂れた黒い筋
        lips = J.get('lips', J['mouth'])
        d = np.linalg.norm((P - lips) * A([.8, .6, 1.6], np.float32), axis=-1)
        c = lerp(c, SOOT, smooth(.035, .012, d) * .85)
        hand = np.zeros_like(x)
        for s in ('l', 'r'):
            hand = np.maximum(hand, smooth(.14, .07, np.linalg.norm(P - J[f'{s}-hand'], axis=-1)))
            hand = np.maximum(hand, smooth(.3, .1, np.linalg.norm(P - J[f'{s}-finger-3-4'], axis=-1)) * (z < J[f'{s}-hand'][2] + .05) *
                              (np.abs(x) > .15))
        c = lerp(c, srgb(0x3a342d) * (.8 + .4 * n_mid[..., None]), hand * .7)
        tips = np.zeros_like(x)
        for s in ('l', 'r'):
            for f in range(1, 6):
                q = J.get(f'{s}-finger-{f}-4', J.get(f'{s}-finger-{f}-3'))
                tips = np.maximum(tips, smooth(.03, .008, np.linalg.norm(P - q, axis=-1)))
        c = lerp(c, SOOT, tips * .8)
        c = c * (.5 + .5 * ao[..., None])
        # 目と口：深いくぼみの中は真っ黒（縁は煤でにじむ）
        hole = np.zeros_like(x)
        for s in ('l', 'r'):
            e = J[f'{s}-eye']
            d2 = ((x - e[0]) / .019) ** 2 + ((z - e[2] - .001) / .013) ** 2
            hole = np.maximum(hole, smooth(1.05, .6, d2 + .25 * n_mid) * (y < e[1] + .02))
        d2 = (x / .022) ** 2 + ((z - lips[2]) / .01) ** 2
        hole = np.maximum(hole, smooth(1.05, .55, d2 + .25 * n_mid) * (y < lips[1] - .02))
        c = lerp(c, srgb(0x040303), hole)
        put('skin', c, -crack * .0009 + disp('mudcrack', k, .12) * .0007, .95)

    # ---------------- 上衣：煤けた毛織 ----------------
    k = sel('shirt')
    if k.any():
        d_ = detail('wool', k, .6, 1.1)
        c = srgb(0x2c2925) * d_[..., None] * (.85 + .3 * n_mid[..., None])
        cuff = np.zeros_like(x)
        for s in ('l', 'r'):
            cuff = np.maximum(cuff, smooth(.1, .03, np.linalg.norm(P - J[f'{s}-hand'], axis=-1)))
        c = lerp(c, SOOT, cuff * .6)
        put('shirt', dirty(c, .3, 1, 1.0), disp('wool', k, .6) * .0008, .95)

    # ---------------- ズボン：粗い綾織、膝に厚い泥 ----------------
    k = sel('trou')
    if k.any():
        d_ = detail('trou', k, .7, 1.0)
        c = srgb(0x352f28) * d_[..., None] * (.85 + .3 * n_mid[..., None])
        mudk = knee * smooth(.3, .55, fbm(P, 20, 3, seed + 41) + knee * .4)
        c = lerp(c, lerp(MUD, EARTH, smooth(.4, .7, n_mid)), mudk * .9)
        put('trou', dirty(c, 1.2, 1), disp('trou', k, .7) * .0008 + mudk * .0012, .95)

    # ---------------- 長靴 ----------------
    k = sel('boot')
    if k.any():
        d_ = detail('leather', k, .5, 1.0)
        c = srgb(0x231d18) * d_[..., None]
        cake = smooth(.18, .06, z + .05 * fbm(P, 12, 3, seed + 51)) * smooth(.35, .55, fbm(P, 30, 3, seed + 52) + .3)
        c = lerp(c, lerp(EARTH, MUD, n_mid), cake * .9)
        put('boot', dirty(c, .4, .7), disp('leather', k, .5) * .001 + cake * .0015, (.72 + .22 * cake + .06 * n_mid))

    # ---------------- 前掛け：分厚い古革。下は墓土と灰で白茶ける ----------------
    k = sel('apron')
    if k.any():
        d_ = detail('oldleather', k, .5, 1.2)
        c = lerp(srgb(0x3e2c1f), srgb(0x2e2117), smooth(.3, .7, n_big)) * d_[..., None]
        hem = smooth(1.0, .55, z + .08 * n_big)          # 下へいくほど土
        drip = fbm(P * A([1, 1, .18], np.float32), 14, 3, seed + 61)       # 縦に流れた筋（斑点にしない）
        dirt = hem * smooth(.25, .7, drip + hem * .35)
        c = lerp(c, lerp(EARTH * .8, EARTH * .9 + ASH * .15, smooth(.55, .85, n_mid)), dirt * .6)
        scr = smooth(.93, .99, 1 - np.abs(2 * fbm(P * A([1, .3, 4], np.float32), 60, 2, seed + 62) - 1)) * \
            smooth(.4, .6, fbm(P, 8, 2, seed + 63))
        c = lerp(c, c * 1.6 + .02, scr * .5)                       # 引っかき傷
        put('apron', dirty(c, .2, .8, .8), disp('oldleather', k, .5) * .0014 - scr * .0004, (.7 + .2 * dirt - .15 * scr))

    # ---------------- 肩掛け：粗い麻 ----------------
    k = sel('cape')
    if k.any():
        d_ = detail('coat', k, .7, 1.0)
        c = srgb(0x302b26) * d_[..., None] * (.85 + .3 * n_mid[..., None])
        put('cape', dirty(c, .1, 1, 1.3), disp('coat', k, .7) * .001, .95)

    # ---------------- 紐・木札・鍵・刻み目 ----------------
    k = sel('cord')
    if k.any():
        tw = .5 + .5 * np.sin((x + y + z) * 900)
        c = srgb(0x4e4130) * (.7 + .4 * tw[..., None]) * (.8 + .3 * n_mid[..., None])
        put('cord', dirty(c, .1, .7), tw * .0003, .95)
    k = sel('tag')
    if k.any():
        wd = ph('wood', 'Diffuse', k, .3, gray=False)
        c = lerp(wd * A([.55, .45, .35], np.float32), srgb(0x4a3a28), .4)
        num = smooth(.9, .97, 1 - np.abs(2 * vnoise(P * A([1, 1, .35], np.float32), 260, seed + 71) - 1)) * \
            smooth(.45, .55, vnoise(P, 90, seed + 72))
        c = lerp(c, SOOT, num * .8)                          # 刻んだ番号の線
        put('tag', dirty(c, .2, .9), -num * .0004, .85)
    k = sel('iron')
    if k.any():
        rl = ph('rust', 'Diffuse', k, .35, gray=False)
        rm = smooth(.4, .65, fbm(P, 40, 3, seed + 81) + (1 - ao) * .3)
        c = lerp(srgb(0x24211f) * (.8 + .4 * n_mid[..., None]), lerp(rl.mean(-1, keepdims=True), rl, .5) * .3, rm)
        put('iron', c * (.5 + .5 * ao[..., None]), disp('rust', k, .35) * .0006, .5 + .4 * rm, .7 * (1 - rm))
    put('notch', srgb(0x120e0b), None, .95)
    put('hole', srgb(0x030303), None, .95)
    col *= (.97 + .06 * n_fine[..., None])
    return col, hgt, rough, metal
