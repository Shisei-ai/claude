// ============================================================
// data.js — スキル・セット効果・コンボ・秘宝・アイテム・呪い・イベント・キャラ
// ------------------------------------------------------------
// ゲームの「中身」はすべてここにデータとして書いてあります。
// 新しいスキルを足したいときは SKILLS に1つ追加するだけでOKです。
//
// スキルの書き方:
//   name   : 表示名        el     : 属性(ELEMENTSのキー)
//   rarity : common / uncommon / rare
//   kind   : 'active'（ボタンで使う） / 'passive'（装備するだけで効く）
//   target : 'cell'（マスを選ぶ） / 'none'（すぐ発動）
//   cost   : [Lv1, Lv2, Lv3] のエナジー消費
//   limit  : [Lv1, Lv2, Lv3] 1ステージの使用回数上限（省略=無制限）
//   minCost: コスト軽減の下限（省略時は1。ただし元のコストがそれ以下ならそちら）
//   desc(lv)        : 説明文
//   use(S, lv, t)   : 効果。S はステージ操作用の道具箱（stage.js の API）
//   canUse(S, lv)   : 使えないときに理由の文字列を返す（省略可）
//   hooks           : パッシブ効果。stage.js が決まったタイミングで呼ぶ
//      waveStart(S, lv)      各ウェーブ開始時
//      stageStart(S, lv)     ステージ開始時（1回だけ）
//      afterAction(S, lv, a) 行動の後（a.off = 今回消えたマス数）
//      clear(S, lv)          ステージクリア時
// ============================================================

