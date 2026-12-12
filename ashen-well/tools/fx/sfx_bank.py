"""宿敵の技の音（録った音の素材）を 1 つの束 models/sfx.json にまとめる。

素材はすべて CC0（クレジット不要・改変自由）：
  - Kenney「Impact Sounds」「RPG Audio」（kenney.nl。GitHub の写し Boyquotes/kenney-impact-sounds-for-godot・
    Boyquotes/kenney-rpg-audio-for-godot）
  - OpenGameArt の CC0 の音（GitHub の写し zuujis-cc0/opengameart-sound-effect*）：
    「150 Combat Sound Effects」(untamedpixels)、「80 CC0 RPG SFX」「80 CC0 creature SFX」「40 CC0 water/splash/slime SFX」
    「75 CC0 breaking/falling/hit SFX」(rubberduck)、「20 Sword Sound Effects」「16 Monster Growls」「Bones Rattle」(StarNinjas)、
    「Fire Staff Sound Effects」(LEGIT Audio)、「Creepy incoherent chanting」、「Demon voice」、「Deep bone crack/break SFX」、
    「Metal footsteps on concrete」、「Metal clang, explosions, zing」、「Misc SFX pack」、「Fireball」(Julien Matthey)
どれも短く切り（頭の無音を詰め、尾が消えたところで切って 20ms で絞る）、ピークを -1 dBFS にそろえ、
モノラル 44.1kHz・64kbps の MP3 にして base64 で JSON に入れる（ページはこれを 1 回読み、Web Audio で鳴らす）。
音の高さ・大きさ・左右・遠さは、鳴らすときにゲームが決める（巨体ほど低く鳴らす、など）。

使い方: python sfx_bank.py <素材の写しを置くフォルダ> <出力 json>
  フォルダに写しが無ければ、git の blob なしの浅い複製で取ってきて、使う音だけを取り出す。
"""
import base64, json, os, subprocess, sys
import numpy as np

