// ============================================================
// config.js — バランス調整用の定数
// ------------------------------------------------------------
// ゲームの難しさや報酬の量は、ほぼこのファイルの数値だけで調整できます。
// 「難しすぎる」「簡単すぎる」と感じたら、まずここを触ってみてください。
// ============================================================

const BALANCE = {
  // --- ラン（1回の冒険）全体 ---
  acts: 3,              // 層の数（各層の最後にボス）
  floorsPerAct: 7,      // 1層あたりの階数（7階目がボス）
  baseSlots: 4,         // スキル装備枠の初期数
  maxSlots: 6,          // スキル装備枠の上限
  itemCap: 3,           // アイテム所持上限（道具袋で増える）

  // --- 燐（スキルの燃料）---
  // 燐は「冒険全体で1つの財布」。ステージをまたいで持ち越し、ステージ中には
  // ほとんど湧かない。主な入手手段は「うまく灯したこと」へのごほうび。
  // → 腕前で稼ぎ、ここぞという場面で術を使う、という流れになる。
  startEnergy: 3,       // 冒険開始時の燐
  maxEnergy: 6,         // 燐の上限（貯めすぎ防止）
  clearEnergy: { battle: 1, elite: 2, boss: 2 }, // ステージクリアで得る燐
  perfectEnergy: 1,     // 盤面を最短手数以内で灯しきったとき、その場で得る燐（番人戦なら幕ごと）
  minStageEnergy: 1,    // 安全網：燐が尽きていても、ステージ開始時にここまでは戻る（貯金はできない）
  restEnergy: 2,        // 灯の間で「火に当たる」と得る燐
  chainEvery: 5,        // タップで連続して闇を減らした回数がこの数に達すると燐を得る
  chainEnergy: 1,       // 連灯達成で得る燐
  chainLimit: 1,        // 連灯で燐を得られるのは1ステージにこの回数まで

  overtimeHp: 1,        // 手数切れ後にタップするたびに削られる灯火(HP)
  retreatHp: 3,         // 撤退時に削られる灯火
  retreatHpBoss: 5,     // 楔の番人から撤退したときに削られる灯火

  // 手数の余裕（最短手数 + この値 が手数上限になる）。層ごと。
  slack: [3, 3, 2],

  // --- 報酬 ---
  restHealRate: 0.4,    // 灯の間での回復割合（最大灯火に対して）
  bossHealRate: 0.25,   // 楔の番人を退けたときの回復割合
  skipGold: 10,
  branchChance: 0.55,   // 囁きの部屋が「分かれ道」になる確率（次の層の道が未定のとき）
  branchSkipGold: 25,   // 分かれ道で「霧に任せる」を選んだときの油         // 報酬を見送ったときにもらえる油

  // --- 術のレア度と、どこで出会えるか ---
  // レア度は「その属性の中での強さ」で決めてある（data.js の rarity）。
  //   common コモン < uncommon アンコモン < rare レア < legend 秘伝
  // 手に入れる場所 × 層ごとの出現の重み。深い場所・強い相手ほど、強い術に出会える。
  // 秘伝は「深い闇」と「楔の番人」からしか出ない（それも第2層から）。思い通りに出会えないのも冒険のうち
  skillOdds: {
    battle: [ // 闇溜まり（ふつうの部屋）・囁きの部屋の拾いもの
      { common: 72, uncommon: 26, rare: 2, legend: 0 },
      { common: 58, uncommon: 36, rare: 6, legend: 0 },
      { common: 46, uncommon: 44, rare: 10, legend: 0 },
    ],
    shop: [   // 油売りの棚
      { common: 60, uncommon: 34, rare: 6, legend: 0 },
      { common: 48, uncommon: 40, rare: 12, legend: 0 },
      { common: 38, uncommon: 46, rare: 16, legend: 0 },
    ],
    elite: [  // 深い闇
      { common: 30, uncommon: 55, rare: 15, legend: 0 },
      { common: 18, uncommon: 52, rare: 27, legend: 3 },
      { common: 8, uncommon: 46, rare: 38, legend: 8 },
    ],
    boss: [   // 楔の番人
      { common: 0, uncommon: 52, rare: 44, legend: 4 },
      { common: 0, uncommon: 36, rare: 50, legend: 14 },
      { common: 0, uncommon: 25, rare: 50, legend: 25 },
    ],
  },

  // 油売りの値段
  prices: { common: 50, uncommon: 80, rare: 120, legend: 180, item: 35, relic: 150, heal: 35, cleanse: 60 },
  shopRerolls: 1,       // 油売りで「他の棚を見る」（品揃えの引き直し）ができる回数。店ごと・無料
  storeKeyRerolls: 2,   // 遺物「蔵の合鍵」で増える回数
};

// 属性（エレメント）の表示用データ
const ELEMENTS = {
  fire:    { name: '炎', color: '#ff6a3d' },
  ice:     { name: '氷', color: '#7fd4ff' },
  thunder: { name: '雷', color: '#ffd84a' },
  light:   { name: '光', color: '#e9f6ff' },
  time:    { name: '時', color: '#86e0c4' },
  shadow:  { name: '影', color: '#b9a2ff' },
  none:    { name: '無', color: '#c9b9a6' },
};

const RARITY_NAME = { common: 'コモン', uncommon: 'アンコモン', rare: 'レア', legend: '秘伝' };
const RARITIES = ['common', 'uncommon', 'rare', 'legend']; // 弱い順
