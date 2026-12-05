// ============================================================
// audio.js — 効果音（SE）と音楽（BGM）
// ------------------------------------------------------------
// 音声ファイルは1つも使いません。Web Audio API で、その場で波形を作って鳴らします。
//
// ■ 音の通り道（ミキサー）
//
//   [BGMの楽器] → 曲ごとの音量 → ダッキング → BGM音量 ─┬─→ マスター → 圧縮器 → スピーカー
//                                                      └─→ 残響（リバーブ）─┘
//   [効果音]   → SE音量 ──────────────────────────────┬─→ マスター
//                                                      └─→ 残響
//
//   - 残響：「塔の中の、石造りの広い空間」の響き。乱数で作ったインパルス応答を畳み込む
//   - 圧縮器（コンプレッサー）：音が重なっても割れないように、大きすぎる音を抑える
//   - ダッキング：大きな演出のあいだ、BGMを一時的に小さくして効果音を聞かせる
//
// ■ BGM のしくみ（生成音楽）
//   曲は「音階・コード進行・テンポ」と「層（パッド・鐘・琴・太鼓・風…）」の設定だけを持ちます。
//   再生中は 0.15 秒ごとに「少し先の1小節ぶん」の音を予約していきます（先読みスケジューラ）。
//   旋律は乱数で作りますが、乱数の種を「小節番号 % 曲の長さ」にしているので、
//   同じ旋律が一定の小節ごとにくり返され、ちゃんと「曲」として耳に残ります。
//
// ■ 強さ（intensity）
//   同じ層の曲でも、地図では静かに、盤面に入ると太鼓や低音が加わる、というように
//   「強さ」に応じて層を足し引きします（曲を切り替えないので、つながりが自然）。
//
// スマホのブラウザは「画面に触れたあと」でないと音を出せないので、
// 最初のタップで AudioContext を作ります（unlockAudio）。
// ============================================================

const VOL_LEVELS = [0, 0.35, 0.65, 1];   // 切・小・中・大
const VOL_NAMES = ['切', '小', '中', '大'];

const AU = {
  ctx: null,
  g: null,         // ミキサー（buildGraph の戻り値）
  lastSfxAt: 0,    // 直前に「意味のある」効果音を鳴らした時刻（警告音の重複を防ぐ）
};

// ---------- 音階 ----------
// 半音の数で書いた音階。0 が主音
const SCALES = {
  miyako: [0, 1, 5, 7, 8],          // 都節（みやこぶし）：和の、哀しく張りつめた響き
  yo: [0, 2, 5, 7, 9],              // 陽音階：民謡のような、素朴であたたかい響き
  minor: [0, 3, 5, 7, 10],          // 短調の五音
  major: [0, 2, 4, 7, 9],           // 長調の五音
  hira: [0, 2, 3, 7, 8],            // 平調子：琴の調弦。古い書庫の響き
  lydian: [0, 2, 4, 6, 7, 9, 11],   // リディア旋法：浮遊感、鏡のような透明さ
  dorian: [0, 2, 3, 5, 7, 9, 10],   // ドリア旋法：緊張しつつ、どこか凛とした響き
  phrygian: [0, 1, 3, 5, 7, 8, 10], // フリギア旋法：半音で始まる、不穏な響き
};

const midiHz = m => 440 * Math.pow(2, (m - 69) / 12);

/** 曲の音階の deg 番目の音（オクターブをまたいでもよい）の周波数 */
function degHz(th, deg, oct = 0) {
  const sc = SCALES[th.scale];
  const n = sc.length;
  const o = Math.floor(deg / n);
  const i = ((deg % n) + n) % n;
  return midiHz(th.root + 12 * (oct + o) + sc[i]);
}

// ---------- 乱数（種つき） ----------
// 同じ種からは同じ並びの乱数が出る。旋律をくり返させるために使う
function seeded(...parts) {
  let h = 2166136261;
  for (const ch of parts.join('|')) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); }
  let a = h >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// ============================================================
// ミキサーを組み立てる（本番の再生と、テスト用のオフライン描画で共用）
// ============================================================
function buildGraph(c) {
  const comp = c.createDynamicsCompressor();
  comp.threshold.value = -16;
  comp.knee.value = 12;
  comp.ratio.value = 4;
  comp.attack.value = 0.005;
  comp.release.value = 0.25;
  const master = c.createGain();
  master.gain.value = 0.9;
  master.connect(comp).connect(c.destination);

  // 残響：減衰していくノイズを「部屋の響き」として畳み込む（左右で別の乱数にして広がりを出す）
  const len = Math.floor(c.sampleRate * 2.8);
  const ir = c.createBuffer(2, len, c.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const d = ir.getChannelData(ch);
    let lp = 0;
    for (let i = 0; i < len; i++) {
      const t = i / c.sampleRate;
      lp = lp * 0.6 + (Math.random() * 2 - 1) * 0.4; // 少しこもらせて、石壁らしい柔らかさに
      d[i] = lp * Math.exp(-t * 2.3) * (t < 0.012 ? t / 0.012 : 1);
    }
  }
  const verb = c.createConvolver();
  verb.buffer = ir;
  const verbOut = c.createGain();
  verbOut.gain.value = 0.8;
  verb.connect(verbOut).connect(master);

  // BGM：曲ごとの音量 → ダッキング → BGM音量 → (マスター / 残響)
  const bgmIn = c.createGain();
  // 低すぎる音（耳に聞こえにくく、スマホのスピーカーでは割れやすい）を切る
  const lowCut = c.createBiquadFilter();
  lowCut.type = 'highpass';
  lowCut.frequency.value = 40;
  const duck = c.createGain();
  const bgmVol = c.createGain();
  const bgmWet = c.createGain();
  bgmWet.gain.value = 0.45;
  bgmIn.connect(lowCut).connect(duck).connect(bgmVol);
  bgmVol.connect(master);
  bgmVol.connect(bgmWet).connect(verb);

  // SE：SE音量 → (マスター / 残響)
  const sfxIn = c.createGain();
  const sfxWet = c.createGain();
  sfxWet.gain.value = 0.22;
  sfxIn.connect(master);
  sfxIn.connect(sfxWet).connect(verb);

  // ノイズ（風・焚き火・打撃音の素材）
  const nlen = c.sampleRate * 2;
  const noise = c.createBuffer(1, nlen, c.sampleRate);
  const nd = noise.getChannelData(0);
  for (let i = 0; i < nlen; i++) nd[i] = Math.random() * 2 - 1;

  return { master, verb, bgmIn, duck, bgmVol, sfxIn, noise };
}

