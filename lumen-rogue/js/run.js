// ============================================================
// run.js — 1回の冒険（ラン）の進行
// ------------------------------------------------------------
// ラン全体の流れ:
//   マップで部屋を選ぶ → 部屋（戦闘/店/休憩/謎/宝）→ 報酬 → 次の階へ
//   各層の7階目はボス。3層のボスを倒せばクリア。灯火(HP)が0になったら終了。
//
// G はゲーム全体の状態をまとめた入れ物です。
//   G.meta  : 永続データ（meta.js）
//   G.run   : 進行中のラン（このファイル）
//   G.stage : 進行中のパズル（stage.js）
// ============================================================

const G = { meta: null, run: null, stage: null, lastRun: null };

const TOTAL_FLOORS = BALANCE.acts * BALANCE.floorsPerAct;
const actOf = floor => Math.ceil(floor / BALANCE.floorsPerAct);
const localOf = floor => ((floor - 1) % BALANCE.floorsPerAct) + 1;

// ---------- ルート（どの層を進むか） ----------
// R.route[深さ-1] に、選んだ層の id（ACTS のキー）が入る。まだ決まっていなければ null。
/** その深さで進む層の id（未定なら null） */
function routeOf(act, R = G.run) {
  return (R && R.route && R.route[act - 1]) || null;
}
/** その深さの層のデータ。未定なら、その深さの最初の候補を仮に返す（表示用） */
function actInfo(act, R = G.run) {
  return ACTS[routeOf(act, R) || ROUTES[act - 1][0]];
}
/** その深さの道がまだ決まっていなければ、霧が（ランダムに）決める */
function ensureRoute(act) {
  const R = G.run;
  if (routeOf(act)) return false;
  R.route[act - 1] = rpick(R.rng, ROUTES[act - 1]);
  return true;
}

// ---------- 状態を調べる小さな関数たち ----------
const hasRelic = id => G.run.relics.includes(id);
const hasCurse = id => G.run.curses.includes(id);
const equippedSkills = () => G.run.equipped.map(uid => G.run.skills.find(s => s.uid === uid)).filter(Boolean);

/** 装備中のスキルのレベル（装備していなければ0） */
function equippedLv(id) {
  const s = equippedSkills().find(x => x.id === id);
  return s ? s.lv : 0;
}

/** 装備中の属性ごとの数 */
function setCount(el) {
  return equippedSkills().filter(s => SKILLS[s.id].el === el).length;
}
const hasSet = (el, n) => el !== 'none' && setCount(el) >= n;

function hasCombo(id) {
  const c = COMBOS.find(x => x.id === id);
  return !!c && equippedLv(c.a) > 0 && equippedLv(c.b) > 0;
}
const activeCombos = () => COMBOS.filter(c => hasCombo(c.id));

/** 今発動しているセット効果の一覧 [{el, n, desc}] */
function activeSets() {
  const out = [];
  for (const el of Object.keys(SETS)) {
    const n = setCount(el);
    if (n >= 2) out.push({ el, n: 2, desc: SETS[el][2] });
    if (n >= 3) out.push({ el, n: 3, desc: SETS[el][3] });
  }
  return out;
}

// ============================================================
// ランの開始
// ============================================================
function newRun({ charId, asc = 0, daily = false }) {
  const ch = CHARS[charId];
  const seed = daily ? hashSeed('lumen-' + todayStr()) : (Math.random() * 2 ** 32) >>> 0;
  const M = G.meta;
  let maxHp = ch.hp + ['up_hp1', 'up_hp2', 'up_hp3'].filter(isUnlocked).length;
  if (asc >= 2) maxHp -= 2;

  G.run = {
    seed, rng: makeRng(seed), charId, asc, daily,
    hp: maxHp, maxHp,
    energy: BALANCE.startEnergy + (isUnlocked('up_energy') ? 1 : 0), // 燐：冒険全体で持ち越す
    gold: ch.gold + (isUnlocked('up_gold') ? 40 : 0),
    floor: 1,
    route: ['ash', null, null], // 進む層。2・3層目は「分かれ道」で決まる
    routeHow: ['start', null, null], // その層へどう進んだか（'chose'＝分かれ道で選んだ／それ以外＝霧が決めた）。顛末の文に使う
    skills: [], equipped: [], nextUid: 1,
    slots: BALANCE.baseSlots, itemCap: BALANCE.itemCap,
    items: [], relics: [], curses: [],
    rooms: [], phase: 'map',
    stageData: null, reward: null, shop: null, event: null,
    seenEvents: [],
    bonusShards: 0,   // 道中で人々を助けて得た陽の欠片
    // beaten：鎮めた番人 / fled：退いて通り過ぎた番人（どちらも番人のid。顛末の文に使う）
    stats: { clears: 0, elites: 0, bosses: 0, taps: 0, skills: 0, bestChain: 0, beaten: [], fled: [] },
  };
  ch.skills.forEach(id => gainSkill(id));
  ch.items.forEach(id => gainItem(id));
  M.runs += 1;
  if (daily) {
    if (M.daily.date !== todayStr()) M.daily = { date: todayStr(), best: 0, tries: 0 };
    M.daily.tries += 1;
  }
  saveMeta();
  genRooms();
  saveRun();
}

