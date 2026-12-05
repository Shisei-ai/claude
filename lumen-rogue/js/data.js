// ============================================================
// data.js — 世界設定・スキル・セット効果・コンボ・秘宝・アイテム・呪い・イベント・灯芯
// ------------------------------------------------------------
// ゲームの「中身」はすべてここにデータとして書いてあります。
// 新しいスキルを足したいときは SKILLS に1つ追加するだけでOKです。
//
// 用語（ゲーム内の呼び名 ← プログラム上の名前）
//   灯火（ともしび） ← hp       ランタンの炎＝主人公の命
//   燐（りん）       ← energy   スキルを使うための燃料
//   連灯（れんとう） ← chain    闇を連続で減らした回数
//   油（あぶら）     ← gold     闇の世界の通貨
//   陽の欠片         ← shards   ランを終えると持ち帰れる、太陽のかけら
//   灯芯（とうしん） ← chars    ランタンに挿す芯。開始時のスキルが変わる
//
// スキルの書き方:
//   name   : 表示名        el     : 属性(ELEMENTSのキー)
//   rarity : common / uncommon / rare
//   kind   : 'active'（ボタンで使う） / 'passive'（装備するだけで効く）
//   target : 'cell'（マスを選ぶ） / 'none'（すぐ発動）
//   cost   : [Lv1, Lv2, Lv3] の燐の消費
//   limit  : [Lv1, Lv2, Lv3] 1盤面（＝1幕）あたりの使用回数上限（省略=無制限）
//   minCost: コスト軽減の下限（省略時は1。ただし元のコストがそれ以下ならそちら）
//
// 【調整方針】燐は冒険全体で持ち越す貴重品。強い術ほど「1盤面1回まで」の制限を付け、
//   盤面は基本的に自分の頭（タップ）で解き、術は詰まったときの切り札として使う。
//   desc(lv)        : 説明文
//   use(S, lv, t)   : 効果。S はステージ操作用の道具箱（stage.js の API）
//                     S.light(i) 灯す / S.darken(i) 闇に戻す / S.toggle(i) 反転 など
//   canUse(S, lv)   : 使えないときに理由の文字列を返す（省略可）
//   hooks           : パッシブ効果。stage.js が決まったタイミングで呼ぶ
//      waveStart(S, lv)      各ウェーブ開始時
//      stageStart(S, lv)     ステージ開始時（1回だけ）
//      afterAction(S, lv, a) 行動の後（a.lit = 今回灯ったマス数）
//      clear(S, lv)          ステージクリア時
// ============================================================

// ------------------------------------------------------------
// 世界設定（物語の文章）
// ------------------------------------------------------------
const LORE = {
  prologue: [
    '太陽が輝きを失い、闇に覆われた世界。',
    'かつて灯っていた僅かな光が絶えぬよう、人々は静かに耐え忍んで生きていた。',
    'その中であなたは、その手に握った『蒼いランタン』の力で、唯一新たに「灯す」ことができる存在である。',
    '『蒼いランタン』は、あなたをある場所へと導いていた。',
    '──塔。世界の果てに聳える、世界の楔。',
    'あなたは導きに従い、塔へと挑む。',
  ],
  victory: [
    '楔の頂に、蒼い灯がともった。',
    '塔を伝って光が地の果てまで走り──遥か彼方で、太陽がわずかに瞬いた。',
    '世界はまだ暗い。けれど今夜、闇は少しだけ浅い。',
  ],
  defeat: [
    'ランタンの灯火が、闇に呑まれて細く消えた。',
    '……気がつくと、あなたは塔の麓に立っている。',
    '蒼いランタンは、何事もなかったかのように、ふたたび塔を指していた。',
  ],
};

// ------------------------------------------------------------
// 塔の層（ACTS）とルート（ROUTES）
// ------------------------------------------------------------
// 塔は3つの深さに分かれ、2つ目・3つ目の深さには「道」が2つずつある。
// どちらへ進むかは、囁きの部屋で出会う「分かれ道」で選ぶ（選ばなければ霧が決める）。
// 道ごとに、出やすい盤面の法則・部屋・待っている番人が変わる。
//
//   mods      : その層の盤面に追加で付きやすい法則 { 法則id: 確率 }
//   rooms     : 部屋の出やすさの補正 { 部屋の種類: 重みの増減 }
//   goldMul   : もらえる油の倍率
//   teaser    : 分かれ道で見せる、その道の特徴
const ACTS = {
  ash: {
    depth: 1, name: '灰の回廊', boss: 'keeper',
    text: 'かつて人々が灯した灯籠が、冷たい灰となって並ぶ回廊。ここから先に、光を知る者はいない。',
  },
  mirror: {
    depth: 2, name: '鏡の階', boss: 'twin', mods: { x: 0.3 },
    text: '磨かれた黒い鏡が、灯りの法則を歪めている。映るのは、灯らないあなたの影ばかり。',
    teaser: '鏡が法則を歪める。×字の盤面が多い',
  },
  clock: {
    depth: 2, name: '刻の書庫', boss: 'devourer', mods: { erosion: 0.3 }, goldMul: 1.25,
    text: '止まった時計と崩れた書物が積もる書庫。闇の手が頁をめくるたび、時がこぼれ落ちていく。',
    teaser: '闇の手（侵蝕）が多いが、油が多く手に入る',
  },
  night: {
    depth: 3, name: '永夜の頂', boss: 'emperor', mods: { wrap: 0.3 }, rooms: { rest: 6 },
    text: '世界の楔の心臓部。太陽から輝きを奪ったものが、この闇の底で眠っている。',
    teaser: '輪廻の盤面が多い。灯の間（休憩）が見つかりやすい',
  },
  sun: {
    depth: 3, name: '黒陽の祭壇', boss: 'blacksun', rooms: { elite: 10, treasure: 4 },
    text: '光を喰らう黒い太陽を祀る祭壇。ここでは灯りそのものが、供物として捧げられてきた。',
    teaser: '深い闇（強敵）が多く、光の遺物が見つかりやすい',
  },
};
const ROUTES = [['ash'], ['mirror', 'clock'], ['night', 'sun']];