SR = 44100
K_IMP = ('Boyquotes/kenney-impact-sounds-for-godot', 'kenney-impact', 'addons/kenney impact sounds/')
K_RPG = ('Boyquotes/kenney-rpg-audio-for-godot', 'kenney-rpg', 'addons/kenney rpg audio/')
def oga(n): return ('zuujis-cc0/opengameart-sound-effect' + n, 'oga' + n, '')
O0, O8, O9, O10, O11 = oga(''), oga('-8'), oga('-9'), oga('-10'), oga('-11')
CMB = '150-combat-sound-effects/150gameeffectsounds/'
RPG = '80-cc0-rpg-sfx/80-CC0-RPG-SFX_0/'
WAT = '40-cc0-water-splash-slime-sfx/water-splash-slime-sfx/'
FST = 'fire-staff-sound-effects/legit_audio_fire_staff_-_free_0/LEGIT Audio_FIRE STAFF - FREE/Wavs/'
# 名前: (写し, 中の道, 最長の秒, 頭から飛ばす秒)
BANK = {
 # --- どの宿敵にも：床を打つ・砕ける・重い一撃・足音・構えのきらめき・風切り ---
 'boom':    (O0, CMB + '03_explosions_destruction/low_frequency_explosion_001_48kHz_16bit_1s_a63b8c61_s04.wav', 1.0, 0),
 'boomL':   (O0, CMB + '03_explosions_destruction/low_frequency_explosion_000_48kHz_16bit_2s_84586419_s04.wav', 1.7, 0),
 'crunch':  (O0, CMB + '03_explosions_destruction/explosion_crunch_000_48kHz_16bit_0.78s_e875be4e_s04.wav', .8, 0),
 'rock0':   (K_IMP, 'impact_mining_000.ogg', 1, 0),
 'rock1':   (K_IMP, 'impact_mining_001.ogg', 1, 0),
 'rock2':   (K_IMP, 'impact_mining_002.ogg', 1, 0),
 'rubble':  (O10, '75-cc0-breaking-falling-hit-sfx/sfx_breaking_and_falling/bfh1_falling_01.ogg', 1.1, 0),
 'thud0':   (K_IMP, 'impact_punch_heavy_000.ogg', .7, 0),
 'thud1':   (K_IMP, 'impact_punch_heavy_002.ogg', .6, 0),
 'soft':    (K_IMP, 'impact_soft_heavy_000.ogg', .6, 0),
 'step0':   (K_IMP, 'footstep_concrete_000.ogg', .3, 0),
 'step1':   (K_IMP, 'footstep_concrete_004.ogg', .3, 0),
 'shing0':  (K_RPG, 'draw_knife_1.ogg', .6, 0),
 'shing1':  (K_RPG, 'draw_knife_2.ogg', .6, 0),
 'sword0':  (O9, '20-sword-sound-effects-attacks-and-clashes/sword_-_starninjas_1/sword - StarNinjas/sword.6.ogg', .55, 0),
 'sword1':  (O9, '20-sword-sound-effects-attacks-and-clashes/sword_-_starninjas_1/sword - StarNinjas/sword.3.ogg', .6, 0),
 'swish':   (O10, 'misc-sfx-pack/SFX/SFX/Swish.ogg', .6, 0),
 'wind':    (O0, CMB + '04_magic_spells/Wind Spell Impact 5_s07.wav', 1.4, 0),
 'clang':   (O11, 'metal-clang-explosions-zing/psii-metal-play-set-1/psii-metal-play-set-1/clang1.wav', .5, 0),
 'die':     (O10, RPG + 'creature_die_01.ogg', 1.1, 0),
 # --- 灰被りの司祭：ひびの入った鐘・香炉の鎖・祈りの声・残り火 ---
 'bell0':   (K_IMP, 'impact_bell_heavy_000.ogg', 1.5, 0),
 'bell1':   (K_IMP, 'impact_bell_heavy_001.ogg', 1.7, 0),
 'chain0':  (O10, RPG + 'chain_01.ogg', .55, 0),
 'chain1':  (O10, RPG + 'chain_02.ogg', .5, 0),
 'chant':   (O10, 'creepy-incoherent-chanting/Creepychanting/chant2.wav', 2.2, 0),
 'fireI':   (O0, CMB + '04_magic_spells/Fire Spell Impact 4_s06.wav', 1.3, 0),
 'roar0':   (O10, RPG + 'creature_roar_02.ogg', 1.1, 0),
 # --- 溺れた聖騎士：鎧・波・水しぶき・泡 ---
 'metal0':  (K_IMP, 'impact_metal_heavy_000.ogg', .3, 0),
 'metal1':  (K_IMP, 'impact_metal_heavy_001.ogg', .4, 0),
 'plate':   (K_IMP, 'impact_plate_heavy_001.ogg', .4, 0),
 'mstep0':  (O8, 'metal-footsteps-on-concrete/metal_steps_48k24b/metal_steps_01.wav', .2, 0),
 'mstep1':  (O8, 'metal-footsteps-on-concrete/metal_steps_48k24b/metal_steps_04.wav', .2, 0),
 'splash0': (O10, WAT + 'splash_04.ogg', 1.0, 0),
 'splash1': (O10, WAT + 'splash_01.ogg', 1.1, 0),
 'splash2': (O10, WAT + 'splash_05.ogg', 1.0, 0),
 'waterI':  (O0, CMB + '04_magic_spells/Water Spell Impact 1_s06.wav', 1.5, 0),
 'bubble':  (O10, WAT + 'bubble_02.ogg', .4, 0),
 'roar1':   (O10, RPG + 'creature_roar_03.ogg', 1.2, 0),
 # --- 骨の書庫番：頁・骨の砕ける音・ささやくような詠唱・墨と土 ---
 'page0':   (K_RPG, 'book_flip_1.ogg', .5, 0),
 'page1':   (K_RPG, 'book_flip_2.ogg', .5, 0),
 'bone0':   (O8, 'deep-bone-crackbreak-sfx/deep_breaks/Deep Break 1.wav', 1, 0),
 'bone1':   (O8, 'deep-bone-crackbreak-sfx/deep_breaks/Deep Break 6.wav', .9, 0),
 'rattle0': (O9, 'bones-rattle/bones_rattle/2.ogg', .2, 0),
 'rattle1': (O9, 'bones-rattle/bones_rattle/5.ogg', .2, 0),
 'earth':   (O0, CMB + '04_magic_spells/Earth Spell Impact 4_s07.wav', 1.3, 0),
 'growl':   (O8, 'demon-voice/all_demon_lord_audio_files_0/DL DEMON GROWL 4.wav', 2.0, 0),
 # --- 最初の灯持ち：蒼い焔（噴き上がる・薙ぐ・爆ぜる）・黒い長剣 ---
 'fnova':   (O0, CMB + '04_magic_spells/Fire Spell Impact 1_s06.wav', 1.7, 0),
 'fwhoosh': (O10, RPG + 'spell_fire_06.ogg', 1.0, 0),
 'fburst':  (O9, FST + 'LEGIT_FIR_Fire_Staff 7-Audio.wav', .5, 0),
 'fcolumn': (O9, FST + 'LEGIT_FIR_Fire_Staff 3-Audio.wav', 1.7, 0),
 'fireball':(O11, 'fireball-1/105016__julien-matthey__jm-fx-fireball-01.wav', 1.5, 0),
 'roar2':   (O10, '80-cc0-creature-sfx/80-CC0-creature-SFX_0/roar_02.ogg', 1.0, 0),
}