const SKILLS = {
  // ---------------- 炎：強制的に「消灯」させる破壊力 ----------------
  fireball: {
    name: '火球', el: 'fire', rarity: 'uncommon', kind: 'active', target: 'cell',
    cost: [2, 2, 1],
    desc: lv => (lv === 1 ? '対象を中心に十字5マスを消灯する' : '対象を中心に3×3マスを消灯する') + '（封印も焼き払う）',
    use(S, lv, t) {
      const area = S.area(t, lv === 1 ? 'cross' : 'square');
      if (S.hasCombo('frostfire')) {
        const n = area.filter(i => S.cell(i).frozen > 0).length;
        if (n) S.gainEnergy(n, '氷炎');
      }
      area.forEach(i => S.off(i));
    },
  },
  ember: {
    name: '灯消し', el: 'fire', rarity: 'common', kind: 'active', target: 'cell',
    cost: [1, 1, 0], limit: [0, 0, 3], minCost: 0,
    desc: lv => '1マスを消灯する（封印も解く）' + (lv >= 2 ? '。消灯できたらチェイン+1' : '') + (lv === 3 ? '。1ステージ3回まで' : ''),
    use(S, lv, t) {
      if (S.off(t) && lv >= 2) S.addChain(1);
    },
  },
  inferno: {
    name: '業火', el: 'fire', rarity: 'rare', kind: 'active', target: 'cell',
    cost: [3, 2, 3],
    desc: lv => (lv < 3 ? '対象の行をすべて消灯する' : '対象の行と列をすべて消灯する'),
    use(S, lv, t) {
      S.area(t, lv < 3 ? 'row' : 'rowcol').forEach(i => S.off(i));
    },
  },
  kindling: {
    name: '延焼', el: 'fire', rarity: 'uncommon', kind: 'passive',
    desc: lv => `1回の行動で${lv === 3 ? 2 : 3}マス以上消灯すると◆+${lv === 1 ? 1 : 2}`,
    hooks: {
      afterAction(S, lv, a) {
        if (a.off >= (lv === 3 ? 2 : 3)) S.gainEnergy(lv === 1 ? 1 : 2, '延焼');
      },
    },
  },

  // ---------------- 氷：凍らせて「反転しない」マスを作る ----------------
  freeze: {
    name: '凍結', el: 'ice', rarity: 'common', kind: 'active', target: 'cell',
    cost: [1, 1, 0], limit: [0, 0, 3], minCost: 0,
    desc: lv => `1マスを${[3, 5, 5][lv - 1]}手のあいだ凍結する（反転しなくなる）` + (lv === 3 ? '。1ステージ3回まで' : ''),
    use(S, lv, t) { S.freeze(t, [3, 5, 5][lv - 1], false); },
  },
  glacier: {
    name: '氷河', el: 'ice', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [3, 2, 2],
    desc: lv => `消灯しているマスをすべて${lv === 3 ? 3 : 2}手のあいだ凍結する`,
    use(S, lv) {
      S.allCells().filter(i => !S.cell(i).on).forEach(i => S.freeze(i, lv === 3 ? 3 : 2, false));
    },
  },
  shatter: {
    name: '氷葬', el: 'ice', rarity: 'uncommon', kind: 'active', target: 'cell',
    cost: [2, 2, 1],
    desc: lv => `${lv === 3 ? '3×3' : '十字5マス'}の点灯マスを凍結。${lv === 1 ? 3 : 2}手後に砕けて消灯する（封印も砕ける）`,
    use(S, lv, t) {
      S.area(t, lv === 3 ? 'square' : 'cross')
        .filter(i => S.cell(i).on)
        .forEach(i => S.freeze(i, lv === 1 ? 3 : 2, true));
    },
  },
  permafrost: {
    name: '永久凍土', el: 'ice', rarity: 'uncommon', kind: 'passive',
    desc: lv => `凍結の持続が+${lv}手` + (lv === 3 ? '。ステージ開始時に◆+1' : ''),
    hooks: {
      stageStart(S, lv) { if (lv === 3) S.gainEnergy(1); },
    },
  },

  // ---------------- 雷：ランダムに、連鎖的に消す ----------------
  bolt: {
    name: '落雷', el: 'thunder', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 1],
    desc: lv => `ランダムな点灯マスを${lv + 1}つ消灯する`,
    use(S, lv) {
      S.randomLit(lv + 1).forEach(i => S.off(i));
    },
  },
  chainBolt: {
    name: '連鎖雷', el: 'thunder', rarity: 'uncommon', kind: 'active', target: 'cell',
    cost: [2, 2, 2],
    desc: lv => `点灯マスから、つながった点灯マスを伝って最大${[4, 6, 10][lv - 1]}マス消灯する`,
    canUse: () => null,
    use(S, lv, t) {
      let n = [4, 6, 10][lv - 1];
      if (S.flags.bloodstorm) { n *= 2; S.flags.bloodstorm = false; S.toast('血の嵐！'); }
      S.connectedLit(t, n).forEach(i => S.off(i));
    },
  },
  capacitor: {
    name: '蓄電', el: 'thunder', rarity: 'uncommon', kind: 'passive',
    desc: lv => ['チェイン達成で得る◆+1', 'チェイン達成に必要な数-1、得る◆+1', 'チェイン達成に必要な数-1、得る◆+2'][lv - 1],
  },
  staticField: {
    name: '静電気', el: 'thunder', rarity: 'common', kind: 'passive',
    desc: lv => `${[5, 4, 3][lv - 1]}回タップするたびに、ランダムな点灯マス1つを消灯`,
  },

  // ---------------- 光：タップの「形」を変える・情報を得る ----------------
  pinpoint: {
    name: '一点照射', el: 'light', rarity: 'common', kind: 'active', target: 'cell',
    cost: [2, 1, 1],
    desc: lv => '1マスだけを反転する（封印には効かない）' + (lv === 3 ? '。消灯できたら◆+1' : ''),
    use(S, lv, t) {
      const before = S.cell(t).on;
      S.toggle(t);
      if (S.hasCombo('mirrorlight') && S.mods.mirror > 0) {
        const m = S.mirror(t);
        if (m !== t) S.toggle(m);
      }
      if (lv === 3 && before && !S.cell(t).on) S.gainEnergy(1);
    },
  },
  diagonal: {
    name: '斜光', el: 'light', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 0], minCost: 0,
    desc: lv => `次の${lv === 2 ? 2 : 1}回のタップが「×字」の形になる`,
    use(S, lv) {
      S.addMod('diagonal', lv === 2 ? 2 : 1);
      if (S.hasCombo('starlight')) S.addMod('lance', 1);
    },
  },
  lance: {
    name: '光槍', el: 'light', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [2, 1, 1], minCost: 0,
    desc: lv => `次の${lv === 3 ? 2 : 1}回のタップが「行と列すべて」を反転する`,
    use(S, lv) {
      S.addMod('lance', lv === 3 ? 2 : 1);
      if (S.hasCombo('starlight')) S.addMod('diagonal', 1);
    },
  },
  invert: {
    name: '反転世界', el: 'light', rarity: 'rare', kind: 'active', target: 'none',
    cost: [3, 2, 1],
    desc: () => '盤面のすべてのマスを反転する（凍結・封印は除く）',
    use(S) { S.allCells().forEach(i => S.toggle(i)); },
  },
  guide: {
    name: '導きの光', el: 'light', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 1, 1],
    desc: lv => (lv === 3 ? '最短の解をすべて表示する' : `最短の解のうち${lv === 1 ? 1 : 3}手を表示する`) + '。解けない盤面なら教えてくれる',
    use(S, lv) { S.showHints(lv === 3 ? 99 : lv === 1 ? 1 : 3); },
  },

  // ---------------- 時：手数を操る ----------------
  rewind: {
    name: '巻き戻し', el: 'time', rarity: 'common', kind: 'active', target: 'none',
    cost: [1, 0, 0], limit: [0, 2, 5], minCost: 0, noHistory: true,
    desc: lv => '直前の行動を取り消す（手数も戻る。◆は戻らない）' + (lv >= 2 ? `。1ステージ${lv === 2 ? 2 : 5}回まで` : ''),
    canUse: S => (S.historyLength() === 0 ? '取り消せる行動がない' : null),
    use(S) { S.rewind(); },
  },
  haste: {
    name: '加速', el: 'time', rarity: 'common', kind: 'active', target: 'none',
    cost: [2, 2, 1],
    desc: lv => `手数+${lv === 1 ? 3 : 5}`,
    use(S, lv) { S.addMoves(lv === 1 ? 3 : 5); },
  },
  foresight: {
    name: '予知', el: 'time', rarity: 'uncommon', kind: 'passive',
    desc: lv => `各ウェーブ開始時の手数+${[2, 3, 5][lv - 1]}`,
    hooks: { waveStart(S, lv) { S.addMoves([2, 3, 5][lv - 1], true); } },
  },
  stopwatch: {
    name: '時止め', el: 'time', rarity: 'rare', kind: 'active', target: 'none',
    cost: [3, 2, 2],
    desc: lv => `次の${lv === 3 ? 5 : 3}回のタップは手数を消費しない`,
    use(S, lv) { S.addMod('stopwatch', lv === 3 ? 5 : 3); },
  },

  // ---------------- 影：HPを代償にした力 ----------------
  bloodPact: {
    name: '血の契約', el: 'shadow', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [0, 0, 0], minCost: 0,
    desc: lv => `HPを1失い、◆+${lv + 2}`,
    canUse: S => (S.hp() <= 1 ? 'HPが足りない' : null),
    use(S, lv) {
      S.damage(1, true);
      S.gainEnergy(lv + 2);
      if (S.hasCombo('bloodstorm')) S.flags.bloodstorm = true;
    },
  },
  eclipse: {
    name: '日蝕', el: 'shadow', rarity: 'rare', kind: 'active', target: 'cell',
    cost: [2, 2, 1],
    desc: lv => `対象の行と列の点灯マスをすべて消灯。その後ランダムな${[3, 2, 1][lv - 1]}マスが点灯する`,
    use(S, lv, t) {
      const area = S.area(t, 'rowcol');
      area.forEach(i => S.off(i));
      S.randomOff([3, 2, 1][lv - 1], area).forEach(i => S.on(i));
    },
  },
  mirror: {
    name: '影写し', el: 'shadow', rarity: 'uncommon', kind: 'active', target: 'none',
    cost: [1, 1, 0], minCost: 0,
    desc: lv => `次の${lv === 1 ? 2 : 3}回のタップが、点対称の位置にも同時に起きる`,
    use(S, lv) { S.addMod('mirror', lv === 1 ? 2 : 3); },
  },
  lastStand: {
    name: '背水', el: 'shadow', rarity: 'rare', kind: 'passive',
    desc: lv => `HPが最大の${lv === 3 ? '7割' : '半分'}以下のとき、全スキルのコスト-1` + (lv >= 2 ? '。ステージ開始時◆+1' : ''),
    hooks: { stageStart(S, lv) { if (lv >= 2) S.gainEnergy(1); } },
  },
  soulHarvest: {
    name: '魂狩り', el: 'shadow', rarity: 'uncommon', kind: 'passive',
    desc: lv => `クリア時に手数が${[3, 2, 1][lv - 1]}以上残っていればHP+1`,
    hooks: {
      clear(S, lv) { if (S.moves() >= [3, 2, 1][lv - 1]) S.heal(1, '魂狩り'); },
    },
  },

  // ---------------- 無属性 ----------------
  focus: {
    name: '集中', el: 'none', rarity: 'common', kind: 'passive',
    desc: lv => `ステージ開始時に◆+${lv}`,
    hooks: { stageStart(S, lv) { S.gainEnergy(lv); } },
  },
  greed: {
    name: '金運', el: 'none', rarity: 'common', kind: 'passive',
    desc: lv => `クリア時のゴールド+${[30, 60, 100][lv - 1]}%`,
  },
};

