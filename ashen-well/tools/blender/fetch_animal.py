"""動物の形と動き（Quaternius「Ultimate Animated Animal Pack」、CC0 1.0）を取ってくる。置き場所は animal_cache/（記録しない）。
作者の配布元は https://quaternius.com 。ここでは、その glTF をそのまま収めた公開リポジトリから一つずつ取る。
狼（Wolf）：骨 AnimalArmature、動き 12 種（Idle / Walk / Gallop / Attack / Death / Idle_HitReact など）"""
import os, urllib.request
SRC = 'https://raw.githubusercontent.com/benjaminpjones/catch-the-animal/cf8e52eeb64429a210cebb4b12fe62b3ab06af2b/models/glTF/'
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'animal_cache')


def fetch(name='Wolf'):
    os.makedirs(CACHE, exist_ok=True)
    out = os.path.join(CACHE, name + '.gltf')
    if not os.path.exists(out):
        print('取得', name)
        urllib.request.urlretrieve(SRC + name + '.gltf', out)
    return out


if __name__ == '__main__':
    print(fetch())
