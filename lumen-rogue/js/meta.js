// ============================================================
// meta.js — セーブデータ（localStorage）
// ------------------------------------------------------------
// 2種類のデータを保存します。
//   meta : ランをまたいで残るもの（陽の欠片、解放状況、図鑑、記録）
//   run  : 進行中の冒険（アプリを閉じても続きから遊べるように）
// ブラウザによっては保存が禁止されていることもあるので、
// 失敗しても落ちないように必ず try/catch で囲みます。
// ============================================================

const META_KEY = 'lumen_rogue_meta_v1';
// v2: 盤面が「闇(dark)を灯す」仕様に変わったので、古い途中セーブとは互換性がない
const RUN_KEY = 'lumen_rogue_run_v2';

function defaultMeta() {
  return {
    shards: 0,          // 陽の欠片（残り火の里で使う通貨）
    totalShards: 0,
    unlocked: [],       // 解放済み UNLOCKS の id
    maxAsc: 0,          // 選べる最高深度
    runs: 0,
    wins: 0,
    bestFloor: 0,
    bestChain: 0,
    discovered: { skills: [], relics: [], combos: [] },
    daily: { date: '', best: 0, tries: 0 },
    settings: { bgm: 2, se: 2, vibrate: true }, // bgm/se：音量の段階（0切 1小 2中 3大）
    seenHowto: false,
    seenPrologue: false,
  };
}

function loadMeta() {
  const m = defaultMeta();
  try {
    const raw = localStorage.getItem(META_KEY);
    if (raw) {
      const saved = JSON.parse(raw);
      Object.assign(m, saved);
      m.discovered = Object.assign(defaultMeta().discovered, saved.discovered || {});
      m.settings = Object.assign(defaultMeta().settings, saved.settings || {});
      // 以前の「音 オン/オフ」だけの設定からの引き継ぎ
      if (saved.settings && saved.settings.sound === false && saved.settings.se == null) { m.settings.se = 0; m.settings.bgm = 0; }
      delete m.settings.sound;
      m.daily = Object.assign(defaultMeta().daily, saved.daily || {});
    }
  } catch (e) { /* 保存できない環境でも遊べるようにする */ }
  return m;
}

function saveMeta() {
  try { localStorage.setItem(META_KEY, JSON.stringify(G.meta)); } catch (e) { /* noop */ }
}

function saveRun() {
  try {
    if (!G.run) return;
    // 盤面の途中なら、その盤面の状態もいっしょに保存する（アプリを閉じても、続きから再開できる）
    G.run.stageSave = G.run.phase === 'stage' && typeof packStage === 'function' ? packStage() : null;
    localStorage.setItem(RUN_KEY, JSON.stringify(G.run));
  } catch (e) { /* noop */ }
}

function loadRun() {
  try {
    const raw = localStorage.getItem(RUN_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch (e) { return null; }
}

function clearRun() {
  try { localStorage.removeItem(RUN_KEY); } catch (e) { /* noop */ }
}

function isUnlocked(id) {
  return G.meta.unlocked.includes(id);
}

/** 図鑑に登録（初めて見たものを記録） */
function discover(kind, id) {
  const list = G.meta.discovered[kind];
  if (!list.includes(id)) {
    list.push(id);
    saveMeta();
    return true;
  }
  return false;
}

/** 今日の日付（ローカル時間）を YYYY-MM-DD で */
function todayStr() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}