// 最初は封印されていて、研究所で解放するスキル
const LOCKED_SKILLS = ['inferno', 'invert', 'stopwatch', 'eclipse', 'lastStand'];

// ------------------------------------------------------------
// セット効果：同じ属性のスキルを2つ / 3つ装備すると発動
// ------------------------------------------------------------
const SETS = {
  fire:    { 2: '炎スキルで3マス以上消灯すると◆+1', 3: '炎スキルを使うたび、ランダムな点灯マス1つも消灯' },
  ice:     { 2: '凍結の持続+1手', 3: '凍結中のマスは、クリア判定で消灯扱いになる' },
  thunder: { 2: 'ステージ開始時に◆+1', 3: '雷スキルでマスを消すとチェイン+1' },
  light:   { 2: '斜光・光槍のコスト-1', 3: '各ウェーブ開始時に、導きの光が1手ぶん自動で灯る' },
  time:    { 2: '残り手数ボーナスのゴールドが2倍', 3: '手数が0になったとき、1度だけ手数+3' },
  shadow:  { 2: 'HPを失うとき、50%で無効化する', 3: 'エリート・ボスを倒すと最大HP+1' },
};

// ------------------------------------------------------------
// コンボ：特定の2つのスキルを同時に装備すると発動
// ------------------------------------------------------------
const COMBOS = [
  { id: 'starlight',   name: '星光',       a: 'diagonal', b: 'lance',     desc: '斜光か光槍を使うと、もう片方の効果も1回ぶん得る（×字＋行列＝星形）' },
  { id: 'frostfire',   name: '氷炎',       a: 'freeze',   b: 'fireball',  desc: '火球の範囲にある凍結マス1つにつき◆+1' },
  { id: 'timebolt',    name: '時の雷',     a: 'bolt',     b: 'rewind',    desc: '巻き戻しで落雷を取り消すと、落雷の◆が戻る（運命の引き直し）' },
  { id: 'mirrorlight', name: '鏡光',       a: 'mirror',   b: 'pinpoint',  desc: '影写しの効果中、一点照射も点対称の位置に届き、コスト-1' },
  { id: 'bloodstorm',  name: '血の嵐',     a: 'bloodPact',b: 'chainBolt', desc: '血の契約の後、次の連鎖雷の消灯数が2倍' },
  { id: 'eternity',    name: '永劫',       a: 'stopwatch',b: 'staticField',desc: '時止め中は、静電気のカウントが2倍速で進む' },
  { id: 'whitenight',  name: '白夜',       a: 'glacier',  b: 'invert',    desc: '反転世界のコスト-1（最低1）。凍った消灯マスは守られる' },
  { id: 'thunderfire', name: '雷火',       a: 'kindling', b: 'capacitor', desc: 'チェイン達成のたびに、ランダムな点灯マス1つを消灯' },
];