const SKILLS = {
  // ---------------- 炎：力ずくで「灯す」破壊力 ----------------
  fireball: {
    name: '火球', el: 'fire', rarity: 'uncommon', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [3, 2, 2], limit: [1, 1, 1],
    desc: lv => (lv < 3 ? '対象を中心に十字5マスを灯す' : '対象を中心に3×3マスを灯す') + '（封じられた闇も焼き払う）。1盤面1回まで',
    use(S, lv, t) {
      const area = S.area(t, lv < 3 ? 'cross' : 'square');
      if (S.hasCombo('frostfire') && area.some(i => S.cell(i).frozen > 0)) S.gainEnergy(1, '氷炎');
      area.forEach(i => S.light(i));
    },
  },
  ember: {
    name: '灯点し', el: 'fire', rarity: 'common', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [1, 1, 1], limit: [2, 3, 4],
    desc: lv => `1マスを灯す（封じられた闇も解く）。1盤面${lv + 1}回まで`,
    use(S, lv, t) { S.light(t); },
  },
  inferno: {
    name: '業火', el: 'fire', rarity: 'legend', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [4, 3, 4], limit: [1, 1, 1],
    desc: lv => (lv < 3 ? '対象の行をすべて灯す' : '対象の行と列をすべて灯す') + '。1盤面1回まで',
    use(S, lv, t) {
      S.area(t, lv < 3 ? 'row' : 'rowcol').forEach(i => S.light(i));
    },
  },
  kindling: {
    name: '延焼', el: 'fire', rarity: 'uncommon', kind: 'passive',
    // 燐を生む効果だったが「術で燐を稼いでまた術」の循環を生むので、燃え広がる効果に変更
    desc: lv => `炎の術で灯したマスのとなりの闇${lv}つに、火が燃え移る`,
  },

  // ---------------- 氷：凍らせて「反転しない」マスを作る ----------------
  freeze: {
    name: '凍結', el: 'ice', rarity: 'common', kind: 'active', target: 'cell',
    cost: [1, 1, 1],
    desc: lv => `1マスを${[3, 4, 6][lv - 1]}手のあいだ凍結する（反転しなくなる）`,
    use(S, lv, t) { S.freeze(t, [3, 4, 6][lv - 1], false); },
  },
  glacier: {
    name: '氷河', el: 'ice', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [3, 3, 3], limit: [1, 1, 1],
    desc: lv => `灯っているマスをすべて${[1, 2, 3][lv - 1]}手のあいだ凍結する（闇に戻らなくなる）。1盤面1回まで`,
    use(S, lv) {
      S.allCells().filter(i => !S.cell(i).dark).forEach(i => S.freeze(i, [1, 2, 3][lv - 1], false));
    },
  },
  shatter: {
    name: '氷葬', el: 'ice', rarity: 'uncommon', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [2, 2, 2], limit: [1, 1, 1],
    desc: lv => `${lv === 3 ? '3×3' : '十字5マス'}の闇を凍結。${lv === 1 ? 3 : 2}手後に砕けて灯る（封じられた闇も砕ける）。1盤面1回まで`,
    use(S, lv, t) {
      S.area(t, lv === 3 ? 'square' : 'cross')
        .filter(i => S.cell(i).dark)
        .forEach(i => S.freeze(i, lv === 1 ? 3 : 2, true));
    },
  },
  permafrost: {
    name: '永久凍土', el: 'ice', rarity: 'common', kind: 'passive',
    desc: lv => `凍結の持続が+${lv}手`,
  },

  // ---------------- 雷：ランダムに、連鎖的に灯す ----------------
  bolt: {
    name: '落雷', el: 'thunder', rarity: 'common', kind: 'active', target: 'none',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [2, 2, 2],
    desc: lv => `ランダムな闇マスを${[2, 3, 4][lv - 1]}つ灯す`,
    use(S, lv) {
      S.randomDark([2, 3, 4][lv - 1]).forEach(i => S.light(i));
    },
  },
  chainBolt: {
    name: '連鎖雷', el: 'thunder', rarity: 'rare', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [3, 3, 3], limit: [1, 1, 1],
    desc: lv => `闇マスから、つながった闇を伝って最大${[3, 4, 6][lv - 1]}マス灯す。1盤面1回まで`,
    use(S, lv, t) {
      let n = [3, 4, 6][lv - 1];
      if (S.flags.bloodstorm) { n *= 2; S.flags.bloodstorm = false; S.toast('血の嵐！'); }
      S.connectedDark(t, n).forEach(i => S.light(i));
    },
  },
  capacitor: {
    name: '蓄電', el: 'thunder', rarity: 'uncommon', kind: 'passive',
    desc: lv => ['連灯達成に必要な数-1', '連灯達成に必要な数-1。連灯の燐を1ステージ2回まで得られる', '連灯達成に必要な数-2。連灯の燐を1ステージ2回まで得られる'][lv - 1],
  },
  staticField: {
    name: '静電気', el: 'thunder', rarity: 'common', kind: 'passive',
    desc: lv => `${[6, 5, 4][lv - 1]}回タップするたびに、ランダムな闇マス1つを灯す`,
  },

  // ---------------- 光：タップの「形」を変える・導きを得る ----------------
  pinpoint: {
    name: '一点照射', el: 'light', rarity: 'uncommon', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [2, 2, 1], limit: [1, 0, 0],
    desc: lv => '1マスだけを反転する（封じられた闇も解いて反転する）' + (lv === 1 ? '。1盤面1回まで' : ''),
    use(S, lv, t) {
      S.unseal(t);
      S.toggle(t);
      if (S.hasCombo('mirrorlight') && S.mods.mirror > 0) {
        const m = S.mirror(t);
        if (m !== t) S.toggle(m);
      }
    },
  },
  diagonal: {
    name: '斜光', el: 'light', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 1],
    desc: lv => `次の${lv}回のタップが「×字」の形になる`,
    use(S, lv) {
      S.addMod('diagonal', lv + (S.hasSet('light', 2) ? 1 : 0));
      if (S.hasCombo('starlight')) S.addMod('lance', 1);
    },
  },
  lance: {
    name: '光槍', el: 'light', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [2, 2, 2],
    desc: lv => `次の${lv}回のタップが「行と列すべて」を反転する`,
    use(S, lv) {
      S.addMod('lance', lv + (S.hasSet('light', 2) ? 1 : 0));
      if (S.hasCombo('starlight')) S.addMod('diagonal', 1);
    },
  },
  invert: {
    name: '反転世界', el: 'light', rarity: 'legend', kind: 'active', target: 'none',
    cost: [4, 4, 3], limit: [1, 1, 1],
    desc: () => '盤面のすべてのマスの光と闇を入れ替える（凍結・封印は除く）。1盤面1回まで',
    use(S) { S.allCells().forEach(i => S.toggle(i)); },
  },
  guide: {
    name: '導きの光', el: 'light', rarity: 'rare', kind: 'active', target: 'none',
    // 強すぎたので調整：燐2・1盤面の回数制限あり。Lv1は「範囲」しか教えてくれない
    cost: [2, 2, 1], limit: [1, 1, 2],
    desc: lv => '蒼いランタンが、' + (lv === 1 ? '次に押すべきマスがある3×3の範囲を、ぼんやり照らす'
      : lv === 2 ? '次に押すべきマスを1つだけ示す' : '次に押すべきマスを2つまで示す')
      + '。灯しきれない形なら教えてくれる',
    use(S, lv) { if (lv === 1) S.showHints(1, true); else S.showHints(lv === 2 ? 1 : 2); },
  },

  // ---------------- 時：手数を操る ----------------
  rewind: {
    name: '巻き戻し', el: 'time', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 1], limit: [1, 2, 3], noHistory: true,
    desc: lv => `直前の行動を取り消す（手数も戻る。燐は戻らない）。1盤面${lv}回まで`,
    canUse: S => (S.historyLength() === 0 ? '取り消せる行動がない' : null),
    use(S) { S.rewind(); },
  },
  haste: {
    name: '加速', el: 'time', rarity: 'common', kind: 'active', target: 'none',
    cost: [2, 2, 2],
    desc: lv => `手数+${[2, 3, 4][lv - 1]}`,
    use(S, lv) { S.addMoves([2, 3, 4][lv - 1]); },
  },
  foresight: {
    name: '予知', el: 'time', rarity: 'uncommon', kind: 'passive',
    desc: lv => `各ウェーブ開始時の手数+${[1, 2, 3][lv - 1]}`,
    hooks: { waveStart(S, lv) { S.addMoves([1, 2, 3][lv - 1], true); } },
  },
  stopwatch: {
    name: '時止め', el: 'time', rarity: 'legend', kind: 'active', target: 'none',
    cost: [3, 3, 3], limit: [1, 1, 1],
    desc: lv => `次の${[2, 3, 4][lv - 1]}回のタップは手数を消費しない。1盤面1回まで`,
    use(S, lv) { S.addMod('stopwatch', [2, 3, 4][lv - 1]); },
  },

  // ---------------- 影：灯火を代償にした力 ----------------
  bloodPact: {
    name: '血の契約', el: 'shadow', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [0, 0, 0], minCost: 0, limit: [1, 1, 1],
    desc: lv => `灯火を${lv === 1 ? 2 : 1}削り、燐+${lv === 3 ? 3 : 2}。1盤面1回まで`,
    canUse: (S, lv) => (S.hp() <= (lv === 1 ? 2 : 1) ? '灯火が足りない' : null),
    use(S, lv) {
      S.damage(lv === 1 ? 2 : 1, true);
      S.gainEnergy(lv === 3 ? 3 : 2);
      S.flags.pactUsed = true; // 紅月（身代わり）用
      if (S.hasCombo('bloodstorm')) S.flags.bloodstorm = true;
    },
  },
  eclipse: {
    name: '日蝕', el: 'shadow', rarity: 'rare', kind: 'active', target: 'cell',
    breaksSeal: true, // 封じられた闇を破れる（マップで「破る手段」として数える）
    cost: [3, 3, 3], limit: [1, 1, 1],
    desc: lv => `対象の行と列の闇をすべて灯す。その代償に、ランダムな${[4, 3, 2][lv - 1]}マスが闇に還る。1盤面1回まで`,
    use(S, lv, t) {
      const area = S.area(t, 'rowcol');
      area.forEach(i => S.light(i));
      const newmoon = S.hasCombo('newmoon') && S.hp() <= S.maxHp() / 2;
      if (!newmoon) S.randomLit([4, 3, 2][lv - 1], area).forEach(i => S.darken(i));
    },
  },
  mirror: {
    name: '影写し', el: 'shadow', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [1, 1, 1],
    desc: lv => `次の${lv}回のタップが、点対称の位置にも同時に起きる`,
    canUse: S => (S.mirrorBoard() ? 'この盤面はもとから鏡写し' : null),
    use(S, lv) { S.addMod('mirror', lv); },
  },
  lastStand: {
    name: '背水', el: 'shadow', rarity: 'rare', kind: 'passive',
    desc: lv => `灯火が最大の${['半分', '6割', '7割'][lv - 1]}以下のとき、全スキルのコスト-1（最低1）`,
  },
  soulHarvest: {
    name: '魂狩り', el: 'shadow', rarity: 'common', kind: 'passive',
    desc: lv => `クリア時に手数が${[3, 2, 1][lv - 1]}以上残っていれば灯火+1`,
    hooks: {
      clear(S, lv) { if (S.moves() >= [3, 2, 1][lv - 1]) S.heal(1, '魂狩り'); },
    },
  },

  // ---------------- 無属性 ----------------
  focus: {
    name: '集中', el: 'none', rarity: 'common', kind: 'passive',
    // 「毎回燐が湧く」と術が実質無料になるので、「燐が尽きていたら少しだけ戻す」安全網に変更
    desc: lv => `ステージ開始時、燐が${lv === 3 ? 3 : 2}未満なら${lv === 3 ? 3 : 2}まで戻る` + (lv >= 2 ? '。燐の上限+1' : ''),
    hooks: {
      stageStart(S, lv) {
        const want = lv === 3 ? 3 : 2;
        if (S.energy() < want) S.gainEnergy(want - S.energy(), '集中');
      },
    },
  },
  greed: {
    name: '倹約', el: 'none', rarity: 'common', kind: 'passive',
    desc: lv => `クリア時にもらえる油+${[30, 60, 100][lv - 1]}%`,
  },

  // ============================================================
  // ここから下は「ビルドの軸」を増やすために足した術。
  // 方針：
  //  ・術から燐が湧く循環は作らない（燐はあくまで腕前と部屋のクリアで得る）
  //  ・盤面を「読みやすく」はしない。ルールをねじ曲げる・資源を変換する・番人の理に抗う、のどれか
  //  ・他属性の術と自然に噛み合う「きっかけ」（炎の術を使った／凍ったマスがある／連灯／手数切れ）を持たせる
  // ============================================================

  // ---------------- 炎 ----------------
  wildfire: {
    name: '野火', el: 'fire', rarity: 'common', kind: 'active', target: 'cell', needsDark: true,
    breaksSeal: true,
    cost: [2, 2, 1], limit: [1, 1, 1],
    // 闇が長く続く列ほど得をする＝盤面の「形」を見て狙う術
    desc: lv => `対象の闇から${lv === 1 ? '左右' : '上下左右'}へ、闇が続くかぎり灯す（封じられた闇も焼く）。1盤面1回まで`,
    use(S, lv, t) { S.darkRun(t, lv === 1 ? 'h' : 'hv').forEach(i => S.light(i)); },
  },
  heatHaze: {
    name: '陽炎', el: 'fire', rarity: 'rare', kind: 'passive',
    // 炎の術 → 手数を使わないタップ。「灯す」と「押す」をつなぐ
    desc: lv => `炎の術を使うと、次の${lv}回のタップは手数を消費しない`,
  },
  shiranui: {
    name: '不知火', el: 'fire', rarity: 'rare', kind: 'active', target: 'none',
    breaksSeal: true,
    cost: [3, 2, 2], limit: [1, 1, 1],
    desc: lv => '封じられた闇をすべて灯す' + (lv === 3 ? '。錠のかかった闇も灯す' : '') + '。1盤面1回まで',
    use(S, lv) {
      const lit = S.allCells().filter(i => S.cell(i).seal || (lv === 3 && S.cell(i).lock && S.cell(i).dark));
      lit.forEach(i => S.light(i));
      if (S.hasCombo('wisp')) lit.forEach(i => S.spread([i], 1));
    },
  },

  // ---------------- 氷 ----------------
  frostward: {
    name: '霜の守り', el: 'ice', rarity: 'common', kind: 'active', target: 'cell',
    cost: [1, 1, 1],
    desc: lv => `対象の十字5マスのうち、灯っているマスを${[2, 3, 4][lv - 1]}手のあいだ凍結する（闇に戻らなくなる）`,
    use(S, lv, t) {
      S.area(t, S.hasCombo('rime') ? 'square' : 'cross').filter(i => !S.cell(i).dark).forEach(i => S.freeze(i, [2, 3, 4][lv - 1], false));
    },
  },
  icicle: {
    name: '氷柱', el: 'ice', rarity: 'rare', kind: 'active', target: 'cell',
    cost: [2, 2, 2], limit: [1, 1, 1],
    // 盤面を「凍った線」で区切って、小さな盤面として解く
    desc: lv => `対象の${lv === 3 ? '行と列' : '行'}を、灯も闇もまとめて${lv === 1 ? 2 : 3}手のあいだ凍結する。1盤面1回まで`,
    use(S, lv, t) {
      const shape = lv === 3 ? 'rowcol' : 'row';
      const cells = new Set(S.area(t, shape));
      if (S.hasCombo('icemirror')) S.area(S.mirror(t), shape).forEach(i => cells.add(i));
      const fall = S.hasCombo('glacierfall');
      cells.forEach(i => S.freeze(i, lv === 1 ? 2 : 3, fall && S.cell(i).dark));
    },
  },
  hibernate: {
    name: '冬籠り', el: 'ice', rarity: 'uncommon', kind: 'passive',
    // 「削られない」にすると、安い凍結術と合わせて手数の制限そのものが消えてしまうので、最大でも4回に1回は削られる
    desc: lv => `凍ったマスが盤面にある間、手数切れのタップで灯火が削られるのが${lv + 1}タップに1回になる`,
  },

  // ---------------- 雷 ----------------
  charge: {
    name: '帯電', el: 'thunder', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 1],
    desc: lv => `次の${lv + 1}回のタップは、闇が減らなくても連灯が途切れない`,
    use(S, lv) { S.addMod('charge', lv + 1); },
  },
  thunderclap: {
    name: '雷鳴', el: 'thunder', rarity: 'uncommon', kind: 'passive',
    // 闇を減らし続ける「良いタップ」の連なりが、手数になって返ってくる
    desc: lv => `連灯が${[4, 3, 2][lv - 1]}の倍数に達するたび、手数+1`,
  },
  thunderNet: {
    name: '雷網', el: 'thunder', rarity: 'rare', kind: 'active', target: 'none',
    breaksSeal: true,
    cost: [3, 2, 2], limit: [1, 1, 1],
    desc: lv => `闇のかたまり（つながった闇）ごとに、ランダムな${lv === 3 ? 2 : 1}マスを灯す。1盤面1回まで`,
    use(S, lv) { S.darkIslands().forEach(isl => S.pickFrom(isl, lv === 3 ? 2 : 1).forEach(i => S.light(i))); },
  },

  // ---------------- 光 ----------------
  halo: {
    name: '光環', el: 'light', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [2, 2, 1],
    desc: lv => `次の${lv === 1 ? 1 : 2}回のタップが「3×3」の形になる`,
    use(S, lv) { S.addMod('halo', (lv === 1 ? 1 : 2) + (S.hasSet('light', 2) ? 1 : 0)); },
  },
  sweep: {
    name: '横薙ぎ', el: 'light', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 1],
    desc: lv => `次の${lv}回のタップが「横一列の3マス」の形になる`,
    use(S, lv) { S.addMod('sweep', lv + (S.hasSet('light', 2) ? 1 : 0)); },
  },
  afterglow: {
    name: '残光', el: 'light', rarity: 'uncommon', kind: 'passive',
    // 形を変えたタップを「うまく」使えたときだけ得をする＝読みの腕前に報いる
    desc: lv => `形を変えたタップ（斜光・光槍・光環・横薙ぎ）で闇が${[4, 3, 2][lv - 1]}つ以上減ったら、手数を消費しない`,
  },

  // ---------------- 時 ----------------
  stillness: {
    name: '静謐', el: 'time', rarity: 'uncommon', kind: 'passive',
    desc: lv => `「無駄のない灯し」のたび、灯火+1（1ステージ${lv}回まで）`,
  },
  stasis: {
    name: '停滞', el: 'time', rarity: 'rare', kind: 'active', target: 'none',
    cost: [2, 2, 2], limit: [1, 1, 1],
    // 番人の理や闇の手への「答え」になる術。刻限（時が戻る理）は止められない
    desc: lv => `次の${[4, 6, 8][lv - 1]}回のタップのあいだ、闇の手と番人の理（鼓動・闇の核・貪光）が止まる。1盤面1回まで`,
    use(S, lv) { S.addMod('stasis', [4, 6, 8][lv - 1]); },
  },
  timeWalk: {
    name: '時渡り', el: 'time', rarity: 'rare', kind: 'active', target: 'none',
    cost: [3, 2, 2], limit: [1, 1, 2], noHistory: true,
    desc: lv => `盤面と手数を、この盤面の始まりに戻す。1盤面${lv === 3 ? 2 : 1}回まで`,
    use(S) { S.timeWalk(); },
  },

  // ---------------- 影 ----------------
  shadowstep: {
    name: '影踏み', el: 'shadow', rarity: 'uncommon', kind: 'passive',
    desc: lv => `手数切れのタップで灯火が削られるとき、燐があれば代わりに燐1を払う（1盤面${lv + 1}回まで）`,
  },
  duskveil: {
    name: '宵闇の衣', el: 'shadow', rarity: 'common', kind: 'passive',
    desc: lv => `灯火が最大の半分以下なら、各盤面の手数+${lv}`,
    hooks: { waveStart(S, lv) { if (S.hp() <= S.maxHp() / 2) S.addMoves(lv, true); } },
  },
  sacrifice: {
    name: '身代わり', el: 'shadow', rarity: 'uncommon', kind: 'active', target: 'cell',
    breaksSeal: true,
    cost: [0, 0, 0], minCost: 0, limit: [1, 1, 2],
    desc: lv => `灯火を${lv === 1 ? 2 : 1}削り、対象をタップしたのと同じ形で反転する（手数は使わない。封じられた闇も解く）。1盤面${lv === 3 ? 2 : 1}回まで`,
    canUse: (S, lv) => (!S.flags.pactUsed || !S.hasCombo('crimson')) && S.hp() <= (lv === 1 ? 2 : 1) ? '灯火が足りない' : null,
    use(S, lv, t) {
      if (!(S.flags.pactUsed && S.hasCombo('crimson'))) S.damage(lv === 1 ? 2 : 1);
      const at = [t];
      if (S.hasCombo('twilight') && S.mods.mirror > 0 && S.mirror(t) !== t) at.push(S.mirror(t));
      at.forEach(p => S.pressShape(p).forEach(i => { S.unseal(i); S.toggle(i); }));
    },
  },

  // ---------------- 無属性 ----------------
  prism: {
    name: '七色の灯', el: 'none', rarity: 'legend', kind: 'passive',
    // セット効果（同じ属性を集める）とは逆向きの道：ばらばらの属性を集めるほど得をする
    desc: lv => `宿した術の属性（無を除く）が${lv === 1 ? 4 : 3}種類以上なら、全スキルのコスト-1（最低1）` + (lv === 3 ? '。燐の上限+1' : ''),
  },
  whetstone: {
    name: '研鑽', el: 'none', rarity: 'uncommon', kind: 'passive',
    desc: lv => `灯の間で芯を整えると、宿したほかの術${lv === 3 ? 2 : 1}つもLv+1` + (lv >= 2 ? '。さらに灯火+2' : ''),
  },
};

