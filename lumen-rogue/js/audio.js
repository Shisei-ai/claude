// ============================================================
// audio.js — 効果音（音声ファイルを使わず、その場で波形を作る）
// ------------------------------------------------------------
// Web Audio API の「オシレーター（発振器）」で短い音を鳴らします。
// スマホのブラウザは「ユーザーが触ったあと」でないと音が出せないので、
// 最初のタップのときに AudioContext を作ります。
// ============================================================

let AC = null;

function audioCtx() {
  if (!G.meta || !G.meta.settings.sound) return null;
  try {
    if (!AC) AC = new (window.AudioContext || window.webkitAudioContext)();
    if (AC.state === 'suspended') AC.resume();
    return AC;
  } catch (e) {
    return null;
  }
}

/** 1音鳴らす。freq=周波数(Hz) dur=長さ(秒) type=波形 delay=遅らせる秒数 */
function tone(freq, dur, type = 'sine', vol = 0.08, delay = 0, slideTo = null) {
  const ac = audioCtx();
  if (!ac) return;
  const t0 = ac.currentTime + delay;
  const o = ac.createOscillator();
  const g = ac.createGain();
  o.type = type;
  o.frequency.setValueAtTime(freq, t0);
  if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t0 + dur);
  g.gain.setValueAtTime(0.0001, t0);
  g.gain.exponentialRampToValueAtTime(vol, t0 + 0.01);
  g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
  o.connect(g).connect(ac.destination);
  o.start(t0);
  o.stop(t0 + dur + 0.02);
}

// 和風の五音音階（ペンタトニック）で鳴らすと、何を押しても心地よく聞こえる
const PENTA = [523, 587, 659, 784, 880, 1047, 1175, 1319];

function sfx(kind, arg) {
  if (typeof window === 'undefined') return;
  try {
    switch (kind) {
      case 'tap': {
        const n = typeof arg === 'number' ? arg : 4;
        tone(PENTA[Math.max(0, PENTA.length - 1 - Math.min(n, PENTA.length - 1))], 0.12, 'triangle', 0.07);
        if (G.meta.settings.vibrate && navigator.vibrate) navigator.vibrate(8);
        break;
      }
      case 'skill':
        tone(300, 0.25, 'sawtooth', 0.04, 0, 900);
        tone(880, 0.2, 'sine', 0.05, 0.08);
        break;
      case 'chain':
        [0, 1, 2].forEach(k => tone(PENTA[3 + k], 0.12, 'square', 0.03, k * 0.05));
        break;
      case 'wave':
        [0, 2, 4].forEach((k, j) => tone(PENTA[k], 0.25, 'triangle', 0.06, j * 0.09));
        break;
      case 'clear':
        [0, 2, 4, 5, 7].forEach((k, j) => tone(PENTA[k], 0.35, 'triangle', 0.07, j * 0.08));
        break;
      case 'hurt':
        tone(180, 0.25, 'sawtooth', 0.06, 0, 70);
        if (G.meta.settings.vibrate && navigator.vibrate) navigator.vibrate([30, 40, 30]);
        break;
      case 'buy':
        tone(1047, 0.1, 'square', 0.03);
        tone(1319, 0.15, 'square', 0.03, 0.07);
        break;
      case 'ui':
        tone(660, 0.05, 'sine', 0.03);
        break;
      case 'ascend': // 次の階へ：やわらかく上っていく2音
        tone(PENTA[1], 0.18, 'sine', 0.05);
        tone(PENTA[3], 0.28, 'sine', 0.05, 0.12);
        break;
      case 'bossBreak': // 番人の最後の盤面を灯した：低い衝撃と、ひび割れるような高音
        tone(90, 0.7, 'sawtooth', 0.07, 0, 40);
        [7, 5, 4, 2, 0].forEach((k, j) => tone(PENTA[k] * 2, 0.08, 'square', 0.025, 0.05 + j * 0.04));
        [0, 2, 4, 5, 7].forEach((k, j) => tone(PENTA[k], 0.4, 'triangle', 0.06, 0.3 + j * 0.08));
        break;
      case 'bossDown': // 撃破の幕：重い鐘のような響き
        tone(110, 1.6, 'sine', 0.08, 0, 82);
        tone(220, 1.2, 'triangle', 0.04, 0.02);
        [4, 2, 0].forEach((k, j) => tone(PENTA[k], 0.8, 'sine', 0.045, 0.6 + j * 0.22));
        break;
      case 'fall': // 倒れる：灯が細くなっていくように、音が下がって消える
        tone(PENTA[4], 0.6, 'triangle', 0.06, 0, PENTA[0]);
        [3, 1, 0].forEach((k, j) => tone(PENTA[k] / 2, 0.7, 'sine', 0.05, 0.4 + j * 0.35));
        tone(98, 1.8, 'sine', 0.06, 1.2, 55);
        break;
      case 'dawn': // 夜明け：低い響きから、高く明るい和音が開いていく
        tone(130, 2.2, 'sine', 0.06, 0, 196);
        [0, 2, 4, 5, 7].forEach((k, j) => tone(PENTA[k], 1.4, 'triangle', 0.05, 0.4 + j * 0.2));
        tone(PENTA[7] * 2, 1.6, 'sine', 0.03, 1.5);
        break;
      case 'act': // 新しい層へ：低い響きの上に、ゆっくり開く和音
        tone(130, 1.2, 'sine', 0.07, 0, 98);
        [0, 2, 4, 7].forEach((k, j) => tone(PENTA[k], 0.9, 'triangle', 0.045, 0.25 + j * 0.18));
        break;
    }
  } catch (e) { /* 音が出なくてもゲームは続ける */ }
}