// ============================================================
// マップ：部屋の選択肢を作る
// ============================================================
// ============================================================
// 燐（冒険全体の財布）
// ============================================================
/** 燐の上限。遺物・呪い・スキルで少し変わる */
function energyCap() {
  return Math.max(2, BALANCE.maxEnergy
    + (hasRelic('battery') ? 2 : 0)
    - (hasCurse('drain') ? 2 : 0)
    + (equippedLv('focus') >= 2 ? 1 : 0)
    + (equippedLv('prism') === 3 ? 1 : 0));
}

/** ステージの外で燐を得る。実際に増えた量を返す（上限で切り捨て） */
function gainRunEnergy(n) {
  const R = G.run;
  const before = R.energy ?? 0;
  R.energy = Math.min(energyCap(), before + n);
  return R.energy - before;
}

function genRooms() {
  const R = G.run;
  const r = R.rng;
  const act = actOf(R.floor);
  const local = localOf(R.floor);
  // 新しい層に入ったのに道が決まっていなければ、霧が選ぶ
  if (ensureRoute(act) && typeof toast === 'function') toast(`霧の中で、道は「${actInfo(act).name}」へ続いていた`, 'big');
  const info = actInfo(act);

  let types;
  if (local === BALANCE.floorsPerAct) {
    types = ['boss'];
  } else if (R.floor === 1) {
    types = ['battle', 'battle'];
  } else if (local === BALANCE.floorsPerAct - 1) {
    types = ['rest', rpick(r, ['shop', 'battle', 'event', 'elite'])];
  } else {
    const n = 3 + (hasRelic('quill') ? 1 : 0);
    const table = [['battle', 45], ['event', 20]];
    if (local >= 2) table.push(['shop', 12]);
    if (local >= 3) table.push(['elite', 14], ['rest', 6], ['treasure', 4]);
    // 層ごとの部屋の出やすさ
    for (const [t, d] of Object.entries(info.rooms || {})) {
      const row = table.find(x => x[0] === t);
      if (row) row[1] = Math.max(1, row[1] + d);
    }
    types = [];
    // 候補が足りない階でも無限ループしないよう、試行回数に上限を付ける
    for (let tries = 0; types.length < n && tries < 100; tries++) {
      const t = rweighted(r, table);
      // 戦闘以外は同じものが2つ以上並ばないように
      if (t !== 'battle' && types.includes(t)) continue;
      if (t === 'battle' && types.filter(x => x === 'battle').length >= 2) continue;
      types.push(t);
    }
  }
  // 分かれ道：次の層の道がまだ決まっていなければ、囁きの部屋が「分かれ道」になることがある
  const branchable = act < BALANCE.acts && !routeOf(act + 1) && local >= 2;
  let branched = false;
  R.rooms = types.map(type => {
    const room = { type };
    if (type === 'battle' || type === 'elite') room.spec = makeSpec(type, act, local);
    if (type === 'boss') room.boss = info.boss;
    if (type === 'event' && branchable && !branched && rchance(r, BALANCE.branchChance)) {
      room.branch = true;
      branched = true;
    }
    return room;
  });
}

// ------------------------------------------------------------
// 「どんな点灯パターンでも、普通のタップで必ず解ける」盤面サイズ [横, 縦]
// ライツアウトは盤面の大きさによって「絶対に解けない形」が存在します
// （例えば 5×5 の十字では、ランダムな形の3/4は解けない）。
// スキルで光を消したときに理不尽な詰みが起きないよう、
// 盤面はこの表のサイズから選びます。tests/run-tests.js で検証しています。
// 「解けない」状況は、封印や錠などの目に見えるギミックで意図的に作ります。
// ------------------------------------------------------------
const SOLVABLE_SIZES = {
  'cross':      [[3, 3], [3, 4], [4, 5], [4, 6], [5, 6], [4, 7], [6, 6], [6, 7], [7, 7]],
  'x':          [[3, 3], [3, 4], [4, 5], [4, 6], [5, 6], [5, 7], [6, 6], [6, 7], [7, 7]],
  'cross+wrap': [[4, 4], [4, 5], [4, 7], [5, 7], [7, 7]],
  'x+wrap':     [[3, 4], [4, 5], [4, 6], [5, 6], [5, 7], [6, 7], [7, 7]],
};

/** 目標のマス数に一番近い「必ず解けるサイズ」を選ぶ */
function fitSize(cells, pattern, wrap) {
  const list = SOLVABLE_SIZES[pattern + (wrap ? '+wrap' : '')];
  let best = list[0];
  for (const sz of list) {
    const d = Math.abs(sz[0] * sz[1] - cells);
    const bd = Math.abs(best[0] * best[1] - cells);
    if (d < bd || (d === bd && sz[0] * sz[1] > best[0] * best[1])) best = sz;
  }
  return best;
}

// 進行度ごとの目標マス数（層 → 階）
const AREA_TABLE = [
  [9, 12, 20, 20, 30, 30],
  [30, 30, 36, 36, 42, 42],
  [36, 42, 42, 49, 49, 49],
];