// 最初は封じられていて、残り火の里で解放するスキル
const LOCKED_SKILLS = ['inferno', 'invert', 'stopwatch', 'eclipse', 'lastStand', 'shiranui', 'thunderNet', 'timeWalk', 'prism'];

// ------------------------------------------------------------
// セット効果：同じ属性のスキルを2つ / 3つ装備すると発動
// ------------------------------------------------------------
const SETS = {
  fire:    { 2: '炎スキルのコスト-1（最低1）', 3: '炎スキルを使うたび、ランダムな闇1つも灯る' },
  ice:     { 2: '凍結の持続+1手', 3: '凍結中のマスは、クリア判定で「灯っている」扱いになる' },
  thunder: { 2: '連灯達成に必要な数-1', 3: '雷スキルでマスを灯すと連灯+1' },
  light:   { 2: '斜光・光槍・光環・横薙ぎの効果が1回ぶん増える', 3: '各ウェーブ開始時に、次に押すべきマスが1つ示される' },
  time:    { 2: '残り手数ボーナスの油が2倍', 3: '手数が0になったとき、1度だけ手数+3' },
  shadow:  { 2: '灯火が削られるとき、50%で無効化する', 3: '深い闇・楔の番人を越えると最大灯火+1' },
};

// ------------------------------------------------------------
// コンボ：特定の2つのスキルを同時に装備すると発動
// ------------------------------------------------------------
const COMBOS = [
  { id: 'starlight',   name: '星光',   a: 'diagonal',  b: 'lance',       desc: '斜光か光槍を使うと、もう片方の効果も1回ぶん得る（×字＋行列＝星形）' },
  { id: 'frostfire',   name: '氷炎',   a: 'freeze',    b: 'fireball',    desc: '火球の範囲に凍結マスがあると燐+1' },
  { id: 'timebolt',    name: '時の雷', a: 'bolt',      b: 'rewind',      desc: '巻き戻しで落雷を取り消すと、落雷の燐が戻る（運命の引き直し）' },
  { id: 'mirrorlight', name: '鏡光',   a: 'mirror',    b: 'pinpoint',    desc: '影写しの効果中、一点照射も点対称の位置に届き、コスト-1' },
  { id: 'bloodstorm',  name: '血の嵐', a: 'bloodPact', b: 'chainBolt',   desc: '血の契約の後、次の連鎖雷で灯せる数が2倍' },
  { id: 'eternity',    name: '永劫',   a: 'stopwatch', b: 'staticField', desc: '時止め中は、静電気のカウントが2倍速で進む' },
  { id: 'whitenight',  name: '白夜',   a: 'glacier',   b: 'invert',      desc: '反転世界のコスト-1（最低1）。凍った灯は闇に反転しない' },
  { id: 'thunderfire', name: '雷火',   a: 'kindling',  b: 'capacitor',   desc: '連灯達成のたびに、ランダムな闇1つを灯す' },
  // ---- 新しい術とつなぐコンボ ----
  { id: 'frozentime',  name: '凍てる刻', a: 'stasis',     b: 'glacier',     desc: '停滞の効果中は、凍結の残り時間が減らない' },
  { id: 'stormfront',  name: '前線',     a: 'charge',     b: 'thunderclap', desc: '帯電の効果中は、闇が減らなかったタップも連灯+1になる' },
  { id: 'aurora',      name: '極光',     a: 'halo',       b: 'frostward',   desc: '光環のタップで灯ったマスは、1手のあいだ凍る（すぐ闇に戻らない）' },
  { id: 'longnight',   name: '長夜',     a: 'duskveil',   b: 'lastStand',   desc: '灯火が最大の半分以下なら、手数切れで灯火が削られるのが2タップに1回になる' },
  { id: 'crimson',     name: '紅月',     a: 'sacrifice',  b: 'bloodPact',   desc: '血の契約を使ったステージでは、身代わりが灯火を削らない' },
  { id: 'blazeclock',  name: '劫火の刻', a: 'heatHaze',   b: 'stopwatch',   desc: '手数を消費しないタップが残っている間、炎の術のコスト-1（最低1）' },
  { id: 'rebirth',     name: '再誕',     a: 'stillness',  b: 'timeWalk',    desc: '時渡りで戻すと、タップの数も数え直す（もう一度「無駄のない灯し」を狙える）' },
  { id: 'icemirror',   name: '氷鏡',     a: 'icicle',     b: 'mirror',      desc: '氷柱が、点対称の位置の行（列）も凍らせる' },
  { id: 'twilight',    name: '黄昏',     a: 'sacrifice',  b: 'mirror',      desc: '影写しの効果中、身代わりも点対称の位置に届く' },
  { id: 'livewire',    name: '活線',     a: 'charge',     b: 'staticField', desc: '帯電の効果中は、静電気のカウントが2倍速で進む' },
  { id: 'wildland',    name: '燎原',     a: 'wildfire',   b: 'kindling',    desc: '野火で灯したマスからは、延焼が2倍燃え移る' },
  { id: 'sunspear',    name: '陽槍',     a: 'afterglow',  b: 'lance',       desc: '光槍のタップは、闇を1つでも減らせば手数を消費しない' },
  { id: 'glacierfall', name: '氷瀑',     a: 'icicle',     b: 'shatter',     desc: '氷柱で凍らせた闇は、溶けると砕けて灯る' },
  { id: 'rime',        name: '樹氷',     a: 'frostward',  b: 'permafrost',  desc: '霜の守りの範囲が3×3になる' },
  { id: 'newmoon',     name: '新月',     a: 'eclipse',    b: 'duskveil',    desc: '灯火が最大の半分以下なら、日蝕の代償（闇に還るマス）がなくなる' },
  { id: 'wisp',        name: '狐火',     a: 'shiranui',   b: 'ember',       desc: '不知火で灯したマスから、となりの闇へ1つずつ火が移る' },
];