// ------------------------------------------------------------
// 秘宝（レリック）：持っているだけで常に効く。枠の制限なし
// ------------------------------------------------------------
const RELICS = {
  lantern:     { name: '古びた行灯',   desc: '最大HP+3（入手時にHPも3回復）', onGain(R) { R.maxHp += 3; R.hp += 3; } },
  coin:        { name: '招き猫の小判', desc: 'ゴールド獲得量+25%' },
  belt:        { name: '拡張帯',       desc: 'スキル装備枠+1', onGain(R) { R.slots = Math.min(BALANCE.maxSlots, R.slots + 1); } },
  battery:     { name: '雷石',         desc: 'ステージ開始時に◆+1' },
  crown:       { name: '砂の冠',       desc: '各ウェーブ開始時の手数+2' },
  brokenMirror:{ name: '割れた鏡',     desc: '各ウェーブ開始時、最短の解のうち2手を自動で押してくれる' },
  sageStone:   { name: '賢者の石',     desc: '報酬の選択肢が1つ増える' },
  cursedRing:  { name: '呪いの指輪',   desc: '全スキルのコスト-1。ただし最大HP-3', onGain(R) { R.maxHp = Math.max(1, R.maxHp - 3); R.hp = Math.min(R.hp, R.maxHp); } },
  phoenix:     { name: '不死鳥の羽',   desc: 'HPが0になったとき、1度だけHP5で復活する' },
  chainCrown:  { name: '連環の冠',     desc: 'チェイン達成に必要な数-1（最低2）' },
  quill:       { name: '地図師の羽筆', desc: '部屋の選択肢が1つ増える' },
  hourglass:   { name: '砂時計の欠片', desc: '手数切れのHP消費が、2タップに1回になる' },
  pouch:       { name: '道具袋',       desc: 'アイテム所持上限+2', onGain(R) { R.itemCap += 2; } },
  fireflyJar:  { name: '蛍の瓶',       desc: 'ステージクリア時にHP+1' },
};