// ============================================================
// 楽器（音色）。どれも (c=AudioContext, d=出力先, t=鳴らす時刻, …) の形
// ============================================================
/** 音量の包絡（エンベロープ）：t からa秒で peak まで上がり、そのあと dur 秒かけて消える */
function envGain(c, d, t, peak, a, dur) {
  const g = c.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(Math.max(peak, 0.0002), t + a);
  g.gain.exponentialRampToValueAtTime(0.0001, t + a + dur);
  g.connect(d);
  return g;
}
function oscAt(c, type, f, t, stop, d) {
  const o = c.createOscillator();
  o.type = type;
  o.frequency.setValueAtTime(f, t);
  o.connect(d);
  o.start(t);
  o.stop(stop);
  return o;
}
/** 左右の定位（-1 左 〜 +1 右）。対応していない環境ではそのまま */
function panTo(c, d, p) {
  if (!p || !c.createStereoPanner) return d;
  const n = c.createStereoPanner();
  n.pan.value = p;
  n.connect(d);
  return n;
}
function noiseSrc(c, g, t, stop) {
  const s = c.createBufferSource();
  s.buffer = g.noise;
  s.loop = true;
  s.start(t, Math.random() * 1.5);
  s.stop(stop);
  return s;
}

const INST = {
  /** 鐘：ランタンのガラスや、寺の小さな鈴のような響き（整数倍でない倍音を重ねる） */
  bell(c, d, t, f, vol, decay = 2.4, pan = 0) {
    const out = panTo(c, d, pan);
    [[1, 1, 1], [2.76, 0.32, 0.5], [5.4, 0.1, 0.28], [8.93, 0.04, 0.12]].forEach(([r, a, k]) => {
      if (f * r > 16000) return;
      const g = envGain(c, out, t, vol * a, 0.004, decay * k);
      oscAt(c, 'sine', f * r, t, t + decay * k + 0.05, g);
    });
  },
  /** 琴（はじく弦）：明るい頭の音が、すぐ丸くなって消える */
  pluck(c, d, t, f, vol, decay = 1.1, pan = 0) {
    const out = panTo(c, d, pan);
    const lp = c.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.setValueAtTime(Math.min(f * 8, 9000), t);
    lp.frequency.exponentialRampToValueAtTime(Math.max(f * 1.5, 300), t + decay * 0.6);
    const g = envGain(c, out, t, vol, 0.003, decay);
    lp.connect(g);
    const o1 = oscAt(c, 'triangle', f * 1.012, t, t + decay + 0.05, lp);
    o1.frequency.exponentialRampToValueAtTime(f, t + 0.04);
    const g2 = c.createGain();
    g2.gain.value = 0.25;
    g2.connect(lp);
    oscAt(c, 'sawtooth', f, t, t + decay + 0.05, g2);
  },
  /** パッド：ゆっくり立ち上がる、霧のような和音（少しずらした2つの波を重ねる） */
  pad(c, d, t, freqs, dur, vol, cutoff = 900, type = 'sawtooth') {
    // 波を何本も重ねるので、本数で割って「旋律の邪魔をしない」大きさにそろえる
    vol = (vol * 1.6) / (freqs.length * 2);
    const lp = c.createBiquadFilter();
    lp.type = 'lowpass';
    lp.Q.value = 0.6;
    lp.frequency.setValueAtTime(cutoff * 0.6, t);
    lp.frequency.linearRampToValueAtTime(cutoff, t + dur * 0.5);
    lp.frequency.linearRampToValueAtTime(cutoff * 0.7, t + dur);
    const g = c.createGain();
    const a = Math.min(1.6, dur * 0.35);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(vol, t + a);
    g.gain.setValueAtTime(vol, t + dur - 0.2);
    g.gain.linearRampToValueAtTime(0.0001, t + dur + 1.2);
    lp.connect(g).connect(d);
    freqs.forEach(f => {
      [-7, 7].forEach(cents => {
        const o = oscAt(c, type, f, t, t + dur + 1.3, lp);
        o.detune.value = cents;
      });
    });
  },
  /** 持続音（ドローン）：低く鳴り続ける土台の音 */
  drone(c, d, t, f, dur, vol) {
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(vol, t + dur * 0.3);
    g.gain.linearRampToValueAtTime(vol * 0.8, t + dur * 0.8);
    g.gain.linearRampToValueAtTime(0.0001, t + dur + 1);
    g.connect(d);
    oscAt(c, 'sine', f, t, t + dur + 1.1, g);
    const g2 = c.createGain();
    g2.gain.value = 0.3;
    g2.connect(g);
    oscAt(c, 'triangle', f * 2.003, t, t + dur + 1.1, g2);
  },
  /** 声（合唱のような）：のこぎり波を「あ」の母音のフィルターに通し、ゆらぎ（ビブラート）を付ける */
  choir(c, d, t, f, dur, vol) {
    vol *= 0.4; // 3本の声 × 3つの母音フィルターを重ねるぶん、小さくする
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(vol, t + dur * 0.4);
    g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.8);
    g.connect(d);
    [[700, 1], [1150, 0.6], [2600, 0.18]].forEach(([fc, a]) => {
      const bp = c.createBiquadFilter();
      bp.type = 'bandpass';
      bp.frequency.value = fc;
      bp.Q.value = 6;
      const ga = c.createGain();
      ga.gain.value = a * 3;
      bp.connect(ga).connect(g);
      [-9, 0, 9].forEach(cents => {
        const o = oscAt(c, 'sawtooth', f, t, t + dur + 0.9, bp);
        o.detune.value = cents;
        const lfo = c.createOscillator();
        lfo.frequency.value = 4.6 + Math.random();
        const lg = c.createGain();
        lg.gain.value = 9;
        lfo.connect(lg).connect(o.detune);
        lfo.start(t);
        lfo.stop(t + dur + 0.9);
      });
    });
  },
  /** 低音：丸い弦のような低い音 */
  bass(c, d, t, f, vol, dur = 0.5) {
    const lp = c.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 420;
    const g = envGain(c, d, t, vol, 0.01, dur);
    lp.connect(g);
    oscAt(c, 'triangle', f, t, t + dur + 0.05, lp);
    const g2 = c.createGain();
    g2.gain.value = 0.5;
    g2.connect(lp);
    oscAt(c, 'sine', f / 2, t, t + dur + 0.05, g2);
  },
  /** 太鼓：音程が急に下がる正弦波＋打面のノイズ */
  drum(c, d, t, vol, f0 = 120, f1 = 44, dec = 0.5, g0 = null) {
    const g = envGain(c, d, t, vol, 0.004, dec);
    const o = oscAt(c, 'sine', f0, t, t + dec + 0.05, g);
    o.frequency.exponentialRampToValueAtTime(f1, t + dec * 0.6);
    // スマホの小さなスピーカーは低い音が出にくいので、打った瞬間の「コン」という倍音を少し足す
    const gh = envGain(c, d, t, vol * 0.22, 0.002, 0.07);
    const oh = oscAt(c, 'triangle', f0 * 2.6, t, t + 0.1, gh);
    oh.frequency.exponentialRampToValueAtTime(f0 * 1.4, t + 0.07);
    if (g0) {
      const lp = c.createBiquadFilter();
      lp.type = 'lowpass';
      lp.frequency.value = 1800;
      const gn = envGain(c, d, t, vol * 0.35, 0.002, 0.05);
      lp.connect(gn);
      noiseSrc(c, g0, t, t + 0.08).connect(lp);
    }
  },
  /** 時計の針・木の打音：ごく短いノイズ */
  tick(c, d, t, vol, fc = 5200, g0, pan = 0) {
    const bp = c.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = fc;
    bp.Q.value = 4;
    const g = envGain(c, panTo(c, d, pan), t, vol, 0.001, 0.035);
    bp.connect(g);
    noiseSrc(c, g0, t, t + 0.06).connect(bp);
  },
  /** 風：ノイズを帯域フィルターに通し、中心の高さをゆっくり揺らす */
  wind(c, d, t, dur, vol, fc, g0) {
    const bp = c.createBiquadFilter();
    bp.type = 'bandpass';
    bp.Q.value = 1.4;
    const r = seeded('wind', t.toFixed(2));
    bp.frequency.setValueAtTime(fc, t);
    for (let k = 1; k <= 4; k++) bp.frequency.linearRampToValueAtTime(fc * (0.6 + r() * 0.9), t + (dur * k) / 4);
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(vol, t + dur * 0.35);
    g.gain.linearRampToValueAtTime(vol * 0.6, t + dur * 0.7);
    g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.6);
    bp.connect(g).connect(d);
    noiseSrc(c, g0, t, t + dur + 0.7).connect(bp);
  },
  /** 焚き火：ぱちぱち弾ける小さな音と、低いごうっという燃焼音 */
  crackle(c, d, t, dur, vol, g0, r) {
    const n = 3 + Math.floor(r() * 5);
    for (let k = 0; k < n; k++) {
      INST.tick(c, d, t + r() * dur, vol * (0.4 + r() * 0.6), 1800 + r() * 3000, g0, r() * 1.2 - 0.6);
    }
    const lp = c.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.value = 260;
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.linearRampToValueAtTime(vol * 1.4, t + dur * 0.5);
    g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.3);
    lp.connect(g).connect(d);
    noiseSrc(c, g0, t, t + dur + 0.4).connect(lp);
  },
  /** 吹きぬけるノイズ（術や巻き戻しの「ひゅっ」）：帯域の中心を from→to へ動かす */
  whoosh(c, d, t, dur, vol, from, to, g0, reverse = false) {
    const bp = c.createBiquadFilter();
    bp.type = 'bandpass';
    bp.Q.value = 2;
    bp.frequency.setValueAtTime(from, t);
    bp.frequency.exponentialRampToValueAtTime(to, t + dur);
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    if (reverse) { g.gain.exponentialRampToValueAtTime(vol, t + dur * 0.9); g.gain.linearRampToValueAtTime(0.0001, t + dur); }
    else { g.gain.exponentialRampToValueAtTime(vol, t + dur * 0.15); g.gain.exponentialRampToValueAtTime(0.0001, t + dur); }
    bp.connect(g).connect(d);
    noiseSrc(c, g0, t, t + dur + 0.05).connect(bp);
  },
  /** 単純な音（音程を滑らせることもできる） */
  tone(c, d, t, f, dur, type, vol, slideTo = null, a = 0.01) {
    const g = envGain(c, d, t, vol, a, dur);
    const o = oscAt(c, type, f, t, t + a + dur + 0.05, g);
    if (slideTo) o.frequency.exponentialRampToValueAtTime(slideTo, t + a + dur);
  },
};