def fetch(src, root):
    repo, d, pre = src
    path = os.path.join(root, d)
    if not os.path.isdir(path):
        subprocess.run(['git', 'clone', '-q', '--filter=blob:none', '--no-checkout', '--depth', '1',
                        f'https://github.com/{repo}.git', path], check=True)
    return path, pre


def load(fn):
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'quiet', '-i', fn, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).copy()


def shape(x, maxd, skip):
    x = x[int(skip * SR):]
    w = 256; n = len(x) // w
    env = np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(1)) + 1e-9
    db = 20 * np.log10(env / env.max())
    on = max(0, int(np.argmax(db > -40)) * w - int(.005 * SR))
    x = x[on:on + int(maxd * SR)]
    n = len(x) // w; env = np.sqrt((x[:n * w].reshape(n, w) ** 2).mean(1)) + 1e-9
    db = 20 * np.log10(env / env.max())
    live = np.where(db > -50)[0]
    end = min(len(x), (int(live[-1]) + 2) * w) if len(live) else len(x)
    x = x[:end]
    f = min(len(x), int(.02 * SR)); x[-f:] *= np.linspace(1, 0, f) ** 2
    return x / (np.abs(x).max() + 1e-9) * 10 ** (-1 / 20)


def mp3(x):
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'quiet', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                        '-c:a', 'libmp3lame', '-b:a', '64k', '-f', 'mp3', '-'], input=x.astype(np.float32).tobytes(),
                       capture_output=True, check=True)
    return r.stdout


def main():
    root, out = sys.argv[1], sys.argv[2]
    os.makedirs(root, exist_ok=True)
    clips, tot, secs = {}, 0, 0
    for k, (src, sub, maxd, skip) in BANK.items():
        path, pre = fetch(src, root)
        rel = pre + sub
        fn = os.path.join(path, rel)
        if not os.path.exists(fn):
            subprocess.run(['git', '-C', path, 'checkout', 'HEAD', '--', rel], check=True, capture_output=True)
        x = shape(load(fn), maxd, skip)
        b = mp3(x)
        clips[k] = base64.b64encode(b).decode()
        tot += len(b); secs += len(x) / SR
        print(f'{k:9s} {len(x) / SR:5.2f}s {len(b) / 1024:5.1f}KB  {src[0]}:{sub}')
    json.dump({'note': 'CC0 の音の素材（tools/fx/sfx_bank.py が作る）。値は MP3 の base64', 'clips': clips},
              open(out, 'w'), separators=(',', ':'))
    print(f'{len(clips)} clips, {secs:.1f}s, mp3 {tot / 1024:.0f}KB -> {out} {os.path.getsize(out) / 1024:.0f}KB')


if __name__ == '__main__':
    main()