// ------------------------------------------------------------
// アイテム：使い切り。手数もエナジーも消費しない
// ------------------------------------------------------------
const ITEMS = {
  bomb:   { name: '爆薬',       target: 'cell', desc: '3×3マスを消灯する（封印も壊す）', use(S, t) { S.area(t, 'square').forEach(i => S.off(i)); } },
  elixir: { name: '霊薬',       target: 'none', desc: '◆+3', use(S) { S.gainEnergy(3); } },
  sand:   { name: '砂時計',     target: 'none', desc: '手数+4', use(S) { S.addMoves(4); } },
  potion: { name: '回復薬',     target: 'none', desc: 'HP+3（マップでも使える）', anywhere: true, use(S) { S.heal(3); } },
  scroll: { name: '啓示の巻物', target: 'none', desc: '最短の解をすべて表示する', use(S) { S.showHints(99); } },
  charm:  { name: '雷符',       target: 'none', desc: 'ランダムな点灯マス3つを消灯', use(S) { S.randomLit(3).forEach(i => S.off(i)); } },
  salt:   { name: '清めの塩',   target: 'none', desc: 'すべての封印を解く（マスは点灯したまま普通のマスになる）', use(S) { S.allCells().forEach(i => { S.cell(i).seal = false; }); } },
};

// ------------------------------------------------------------
// 呪い：イベントの代償などで付く。ショップで祓える
// ------------------------------------------------------------
const CURSES = {
  heavyHand: { name: '重い手',     desc: '各ウェーブの手数-2' },
  erosion:   { name: '侵蝕の呪い', desc: 'すべてのステージに「6手ごとに見えない手がマスを押す」が付く' },
  drain:     { name: '枯渇',       desc: 'ステージ開始時の◆-1' },
};

// ------------------------------------------------------------
// キャラクター（開始時の手札）
// ------------------------------------------------------------
const CHARS = {
  apprentice: {
    name: '見習い灯守', hp: 10, gold: 50,
    skills: ['pinpoint', 'bolt', 'guide'], items: ['potion', 'bomb'],
    desc: '癖のない基本型。ヒントと落雷で着実に進む。',
  },
  miko: {
    name: '炎の巫女', hp: 9, gold: 40,
    skills: ['fireball', 'ember', 'focus'], items: [],
    desc: '消灯の暴力。炎の2セットで火球を安く撃ちまくる。',
  },
  clockmaker: {
    name: '時計師', hp: 10, gold: 60,
    skills: ['rewind', 'haste', 'foresight', 'pinpoint'], items: ['sand'],
    desc: '手数を操り、試行錯誤でねじ伏せる。',
  },
  cryomancer: {
    name: '氷の術士', hp: 11, gold: 50,
    skills: ['freeze', 'shatter', 'permafrost'], items: [],
    desc: '最初から氷の3セット。凍ったマスは「消えている」ことになる。',
  },
  pactbearer: {
    name: '影の契約者', hp: 14, gold: 30,
    skills: ['bloodPact', 'mirror', 'soulHarvest', 'ember'], items: [],
    desc: 'HPを燃料にする。高いHPと引き換えに回復手段は乏しい。',
  },
};

