"""MakeHuman の素体（CC0）と体つきの差分を取ってくる。置き場所は mh_cache/（記録しない）。
素体・差分は MakeHuman プロジェクトが CC0 1.0 で公開している：https://github.com/makehumancommunity/makehuman"""
import os, urllib.request
BASE = 'https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/'
FILES = ['3dobjs/base.obj',
         'targets/macrodetails/caucasian-male-young.target', 'targets/macrodetails/asian-male-young.target',
         'targets/macrodetails/universal-male-young-maxmuscle-averageweight.target',
         'targets/macrodetails/universal-male-young-averagemuscle-minweight.target',
         'targets/macrodetails/height/male-young-averagemuscle-averageweight-maxheight.target',
         'targets/macrodetails/proportions/male-young-averagemuscle-averageweight-idealproportions.target']
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'mh_cache')


def fetch():
    os.makedirs(CACHE, exist_ok=True)
    for f in FILES:
        out = os.path.join(CACHE, os.path.basename(f))
        if not os.path.exists(out):
            print('取得', f)
            urllib.request.urlretrieve(BASE + f, out)
    return CACHE


if __name__ == '__main__':
    fetch()
