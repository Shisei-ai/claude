"""効果の絵（風切り・回復の光・血しぶき・砂ぼこり・突きの風）を 1 枚にまとめる。
素材：Kenney「Particle Pack」（CC0、https://kenney.nl/assets/particle-pack。
GitHub の写し Calinou/kenney-particle-pack の addons/kenney_particle_pack/ を使用）。
白い絵の「明るさ×不透明度」を灰色 1 枚（L）にして 128px の升目 4×4 に並べる。
ゲームでは、光るもの（風切り・回復）はこの灰色を色付きで「足し算」で重ね、
血と砂ぼこりは灰色を不透明度（alphaMap）として、暗い赤／灰色で塗る。
使い方: python fx_atlas.py <kenney_particle_pack のフォルダ> <出力 png>
"""
import sys
from PIL import Image
CELLS = ['trace_07', 'circle_05', 'light_01', 'light_03', 'magic_05', 'dirt_01', 'dirt_02', 'dirt_03',
         'smoke_04', 'smoke_07', 'smoke_05', 'smoke_01',   # 3 段目：砂ぼこり（槍の駆け込み・大剣の叩きつけ）
         'trace_04', 'twirl_02', 'muzzle_04', 'trace_01']  # 4 段目：槍の跳び突きの風（円錐に流れる筋・渦の輪・尖った風）
S = 128
src, out = sys.argv[1], sys.argv[2]
A = Image.new('L', (S * 4, S * 4), 0)
for i, n in enumerate(CELLS):
    im = Image.open(f'{src}/{n}.png').convert('RGBA')
    r, g, b, a = im.split()
    lum = Image.merge('RGB', (r, g, b)).convert('L')
    # 明るさ×不透明度
    px = [int(l * al / 255) for l, al in zip(lum.tobytes(), a.tobytes())]
    v = Image.new('L', im.size); v.putdata(px)
    v = v.resize((S - 4, S - 4), Image.LANCZOS)   # 升目の縁に 2px の余白（隣の絵がにじまない）
    if n.startswith('smoke'):
        # 煙の絵は四角の縁まで「ごく薄いもや」が残っていて、何枚も重ねると四角い枠が見える。
        # ごく薄い所（明るさ 12 未満）を消し、縁へ向かって丸く消えるように絞る
        w = S - 4; c = (w - 1) / 2
        px = v.tobytes(); res = []
        for k, val in enumerate(px):
            y, x = divmod(k, w)
            r = ((x - c) ** 2 + (y - c) ** 2) ** .5 / c          # 0 まん中〜1 縁
            t = min(1, max(0, (1 - r) / .3)); m = t * t * (3 - 2 * t)
            res.append(int(max(0, val - 12) * 255 / 243 * m))
        v.putdata(res)
    A.paste(v, ((i % 4) * S + 2, (i // 4) * S + 2))
A.save(out, optimize=True)
print(out, A.size)