// ------------------------------------------------------------
// 秘宝：光の時代の遺物。持っているだけで常に効く。枠の制限なし
// ------------------------------------------------------------
const RELICS = {
  lantern:     { name: '予備の油壺',     desc: '最大灯火+3（入手時に灯火も3回復）', onGain(R) { R.maxHp += 3; R.hp += 3; } },
  coin:        { name: '油商の鑑札',     desc: 'もらえる油+25%' },
  belt:        { name: '灯芯の束',       desc: 'スキル装備枠+1', onGain(R) { R.slots = Math.min(BALANCE.maxSlots, R.slots + 1); } },
  battery:     { name: '燐石',           desc: '燐の上限+2（入手時に燐が満ちる）', onGain(R) { R.energy = energyCap(); } },
  crown:       { name: '砂の冠',         desc: '各ウェーブ開始時の手数+2' },
  brokenMirror:{ name: '割れた鏡',       desc: '各ウェーブ開始時、最短の手のうち2手を自動で押してくれる' },
  sageStone:   { name: '星読みの眼',     desc: '報酬の選択肢が1つ増える' },
  cursedRing:  { name: '黒い太陽の指輪', desc: '全スキルのコスト-1。ただし最大灯火-3', onGain(R) { R.maxHp = Math.max(1, R.maxHp - 3); R.hp = Math.min(R.hp, R.maxHp); } },
  phoenix:     { name: '不死鳥の羽',     desc: '灯火が尽きたとき、1度だけ灯火5で燃え上がる' },
  chainCrown:  { name: '連灯の冠',       desc: '連灯達成に必要な数-1（最低2）' },
  quill:       { name: '地図師の羽筆',   desc: '部屋の選択肢が1つ増える' },
  hourglass:   { name: '砂時計の欠片',   desc: '手数切れで灯火が削られるのが、2タップに1回になる' },
  pouch:       { name: '道具袋',         desc: 'アイテム所持上限+2', onGain(R) { R.itemCap += 2; } },
  fireflyJar:  { name: '蛍の瓶',         desc: 'ステージクリア時に灯火+1' },
  // 油売りの中で買った場合も、その場で回数が増える
  storeKey:    { name: '蔵の合鍵',       desc: `油売りで「他の棚を見る」が+${BALANCE.storeKeyRerolls}回`, onGain(R) { if (R.shop) R.shop.rerolls = shopRerollsLeft() + BALANCE.storeKeyRerolls; } },
};

