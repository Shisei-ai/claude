"""最初の灯持ちの質感の描き方（素材ごと）。texture.bake_maps が焼いた「位置・法線・素材・陰」から、
色（albedo）・高さ（→法線の絵）・粗さ・金属らしさ・蒼い炎の目印（burn）を一画素ずつ決める。

装いは主人公と同じ素材（革の外套・麻の頭巾・編み地の覆面・綾織のズボン・革の長靴）を下地に、原初の灯持ちとしての格を足す：
- 高貴さ：外套と片掛けの外套に、金糸の唐草の刺繍の帯（裾の上と肩の下）。頭巾の顔のまわりにも金糸の縁取り。
  胴着は煮固めた硬い革に唐草の型押し。金具はくすんだ金（凹みに黒ずみ、角は擦れて明るい）
- 蒼い炎の脈：胴（胴着・外套の胴）と脚に、枝分かれする不規則な線が走り、蒼く光る（ゲームが脈打たせる）
- 所々の焼け：外套は所々焼け焦げ、焼け跡の縁に蒼い残り火。右肩（焔の腕の出る所）のまわりは深く焼けている
- 焔の腕の下地：亀甲に割れた炭（松の樹皮の写真）。割れ目の奥は蒼く燃える
写真の質感は Poly Haven（CC0。fetch_tex.py が取ってくる）。寸法はすべてメートル。

返り値の 5 つめ（burn。ORM の R に入れる）はゲームが光らせる目印：
  0.6〜1  いつも光る蒼い炎（脈・残り火・焔の腕の割れ目。値が大きいほど明るい）
  0.3〜0.5  後半に脈が広がって燃え出す所（脈のまわり）
  0     光らない"""