// ============================================================
// 曲（テーマ）の設定
// ------------------------------------------------------------
//   bpm   : テンポ（1分あたりの拍）。1小節＝4拍
//   root  : 主音（MIDI番号。60 が「ド」）
//   scale : 音階（SCALES の名前）
//   prog  : コード進行（音階の何番目の音を根音にするか）。per 小節ごとに次へ
//   loop  : 旋律が何小節でくり返すか
//   gain  : 曲全体の音量の補正（ほかの曲と聞こえ方をそろえるため。省略時は1）
//   layers: 鳴らす層。min/max は「強さ」がその範囲のときだけ鳴る
//           pattern は8分音符（または16分音符）ごとの並び。null は休み
// ============================================================
const THEMES = {
  // タイトル・プロローグ：「蒼灯」。闇の中で、ひとつだけ灯っている音
  title: {
    gain: 1.38,
    bpm: 58, root: 50, scale: 'miyako', prog: [0, 2, 3, 1], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.05, cutoff: 760, oct: 0 },
      { type: 'drone', vol: 0.03, oct: -1, every: 4 },
      { type: 'bell', vol: 0.05, oct: 1, density: 0.2, decay: 3.4 },
      { type: 'wind', vol: 0.016, fc: 520, every: 2 },
    ],
  },
  // 残り火の里（灯芯選び・里・図鑑）：囲炉裏のぬくもり
  village: {
    gain: 2.27,
    bpm: 72, root: 53, scale: 'yo', prog: [0, 3, 1, 2], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.038, cutoff: 1200, oct: 0, wave: 'triangle' },
      { type: 'arp', vol: 0.04, oct: 1, pattern: [0, null, 2, null, 1, null, 4, null], inst: 'pluck', decay: 1.4 },
      { type: 'bell', vol: 0.035, oct: 2, density: 0.1, decay: 2.6 },
      { type: 'crackle', vol: 0.012 },
    ],
  },

  // ---- 塔の層（地図では強さ0、盤面では1、深い闇では2、手数切れで3） ----
  // 灰の回廊：灰の舞う、乾いた静けさ
  ash: {
    gain: 2.23,
    bpm: 64, root: 45, scale: 'minor', prog: [0, 3, 2, 4], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.045, cutoff: 650, oct: 1 },
      { type: 'bell', vol: 0.045, oct: 2, density: 0.16, decay: 3.2 },
      { type: 'wind', vol: 0.02, fc: 420, every: 2 },
      { type: 'bass', min: 1, vol: 0.06, oct: 0, pattern: [0, null, null, null, 0, null, 2, null] },
      { type: 'drum', min: 1, vol: 0.05, pattern: 'x.......x.......' },
      { type: 'arp', min: 2, vol: 0.03, oct: 1, pattern: [0, 2, 4, 2, 0, 2, 4, 5], inst: 'pluck', decay: 0.8 },
      { type: 'heart', min: 3, vol: 0.06 },
    ],
  },
  // 鏡の階：ガラスのように澄んで、音が左右に映りこむ
  mirror: {
    gain: 2.25,
    bpm: 70, root: 52, scale: 'lydian', prog: [0, 4, 5, 3], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.034, cutoff: 1900, oct: 0, wave: 'triangle' },
      { type: 'echo', vol: 0.04, oct: 2, density: 0.2, decay: 2.6 },
      { type: 'arp', min: 1, vol: 0.026, oct: 1, pattern: [0, 2, 4, 6, 4, 2, 0, 2], inst: 'bell', decay: 1.2 },
      { type: 'bass', min: 1, vol: 0.05, oct: 0, pattern: [0, null, null, null, 4, null, null, null] },
      { type: 'tick', min: 2, vol: 0.02, pattern: '..x...x...x...x.', fc: 8000 },
      { type: 'heart', min: 3, vol: 0.06 },
    ],
  },
  // 刻の書庫：時計の針と、琴の調べ
  clock: {
    gain: 2.38,
    bpm: 84, root: 48, scale: 'hira', prog: [0, 2, 3, 1], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.038, cutoff: 850, oct: 1 },
      { type: 'tick', vol: 0.022, pattern: 'x...x...x...x...', fc: 4200, alt: 6200 },
      { type: 'arp', vol: 0.03, oct: 1, pattern: [0, null, 2, null, 1, null, 2, null], inst: 'pluck', decay: 1.0 },
      { type: 'bell', vol: 0.03, oct: 2, density: 0.1, decay: 2.4 },
      { type: 'bass', min: 1, vol: 0.055, oct: 0, pattern: [0, null, 0, null, 3, null, 2, null] },
      { type: 'arp', min: 2, vol: 0.022, oct: 2, pattern: [4, 2, 4, 2, 3, 1, 3, 1], inst: 'pluck', decay: 0.5 },
      { type: 'heart', min: 3, vol: 0.06 },
    ],
  },
  // 永夜の頂：明けない夜。深く、ほとんど何も鳴らない
  night: {
    gain: 1.56,
    bpm: 52, root: 47, scale: 'miyako', prog: [0, 3, 1, 2], per: 4, loop: 8,
    layers: [
      { type: 'choir', vol: 0.03, oct: 0 },
      { type: 'drone', vol: 0.036, oct: -1, every: 4 },
      { type: 'bell', vol: 0.04, oct: 2, density: 0.09, decay: 4 },
      { type: 'wind', vol: 0.016, fc: 300, every: 4 },
      { type: 'drum', min: 1, vol: 0.06, pattern: 'x...............', f0: 90 },
      { type: 'bass', min: 2, vol: 0.05, oct: 0, pattern: [0, null, null, 0, null, null, 1, null] },
      { type: 'heart', min: 3, vol: 0.06 },
    ],
  },
  // 黒陽の祭壇：黒い太陽の熱と、不穏な半音
  sun: {
    gain: 1.69,
    bpm: 66, root: 50, scale: 'phrygian', prog: [0, 1, 0, 6], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.04, cutoff: 560, oct: -1 },
      { type: 'drone', vol: 0.03, oct: -2, every: 4 },
      { type: 'bell', vol: 0.035, oct: 1, density: 0.12, decay: 3 },
      { type: 'drum', min: 1, vol: 0.05, pattern: 'x.......x..x....', f0: 100 },
      { type: 'bass', min: 1, vol: 0.05, oct: -1, pattern: [0, null, 1, null, 0, null, null, null] },
      { type: 'choir', min: 2, vol: 0.022, oct: 0 },
      { type: 'heart', min: 3, vol: 0.06 },
    ],
  },

  // ---- 楔の番人：それぞれの「理」を音にした曲 ----
  // 灰の灯籠守（鼓動）：曲の底で、番人の心臓が脈打つ
  boss_keeper: {
    gain: 2.35,
    bpm: 92, root: 45, scale: 'minor', prog: [0, 0, 3, 2], per: 1, loop: 8,
    layers: [
      { type: 'heart', vol: 0.08, beats: [0, 2] },
      { type: 'bass', vol: 0.06, oct: 0, pattern: [0, 0, null, 0, 3, null, 2, null] },
      { type: 'pad', vol: 0.034, cutoff: 900, oct: 1 },
      { type: 'bell', vol: 0.04, oct: 1, density: 0.32, decay: 1.6 },
      { type: 'tick', vol: 0.014, pattern: '..x...x...x...x.', fc: 7000 },
      { type: 'drum', min: 3, vol: 0.05, pattern: '....x.......x...' },
    ],
  },
  // 双鏡の魔女（鏡写し）：鳴った音が、反対側で「裏返って」鳴り返す
  boss_twin: {
    gain: 2.40,
    bpm: 100, root: 52, scale: 'dorian', prog: [0, 5, 3, 4], per: 1, loop: 8,
    layers: [
      { type: 'echo', vol: 0.045, oct: 1, density: 0.36, decay: 1.6 },
      { type: 'arp', vol: 0.024, oct: 2, pattern: [0, 2, 4, 2, 0, 2, 4, 2], inst: 'bell', decay: 0.7, pans: [-0.5, 0.5] },
      { type: 'bass', vol: 0.055, oct: -1, pattern: [0, null, 0, null, 0, null, 4, null] },
      { type: 'drum', vol: 0.05, pattern: 'x.......x...x...' },
      { type: 'pad', vol: 0.03, cutoff: 1500, oct: 0, wave: 'triangle' },
      { type: 'tick', min: 3, vol: 0.02, pattern: 'x.x.x.x.x.x.x.x.', fc: 8000 },
    ],
  },
  // 刻喰らい（刻限）：急かす時計の針と、下っていく音型
  boss_devourer: {
    gain: 2.52,
    bpm: 108, root: 48, scale: 'hira', prog: [0, 3, 2, 1], per: 1, loop: 8,
    layers: [
      { type: 'tick', vol: 0.03, pattern: 'x.x.x.x.x.x.x.x.', fc: 4600, alt: 7000 },
      { type: 'arp', vol: 0.032, oct: 1, pattern: [4, 3, 2, 1, 4, 3, 2, 0], inst: 'pluck', decay: 0.6 },
      { type: 'bass', vol: 0.06, oct: -1, pattern: [0, null, 0, null, 0, null, 0, 1] },
      { type: 'drum', vol: 0.05, pattern: 'x.....x...x.....' },
      { type: 'pad', vol: 0.03, cutoff: 900, oct: 1 },
      { type: 'bell', min: 3, vol: 0.03, oct: 2, density: 0.3, decay: 1 },
    ],
  },
  // 永夜の帝（闇の核）：低い合唱と、4拍ごとに脈打つ核
  boss_emperor: {
    gain: 1.47,
    bpm: 76, root: 47, scale: 'miyako', prog: [0, 1, 3, 2], per: 1, loop: 8,
    layers: [
      { type: 'choir', vol: 0.035, oct: 0 },
      { type: 'drone', vol: 0.036, oct: -1, every: 4 },
      { type: 'drum', vol: 0.05, pattern: 'x...............', f0: 80, f1: 36, dec: 0.9 },
      { type: 'bass', vol: 0.05, oct: -1, pattern: [0, null, null, 1, null, null, 0, null] },
      { type: 'bell', vol: 0.038, oct: 1, density: 0.22, decay: 2.6 },
      { type: 'tick', min: 3, vol: 0.016, pattern: '....x.......x...', fc: 3000 },
    ],
  },
  // 黒き太陽（貪光）：光を喰らう、重く速い太鼓
  boss_blacksun: {
    gain: 1.89,
    bpm: 116, root: 50, scale: 'phrygian', prog: [0, 1, 0, 5], per: 1, loop: 8,
    layers: [
      { type: 'drum', vol: 0.06, pattern: 'x..x..x.x..x..x.', f0: 110 },
      { type: 'bass', vol: 0.06, oct: -1, pattern: [0, 0, 1, 0, 0, 0, 1, 0] },
      { type: 'pad', vol: 0.034, cutoff: 700, oct: 0 },
      { type: 'choir', vol: 0.02, oct: 0 },
      { type: 'bell', vol: 0.036, oct: 1, density: 0.3, decay: 1.4 },
      { type: 'tick', vol: 0.014, pattern: '..x...x...x...x.', fc: 6000 },
    ],
  },

  // ---- 部屋 ----
  // 油売り：少しおどけた、はずむ琴
  shop: {
    gain: 2.78,
    bpm: 88, root: 55, scale: 'major', prog: [0, 3, 1, 4], per: 1, loop: 8,
    layers: [
      { type: 'arp', vol: 0.036, oct: 0, pattern: [0, 2, 1, 3, 2, null, 4, null], inst: 'pluck', decay: 0.7 },
      { type: 'bass', vol: 0.05, oct: -1, pattern: [0, null, null, null, 2, null, null, null] },
      { type: 'bell', vol: 0.03, oct: 1, density: 0.14, decay: 1.8 },
      { type: 'tick', vol: 0.012, pattern: '....x.......x...', fc: 3500 },
      { type: 'pad', vol: 0.022, cutoff: 1300, oct: 0, wave: 'triangle' },
    ],
  },
  // 灯の間（休憩）：焚き火のそばの子守唄
  rest: {
    gain: 2.13,
    bpm: 56, root: 53, scale: 'yo', prog: [0, 3, 2, 0], per: 2, loop: 8,
    layers: [
      { type: 'crackle', vol: 0.02 },
      { type: 'pad', vol: 0.042, cutoff: 950, oct: 0, wave: 'triangle' },
      { type: 'bell', vol: 0.038, oct: 1, density: 0.14, decay: 3 },
      { type: 'drone', vol: 0.018, oct: -1, every: 4 },
    ],
  },
  // 囁き（イベント）：どこからか聞こえる声。分かれ道（強さ1）では鐘の音が加わる
  event: {
    gain: 3.20,
    bpm: 58, root: 44, scale: 'miyako', prog: [0, 2, 1, 3], per: 2, loop: 8,
    layers: [
      { type: 'choir', vol: 0.024, oct: 1 },
      { type: 'wind', vol: 0.018, fc: 700, every: 2 },
      { type: 'echo', vol: 0.032, oct: 2, density: 0.12, decay: 3 },
      { type: 'drone', min: 1, vol: 0.03, oct: -1, every: 4 },
      { type: 'toll', min: 1, vol: 0.06, every: 4 },
    ],
  },

  // ---- 結末 ----
  // 夜明け：塔の頂に灯がともり、明るい和音が開いていく
  dawn: {
    gain: 1.64,
    bpm: 66, root: 50, scale: 'major', prog: [0, 3, 4, 2], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.042, cutoff: 1800, oct: 0, wave: 'triangle' },
      { type: 'arp', vol: 0.03, oct: 1, pattern: [0, 1, 2, 3, 4, 3, 2, 1], inst: 'pluck', decay: 1.4 },
      { type: 'bell', vol: 0.04, oct: 2, density: 0.18, decay: 3 },
      { type: 'drone', vol: 0.021, oct: -1, every: 4 },
    ],
  },
  // 鎮魂：灯が尽きたあと。ゆっくり下っていく鐘
  requiem: {
    gain: 1.49,
    bpm: 50, root: 45, scale: 'miyako', prog: [0, 3, 2, 1], per: 2, loop: 8,
    layers: [
      { type: 'pad', vol: 0.04, cutoff: 600, oct: 0 },
      { type: 'bell', vol: 0.042, oct: 1, density: 0.13, decay: 4, down: true },
      { type: 'drone', vol: 0.027, oct: -1, every: 4 },
      { type: 'wind', vol: 0.014, fc: 360, every: 4 },
    ],
  },
};