/** 戦闘部屋の盤面の設計図（大きさ・手数・ギミック）を作る */
function makeSpec(type, act, local) {
  const r = G.run.rng;
  const asc = G.run.asc;
  const elite = type === 'elite';
  const t = (act - 1) * 6 + local; // 1〜18の進行度

  const spec = {
    w: 3, h: 3,
    presses: Math.max(2, 2 + Math.round(t * 0.75) + rint(r, -1, 1) + (elite ? 3 : 0)),
    walls: 0, locks: 0, seals: 0, noise: 0,
    pattern: 'cross', wrap: false, erosion: 0, mods: [],
  };
  // 盤面のルール変化
  const chance = [0, 0.35, 0.6][act - 1] + (act === 1 && local >= 5 ? 0.25 : 0) + (elite ? 0.5 : 0);
  let count = rchance(r, chance) ? 1 : 0;
  if (act === 3 && rchance(r, 0.3)) count++;
  const pool = rshuffle(r, ['x', 'wrap', 'erosion']);
  for (let k = 0; k < count; k++) applyMod(spec, pool[k], act);
  // 層ごとの「出やすい法則」
  for (const [m, p] of Object.entries(actInfo(act).mods || {})) if (rchance(r, p)) applyMod(spec, m, act);
  if (asc >= 3 && !spec.mods.includes('erosion') && rchance(r, 0.3)) applyMod(spec, 'erosion', act);

  // 大きさ（ルールに合わせて「必ず解けるサイズ」を選ぶ）
  const area = AREA_TABLE[act - 1][local - 1] + (elite ? 8 : 0);
  [spec.w, spec.h] = fitSize(area, spec.pattern, spec.wrap);
  const cells = spec.w * spec.h;

  if (cells >= 16 && (act > 1 || local >= 4)) spec.walls = rint(r, 0, act + (elite ? 1 : 0));
  if (act >= 2) spec.locks = rint(r, 0, act === 3 ? 3 : 1);
  // 封印・ノイズは「術がないと解けない」要素。燐は貴重なので、1盤面あたり多くても2つ程度に抑える
  if (act >= 2 && (local >= 2 || elite)) spec.seals = rint(r, 0, 1);
  if (elite) spec.seals += 1;
  if ((act === 2 && local >= 4) || act === 3) spec.noise = rint(r, 0, 1);

  spec.slack = Math.max(1, BALANCE.slack[act - 1] - (elite ? 1 : 0) - (asc >= 1 ? 1 : 0));
  return spec;
}

function applyMod(spec, mod, act) {
  if (spec.mods.includes(mod)) return;
  spec.mods.push(mod);
  if (mod === 'x') spec.pattern = 'x';
  if (mod === 'wrap') spec.wrap = true;
  if (mod === 'erosion') spec.erosion = act === 3 ? 4 : 5;
}

// ------------------------------------------------------------
// 部屋選びのための「見立て」
// ------------------------------------------------------------
/** 封じられた闇を破れる手段（宿している術・持っている道具）の名前一覧 */
function sealBreakers() {
  const R = G.run;
  const out = equippedSkills().filter(s => SKILLS[s.id].breaksSeal).map(s => SKILLS[s.id].name);
  R.items.forEach(id => { if (ITEMS[id] && ITEMS[id].breaksSeal) out.push(ITEMS[id].name); });
  return out;
}

/**
 * 盤面の設計図から「闇の深さ」（危険度 1〜5）を見積もる。
 * 広さ・封じられた闇・錠・ルール変化・ノイズが多いほど深い。
 */
function specDanger(spec) {
  const score = (spec.w * spec.h) / 12 + spec.seals * 1.2 + spec.locks * 0.5
    + spec.mods.length + spec.noise * 0.6;
  return Math.max(1, Math.min(5, 1 + Math.floor(score / 1.5)));
}

/**
 * 楔の番人の各幕（ウェーブ）の設計図。番人ごとに固有の「理」を持つ。
 *   heartEvery : 鼓動。この手数ごとに心臓のマスが脈打つ（押される）
 *   mirror     : 鏡写し。タップも術も点対称の位置に同時に起きる
 *   timeLimit  : 刻限。手数を使い切って灯しきれないと盤面が最初に戻る
 *   cores/coreEvery : 闇の核の数と、核が闇を広げる間隔
 *   devour     : 貪光。闇を増やすタップで手数がさらに1減る
 * 盤面の大きさは SOLVABLE_SIZES の中から選ぶ（理が盤面を変えても、必ず解ける形を保つため）
 * 番人戦の難しさは「理」が担うので、封じられた闇は控えめにしている（多くても幕に1つ）
 */
function bossSpecs(bossId) {
  const base = { walls: 0, locks: 0, seals: 0, noise: 0, pattern: 'cross', wrap: false, erosion: 0, mods: [] };
  const act = Object.values(ACTS).find(a => a.boss === bossId).depth;
  const mk = (o, mods = [], extraSlack = 0) => {
    const s = { ...base, ...o, mods: [] };
    mods.forEach(m => applyMod(s, m, act));
    if (o.erosion) s.erosion = o.erosion;
    s.slack = Math.max(1, BALANCE.slack[act - 1] + extraSlack - (G.run.asc >= 1 ? 1 : 0));
    if (G.run.asc >= 5 && !s.mirror) s.seals += 1;
    return s;
  };
  switch (bossId) {
    case 'keeper': // 灰の灯籠守：鼓動
      return [
        mk({ w: 4, h: 5, presses: 6, heartEvery: 4 }),
        mk({ w: 5, h: 6, presses: 7, walls: 1, heartEvery: 3 }),
      ];
    case 'twin': // 双鏡の魔女：鏡写し（中心のマスがない偶数×偶数の盤面だけを使う）
      return [
        mk({ w: 6, h: 6, presses: 4, mirror: true }),
        mk({ w: 6, h: 6, presses: 5, mirror: true }, ['x']),
        mk({ w: 6, h: 6, presses: 6, mirror: true }),
      ];
    case 'devourer': // 刻喰らい：刻限
      return [
        mk({ w: 6, h: 6, presses: 8, timeLimit: true }, [], 1),
        mk({ w: 5, h: 7, presses: 9, timeLimit: true }, ['wrap'], 1),
        mk({ w: 6, h: 6, presses: 10, seals: 1, timeLimit: true }, ['x'], 1),
      ];
    case 'emperor': // 永夜の帝：闇の核
      return [
        mk({ w: 7, h: 7, presses: 11, cores: 2, coreEvery: 4 }),
        mk({ w: 7, h: 7, presses: 12, cores: 2, coreEvery: 4 }, ['wrap']),
        mk({ w: 7, h: 7, presses: 13, seals: 1, cores: 3, coreEvery: 4 }, ['x']),
      ];
    case 'blacksun': // 黒き太陽：貪光
    default:
      return [
        mk({ w: 7, h: 7, presses: 11, devour: true }, [], 2),
        mk({ w: 6, h: 7, presses: 11, seals: 1, devour: true }, ['x'], 2),
        mk({ w: 7, h: 7, presses: 13, noise: 1, devour: true }, ['wrap'], 2),
      ];
  }
}