// ------------------------------------------------------------
// アイテム：使い切り。手数も燐も消費しない
// ------------------------------------------------------------
const ITEMS = {
  bomb:   { name: '火薬玉',     breaksSeal: true, target: 'cell', desc: '十字5マスを灯す（封じられた闇も吹き飛ばす）', use(S, t) { S.area(t, 'cross').forEach(i => S.light(i)); } },
  elixir: { name: '燐の小瓶',   target: 'none', desc: '燐+2', use(S) { S.gainEnergy(2); } },
  sand:   { name: '砂時計',     target: 'none', desc: '手数+3', use(S) { S.addMoves(3); } },
  potion: { name: '灯油の小瓶', target: 'none', desc: '灯火+3（マップでも使える）', anywhere: true, use(S) { S.heal(3); } },
  scroll: { name: '啓示の巻物', target: 'none', desc: '次に押すべきマスを3つ示す', use(S) { S.showHints(3); } },
  charm:  { name: '雷符',       breaksSeal: true, target: 'none', desc: 'ランダムな闇2つを灯す', use(S) { S.randomDark(2).forEach(i => S.light(i)); } },
  salt:   { name: '清めの塩',   breaksSeal: true, target: 'none', desc: 'すべての封印を解く（闇のまま、普通のマスに戻る）', use(S) { S.allCells().forEach(i => { S.cell(i).seal = false; }); } },
};