// ------------------------------------------------------------
// 研究所（メタ進行）：ランを終えるともらえる「星の欠片」で解放
// ------------------------------------------------------------
const UNLOCKS = [
  { id: 'char_miko',       type: 'char',  target: 'miko',       cost: 12, name: 'キャラ：炎の巫女' },
  { id: 'char_clockmaker', type: 'char',  target: 'clockmaker', cost: 20, name: 'キャラ：時計師' },
  { id: 'char_cryomancer', type: 'char',  target: 'cryomancer', cost: 20, name: 'キャラ：氷の術士' },
  { id: 'char_pactbearer', type: 'char',  target: 'pactbearer', cost: 35, name: 'キャラ：影の契約者' },
  { id: 'skill_inferno',   type: 'skill', target: 'inferno',    cost: 10, name: 'スキル解放：業火' },
  { id: 'skill_invert',    type: 'skill', target: 'invert',     cost: 10, name: 'スキル解放：反転世界' },
  { id: 'skill_stopwatch', type: 'skill', target: 'stopwatch',  cost: 14, name: 'スキル解放：時止め' },
  { id: 'skill_eclipse',   type: 'skill', target: 'eclipse',    cost: 14, name: 'スキル解放：日蝕' },
  { id: 'skill_lastStand', type: 'skill', target: 'lastStand',  cost: 18, name: 'スキル解放：背水' },
  { id: 'up_hp1',  type: 'up', target: 'hp',     cost: 8,  name: '鍛錬Ⅰ：最大HP+1' },
  { id: 'up_hp2',  type: 'up', target: 'hp',     cost: 16, name: '鍛錬Ⅱ：最大HP+1', req: 'up_hp1' },
  { id: 'up_hp3',  type: 'up', target: 'hp',     cost: 28, name: '鍛錬Ⅲ：最大HP+1', req: 'up_hp2' },
  { id: 'up_gold', type: 'up', target: 'gold',   cost: 10, name: '蓄え：初期ゴールド+40' },
  { id: 'up_energy', type: 'up', target: 'energy', cost: 30, name: '灯心：ステージ開始時◆+1' },
];

// ------------------------------------------------------------
// 深度（アセンション）：クリアするたびに解放される高難度
// ------------------------------------------------------------
const ASCENSIONS = [
  '通常',
  '深度1：全ステージの手数-1',
  '深度2：最大HP-2',
  '深度3：侵蝕の付いた部屋が増える',
  '深度4：ショップの価格+25%',
  '深度5：ボスの盤面に封印+1',
];

