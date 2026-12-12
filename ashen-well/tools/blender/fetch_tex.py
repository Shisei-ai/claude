"""布・革・錆・汚れの写真の質感（Poly Haven、CC0）を取ってくる。置き場所は tex_cache/（記録しない）。
Poly Haven の質感はすべて CC0（著作権を放棄）：https://polyhaven.com/license
使い道：
- 色の「むら・織り目・しわ」だけを写真から借り、色そのものは主人公の色に染め直す（hero_paint.py）
- 高さの写真（displacement）は、法線の絵（凹凸）に足す
- 汚れの写真（しみのある漆喰や打ち放しの床）は、しみ・汚れの形の型として使う"""
import os, json, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'tex_cache')
# 名前 -> (Poly Haven の id, 取る絵の種類)
SETS = {
    'coat': ('hessian_230', ('Diffuse', 'Displacement', 'Rough')),          # 外套：目の粗い厚手の麻布
    'hood': ('hessian_380', ('Diffuse', 'Displacement')),                    # 頭巾：もう少し細かい麻布
    'wool': ('poly_wool_herringbone', ('Diffuse', 'Displacement')),          # 外套に重ねる毛織のむら
    'mask': ('knitted_fleece', ('Diffuse', 'Displacement')),                 # 覆面：編み地
    'trou': ('denim_fabric_05', ('Diffuse', 'Displacement')),                # ズボン：厚い綾織
    'leather': ('brown_leather', ('Diffuse', 'Displacement', 'Rough')),     # 長靴・手袋・帯：しわのある革
    'oldleather': ('fabric_leather_02', ('Diffuse', 'Displacement')),        # 胴着：古びた革
    'rust': ('rust_coarse_01', ('Diffuse', 'Displacement', 'Rough')),       # 金具：錆
    'wood': ('fine_grained_wood', ('Diffuse', 'Rough')),             # 宿敵の杖：古い木
    'stain1': ('brushed_concrete_2', ('Diffuse',)),                          # しみの型
    'stain2': ('blue_plaster_weathered', ('Diffuse',)),                      # しみ・色あせの型
    'rmetal': ('rusty_metal_02', ('Diffuse', 'Displacement', 'Rough')),      # 聖騎士の鎧：錆びた鋼
    'gmetal': ('green_metal_rust', ('Diffuse', 'Rough')),                    # 聖騎士の鎧：緑青と水垢
    'linen': ('rough_linen', ('Diffuse', 'Displacement')),                   # 聖騎士の陣羽織：目の粗い麻
    'jacq': ('quatrefoil_jacquard_fabric', ('Diffuse', 'Displacement')),     # 陣羽織の縁の織り模様
    'caban': ('caban', ('Diffuse', 'Displacement')),                         # 聖騎士の外套：厚い毛織
    'wallp': ('decrepit_wallpaper', ('Diffuse', 'Displacement')),          # 書庫番の紙の長衣・頁：黄ばみ・しみ・めくれ
    'plaster': ('clay_plaster', ('Diffuse', 'Displacement')),               # 書庫番の骨の角：細かなひびと粒
    'bark': ('pine_bark', ('Diffuse', 'Displacement')),                     # 最初の灯持ちの炭の腕：亀甲に割れた炭
    'mudcrack': ('mud_cracked_dry_03', ('Diffuse', 'Displacement')),        # 焼けて縮み、ひび割れた革
    'floral': ('floral_jacquard', ('Diffuse', 'Displacement')),             # 最初の灯持ちの刺繍・型押しの唐草模様
}
API = 'https://api.polyhaven.com/files/'
UA = {'User-Agent': 'ashen-well-texture-fetch'}


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def fetch(res='1k'):
    os.makedirs(CACHE, exist_ok=True)
    out = {}
    for name, (pid, kinds) in SETS.items():
        files = None
        for k in kinds:
            path = os.path.join(CACHE, f'{name}_{k}.jpg')
            if not os.path.exists(path):
                files = files or json.loads(_get(API + pid))
                url = files[k][res]['jpg']['url']
                print('取得', pid, k)
                open(path, 'wb').write(_get(url))
            out[(name, k)] = path
        # 一枚の写真が実物で何 m 四方か（模様の大きさを合わせるため）
        ip = os.path.join(CACHE, f'{name}_info.json')
        if not os.path.exists(ip):
            info = json.loads(_get('https://api.polyhaven.com/info/' + pid))
            json.dump({'id': pid, 'size_m': [d / 1000 for d in info.get('dimensions', [300, 300])],
                       'authors': info.get('authors', {})}, open(ip, 'w'))
        out[(name, 'info')] = ip
    return out


if __name__ == '__main__':
    fetch()