// ============================================================
// 部屋に入る
// ============================================================
function enterRoom(index) {
  const R = G.run;
  const room = R.rooms[index];
  if (!room) return;
  switch (room.type) {
    case 'battle':
    case 'elite':
    case 'boss':
      prepareStage(room);
      break;
    case 'shop':
      genShop();
      R.phase = 'shop';
      break;
    case 'rest':
      R.phase = 'rest';
      break;
    case 'event':
      startEvent(room);
      break;
    case 'treasure': {
      const id = randomRelicId();
      const gold = rint(R.rng, 20, 40);
      R.gold += gold;
      const lines = [`油 +${gold}`];
      if (id) { gainRelic(id); lines.unshift(`光の遺物「${RELICS[id].name}」を手に入れた`); }
      R.reward = { title: '光の遺物', lines, steps: [], step: 0 };
      R.phase = 'reward';
      break;
    }
  }
  saveRun();
}

/** パズルの部屋：全ウェーブの盤面を先に作って保存しておく */
function prepareStage(room) {
  const R = G.run;
  const act = actOf(R.floor);
  const bossId = actInfo(act).boss;
  const specs = room.type === 'boss' ? bossSpecs(bossId) : [room.spec];
  specs.forEach(s => {
    if (hasCurse('erosion') && !s.erosion) { s.erosion = 6; s.mods = [...s.mods, 'erosion']; }
  });
  R.stageData = {
    kind: room.type,
    name: room.type === 'boss' ? BOSSES[bossId].name : ROOM_TYPES[room.type].name,
    boss: room.type === 'boss' ? bossId : null,
    waves: specs.map(spec => {
      const g = genBoard(R.rng, spec);
      return { spec, board: g.board, par: g.par };
    }),
  };
  R.phase = 'stage';
  saveRun();
  beginStage();
}

/** 部屋を終えて次の階へ */
function finishRoom() {
  const R = G.run;
  R.reward = null;
  R.shop = null;
  R.event = null;
  R.stageData = null;
  R.floor += 1;
  if (R.floor > TOTAL_FLOORS) {
    endRun(true);
    return;
  }
  genRooms();
  R.phase = 'map';
  saveRun();
}

// ============================================================
// 報酬
// ============================================================
function onStageCleared(movesLeft) {
  const R = G.run;
  const kind = R.stageData.kind;
  const act = actOf(R.floor);
  const lines = [];

  const base = kind === 'boss' ? 60 + act * 20 : kind === 'elite' ? 30 + act * 10 : 12 + act * 6;
  const bonus = movesLeft * 2 * (hasSet('time', 2) ? 2 : 1);
  let mult = (actInfo(act).goldMul || 1) + (hasRelic('coin') ? 0.25 : 0);
  const greed = equippedLv('greed');
  if (greed) mult += [0.3, 0.6, 1.0][greed - 1];
  const gold = Math.round((base + bonus) * mult);
  R.gold += gold;
  lines.push(`油 +${gold}（基本${base}・残り手数${bonus}${mult > 1 ? `・×${mult.toFixed(2)}` : ''}）`);

  // 燐：クリアのごほうび（「無駄のない灯し」の分は、盤面を灯した瞬間にもう受け取っている）
  const S = G.stage;
  const eBase = BALANCE.clearEnergy[kind] || 0;
  const eGot = gainRunEnergy(eBase);
  lines.push(`燐 +${eGot}（クリア${eGot < eBase ? '・上限' : ''}）`);
  if (S && S.perfectWaves) lines.push(`無駄のない灯し ${S.perfectWaves}/${S.waves}盤面（燐+${S.perfectWaves * BALANCE.perfectEnergy} 受取済）`);

  if (hasRelic('fireflyJar')) { healRun(1); lines.push('蛍の瓶：灯火+1'); }
  if (hasSet('shadow', 3) && kind !== 'battle') { R.maxHp += 1; R.hp += 1; lines.push('影の加護：最大灯火+1'); }

  R.stats.clears += 1;

  // 最後の楔の番人：この先に塔はないので、報酬は選ばせずにそのまま結末へ
  if (kind === 'boss') (R.stats.beaten = R.stats.beaten || []).push(R.stageData.boss);
  if (kind === 'boss' && R.floor >= TOTAL_FLOORS) {
    R.stats.bosses += 1;
    R.stageData = null;
    endRun(true);
    return;
  }

  const steps = [];
  const extra = hasRelic('sageStone') ? 1 : 0;
  if (kind === 'battle') {
    steps.push({ title: '闇の中で拾ったもの（1つ選ぶ）', options: genCardOptions(3 + extra, { source: 'battle' }) });
  } else if (kind === 'elite') {
    R.stats.elites += 1;
    const id = randomRelicId();
    if (id) { gainRelic(id); lines.push(`光の遺物「${RELICS[id].name}」を手に入れた`); }
    steps.push({ title: '術を1つ覚える', options: genCardOptions(3 + extra, { skillOnly: true, source: 'elite' }) });
  } else if (kind === 'boss') {
    R.stats.bosses += 1;
    // 撃破の幕を出す合図（画面側が一度だけ読んで消す。セーブには入れない）
    G.bossDown = { id: R.stageData.boss, act };
    const heal = Math.ceil(R.maxHp * BALANCE.bossHealRate);
    healRun(heal);
    lines.push(`楔の番人の闇が晴れた。灯火+${heal}`);
    const relics = rshuffle(R.rng, relicPool()).slice(0, 3);
    if (relics.length) steps.push({ title: '光の遺物を1つ選ぶ', options: relics.map(id => ({ kind: 'relic', id })) });
    steps.push({ title: '術を1つ覚える', options: genCardOptions(3 + extra, { skillOnly: true, source: 'boss' }) });
  }
  R.reward = { title: kind === 'boss' ? `${R.stageData.name}を退けた` : '闇は灯された', lines, steps, step: 0 };
  R.stageData = null;
  R.phase = 'reward';
  G.stage = null;
  saveRun();
}