import json
import numpy as np
import texture as X
from texture import vnoise, fbm, srgb, lerp, smooth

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
    glow = np.zeros((H, W), np.float32)          # 蒼い炎の明るさ（陰を焼き込んだあとに色を足す）
    ids = {n: i for i, n in enumerate(names)}
    sel = lambda *ns: np.isin(M, [ids[n] for n in ns if n in ids])
    n_big = fbm(P, 5, 3, seed)
    n_mid = fbm(P, 38, 3, seed + 5)
    n_fine = vnoise(P, 900, seed + 9)
    ash = np.clip(N[..., 2], 0, 1) ** 2 * smooth(.4, .7, fbm(P, 14, 3, seed + 21))
    ASH, SOOT, CHAR = srgb(0x6a665f), srgb(0x0d0c0b), srgb(0x0a0908)
    GOLD, GOLD_D, GOLD_HI = srgb(0x8a6c36), srgb(0x3a2a14), srgb(0xc8a462)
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

    def edist(keys, k):
        d = np.full(x.shape, 1.0, np.float32)
        pts = [p for kk in keys for p in (edges.get(kk) or [])] if edges else []
        if pts and k.any():
            from scipy.spatial import cKDTree
            d[k] = cKDTree(np.asarray(pts, np.float32)).query(P[k], k=1, workers=-1)[0]
        return d

    def flame_set(k, em, lo=.62, halo=None):
        """蒼い炎の目印と明るさ。halo（0..1）は後半に燃え広がる所（0.42 の目印）"""
        e = np.where(k, em, 0)
        glow[k] = np.maximum(glow[k], e[k])
        if halo is not None:
            burn[k] = np.maximum(burn[k], np.where(halo > .3, .42, 0)[k])
        burn[k] = np.maximum(burn[k], np.where(e > .05, lo + (1 - lo) * e, 0)[k])

    # ---------------- 蒼い炎の脈：枝分かれする不規則な線。体の中から外へ、ひびのように走る ----------------
    warp = np.stack([fbm(P, 7, 2, seed + 91), fbm(P, 7, 2, seed + 92), fbm(P, 7, 2, seed + 93)], -1) - .5
    Q = P + warp * .09
    v1 = ridged(Q * A([1, 1, .55]), 9, seed + 94)          # 太い幹（縦に長い）
    v2 = ridged(Q * A([1, 1, .8]), 24, seed + 95)          # 細い枝
    vein_core = np.maximum(smooth(.972, .994, v1), smooth(.98, .996, v2) * smooth(.75, .9, v1 + .25 * fbm(P, 12, 2, seed + 96)))
    vein_halo = np.maximum(smooth(.88, .975, v1), smooth(.93, .985, v2) * .6)
    pulse = .55 + .45 * smooth(.3, .8, fbm(P, 3, 2, seed + 97))           # 太い所・細い所（脈の明るさのむら）

    def veins(k, amount):
        """amount（0..1）：場所ごとの脈の濃さ。返り値：芯（光る）、まわり（焦げ・後半の印）"""
        a = np.where(k, amount, 0)
        core = vein_core * smooth(.25, .6, a + .3 * (fbm(P, 6, 2, seed + 98) - .5))
        return core * pulse, vein_halo * smooth(.2, .5, a)

    # 体の部位ごとの脈の濃さ：胴（胸から腰）と脚。右肩（焔の腕の付け根）へ向かって濃い
    shR = J['r-shoulder']
    torso_amt = smooth(J['spine-3'][2] - .25, J['spine-3'][2] + .05, z) * smooth(J['neck'][2] + .02, J['neck'][2] - .12, z)
    torso_amt = np.clip(torso_amt * (.7 + .3 * smooth(.25, -.2, x)) + np.exp(-np.sum((P - shR) ** 2, -1) / .02) * .8, 0, 1)
    leg_amt = smooth(.95, .3, z) * .6 * smooth(.45, .7, fbm(P, 3, 2, seed + 99) + .1)

    # 所々の焼け：外套の大きな焼け跡（むら）と、右肩のまわり
    shoulder_burn = np.exp(-np.sum((P - (shR + A([.04, 0, -.05]))) ** 2, -1) / .03)
    scorch_base = np.clip(smooth(.7, .82, fbm(P, 4, 3, seed + 40)) * .9 + shoulder_burn * .6 + smooth(.45, .1, z) * .3, 0, 1)

    def charred(c, k, de, depth=1.0, cr_scale=.35, edge_w=.03):
        """焼け焦げ：c を焦がし、ひびと縁の蒼い残り火を足す。返り値：色・高さ・焦げの度合い・残り火"""
        sc = np.clip(scorch_base * depth + smooth(edge_w, 0, de) * (.55 + .5 * vnoise(P, 40, seed + 41)) * depth, 0, 1)
        sc = smooth(.35, .8, sc + .2 * (n_mid - .5))
        crk = stain('mudcrack', k, cr_scale, .1, .35)
        flake = smooth(.45, .75, fbm(P, 60, 3, seed + 42))
        cc = lerp(c, CHAR * (.8 + .6 * flake[..., None]), sc * .92)
        cc = lerp(cc, srgb(0x34322f) * (.8 + .4 * n_fine[..., None]), sc * flake * .4)
        cc = cc * (1 - .6 * (crk * sc))[..., None]
        rim = (smooth(.006, .0015, de) * smooth(.0, .001, de) * smooth(.5, .78, vnoise(P, 45, seed + 45))
               * (.5 + .7 * vnoise(P, 160, seed + 43))) * smooth(.4, .8, sc)
        pockets = crk * smooth(.9, .99, sc) * smooth(.7, .9, fbm(P, 22, 2, seed + 44))
        em = np.clip(np.maximum(rim, pockets * .35), 0, 1)
        h = -crk * sc * .0012 + flake * sc * .0003
        return cc, h, sc, em

    def embroidery(k, band, scale=.3):
        """金糸の唐草の刺繍：band（0..1）の所に、唐草の写真の明るい所を金糸として縫い取る。返り値：糸の量・高さ"""
        if not k.any():
            return np.zeros(x.shape, np.float32), np.zeros(x.shape, np.float32)
        L = ph('floral', 'Diffuse', k, scale)
        m = float(L[k].mean())
        pat = smooth(m * .95, m * 1.3, L)                    # 模様の明るい所が糸
        bd = smooth(.0, .15, band) * smooth(1.0, .85, band)
        frame = smooth(.06, .0, np.abs(band - .06)) + smooth(.06, .0, np.abs(band - .94))    # 帯の上下の縁の線
        th = np.clip(pat * bd + frame * .9, 0, 1) * (band > 0)
        worn = smooth(.55, .8, fbm(P, 18, 3, seed + 61))     # 擦り切れて糸の抜けた所
        th = th * (1 - .75 * worn)
        return th, th * .0006

    def gold_thread(c, th):
        g = lerp(GOLD * .55, GOLD_HI * .8, smooth(.5, .9, n_fine)) * (.7 + .5 * smooth(.6, .9, ao))[..., None]
        return lerp(c, g, th * .9)

    # ---------------- 外套（胴・裾）と片掛けの外套：黒に近い焦茶の古い革。金糸の帯、所々の焼け ----------------
    for nm, ekeys, base, alt in (('coat', ('coat',), 0x221c17, 0x2a221b), ('cloak', ('cloak',), 0x1f1915, 0x271f19)):
        ck = sel(nm)
        if not ck.any():
            continue
        de = edist(ekeys, ck)
        ld = detail('oldleather', ck, .55, .6)
        lm = fbm(P, 11, 3, seed + 88)
        c = mottle(base, alt) * ld[..., None] * (.8 + .45 * lm[..., None])
        rgh = .74 + .1 * (ld - 1) + .1 * (.5 - lm)
        hh = disp('oldleather', ck, .55) * .0008
        crease = smooth(.92, .99, ridged(P * A([1, 1, .2]), 16, seed + 81)) * .8
        edge_st = (np.abs(de - .009) < .0007) * stitch_dash(x + y + z, .0065, .6)
        pol = np.clip(smooth(.4, .85, N[..., 2]) * smooth(1.6, 1.85, z), 0, 1)
        c = c * (1 - .5 * crease[..., None])
        c = lerp(c, c * 1.45 + .004, pol * .4)
        c = lerp(c, srgb(0x3a3027), edge_st.astype(np.float32) * .6)
        # 金糸の帯：裾の上（膝の下）と、片掛けは肩の下にも
        if nm == 'cloak':
            band = np.where((z > .48) & (z < .62), (z - .48) / .14, 0) + np.where((z > 1.6) & (z < 1.7), (z - 1.6) / .1, 0)
        else:
            band = np.where((z > .42) & (z < .55), (z - .42) / .13, 0)
        th, th_h = embroidery(ck, band, .28)
        c = gold_thread(c, th)
        c, h2, sc, em = charred(c, ck, de, 1.0, .35)
        cav = smooth(.75, .35, ao)
        dust = np.clip(cav * .5 + crease * .3 + ash * 1.1, 0, 1) * smooth(.35, .65, fbm(P, 20, 3, seed + 87))
        c = lerp(c, ASH * .7, dust * .55)
        rgh = rgh - .06 + .15 * crease + .15 * dust + .1 * sc - .15 * pol - .25 * th
        hh = hh - crease * .0009 + edge_st * .0003 + h2 + th_h
        # 外套の胴に走る蒼い炎の脈（裾には走らない）
        vc, vh = veins(ck, torso_amt * (z > J['coat-bot'][2] - .02) * (.8 if nm == 'coat' else 0))
        c = lerp(c, CHAR, vh * .7)
        hh = hh - vc * .0008
        put(nm, c, hh, np.clip(rgh, .3, .88), np.clip(.15 + .4 * sc + .6 * th, 0, .8))
        flame_set(ck, np.maximum(em, vc), halo=vh)

    # ---------------- 胴着：煮固めた硬い革。唐草の型押し、胸の稜線、擦れた艶。蒼い炎の脈がいちばん濃い ----------------
    vk = sel('vest')
    if vk.any():
        de = edist(('vest',), vk)
        L = ph('floral', 'Displacement', vk, .22)
        emb = np.zeros(x.shape, np.float32)
        emb[vk] = L[vk] - float(L[vk].mean())
        panel = smooth(.012, .02, de)                          # 縁から少し内側だけに型押し（縁は平らな帯）
        c = mottle(0x2c1b15, 0x3a2419) * detail('oldleather', vk, .7, 1.1)[..., None]
        c = c * (1 + 1.6 * emb * panel)[..., None]
        c = lerp(c, c * 1.6 + .01, smooth(.5, .85, ao) * smooth(.3, .7, N[..., 2] * .5 + .5) * .3)    # 張った面の艶
        groove = smooth(.003, .0, np.abs(de - .011))           # 縁取りの内の溝
        c = c * (1 - .5 * groove)[..., None]
        vc, vh = veins(vk, torso_amt)
        c = lerp(c, CHAR, vh * .75)
        c, h2, sc, em = charred(c, vk, np.ones_like(x), .5, .3)
        put('vest', c, emb * panel * .0018 - groove * .0008 - vc * .001 + h2, np.clip(.42 - .25 * emb * panel + .2 * vh, .25, .8), .15 + .4 * sc)
        flame_set(vk, np.maximum(vc, em), halo=vh)

    # ---------------- 頭巾と肩掛け：黒に近い厚い麻と毛織。顔のまわりに金糸の縁取り。顔の奥は真っ黒 ----------------
    hk = sel('hood')
    if hk.any():
        dh = edist(('hood',), hk)
        d1 = detail('hood', hk, .45, 1.0)
        c = mottle(0x23201d, 0x2a2622) * d1[..., None] * detail('wool', hk, .9, .45)[..., None]
        fray = np.clip(smooth(.007, 0, dh) * (.5 + .7 * vnoise(P, 300, seed + 76)), 0, 1)
        c = lerp(c, c * 1.3 + .003, fray * .4)
        E0 = (J['l-eye'] + J['r-eye']) / 2
        hc = A([0, J['head'][1], E0[2] - .02])
        # 顔の開きのまわりの金糸の縁取り（開きの縁から 1〜3.5cm）
        face = (np.linalg.norm(P - hc, axis=-1) < .22) & (z > J['jaw'][2] - .06)
        band = np.where(face, np.clip((dh - .008) / .026, 0, 1), 0) * (dh < .034)
        th, th_h = embroidery(hk, band, .2)
        c = gold_thread(c, th)
        c, h2, sc, em = charred(c, hk, dh, .7, .3, .04)
        c = lerp(c, ASH * .5, (ash * smooth(.4, .7, fbm(P, 20, 3, seed + 77))) * .35)
        to_c = hc - P
        dist = np.linalg.norm(to_c, axis=-1)
        inner = (np.sum(N * to_c, -1) > 0).astype(np.float32)
        dark = np.maximum(inner * smooth(.3, .12, dist), smooth(.13, .07, dist))
        c = c * (1 - .97 * dark[..., None])
        em = em * (1 - dark)
        put('hood', c, disp('hood', hk, .45) * .0016 + disp('wool', hk, .9) * .0006 + h2 + th_h, np.clip(.93 - .4 * th, 0, 1),
            np.maximum(smooth(.5, .9, dark), .18 + .4 * sc + .5 * th))
        flame_set(hk, em)

    # ---------------- 覆面：黒い編み地。顔の闇に溶ける ----------------
    mk = sel('mask')
    if mk.any():
        c = mottle(0x1e1c1a, 0x24211e) * detail('mask', mk, .7, 1.2)[..., None]
        E = (J['l-eye'] + J['r-eye']) / 2
        hc = A([0, J['head'][1], E[2] - .02])
        fd = np.linalg.norm(P - hc, axis=-1)
        md = np.maximum(smooth(.27, .15, fd), smooth(E[2] - .09, E[2] - .03, z))
        c = c * (1 - .97 * md)[..., None]
        put('mask', c, disp('mask', mk, .7) * .0012, .95, np.maximum(smooth(.5, .9, md), .25))

    put('skin', srgb(0x020202), 0, 1.0, 1.0)
    put('eyew', srgb(0x010101), 0, 1.0, 1.0)

    # ---------------- 焔の腕の下地：亀甲に割れた炭。割れ目の奥で蒼い炎が燃える（肩ほど熱い）----------------
    ak = sel('flarm')
    if ak.any():
        bk_ = detail('bark', ak, .45, 1.0)
        bd = disp('bark', ak, .45)
        plate = smooth(.75, 1.15, bk_)
        gap = smooth(.9, .62, bk_) * smooth(.35, .55, fbm(P, 14, 2, seed + 53) + .25)
        c = lerp(CHAR, srgb(0x3e3a35), plate * .8) * (.85 + .3 * n_mid[..., None])
        c = lerp(c, srgb(0x5e5a54), plate * smooth(.6, .9, fbm(P, 90, 2, seed + 51)) * .35)
        em = np.clip(gap * (.55 + .45 * fbm(P, 30, 2, seed + 52)), 0, 1)
        c = lerp(c, srgb(0x03081c), gap * .85)
        put('flarm', c, bd * .005, np.clip(.6 - .2 * plate, .3, .9), .35 + .25 * plate)
        burn[ak] = .42
        flame_set(ak, em, .66)

    # ---------------- 草摺：使い込んだ厚い革の帯。縁の縫い目、先は焼けてぼろぼろ ----------------
    tk_ = sel('tass')
    if tk_.any():
        de = edist(('tass',), tk_)
        c = mottle(0x2a1f18, 0x33261c) * detail('leather', tk_, .5, 1.3)[..., None]
        st = (np.abs(de - .008) < .0007) * stitch_dash(x + z, .006, .6)
        rv = smooth(.0045, .003, np.abs(z - (J['spine-3'][2] - .1))) * smooth(.4, .6, np.sin(np.arctan2(x, -y) * 40) * .5 + .5)   # 上の縁の鋲の列
        c = lerp(c, srgb(0x3c2f24), st * .6)
        c = lerp(c, GOLD * .7, rv)
        c, h2, sc, em = charred(c, tk_, de, .8, .3)
        vc, vh = veins(tk_, leg_amt * .6)
        put('tass', c, disp('leather', tk_, .5) * .001 + st * .0003 + rv * .001 + h2 - vc * .0006, .6 - .2 * rv, .2 + .4 * sc + .6 * rv)
        flame_set(tk_, np.maximum(em, vc), halo=vh)

    # ---------------- ズボン・長靴・帯・手袋：黒に近い革と布。脚には蒼い炎の脈 ----------------
    tk = sel('trou')
    if tk.any():
        c = mottle(0x252320, 0x2b2825) * detail('trou', tk, .7, 1.3)[..., None]
        c, h2, sc, em = charred(c, tk, np.ones_like(x), .5, .3)
        vc, vh = veins(tk, leg_amt)
        c = lerp(c, CHAR, vh * .7)
        put('trou', c, disp('trou', tk, .7) * .001 + h2 - vc * .0006, .9, .2 + .4 * sc)
        flame_set(tk, np.maximum(em, vc), halo=vh)

    lk = sel('boot', 'glove', 'belt', 'leather')
    ldd = detail('leather', lk, .6, 1.4)
    lh = disp('leather', lk, .6)
    ed = X.edge_dist(cov.copy(), 12)
    scuff = smooth(.6, .8, fbm(P, 60, 3, seed + 33))
    for nm, base, alt, r0, va in (('boot', 0x1f1712, 0x281e17, .5, .55), ('glove', 0x211913, 0x2a2018, .55, 0),
                                  ('leather', 0x2b2019, 0x33261c, .5, 0), ('belt', 0x1d1510, 0x251b14, .5, .3)):
        k = sel(nm)
        if not k.any():
            continue
        c = mottle(base, alt) * ldd[..., None]
        burnish = smooth(4, 0, ed)
        c = c * (1 - .3 * burnish[..., None])
        c = lerp(c, c * 1.5 + .01, scuff * .3)
        c, h2, sc, em = charred(c, k, np.ones_like(x), .45, .25)
        vc, vh = veins(k, leg_amt * va)
        c = lerp(c, ASH * .45, ash * .3)
        put(nm, c, lh * .0012 - burnish * .0003 + h2 - vc * .0006, r0 - .15 * scuff + .1 * sc, .2 + .4 * sc)
        flame_set(k, np.maximum(em, vc), halo=vh)

    # ---------------- 金具：くすんだ金。凹みは黒ずみ、角は擦れて明るい ----------------
    gk = sel('gold')
    if gk.any():
        tarn = smooth(.75, .35, ao) * .8 + smooth(.55, .8, fbm(P, 40, 3, seed + 62)) * .35
        worn = smooth(.006, .0, ed) * .6 + smooth(.8, .95, ao) * .25
        c = lerp(GOLD, GOLD_D, np.clip(tarn, 0, 1)) * (.85 + .3 * n_fine[..., None])
        c = lerp(c, GOLD_HI, np.clip(worn, 0, 1) * .7)
        c = lerp(c, SOOT, smooth(.6, .9, fbm(P, 25, 3, seed + 63)) * .35)
        put('gold', c, -tarn * .0003 + n_fine * .0001, np.clip(.32 + .35 * tarn - .15 * worn, .2, .8), np.clip(.95 - .4 * tarn, .4, 1))

    # ---------------- 鉄：黒い鉄。煤と錆 ----------------
    ik = sel('iron')
    if ik.any():
        rp = ph('rust', 'Diffuse', ik, .3, gray=False)
        rr = ph('rust', 'Rough', ik, .3)
        rust = smooth(.5, .75, rr) * .6
        c = srgb(0x1c1b19) * (.8 + .4 * n_fine[..., None])
        c = lerp(c, rp * .12, rust * .6)
        put('iron', c, disp('rust', ik, .3) * .0007, .5 + .35 * rust, .75 - .5 * rust)

    # ---------------- 黒い長剣：黒い鋼。長い研ぎの筋 ----------------
    bk2 = sel('blade')
    if bk2.any():
        ax = J['sword-ax'] if 'sword-ax' in J else A([0, -1, 0], np.float32)
        al = np.sum(P * ax, -1)
        streaks = fbm(np.stack([al * .05, x * 6, y * 6 + z * 6], -1), 40, 2, seed + 61)
        c = srgb(0x0d0d0f) * (.8 + .35 * streaks[..., None]) * (.9 + .2 * n_fine[..., None])
        c = lerp(c, srgb(0x2a2724), smooth(.004, .0, ed) * .4)
        put('blade', c, streaks * .0002, .26 + .12 * streaks, .92)

    # ---------------- 灯：焼けた木の枠 ----------------
    lk2 = sel('lamp')
    if lk2.any():
        wd = detail('wood', lk2, .4, 1.2)
        c = mottle(0x2a2019, 0x30251c) * wd[..., None]
        c, h2, sc, em = charred(c, lk2, np.ones_like(x), .9, .2)
        c = lerp(c, ASH * .45, ash * .5)
        put('lamp', c, h2, .7, .25 + .4 * sc)

    # 陰を色に焼き込む。蒼い炎は陰の上から足す（光る物は陰に沈まない）
    out = col * (.2 + .8 * ao[..., None]) ** 1.15
    g = np.clip(glow, 0, 1)
    EC = lerp(lerp(srgb(0x020a26), srgb(0x0e3aa8), smooth(0, .5, g)), srgb(0x6fb2ff), smooth(.55, 1, g))
    out = lerp(out, EC, smooth(.04, .4, g) * .92)
    return out, hgt, rough, metal, burn