// ============================================================
// 1小節ぶんの音を予約する
// ============================================================
function scheduleBar(th, id, c, g, d, t0, bar, intensity) {
  const beat = 60 / th.bpm;
  const barDur = beat * 4;
  const step8 = beat / 2;
  const step16 = beat / 4;
  const chordRoot = th.prog[Math.floor(bar / th.per) % th.prog.length];
  const chordStart = bar % th.per === 0;
  const chordDur = barDur * th.per;
  const lb = bar % th.loop; // 旋律のくり返し位置

  th.layers.forEach((L, li) => {
    if (intensity < (L.min || 0) || intensity > (L.max ?? 9)) return;
    const r = seeded(id, li, lb);
    switch (L.type) {
      case 'pad':
        if (chordStart) INST.pad(c, d, t0, [0, 2, 4].map(k => degHz(th, chordRoot + k, L.oct)), chordDur, L.vol, L.cutoff, L.wave || 'sawtooth');
        break;
      case 'choir':
        if (chordStart) {
          INST.choir(c, d, t0, degHz(th, chordRoot, L.oct), chordDur, L.vol);
          INST.choir(c, d, t0 + 0.05, degHz(th, chordRoot + 2, L.oct), chordDur, L.vol * 0.7);
        }
        break;
      case 'drone':
        if (bar % L.every === 0) INST.drone(c, d, t0, degHz(th, 0, L.oct), barDur * L.every, L.vol);
        break;
      case 'wind':
        if (bar % L.every === 0) INST.wind(c, d, t0, barDur * L.every, L.vol, L.fc, g);
        break;
      case 'crackle':
        INST.crackle(c, d, t0, barDur, L.vol, g, seeded(id, 'fire', bar));
        break;
      case 'toll':
        // 分かれ道：遠くで鳴る低い鐘
        if (bar % L.every === 0) INST.bell(c, d, t0, degHz(th, 0, -1), L.vol, 5);
        break;
      case 'bell':
      case 'echo': {
        // 旋律：8分音符の格子に、確率で音を置く（拍の頭ほど置かれやすい）
        let deg = chordRoot + [0, 2, 4][Math.floor(r() * 3)];
        for (let s = 0; s < 8; s++) {
          const p = L.density * (s === 0 ? 1.6 : s % 2 === 0 ? 1.2 : 0.55);
          if (r() >= p) continue;
          const mv = r();
          if (L.down) deg -= mv < 0.6 ? 1 : 0;
          else deg += mv < 0.35 ? -1 : mv < 0.7 ? 1 : mv < 0.85 ? 2 : -2;
          if (deg > chordRoot + 7) deg -= 3;
          if (deg < chordRoot - 3) deg += 3;
          const f = degHz(th, deg, L.oct);
          const v = L.vol * (0.7 + r() * 0.3);
          const t = t0 + s * step8;
          if (L.type === 'bell') INST.bell(c, d, t, f, v, L.decay);
          else {
            // 鏡写し：右で鳴った音が、少し遅れて左で「上下を裏返して」鳴り返す
            const mirrorDeg = 2 * chordRoot + 4 - deg;
            INST.bell(c, d, t, f, v, L.decay, 0.6);
            INST.bell(c, d, t + step8 * 0.75, degHz(th, mirrorDeg, L.oct), v * 0.6, L.decay, -0.6);
          }
        }
        break;
      }
      case 'arp':
        L.pattern.forEach((k, s) => {
          if (k == null) return;
          const f = degHz(th, chordRoot + k, L.oct);
          const pan = L.pans ? L.pans[s % L.pans.length] : 0;
          INST[L.inst](c, d, t0 + s * step8, f, L.vol * (s % 2 ? 0.75 : 1), L.decay, pan);
        });
        break;
      case 'bass':
        L.pattern.forEach((k, s) => {
          if (k == null) return;
          INST.bass(c, d, t0 + s * step8, degHz(th, chordRoot + k, L.oct), L.vol, step8 * 1.6);
        });
        break;
      case 'drum':
        [...L.pattern].forEach((ch, s) => {
          if (ch === '.') return;
          INST.drum(c, d, t0 + s * step16, L.vol * (ch === 'X' ? 1.3 : 1), L.f0 || 120, L.f1 || 44, L.dec || 0.5, g);
        });
        break;
      case 'tick':
        [...L.pattern].forEach((ch, s) => {
          if (ch === '.') return;
          const fc = L.alt && s % 8 === 4 ? L.alt : L.fc;
          INST.tick(c, d, t0 + s * step16, L.vol, fc, g, s % 8 === 4 ? 0.3 : -0.3);
        });
        break;
      case 'heart':
        // 心臓の鼓動：ドクン（強）→ドクン（弱）
        (L.beats || [0]).forEach(b => {
          const t = t0 + b * beat;
          INST.drum(c, d, t, L.vol, 70, 38, 0.32);
          INST.drum(c, d, t + 0.2, L.vol * 0.6, 62, 36, 0.28);
        });
        break;
    }
  });
  return barDur;
}