function genCardOptions(n, { skillOnly = false, source = 'battle' }) {
  const R = G.run;
  const out = [];
  const usedSkills = new Set();
  for (let k = 0; k < n; k++) {
    if (!skillOnly && rchance(R.rng, 0.22)) {
      out.push({ kind: 'item', id: randomItemId() });
      continue;
    }
    const id = randomSkillId(null, source, usedSkills);
    if (id) { usedSkills.add(id); out.push({ kind: 'skill', id }); }
    else out.push({ kind: 'item', id: randomItemId() });
  }
  return out;
}

function skillPool() {
  const R = G.run;
  return Object.keys(SKILLS).filter(id => {
    if (LOCKED_SKILLS.includes(id) && !isUnlocked('skill_' + id)) return false;
    const owned = R.skills.find(s => s.id === id);
    return !owned || owned.lv < 3;
  });
}

/**
 * 術を1つ選ぶ。
 *   rarity : レア度を指定（囁きの「レアスキルを得る」など）。null なら source の重みで決める
 *   source : どこで手に入れるか（battle / shop / elite / boss）。config.js の skillOdds を見る
 * 選んだレア度の術がもう残っていなければ、1つ下のレア度から（それもなければ上から）選ぶ。
 * 「たまたま上のレア度に化ける」ことがないよう、まず下へ探す
 */
function randomSkillId(rarity = null, source = 'battle', exclude = new Set()) {
  const R = G.run;
  const pool = skillPool().filter(id => !exclude.has(id));
  if (!pool.length) return null;
  if (!rarity) {
    const table = BALANCE.skillOdds[source] || BALANCE.skillOdds.battle;
    const w = table[actOf(Math.min(R.floor, TOTAL_FLOORS)) - 1];
    rarity = rweighted(R.rng, Object.entries(w).filter(([, v]) => v > 0));
  }
  const k = RARITIES.indexOf(rarity);
  const order = [...RARITIES.slice(0, k + 1).reverse(), ...RARITIES.slice(k + 1)];
  for (const r of order) {
    const of = pool.filter(id => SKILLS[id].rarity === r);
    if (of.length) return rpick(R.rng, of);
  }
  return rpick(R.rng, pool);
}

const relicPool = () => Object.keys(RELICS).filter(id => !G.run.relics.includes(id));
function randomRelicId() {
  const pool = relicPool();
  return pool.length ? rpick(G.run.rng, pool) : null;
}
const randomItemId = () => rpick(G.run.rng, Object.keys(ITEMS));

// ---------- 入手 ----------
/** スキルを得る。すでに持っていればレベルアップ */
function gainSkill(id) {
  const R = G.run;
  discover('skills', id);
  const owned = R.skills.find(s => s.id === id);
  if (owned) {
    if (owned.lv < 3) owned.lv += 1;
    return owned;
  }
  const inst = { uid: R.nextUid++, id, lv: 1 };
  R.skills.push(inst);
  if (R.equipped.length < R.slots) equip(inst.uid);
  return inst;
}

function gainRelic(id) {
  const R = G.run;
  if (R.relics.includes(id)) return;
  R.relics.push(id);
  discover('relics', id);
  if (RELICS[id].onGain) RELICS[id].onGain(R);
}

/**
 * 持ちきれないとき：index の道具を手放して、代わりに id を持つ。
 * 手放した道具は戻らない（入れ替えはプレイヤーが選んだときだけ行う）
 */
function swapItem(index, id) {
  const R = G.run;
  if (!ITEMS[id] || index < 0 || index >= R.items.length) return false;
  R.items[index] = id;
  saveRun();
  return true;
}