// ------------------------------------------------------------
// 呪い：イベントの代償などで付く。油売りに祓ってもらえる
// ------------------------------------------------------------
const CURSES = {
  heavyHand: { name: '重い手',     desc: '各ウェーブの手数-2' },
  erosion:   { name: '侵蝕の呪い', desc: 'すべてのステージに「6手ごとに闇の手がマスを押す」が付く' },
  drain:     { name: '枯渇',       desc: '燐の上限-2' },
};

// ------------------------------------------------------------
// 灯芯（とうしん）：ランタンに挿す芯。開始時のスキルと灯火が変わる
// 主人公はただ一人。変わるのはランタンの「灯り方」です。
// ------------------------------------------------------------
const CHARS = {
  apprentice: {
    name: '蒼の灯芯', hp: 10, gold: 50,
    skills: ['pinpoint', 'ember', 'focus'], items: ['potion', 'bomb'],
    desc: 'はじめからランタンに宿っていた芯。癖のない術で、どんな闇にも向き合える。',
  },
  miko: {
    name: '紅蓮の灯芯', hp: 9, gold: 40,
    skills: ['fireball', 'ember', 'focus'], items: [],
    desc: '炎の混じった荒々しい灯。炎の2セットで、闇ごと焼き払う。',
  },
  clockmaker: {
    name: '刻の灯芯', hp: 10, gold: 60,
    skills: ['rewind', 'haste', 'foresight', 'pinpoint'], items: ['sand'],
    desc: '時を刻んで揺れる灯。手数を操り、試行錯誤でねじ伏せる。',
  },
  cryomancer: {
    name: '氷晶の灯芯', hp: 11, gold: 50,
    skills: ['freeze', 'shatter', 'permafrost'], items: [],
    desc: '最初から氷の3セット。凍りついた闇は「灯っている」ことになる。',
  },
  pactbearer: {
    name: '影の灯芯', hp: 14, gold: 30,
    skills: ['bloodPact', 'mirror', 'soulHarvest', 'ember'], items: [],
    desc: '灯火そのものを燃料にする。大きな灯火と引き換えに、癒しは乏しい。',
  },
};