// ============================================================
// BGM：場面に合わせて曲を選び、先読みで鳴らし続ける
// ============================================================
const BGM = {
  want: null,      // 鳴らしたい曲 { id, intensity }
  cur: null,       // 再生中 { id, th, gain, bar, next }
  timer: null,

  /** 場面の曲を指定する。同じ曲なら「強さ」だけ変える（次の小節から反映） */
  set(id, intensity = 0, opts = {}) {
    this.want = id ? { id, intensity } : null;
    const c = AU.ctx;
    if (!c) return; // まだ画面に触れていない：最初のタップで始める
    if (!id || !THEMES[id] || bgmLevel() === 0) { this.stop(opts.fadeOut ?? 1); return; }
    if (this.cur && this.cur.id === id) return;
    this.stop(opts.fadeOut ?? 1.4);
    const gain = c.createGain();
    const now = c.currentTime;
    const start = now + 0.08 + (opts.delay || 0);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.linearRampToValueAtTime(THEMES[id].gain || 1, start + (opts.fadeIn ?? 1.6));
    gain.connect(AU.g.bgmIn);
    this.cur = { id, th: THEMES[id], gain, bar: 0, next: start };
    this.ensureTimer();
    this.pump();
  },
  /** 今の曲を、fade 秒かけて消す */
  stop(fade = 1.2) {
    const cur = this.cur;
    if (!cur || !AU.ctx) { this.cur = null; return; }
    const now = AU.ctx.currentTime;
    cur.gain.gain.cancelScheduledValues(now);
    cur.gain.gain.setValueAtTime(cur.gain.gain.value, now);
    cur.gain.gain.linearRampToValueAtTime(0.0001, now + fade);
    setTimeout(() => { try { cur.gain.disconnect(); } catch (e) { /* もう外れている */ } }, (fade + 4) * 1000);
    this.cur = null;
  },
  /** 少し先（0.7秒）までの小節を予約する */
  pump() {
    const c = AU.ctx;
    const cur = this.cur;
    if (!c || !cur) return;
    const ahead = c.currentTime + 0.7;
    while (cur.next < ahead) {
      const dur = scheduleBar(cur.th, cur.id, c, AU.g, cur.gain, cur.next, cur.bar, this.want ? this.want.intensity : 0);
      cur.next += dur;
      cur.bar++;
    }
  },
  ensureTimer() {
    if (!this.timer) this.timer = setInterval(() => { try { this.pump(); } catch (e) { /* 音が止まってもゲームは続ける */ } }, 150);
  },
  /** 大きな演出のあいだ、BGMを一時的に小さくする */
  duck(to = 0.35, hold = 2.5) {
    const c = AU.ctx;
    if (!c) return;
    const p = AU.g.duck.gain;
    const now = c.currentTime;
    p.cancelScheduledValues(now);
    p.setValueAtTime(p.value, now);
    p.linearRampToValueAtTime(to, now + 0.25);
    p.setValueAtTime(to, now + hold);
    p.linearRampToValueAtTime(1, now + hold + 1.5);
  },
  /** 音量設定を変えたあとに呼ぶ */
  refresh() {
    applyVolumes();
    if (bgmLevel() === 0) this.stop(0.5);
    else if (this.want && !this.cur) { const w = this.want; this.set(w.id, w.intensity); }
  },
};