/** 持ちきれなかった道具を「入れ替えるかどうか」の判断待ちとして預ける（囁きの部屋など） */
function queueItem(id) {
  (G.run.pendingItems = G.run.pendingItems || []).push(id);
}

/** 判断待ちの道具を1つ片付ける。swapIndex が null ならあきらめる */
function resolvePendingItem(swapIndex) {
  const R = G.run;
  const id = (R.pendingItems || []).shift();
  if (id && swapIndex != null) swapItem(swapIndex, id);
  saveRun();
}

/** アイテムを得る。持ちきれなければ false */
function gainItem(id) {
  const R = G.run;
  if (R.items.length >= R.itemCap) return false;
  R.items.push(id);
  return true;
}

function addCurse() {
  const R = G.run;
  const pool = Object.keys(CURSES).filter(c => !R.curses.includes(c));
  if (!pool.length) return null;
  const c = rpick(R.rng, pool);
  R.curses.push(c);
  return c;
}

function healRun(n) {
  const R = G.run;
  R.hp = Math.min(R.maxHp, R.hp + n);
}

// ---------- 装備 ----------
function equip(uid) {
  const R = G.run;
  if (R.equipped.includes(uid) || R.equipped.length >= R.slots) return false;
  R.equipped.push(uid);
  activeCombos().forEach(c => discover('combos', c.id));
  return true;
}

function unequip(uid) {
  const R = G.run;
  R.equipped = R.equipped.filter(u => u !== uid);
}

/**
 * 報酬を選ぶ。道具を持ちきれないときは false を返す（画面側が入れ替えを尋ねる）。
 * swapIndex を渡すと、その道具を手放して入れ替える
 */
function pickReward(i, swapIndex = null) {
  const R = G.run;
  const step = R.reward.steps[R.reward.step];
  const opt = step && step.options[i];
  if (!opt) return;
  if (opt.kind === 'item' && R.items.length >= R.itemCap) {
    if (swapIndex == null || !swapItem(swapIndex, opt.id)) return false;
  } else if (opt.kind === 'item') gainItem(opt.id);
  if (opt.kind === 'skill') gainSkill(opt.id);
  if (opt.kind === 'relic') gainRelic(opt.id);
  advanceReward();
  return true;
}

function skipReward() {
  G.run.gold += BALANCE.skipGold;
  advanceReward();
}

function advanceReward() {
  const R = G.run;
  R.reward.step += 1;
  if (R.reward.step >= R.reward.steps.length) finishRoom();
  else saveRun();
}

// ============================================================
// 店
// ============================================================
function priceOf(base) {
  return Math.round(base * (G.run.asc >= 4 ? 1.25 : 1));
}

/**
 * 棚の品（術3・道具2・遺物1）を選ぶ。
 * avoid に入っている品は、ほかに候補があるかぎり避ける（「他の棚を見る」で同じ品が並ばないように）
 */
function stockShelves(avoid = new Set()) {
  const R = G.run;
  const used = new Set(avoid);
  const skills = [];
  for (let k = 0; k < 3; k++) {
    const id = randomSkillId(null, 'shop', used) || randomSkillId(null, 'shop', new Set(skills.map(s => s.id)));
    if (!id) break;
    used.add(id);
    skills.push({ id, price: priceOf(BALANCE.prices[SKILLS[id].rarity]), sold: false });
  }
  const items = [0, 1].map(() => {
    const fresh = Object.keys(ITEMS).filter(id => !avoid.has(id));
    const id = fresh.length ? rpick(R.rng, fresh) : randomItemId();
    return { id, price: priceOf(BALANCE.prices.item + rint(R.rng, -5, 10)), sold: false };
  });
  const relicFresh = relicPool().filter(id => !avoid.has(id));
  const rid = relicFresh.length ? rpick(R.rng, relicFresh) : randomRelicId();
  const relic = rid ? { id: rid, price: priceOf(BALANCE.prices.relic + rint(R.rng, -10, 30)), sold: false } : null;
  return { skills, items, relic };
}

/** この店で「他の棚を見る」ができる回数（基本 + 遺物） */
const shopRerollMax = () => BALANCE.shopRerolls + (hasRelic('storeKey') ? BALANCE.storeKeyRerolls : 0);
/** 残り回数（この機能より前のセーブには回数がないので、その場合は最大値） */
const shopRerollsLeft = () => (G.run.shop && G.run.shop.rerolls != null ? G.run.shop.rerolls : shopRerollMax());

function genShop() {
  G.run.shop = {
    ...stockShelves(),
    healSold: false,
    cleanseSold: false,
    rerolls: shopRerollMax(),
  };
}

/**
 * 他の棚を見る：術・道具・遺物の品揃えを引き直す（サービスはそのまま）。
 * 売り切れた枠も新しい品になる。今並んでいる品は、なるべく避ける。結果メッセージを返す
 */
function shopReroll() {
  const S = G.run.shop;
  if (!S) return '店がない';
  const left = shopRerollsLeft();
  if (left <= 0) return 'もう、ほかに棚はない';
  const shown = new Set([...S.skills, ...S.items, ...(S.relic ? [S.relic] : [])].map(e => e.id));
  Object.assign(S, stockShelves(shown));
  S.rerolls = left - 1;
  saveRun();
  return null;
}

