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

  // --- ステージ（パズル）中 ---
  startEnergy: 3,       // ステージ開始時の燐(◆)
  maxEnergy: 9,         // 燐の上限
  chainEvery: 3,        // 連灯がこの数に達するたびに燐を得る
  chainEnergy: 1,       // 連灯達成で得る燐
  overtimeHp: 1,        // 手数切れ後にタップするたびに削られる灯火(HP)
  retreatHp: 3,         // 撤退時に削られる灯火
  retreatHpBoss: 5,     // 楔の番人から撤退したときに削られる灯火

  // 手数の余裕（最短手数 + この値 が手数上限になる）。層ごと。
  slack: [3, 3, 2],

  // --- 報酬 ---
  restHealRate: 0.4,    // 灯の間での回復割合（最大灯火に対して）
  bossHealRate: 0.25,   // 楔の番人を退けたときの回復割合
  skipGold: 10,         // 報酬を見送ったときにもらえる油

  // レア度ごとの出現重み（層ごと）
  rarityWeights: [
    { common: 62, uncommon: 31, rare: 7 },
    { common: 50, uncommon: 38, rare: 12 },
    { common: 40, uncommon: 42, rare: 18 },
  ],

  // 油売りの値段
  prices: { common: 50, uncommon: 80, rare: 120, item: 35, relic: 150, heal: 35, cleanse: 60 },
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

const RARITY_NAME = { common: 'コモン', uncommon: 'アンコモン', rare: 'レア' };