// ------------------------------------------------------------
// 残り火の里（メタ進行）：持ち帰った「陽の欠片」で人々が力を貸してくれる
// ------------------------------------------------------------
const UNLOCKS = [
  { id: 'char_miko',       type: 'char',  target: 'miko',       cost: 12, name: '灯芯：紅蓮' },
  { id: 'char_clockmaker', type: 'char',  target: 'clockmaker', cost: 20, name: '灯芯：刻' },
  { id: 'char_cryomancer', type: 'char',  target: 'cryomancer', cost: 20, name: '灯芯：氷晶' },
  { id: 'char_pactbearer', type: 'char',  target: 'pactbearer', cost: 35, name: '灯芯：影' },
  { id: 'skill_inferno',   type: 'skill', target: 'inferno',    cost: 10, name: '術の記憶：業火' },
  { id: 'skill_invert',    type: 'skill', target: 'invert',     cost: 10, name: '術の記憶：反転世界' },
  { id: 'skill_stopwatch', type: 'skill', target: 'stopwatch',  cost: 14, name: '術の記憶：時止め' },
  { id: 'skill_eclipse',   type: 'skill', target: 'eclipse',    cost: 14, name: '術の記憶：日蝕' },
  { id: 'skill_lastStand', type: 'skill', target: 'lastStand',  cost: 18, name: '術の記憶：背水' },
  { id: 'skill_shiranui',  type: 'skill', target: 'shiranui',   cost: 12, name: '術の記憶：不知火' },
  { id: 'skill_thunderNet',type: 'skill', target: 'thunderNet', cost: 12, name: '術の記憶：雷網' },
  { id: 'skill_timeWalk',  type: 'skill', target: 'timeWalk',   cost: 16, name: '術の記憶：時渡り' },
  { id: 'skill_prism',     type: 'skill', target: 'prism',      cost: 22, name: '術の記憶：七色の灯' },
  { id: 'up_hp1',    type: 'up', target: 'hp',     cost: 8,  name: '里の祈りⅠ：最大灯火+1' },
  { id: 'up_hp2',    type: 'up', target: 'hp',     cost: 16, name: '里の祈りⅡ：最大灯火+1', req: 'up_hp1' },
  { id: 'up_hp3',    type: 'up', target: 'hp',     cost: 28, name: '里の祈りⅢ：最大灯火+1', req: 'up_hp2' },
  { id: 'up_gold',   type: 'up', target: 'gold',   cost: 10, name: '里の蓄え：はじめの油+40' },
  { id: 'up_energy', type: 'up', target: 'energy', cost: 30, name: '燐石の研磨：冒険開始時の燐+1' },
];

// ------------------------------------------------------------
// 夜深（よぶか）：塔を越えるたびに解放される、より深い闇
// ------------------------------------------------------------
const ASCENSIONS = [
  '宵：はじめての夜。特別なきまりはない',
  '夜深1：全ステージの手数-1',
  '夜深2：最大灯火-2',
  '夜深3：闇の侵蝕が起きる部屋が増える',
  '夜深4：油売りの値段+25%',
  '夜深5：楔の番人の盤面に、封じられた闇+1',
];

// ------------------------------------------------------------
// イベント（「囁き」の部屋）
// options[].cond(R) が false の選択肢は押せない
// options[].run(R, api) は結果の文章を返す
// ------------------------------------------------------------
const EVENTS = [
  {
    id: 'altar', title: '黒い祭壇',
    text: '祭壇の上で、蒼とは違う色の灯がかすかに揺れている。代償を払えば、その術はあなたのものになるだろう。',
    options: [
      { label: '灯火を3捧げる → レアスキルを得る', cond: R => R.hp > 3,
        run: (R, A) => { A.damage(3); const id = A.randomSkill('rare'); A.gainSkill(id); return `「${SKILLS[id].name}」の術を得た。灯火が細くなった気がする。`; } },
      { label: '立ち去る', run: () => 'あなたは祭壇に背を向けた。' },
    ],
  },
  {
    id: 'merchant', title: '迷子の行商人',
    text: '「灯り……！ あんた、本当に灯せるのかい」闇の中でうずくまっていた男が、古びた箱を差し出してくる。「こいつを譲るよ。油を少し分けてくれりゃいい」',
    options: [
      { label: '80の油を渡す → ランダムな秘宝', cond: R => R.gold >= 80,
        run: (R, A) => { R.gold -= 80; const id = A.randomRelic(); if (!id) { R.gold += 80; return '箱は空だった。男は申し訳なさそうに油を返した。'; } A.gainRelic(id); return `「${RELICS[id].name}」を手に入れた。`; } },
      { label: '断る', run: () => '男は肩を落とし、闇の奥へ消えていった。' },
    ],
  },
  {
    id: 'spring', title: '光の沈む泉',
    text: '太陽が輝いていた頃の光が、泉の底に沈んでいる。水面に手を伸ばすと、指先がほのかに温かい。',
    options: [
      { label: 'ランタンに水をくぐらせる → 灯火を5回復', run: (R, A) => { A.heal(5); return '蒼い炎が、少し力を取り戻した。'; } },
      { label: '底の光をすくい上げる → 最大灯火+1', run: R => { R.maxHp += 1; R.hp += 1; return '古い光がランタンに溶けた。最大灯火+1。'; } },
    ],
  },
  {
    id: 'gamble', title: '賭場の亡霊',
    text: '「丁か半か。勝てば倍だ」光の届かぬ片隅で、骸骨がサイコロを振っている。',
    options: [
      { label: '50の油を賭ける（50%で+50）', cond: R => R.gold >= 50,
        run: (R, A) => { if (A.chance(0.5)) { R.gold += 50; return '勝った！ 油+50。'; } R.gold -= 50; return '負けた……。油-50。'; } },
      { label: '立ち去る', run: () => '骸骨は、カタカタと笑った。' },
    ],
  },
  {
    id: 'library', title: '光の時代の書庫',
    text: 'まだ太陽が輝いていた頃の書物が、崩れかけた棚に眠っている。灯りの術について書かれているようだ。',
    options: [
      { label: '書を読む → 所持スキル1つがランダムに強化', cond: R => R.skills.some(s => s.lv < 3),
        run: (R, A) => { const s = A.upgradeRandomSkill(); return s ? `「${SKILLS[s.id].name}」がLv${s.lv}になった。` : '文字は掠れて読めなかった。'; } },
      { label: '書を燃料にする → 油+40', run: R => { R.gold += 40; return '少し心が痛んだ。油+40。'; } },
    ],
  },
  {
    id: 'box', title: '封じられた箱',
    text: '鎖で縛られた箱。中から強い力を感じるが、闇の匂いもする。',
    options: [
      { label: '開ける → 秘宝を得るが、呪いを受ける',
        run: (R, A) => { const id = A.randomRelic(); const c = A.addCurse(); let t = ''; if (id) { A.gainRelic(id); t += `「${RELICS[id].name}」を手に入れた。`; } if (c) t += `呪い「${CURSES[c].name}」を受けた……。`; return t || '箱は空だった。'; } },
      { label: '触れずにおく', run: () => '賢明な判断かもしれない。' },
    ],
  },
  {
    id: 'wisp', title: '迷い灯',
    text: '誰かが灯した小さな灯の名残。消えかけながら、あなたのランタンに寄り添ってくる。',
    options: [
      { label: '連れて行く → ランダムなアイテム2つ',
        // 持ちきれない分は、入れ替えるかどうかをあとで尋ねる
        run: (R, A) => { const ids = [A.randomItem(), A.randomItem()]; ids.forEach(id => { if (!A.gainItem(id)) A.queueItem(id); }); return `迷い灯が${ids.map(id => ITEMS[id].name).join('と')}のありかを照らした。`; } },
      { label: '見送る → 油+30', run: R => { R.gold += 30; return '灯はお礼のように、油の滴を残して消えた。油+30。'; } },
    ],
  },
  {
    id: 'shadowDeal', title: '影の取引',
    text: '「その灯火を少し分けろ。代わりに、もっと多くの術を背負えるようにしてやる」',
    options: [
      { label: '最大灯火-3 → スキル装備枠+1', cond: R => R.maxHp > 4 && R.slots < BALANCE.maxSlots,
        run: R => { R.maxHp -= 3; R.hp = Math.min(R.hp, R.maxHp); R.slots += 1; return '装備枠が1つ増えた。'; } },
      { label: '断る', run: () => '影は音もなく消えた。' },
    ],
  },
  {
    id: 'pilgrims', title: '消えかけの篝火',
    text: '塔に迷い込んだ人々が、今にも消えそうな小さな火を囲んで震えている。あなたのランタンを見て、誰かが息をのんだ。',
    options: [
      { label: '蒼い灯を分け与える（灯火-2）→ 帰還時に陽の欠片+5', cond: R => R.hp > 2,
        run: (R, A) => { A.damage(2); R.bonusShards = (R.bonusShards || 0) + 5; return '篝火が蒼く燃え上がった。「ありがとう……あなたの帰りを、里で待っています」'; } },
      { label: '油を分ける（油-30）→ 帰還時に陽の欠片+3', cond: R => R.gold >= 30,
        run: R => { R.gold -= 30; R.bonusShards = (R.bonusShards || 0) + 3; return '人々は何度も頭を下げた。'; } },
      { label: '黙って先へ進む', run: () => '背中に視線を感じながら、あなたは階段を上った。' },
    ],
  },
];