function bgmLevel() { return G.meta ? G.meta.settings.bgm ?? 2 : 0; }
function seLevel() { return G.meta ? G.meta.settings.se ?? 2 : 0; }

function applyVolumes() {
  if (!AU.ctx) return;
  const now = AU.ctx.currentTime;
  AU.g.bgmVol.gain.setTargetAtTime(VOL_LEVELS[bgmLevel()] * 1.0, now, 0.05);
  AU.g.sfxIn.gain.setTargetAtTime(VOL_LEVELS[seLevel()] * 1.0, now, 0.05);
}

/** AudioContext を用意する（最初のタップのときに呼ぶ）。使えないときは null */
function audioCtx() {
  if (typeof window === 'undefined') return null;
  if (!AU.ctx) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      AU.ctx = new AC();
      AU.g = buildGraph(AU.ctx);
      applyVolumes();
      // 画面が隠れたら音を止め、戻ったら再開する（電池の節約）
      document.addEventListener('visibilitychange', () => {
        if (!AU.ctx) return;
        if (document.hidden) AU.ctx.suspend(); else AU.ctx.resume();
      });
    } catch (e) {
      AU.ctx = null;
      return null;
    }
  }
  if (AU.ctx.state === 'suspended' && !document.hidden) AU.ctx.resume();
  return AU.ctx;
}