/** 買い物。結果メッセージを返す。道具を持ちきれないときは swapIndex の道具と入れ替える */
function shopBuy(kind, index, swapIndex = null) {
  const R = G.run;
  const S = R.shop;
  let entry;
  if (kind === 'skill') entry = S.skills[index];
  if (kind === 'item') entry = S.items[index];
  if (kind === 'relic') entry = S.relic;
  if (kind === 'heal') entry = { price: priceOf(BALANCE.prices.heal), sold: S.healSold };
  if (kind === 'cleanse') entry = { price: priceOf(BALANCE.prices.cleanse), sold: S.cleanseSold };
  if (!entry || entry.sold) return '売り切れ';
  if (R.gold < entry.price) return '油が足りない';
  const swap = kind === 'item' && R.items.length >= R.itemCap;
  if (swap && (swapIndex == null || swapIndex < 0 || swapIndex >= R.items.length)) return 'アイテムがいっぱい';
  if (kind === 'heal' && R.hp >= R.maxHp) return '灯火は満ちている';
  if (kind === 'cleanse' && !R.curses.length) return '呪いはない';

  R.gold -= entry.price;
  if (kind === 'skill') { gainSkill(entry.id); entry.sold = true; }
  if (kind === 'item') { if (swap) R.items[swapIndex] = entry.id; else gainItem(entry.id); entry.sold = true; }
  if (kind === 'relic') { gainRelic(entry.id); entry.sold = true; }
  if (kind === 'heal') { healRun(4); S.healSold = true; }
  if (kind === 'cleanse') { R.curses.shift(); S.cleanseSold = true; }
  saveRun();
  return null;
}

// ============================================================
// 休憩所
// ============================================================
function restHeal() {
  const R = G.run;
  healRun(Math.ceil(R.maxHp * BALANCE.restHealRate));
  gainRunEnergy(BALANCE.restEnergy);
  finishRoom();
}

function restUpgrade(uid) {
  const s = G.run.skills.find(x => x.uid === uid);
  if (!s || s.lv >= 3) return;
  s.lv += 1;
  // 研鑽：宿したほかの術も育つ
  const ws = equippedLv('whetstone');
  if (ws) {
    const others = equippedSkills().filter(x => x.uid !== uid && x.id !== 'whetstone' && x.lv < 3);
    rshuffle(G.run.rng, others).slice(0, ws === 3 ? 2 : 1).forEach(x => { x.lv += 1; });
    if (ws >= 2) healRun(2);
  }
  finishRoom();
}

// ============================================================
// イベント
// ============================================================
/** イベントから使える道具箱 */
const EVENT_API = {
  damage(n) { G.run.hp = Math.max(1, G.run.hp - n); },
  heal(n) { healRun(n); },
  chance: p => rchance(G.run.rng, p),
  randomSkill: rarity => randomSkillId(rarity) || 'bolt',
  gainSkill: id => gainSkill(id),
  randomRelic: () => randomRelicId(),
  gainRelic: id => gainRelic(id),
  randomItem: () => randomItemId(),
  gainItem: id => gainItem(id),
  queueItem: id => queueItem(id),
  addCurse: () => addCurse(),
  upgradeRandomSkill() {
    const cands = G.run.skills.filter(s => s.lv < 3);
    if (!cands.length) return null;
    const s = rpick(G.run.rng, cands);
    s.lv += 1;
    return s;
  },
};

function startEvent(room) {
  const R = G.run;
  // 分かれ道：次の層をどちらにするか選ぶ特別な囁き
  if (room && room.branch && !routeOf(actOf(R.floor) + 1)) {
    R.event = { id: 'branch', depth: actOf(R.floor) + 1, result: null };
    R.phase = 'event';
    return;
  }
  let pool = EVENTS.filter(e => !R.seenEvents.includes(e.id));
  if (!pool.length) pool = EVENTS;
  const ev = rpick(R.rng, pool);
  R.seenEvents.push(ev.id);
  R.event = { id: ev.id, result: null };
  R.phase = 'event';
}

/** 分かれ道の選択肢：次の深さの道ぶん＋「霧に任せる」 */
function branchOptions(depth) {
  return [...ROUTES[depth - 1].map(id => ({ route: id })), { route: null }];
}

function eventChoose(i) {
  const R = G.run;
  if (R.event.id === 'branch') {
    if (R.event.result) return;
    const opt = branchOptions(R.event.depth)[i];
    if (!opt) return;
    if (opt.route) {
      R.route[R.event.depth - 1] = opt.route;
      (R.routeHow = R.routeHow || [])[R.event.depth - 1] = 'chose';
      const a = ACTS[opt.route];
      R.event.result = `あなたは「${a.name}」へ続く道を選んだ。その奥で、${BOSSES[a.boss].name}が待っている。`;
    } else {
      R.gold += BALANCE.branchSkipGold;
      R.event.result = `道標の根元に、誰かが残した油が埋まっていた。油+${BALANCE.branchSkipGold}。道は霧に任せることにした。`;
    }
    saveRun();
    return;
  }
  const ev = EVENTS.find(e => e.id === R.event.id);
  const opt = ev.options[i];
  if (!opt || R.event.result) return;
  if (opt.cond && !opt.cond(R)) return;
  R.event.result = opt.run(R, EVENT_API);
  saveRun();
}

// ============================================================
// ランの終了
// ============================================================
/**
 * 冒険を終える。
 *   win   : 塔の頂まで灯したか
 *   cause : 倒れた原因（'stage'＝盤面で灯火が尽きた / 'timeReset'＝刻限 / 'retreat'＝退く途中 / 'abandon'＝自分でやめた）
 */
