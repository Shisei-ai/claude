"""武器・灯の形（Poly Haven の 3D モデル、CC0）を取ってくる。置き場所は gear_cache/（記録しない）。
Poly Haven のモデルはすべて CC0（著作権を放棄）：https://polyhaven.com/license
写真から起こした本物の古い剣や灯なので、手で組んだ形より、錆・擦り傷・刃こぼれに説得力がある。
gear.py がこれを軽くして（面を減らし、絵を小さくし）、ゲームで使う models/gear.glb にまとめる。"""
import os, sys, json, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'gear_cache')
IDS = ['antique_estoc', 'ornate_medieval_dagger', 'kite_shield', 'Lantern_01', 'wooden_lantern_01', 'machete', 'wooden_handle_saber',
       'ornate_medieval_mace', 'ornate_war_hammer', 'hatchet']
API = 'https://api.polyhaven.com/'
UA = {'User-Agent': 'ashen-well-gear-fetch'}


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def fetch(ids=IDS, res='1k'):
    out = {}
    for pid in ids:
        d = os.path.join(CACHE, pid)
        g = os.path.join(d, f'{pid}_{res}.gltf')
        if not os.path.exists(g):
            os.makedirs(os.path.join(d, 'textures'), exist_ok=True)
            f = json.loads(_get(API + 'files/' + pid))['gltf'][res]['gltf']
            for rel, inc in f['include'].items():
                print('取得', pid, rel)
                open(os.path.join(d, rel), 'wb').write(_get(inc['url']))
            info = json.loads(_get(API + 'info/' + pid))
            json.dump({'id': pid, 'name': info.get('name'), 'authors': info.get('authors', {}), 'dimensions_mm': info.get('dimensions')},
                      open(os.path.join(d, 'info.json'), 'w'), ensure_ascii=False)
            open(g, 'wb').write(_get(f['url']))
        out[pid] = g
    return out


if __name__ == '__main__':
    fetch(sys.argv[1:] or IDS)