/** 画面に触れたときに呼ぶ。音を出せる状態にして、鳴らすはずだった曲を始める */
function unlockAudio() {
  const first = !AU.ctx;
  if (!audioCtx()) return;
  if (first && BGM.want) { const w = BGM.want; BGM.set(w.id, w.intensity); }
}

// ============================================================
// 効果音
// ------------------------------------------------------------
// 方針：「過剰にしない」
//   - タップのように何度も鳴る音ほど、小さく短く、角のない音にする
//   - 音の高さは、いま流れている曲の音階から選ぶ（BGMと濁らない）
//   - 大きな音は、番人の撃破や結末など「節目」だけ
// ============================================================
/** いま流れている曲（なければタイトル曲）の音階で、deg 番目の音 */
function sceneHz(deg, oct = 0) {
  const th = (BGM.cur && BGM.cur.th) || THEMES.title;
  // 曲の主音が低すぎる場合は、効果音として聞きやすい高さ（主音を3〜4オクターブ目）に寄せる
  const base = { ...th, root: 60 + ((th.root % 12) + 12) % 12 };
  return degHz(base, deg, oct);
}

const SFX = {
  /** マスをタップ：ガラスのランタンを指で弾いたような音。灯しきりに近づくほど高くなる */
  tap(c, d, t, a, g) {
    const p = a && a.total ? 1 - a.dark / a.total : 0.5;
    const deg = Math.round(p * 6);
    if (a && a.worse) {
      // 闇を増やしてしまったタップは、低くこもった音
      INST.pluck(c, d, t, sceneHz(deg, -1), 0.1, 0.4);
    } else {
      INST.bell(c, d, t, sceneHz(deg, 0), 0.12, 0.9, (Math.random() - 0.5) * 0.3);
    }
  },
  ui(c, d, t) { INST.tone(c, d, t, 1320, 0.035, 'sine', 0.025); },
  /** 扉を選んで部屋へ入る：木の扉を押す低い音と、足音のような打音 */
  select(c, d, t, a, g) {
    INST.pluck(c, d, t, sceneHz(0, -1), 0.1, 0.6);
    INST.whoosh(c, d, t + 0.02, 0.35, 0.035, 400, 1400, g);
  },
  /** 他の棚を見る：布をめくる音と、木の棚が鳴る低い音 */
  restock(c, d, t, a, g) {
    INST.whoosh(c, d, t, 0.3, 0.04, 2400, 700, g);
    INST.pluck(c, d, t + 0.16, sceneHz(-3, -1), 0.07, 0.5);
    INST.pluck(c, d, t + 0.24, sceneHz(0, -1), 0.06, 0.6);
  },
  /** 報酬やイベントの選択肢を選ぶ：2音の小さな鈴 */
  pick(c, d, t) {
    INST.bell(c, d, t, sceneHz(2, 1), 0.05, 1.2);
    INST.bell(c, d, t + 0.09, sceneHz(4, 1), 0.045, 1.4);
  },
  /** 分かれ道で道を選ぶ：遠くで鳴る、低い鐘 */
  branch(c, d, t) {
    INST.bell(c, d, t, sceneHz(0, -2), 0.1, 4.5);
    INST.bell(c, d, t + 0.02, sceneHz(2, -1), 0.04, 3);
  },
  /** できない操作（錠のマス・燐不足など）：控えめな2音 */
  warn(c, d, t) {
    INST.pluck(c, d, t, 233, 0.05, 0.25);
    INST.pluck(c, d, t + 0.11, 208, 0.05, 0.35);
  },
  /** 術：属性ごとに音色を変える */
  skill(c, d, t, el, g) {
    switch (el) {
      case 'fire': // 炎：ごうっと燃え上がり、火の粉がはぜる
        INST.whoosh(c, d, t, 0.5, 0.22, 500, 2400, g);
        INST.tone(c, d, t, 180, 0.4, 'sine', 0.14, 110);
        INST.crackle(c, d, t + 0.1, 0.4, 0.1, g, seeded('fire', t));
        break;
      case 'ice': // 氷：ガラスが鳴るような、高く澄んだ和音
        [4, 6, 9].forEach((k, j) => INST.bell(c, d, t + j * 0.05, sceneHz(k, 1), 0.04, 1.6, j - 1));
        INST.whoosh(c, d, t, 0.4, 0.03, 9000, 5000, g);
        break;
      case 'thunder': // 雷：鋭いはじけと、遠い轟き
        INST.whoosh(c, d, t, 0.12, 0.12, 6000, 1500, g);
        INST.tone(c, d, t, 1400, 0.15, 'square', 0.025, 180);
        INST.drum(c, d, t + 0.05, 0.08, 90, 40, 0.9, g);
        break;
      case 'light': // 光：やわらかな鐘の和音が、上へひらく
        [0, 2, 4].forEach((k, j) => INST.bell(c, d, t + j * 0.07, sceneHz(k, 1), 0.045, 2));
        INST.whoosh(c, d, t, 0.6, 0.02, 3000, 9000, g);
        break;
      case 'time': // 時：カチ、コチ、と針が戻る
        INST.tick(c, d, t, 0.3, 4400, g, -0.3);
        INST.tick(c, d, t + 0.12, 0.25, 6400, g, 0.3);
        INST.tone(c, d, t + 0.05, sceneHz(4, 0), 0.5, 'sine', 0.09, sceneHz(0, 0), 0.25);
        break;
      case 'shadow': // 影：低いところから、逆再生のように膨らむ
        INST.whoosh(c, d, t, 0.45, 0.2, 300, 1200, g, true);
        INST.tone(c, d, t, 110, 0.5, 'sawtooth', 0.07, 160, 0.35);
        break;
      default: // 無属性・道具：小さな鈴
        INST.bell(c, d, t, sceneHz(4, 0), 0.09, 1.2);
        INST.whoosh(c, d, t, 0.25, 0.04, 1500, 4000, g);
    }
  },
  /** 連灯：曲の音階で駆け上がる3音 */
  chain(c, d, t) {
    [2, 4, 6].forEach((k, j) => INST.bell(c, d, t + j * 0.06, sceneHz(k, 1), 0.04, 1));
  },
  /** 燐を得た：ごく小さなきらめき */
  energy(c, d, t) {
    INST.bell(c, d, t, sceneHz(7, 1), 0.025, 0.8, 0.3);
    INST.bell(c, d, t + 0.07, sceneHz(9, 1), 0.02, 0.9, -0.3);
  },
  /** 盤面（1幕）を灯しきった */
  wave(c, d, t) {
    [0, 2, 4, 7].forEach((k, j) => INST.bell(c, d, t + j * 0.08, sceneHz(k, 0), 0.055, 1.6));
  },
  /** 部屋を灯しきった */
  clear(c, d, t, a, g) {
    [0, 2, 4, 5, 7, 9].forEach((k, j) => INST.bell(c, d, t + j * 0.075, sceneHz(k, 0), 0.055, 1.8));
    INST.bell(c, d, t + 0.5, sceneHz(0, 1), 0.06, 3);
    INST.whoosh(c, d, t + 0.4, 1.2, 0.02, 3000, 10000, g);
  },
  /** 灯火が削れた：にぶい衝撃と、濁った2音 */
  hurt(c, d, t, a, g) {
    INST.drum(c, d, t, 0.12, 100, 40, 0.35, g);
    INST.tone(c, d, t, 196, 0.25, 'triangle', 0.035, 150);
    INST.tone(c, d, t, 208, 0.25, 'triangle', 0.03, 158);
  },
  /** 灯火が戻った */
  heal(c, d, t) {
    [0, 2, 4].forEach((k, j) => INST.bell(c, d, t + j * 0.1, sceneHz(k, 0), 0.045, 1.6));
  },
  /** 油で買い物：小銭が触れ合う音 */
  buy(c, d, t) {
    INST.bell(c, d, t, 2093, 0.05, 0.4, -0.2);
    INST.bell(c, d, t + 0.06, 2637, 0.05, 0.5, 0.2);
    INST.bell(c, d, t + 0.13, 3136, 0.04, 0.6);
  },
  /** 巻き戻し・盤面を最初に戻す：ひゅるっと逆向きに吸いこまれる */
  rewind(c, d, t, a, g) {
    INST.whoosh(c, d, t, 0.35, 0.18, 4000, 600, g, true);
  },
  // ---- 番人の理 ----
  pulse(c, d, t) { // 鼓動：心臓が脈打つ
    INST.drum(c, d, t, 0.14, 72, 38, 0.32);
    INST.drum(c, d, t + 0.2, 0.09, 64, 36, 0.28);
  },
  core(c, d, t) { // 闇の核：低くうなる脈動
    INST.tone(c, d, t, 62, 0.6, 'sine', 0.1, 48, 0.08);
    INST.choir(c, d, t, sceneHz(1, -1), 0.5, 0.025);
  },
  devour(c, d, t, a, g) { // 貪光：光が呑みこまれる
    INST.tone(c, d, t, 520, 0.35, 'sine', 0.12, 70);
    INST.whoosh(c, d, t, 0.35, 0.1, 2000, 200, g);
  },
  timeReset(c, d, t, a, g) { // 刻限：時が巻き戻る
    INST.whoosh(c, d, t, 0.9, 0.25, 6000, 300, g, true);
    for (let k = 0; k < 6; k++) INST.tick(c, d, t + k * 0.09, 0.25, 7000 - k * 700, g, k % 2 ? 0.3 : -0.3);
    INST.drum(c, d, t + 0.9, 0.12, 90, 40, 0.6, g);
  },
  erosion(c, d, t, a, g) { // 侵蝕：闇がにじむ
    INST.crackle(c, d, t, 0.4, 0.07, g, seeded('ero', t));
    INST.tone(c, d, t, 90, 0.5, 'sine', 0.12, 60);
  },
  // ---- 移動・節目 ----
  ascend(c, d, t) { // 次の階へ：やわらかく上る2音
    INST.bell(c, d, t, sceneHz(1, 0), 0.04, 1.2);
    INST.bell(c, d, t + 0.13, sceneHz(3, 0), 0.04, 1.6);
  },
  act(c, d, t) { // 新しい層へ：低い響きの上に、ゆっくり開く和音
    INST.drone(c, d, t, 65, 1.4, 0.08);
    [0, 2, 4, 7].forEach((k, j) => INST.bell(c, d, t + 0.3 + j * 0.2, sceneHz(k, 0), 0.045, 2.2));
  },
  bossBreak(c, d, t, a, g) { // 番人の最後の盤面を灯した：衝撃と、ひび割れる高音
    INST.drum(c, d, t, 0.2, 110, 36, 1.2, g);
    INST.whoosh(c, d, t, 0.5, 0.06, 8000, 2000, g);
    [7, 5, 4, 2, 0].forEach((k, j) => INST.bell(c, d, t + 0.05 + j * 0.035, sceneHz(k, 2), 0.018, 0.4));
    [0, 2, 4, 5, 7].forEach((k, j) => INST.bell(c, d, t + 0.35 + j * 0.08, sceneHz(k, 0), 0.05, 2));
  },
  bossDown(c, d, t) { // 撃破の幕：大きな鐘と、「鎮」の印が押される音
    INST.bell(c, d, t, 98, 0.12, 6);
    INST.bell(c, d, t + 0.01, 147, 0.05, 4);
    INST.drum(c, d, t + 1.5, 0.12, 160, 60, 0.25);
    [4, 2, 0].forEach((k, j) => INST.bell(c, d, t + 2 + j * 0.25, sceneHz(k, 0), 0.04, 2.4));
  },
  fall(c, d, t, a, g) { // 倒れる：灯が細くなっていくように、音が下がって消える
    INST.tone(c, d, t, sceneHz(4, 0), 0.7, 'triangle', 0.05, sceneHz(0, -1));
    [3, 1, 0].forEach((k, j) => INST.bell(c, d, t + 0.5 + j * 0.4, sceneHz(k, -1), 0.05, 2.2));
    INST.drone(c, d, t + 1.2, 55, 2, 0.06);
    INST.wind(c, d, t, 2.6, 0.03, 380, g);
  },
  dawn(c, d, t, a, g) { // 夜明け：低い響きから、高く明るい和音が開いていく
    INST.pad(c, d, t, [130.8, 196, 261.6, 329.6], 2.6, 0.05, 2400, 'triangle');
    [0, 2, 4, 5, 7, 9].forEach((k, j) => INST.bell(c, d, t + 0.4 + j * 0.18, degHz({ root: 62, scale: 'major' }, k, 0), 0.045, 2.6));
    INST.whoosh(c, d, t + 0.4, 2.2, 0.02, 2000, 12000, g);
  },
};

/** 効果音を鳴らす。kind は SFX の名前、arg は音ごとの追加情報 */
function sfx(kind, arg) {
  if (typeof window === 'undefined') return;
  try {
    if (kind === 'tap' && G.meta.settings.vibrate && navigator.vibrate) navigator.vibrate(8);
    if (kind === 'hurt' && G.meta.settings.vibrate && navigator.vibrate) navigator.vibrate([30, 40, 30]);
    if (seLevel() === 0) return;
    const c = audioCtx();
    if (!c || !SFX[kind]) return;
    // 警告音は、ほかの効果音と同時なら鳴らさない（理の発動などには専用の音があるため）
    const now = c.currentTime;
    if (kind === 'warn' && now - AU.lastSfxAt < 0.15) return;
    if (kind !== 'ui') AU.lastSfxAt = now;
    SFX[kind](c, AU.g.sfxIn, now + 0.005, arg, AU.g);
  } catch (e) { /* 音が出なくてもゲームは続ける */ }
}