function endRun(win, cause = 'stage') {
  const R = G.run;
  const M = G.meta;
  // どこで倒れたかを、顛末の文のために覚えておく
  if (!win) {
    const sd = R.stageData;
    R.fall = {
      floor: Math.max(1, R.floor), cause,
      kind: sd ? sd.kind : null, name: sd ? sd.name : null, boss: sd ? sd.boss : null,
      wave: G.stage ? G.stage.wave + 1 : null, waves: G.stage ? G.stage.waves : null,
    };
  }
  const cleared = win ? TOTAL_FLOORS : R.floor - 1;
  let shards = cleared + R.stats.bosses * 4 + R.stats.elites * 2 + (win ? 15 : 0);
  shards = Math.round(shards * (1 + R.asc * 0.25)) + (R.bonusShards || 0);

  M.shards += shards;
  M.totalShards += shards;
  M.bestFloor = Math.max(M.bestFloor, cleared);
  M.bestChain = Math.max(M.bestChain, R.stats.bestChain);
  if (win) {
    M.wins += 1;
    if (R.asc >= M.maxAsc && M.maxAsc < ASCENSIONS.length - 1) M.maxAsc = R.asc + 1;
  }
  if (R.daily && M.daily.date === todayStr()) M.daily.best = Math.max(M.daily.best, cleared);

  G.lastRun = { win, shards, cleared, run: R };
  G.lastRun.tale = composeTale(G.lastRun);
  R.phase = 'over';
  G.stage = null;
  saveMeta();
  clearRun();
}

// ============================================================
// 冒険の顛末：その回の記録（辿った層・鎮めた番人・倒れた場所）から、
// 結末の画面で1行ずつ浮かべる物語の文を組み立てる
// ============================================================
const KANJI_NUM = ['一', '二', '三', '四', '五'];

function composeTale(L) {
  const R = L.run;
  const lines = [];
  const beaten = (R.stats && R.stats.beaten) || [];
  const fled = (R.stats && R.stats.fled) || [];
  const how = R.routeHow || [];
  const ch = CHARS[R.charId];
  const lastAct = L.win ? BALANCE.acts : actOf(R.fall ? R.fall.floor : Math.max(1, R.floor));

  lines.push(`${R.asc > 0 ? `夜深${R.asc}の、ひときわ深い闇の夜。` : ''}${ch.name}を宿した蒼いランタンを携え、あなたは塔へ挑んだ。`);

  for (let act = 1; act <= lastAct; act++) {
    const info = actInfo(act, R);
    const boss = BOSSES[info.boss];
    // 層に入ったいきさつ（分かれ道で選んだか、霧が決めたか）
    if (act === 1) lines.push(`第一層「${info.name}」。灰の降る回廊を、ひとつずつ灯して進んだ。`);
    else if (how[act - 1] === 'chose') lines.push(`分かれ道で、あなたは「${info.name}」へ続く道を選んだ。`);
    else lines.push(`霧に導かれるまま、あなたは「${info.name}」へ踏み入った。`);

    const inThisAct = !L.win && act === lastAct;
    if (inThisAct) break; // 倒れた層は、あとでまとめて語る
    if (beaten.includes(info.boss)) lines.push(`${boss.name}の「${boss.rule}」を越えて──${boss.fall}`);
    else if (fled.includes(info.boss)) lines.push(`${boss.name}とは刃を交えきれず、楔を残したまま、その横を抜けた。`);
  }

  if (L.win) {
    lines.push(...LORE.victory);
    return lines;
  }

  // ---- 倒れたところ ----
  const F = R.fall || { floor: Math.max(1, R.floor), cause: 'stage' };
  const info = actInfo(actOf(F.floor), R);
  const where = `「${info.name}」の${localOf(F.floor)}階`;
  if (F.cause === 'abandon') {
    lines.push(`${where}で、あなたは自らランタンの灯を伏せた。`);
  } else if (F.cause === 'retreat') {
    lines.push(`${where}。退こうとしたその背に闇が追いすがり、灯火は尽きた。`);
  } else if (F.kind === 'boss' && F.boss) {
    const boss = BOSSES[F.boss];
    lines.push(`${where}。${boss.name}の「${boss.rule}」の前に、${F.waves > 1 ? `第${KANJI_NUM[F.wave - 1] || F.wave}幕で、` : ''}灯火は尽きた。`);
    lines.push(boss.triumph);
  } else if (F.kind === 'elite') {
    lines.push(`${where}。強き闇「${F.name}」の盤面を灯しきれず、灯火は尽きた。`);
  } else if (F.kind) {
    lines.push(`${where}。闇の盤面を灯しきれず、灯火は尽きた。`);
  } else {
    lines.push(`${where}で、灯火は尽きた。`);
  }
  if (F.cause !== 'abandon') lines.push(...LORE.defeat);
  else lines.push(LORE.defeat[1], LORE.defeat[2]);
  return lines;
}

function buyUnlock(id) {
  const u = UNLOCKS.find(x => x.id === id);
  const M = G.meta;
  if (!u || isUnlocked(id)) return '解放済み';
  if (u.req && !isUnlocked(u.req)) return '前の段階を先に解放してください';
  if (M.shards < u.cost) return '陽の欠片が足りない';
  M.shards -= u.cost;
  M.unlocked.push(id);
  saveMeta();
  return null;
}

function isCharUnlocked(charId) {
  return charId === 'apprentice' || isUnlocked('char_' + charId);
}
