"""効果の絵（風切り・回復の光・血しぶき）を 1 枚にまとめる。
素材：Kenney「Particle Pack」（CC0、https://kenney.nl/assets/particle-pack。
GitHub の写し Calinou/kenney-particle-pack の addons/kenney_particle_pack/ を使用）。
白い絵の「明るさ×不透明度」を灰色 1 枚（L）にして 128px の升目 4×2 に並べる。
ゲームでは、光るもの（風切り・回復）はこの灰色を色付きで「足し算」で重ね、
血は灰色を不透明度（alphaMap）として暗い赤で塗る。
使い方: python fx_atlas.py <kenney_particle_pack のフォルダ> <出力 png>
"""
import sys
from PIL import Image
CELLS = ['trace_07', 'circle_05', 'light_01', 'light_03', 'magic_05', 'dirt_01', 'dirt_02', 'dirt_03']
S = 128
src, out = sys.argv[1], sys.argv[2]
A = Image.new('L', (S * 4, S * 2), 0)
for i, n in enumerate(CELLS):
    im = Image.open(f'{src}/{n}.png').convert('RGBA')
    r, g, b, a = im.split()
    lum = Image.merge('RGB', (r, g, b)).convert('L')
    # 明るさ×不透明度
    px = [int(l * al / 255) for l, al in zip(lum.tobytes(), a.tobytes())]
    v = Image.new('L', im.size); v.putdata(px)
    v = v.resize((S - 4, S - 4), Image.LANCZOS)   # 升目の縁に 2px の余白（隣の絵がにじまない）
    A.paste(v, ((i % 4) * S + 2, (i // 4) * S + 2))
A.save(out, optimize=True)
print(out, A.size)