// ------------------------------------------------------------
// イベント（「謎」の部屋）
// options[].cond(R) が false の選択肢は押せない
// options[].run(R, api) は結果の文章を返す
// ------------------------------------------------------------
const EVENTS = [
  {
    id: 'altar', title: '血塗られた祭壇',
    text: '祭壇の上で、見たことのない灯りが揺れている。代償を払えば、それはあなたのものになるだろう。',
    options: [
      { label: 'HPを3捧げる → レアスキルを得る', cond: R => R.hp > 3,
        run: (R, A) => { A.damage(3); const id = A.randomSkill('rare'); A.gainSkill(id); return `「${SKILLS[id].name}」を手に入れた。`; } },
      { label: '立ち去る', run: () => 'あなたは祭壇に背を向けた。' },
    ],
  },
  {
    id: 'merchant', title: '迷子の行商人',
    text: '「道に迷っちまってね。食料と交換で、こいつを譲るよ」古びた箱を差し出してくる。',
    options: [
      { label: '80ゴールド払う → ランダムな秘宝', cond: R => R.gold >= 80,
        run: (R, A) => { R.gold -= 80; const id = A.randomRelic(); if (!id) { R.gold += 80; return '箱は空だった。お金は返してもらえた。'; } A.gainRelic(id); return `「${RELICS[id].name}」を手に入れた。`; } },
      { label: '断る', run: () => '行商人は肩をすくめて去っていった。' },
    ],
  },
  {
    id: 'spring', title: '癒しの泉',
    text: '澄んだ水が淡く光っている。体の芯まで温まりそうだ。',
    options: [
      { label: 'HPを5回復する', run: (R, A) => { A.heal(5); return '傷が癒えた。'; } },
      { label: '泉の底の光を飲む → 最大HP+1', run: R => { R.maxHp += 1; R.hp += 1; return '体に光が宿った。最大HP+1。'; } },
    ],
  },
  {
    id: 'gamble', title: '賭場の亡霊',
    text: '「丁か半か。勝てば倍だ」骸骨がサイコロを振っている。',
    options: [
      { label: '50ゴールド賭ける（50%で+50）', cond: R => R.gold >= 50,
        run: (R, A) => { if (A.chance(0.5)) { R.gold += 50; return '勝った！ +50ゴールド。'; } R.gold -= 50; return '負けた……。-50ゴールド。'; } },
      { label: '立ち去る', run: () => '賭け事はほどほどに。' },
    ],
  },
  {
    id: 'library', title: '古の書庫',
    text: '崩れかけた書棚に、灯りの術の書が眠っている。',
    options: [
      { label: '書を読む → 所持スキル1つがランダムに強化', cond: R => R.skills.some(s => s.lv < 3),
        run: (R, A) => { const s = A.upgradeRandomSkill(); return s ? `「${SKILLS[s.id].name}」がLv${s.lv}になった。` : '何も得られなかった。'; } },
      { label: '書を売る → 40ゴールド', run: R => { R.gold += 40; return '+40ゴールド。'; } },
    ],
  },
  {
    id: 'box', title: '封印された箱',
    text: '鎖で縛られた箱。中から強い力を感じるが、良くない気配もする。',
    options: [
      { label: '開ける → 秘宝を得るが、呪いを受ける',
        run: (R, A) => { const id = A.randomRelic(); const c = A.addCurse(); let t = ''; if (id) { A.gainRelic(id); t += `「${RELICS[id].name}」を手に入れた。`; } if (c) t += `呪い「${CURSES[c].name}」を受けた……。`; return t || '箱は空だった。'; } },
      { label: '触れずにおく', run: () => '賢明な判断かもしれない。' },
    ],
  },
  {
    id: 'wisp', title: '迷い灯',
    text: '小さな灯りがふわふわとついてくる。連れて行こうか？',
    options: [
      { label: '連れて行く → ランダムなアイテム2つ',
        run: (R, A) => { const got = [A.randomItem(), A.randomItem()].filter(id => A.gainItem(id)); return got.length ? `${got.map(id => ITEMS[id].name).join('と')}を手に入れた。` : '持ちきれなかった……。'; } },
      { label: '見送る → 30ゴールド', run: R => { R.gold += 30; return '灯りはお礼に小銭を落としていった。+30ゴールド。'; } },
    ],
  },
  {
    id: 'shadowDeal', title: '影の取引',
    text: '「お前の命を少し分けろ。代わりに、もっと多くの術を背負えるようにしてやる」',
    options: [
      { label: '最大HP-3 → スキル装備枠+1', cond: R => R.maxHp > 4 && R.slots < BALANCE.maxSlots,
        run: R => { R.maxHp -= 3; R.hp = Math.min(R.hp, R.maxHp); R.slots += 1; return '装備枠が1つ増えた。'; } },
      { label: '断る', run: () => '影は音もなく消えた。' },
    ],
  },
];

// 部屋の種類
const ROOM_TYPES = {
  battle:   { name: '戦闘',   mark: '戦', desc: 'パズルを解いて報酬を得る' },
  elite:    { name: '強敵',   mark: '強', desc: '難しい盤面。秘宝が手に入る' },
  boss:     { name: '主',     mark: '王', desc: '複数ウェーブの盤面。層の主' },
  shop:     { name: '店',     mark: '店', desc: 'スキル・アイテム・秘宝を買う' },
  rest:     { name: '休憩',   mark: '休', desc: '回復するか、スキルを鍛える' },
  event:    { name: '謎',     mark: '謎', desc: '何が起こるかわからない' },
  treasure: { name: '宝',     mark: '宝', desc: '秘宝が眠っている' },
};

// 盤面のルール変化（ステージ修飾）
const MODIFIERS = {
  x:       { name: '×字盤面', desc: 'タップの形が十字ではなく×字になる' },
  wrap:    { name: 'ループ',  desc: '盤面の端が反対側とつながっている' },
  erosion: { name: '侵蝕',    desc: '一定手数ごとに、見えない手がどこかのマスを押す（灯りが増える）' },
};

// ボス
const BOSSES = [
  { name: '灯籠の主',   desc: '2ウェーブ。4手ごとに見えない手がマスを押す', waves: 2 },
  { name: '双鏡の魔女', desc: '3ウェーブ。十字・×字・ループと法則が変わる', waves: 3 },
  { name: '永夜の帝',   desc: '3ウェーブ。封印・侵蝕・法則変化のすべて', waves: 3 },
];