// 部屋の種類
// reward: 部屋を選ぶときに見せる「得られるもの」の要約
// color : 部屋の扉からもれる光の色
const ROOM_TYPES = {
  battle:   { name: '闇溜まり',   mark: '闇', desc: '闇を灯して先へ進む', reward: '術か道具を1つ', color: '#6f8fb8' },
  elite:    { name: '深い闇',     mark: '深', desc: '封じられた闇が待つ。光の遺物が眠る', reward: '光の遺物＋術', color: '#a98bff' },
  boss:     { name: '楔の番人',   mark: '楔', desc: '幾重にも重なる闇。層を守る番人', reward: '遺物＋術＋灯火回復', color: '#c7a6ff' },
  shop:     { name: '油売り',     mark: '商', desc: '油と引き換えに術・道具・遺物を得る', reward: '油で買い物', color: '#e3c07a' },
  rest:     { name: '灯の間',     mark: '休', desc: '灯火を整えるか、術を磨く', reward: '回復 または 強化', color: '#bfeaff' },
  event:    { name: '囁き',       mark: '謎', desc: '闇の中で何かが待っている', reward: '何が起こるか…', color: '#7fcfc0' },
  treasure: { name: '光の遺物',   mark: '宝', desc: '光の時代の遺物が眠っている', reward: '光の遺物＋油', color: '#e9f7ff' },
};

// 盤面のルール変化（ステージ修飾）
const MODIFIERS = {
  x:       { name: '×字の法則', short: '×字', desc: 'タップの形が十字ではなく×字になる' },
  wrap:    { name: '輪廻の回廊', short: '輪廻', desc: '盤面の端が反対側とつながっている' },
  erosion: { name: '闇の侵蝕',  short: '侵蝕', desc: '一定手数ごとに、闇の手がどこかのマスを押す' },
};

// ------------------------------------------------------------
// 楔の番人（ボス）：それぞれ固有の「理（ことわり）」を持ち、攻略に工夫が要る
// ------------------------------------------------------------
//   rule     : 番人の理の名前
//   ruleDesc : どんなルールか
//   tip      : 攻略のヒント（戦闘中に表示）
const BOSSES = {
  keeper: {
    name: '灰の灯籠守', rule: '鼓動', waves: 2,
    ruleDesc: '盤面に番人の「心臓」がある。決まった手数ごとに、心臓が脈打ってそのマスを押す',
    tip: '脈打つタイミングは数字でわかる。押される形を計算に入れれば、無料の一手にもなる',
    // fall   : 番人を鎮めたときの一文（撃破の幕と、冒険の顛末に使う）
    // triumph: 番人の前で灯火が尽きたときの一文
    fall: '心臓は最後にひとつだけ脈打ち、灯籠守は崩れて灰に還った。',
    triumph: '灯籠守の心臓は、あなたの灯の鼓動まで呑みこんで、なお脈打っていた。',
  },
  twin: {
    name: '双鏡の魔女', rule: '鏡写し', waves: 3,
    ruleDesc: 'すべてのタップと術が、盤面の点対称の位置にも同時に起きる',
    tip: '盤面は必ず点対称。半分だけを見て、ペアで考えよう',
    fall: '二枚の鏡が同時に砕け、魔女はどちらの像も残さずに消えた。',
    triumph: '鏡の向こうのあなたが、先に灯を吹き消した。',
  },
  devourer: {
    name: '刻喰らい', rule: '刻限', waves: 3,
    ruleDesc: '手数切れで灯し続けることはできない。手数を使い切っても灯しきれないと、盤面が最初に戻り灯火-2',
    tip: '最短の手を考えてから押そう。巻き戻し・加速が頼りになる',
    fall: '刻喰らいは最後の一刻を喰らい損ね、止まった時の中で朽ちていった。',
    triumph: '時は巻き戻り、灯したはずの光ごと、刻喰らいに喰われた。',
  },
  emperor: {
    name: '永夜の帝', rule: '闇の核', waves: 3,
    ruleDesc: '盤面に「闇の核」がある。核が闇のままだと、4手ごとに核のとなりのマスが押される',
    tip: '核を先に灯せば脈動は止まる。押されたマス（紫の輪）は、押し直せば元どおり',
    fall: 'すべての核に灯がともり、永夜の帝は自らの夜に溶けていった。',
    triumph: '「永き夜は、まだ明けぬ」──帝の声だけが、闇に残った。',
  },
  blacksun: {
    name: '黒き太陽', rule: '貪光', waves: 3,
    ruleDesc: '闇を増やすタップをすると、黒い太陽が光を喰らい、手数がさらに1減る',
    tip: 'ライツアウトは押す順番を入れ替えても結果は同じ。闇が増えない順番を探そう',
    fall: '黒き太陽は喰らった光を吐き出し、ひび割れて、蒼い光の中に崩れ落ちた。',
    triumph: '黒き太陽は、あなたの最後のひとかけらの光まで喰らい尽くした。',
  },
};

