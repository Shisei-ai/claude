// ============================================================
// stage.js — パズル（ステージ）中のルール
// ------------------------------------------------------------
// 目的：盤面の「闇」をすべて灯すこと。
// プレイヤーの行動は3種類だけです。
//   1. マスをタップ（手数を1使う）
//   2. スキルを使う（燐◆を使う。手数は使わない。燐は冒険全体で持ち越す貴重品）
//   3. アイテムを使う（何も消費しない。使い切り）
// どの行動も doAction() を通ります。doAction は
//   ・巻き戻し用に状態を保存
//   ・連灯（連続で闇を減らした回数）の計算
//   ・パッシブスキルの発動
//   ・クリア判定
// をまとめて面倒見てくれる「共通の入口」です。
// ============================================================

let ACT = null; // 今まさに処理中の行動の記録（何マス灯ったか など）

/**
 * 術がかけた「次のタップへの効果」の残り回数。
 *   diagonal 斜光（×字） / lance 光槍（行と列） / halo 光環（3×3） / sweep 横薙ぎ（横3マス）
 *   mirror 影写し / stopwatch 手数を消費しない / charge 帯電（連灯が途切れない）
 *   stasis 停滞（闇の手・番人の理が止まる）
 */
function freshMods() {
  return { diagonal: 0, lance: 0, halo: 0, sweep: 0, mirror: 0, stopwatch: 0, charge: 0, stasis: 0 };
}
/** 古いセーブ（効果の種類が少なかった頃）でも動くように、欠けている効果を0で埋める */
function modsOf(S) {
  const m = S.mods || (S.mods = freshMods());
  for (const k of Object.keys(freshMods())) if (typeof m[k] !== 'number') m[k] = 0;
  return m;
}
/** フラグの数をひとつ進めて返す（古いセーブでは undefined なので 0 から） */
function bump(S, k) { S.flags[k] = (S.flags[k] || 0) + 1; return S.flags[k]; }

/**
 * 今タップしたら、どの形で押されるか。
 * 形を変える術（斜光・光環・横薙ぎ）は重ねがけすると形が合わさる。光槍は行と列を足す。
 * shaped は「術で形を変えたタップか」（残光の判定に使う）
 */
function tapShapes(S) {
  const m = modsOf(S);
  const shapes = [];
  if (m.diagonal > 0) shapes.push('x');
  if (m.halo > 0) shapes.push('square');
  if (m.sweep > 0) shapes.push('hline');
  const shaped = shapes.length > 0 || m.lance > 0;
  if (!shapes.length) shapes.push(S.board.pattern);
  if (m.lance > 0) shapes.push('lance');
  return { shapes, shaped };
}

/**
 * 演出イベントを積む。ルールの処理（このファイル）は画面を知らなくてよいように、
 * 「何が起きたか」だけを G.stage.fx に記録し、描画側（ui.js / fx.js）が読んで演出にする。
 * テストなど画面がない環境ではたまる一方なので、古いものから捨てる。
 */
// 盤面の出来事のうち、専用の効果音があるもの（演出をオフにしていても音は鳴らす）
const EVENT_SFX = { energy: 'energy', erosion: 'erosion', pulse: 'pulse', core: 'core', timeReset: 'timeReset', devour: 'devour' };

function fxPush(e) {
  const S = G.stage;
  if (!S) return;
  if (EVENT_SFX[e.t]) sfx(EVENT_SFX[e.t]);
  if (!S.fx) S.fx = [];
  S.fx.push(e);
  if (S.fx.length > 30) S.fx.shift();
}

// ---------- 開始 ----------
function beginStage() {
  const R = G.run;
  const sd = R.stageData;
  G.stage = {
    kind: sd.kind, name: sd.name,
    wave: 0, waves: sd.waves.length,
    board: null, init: null, spec: null, par: 0,
    moves: 0, movesMax: 0,
    energy: 0, chain: 0, bestChain: 0, chainPaid: 0,
    waveTaps: 0, perfectWaves: 0, // 最短手数以内で灯しきった盤面の数
    mods: freshMods(),
    flags: { bloodstorm: false, timeSave: false, otTick: 0 },
    uses: {}, history: [], hints: [], fixes: [], hintArea: [],
    taps: 0, erosionCount: 0, staticCount: 0, ruleCount: 0, // ruleCount：番人の理（鼓動・闇の核）の手数カウント
    lastCells: [], clearing: null, dead: false, done: false,
    fx: [],
  };
  const S = G.stage;
  // 燐はステージごとに配られるのではなく、冒険全体の財布（G.run.energy）から持ち込む。
  // ここで使った分は戻ってこない ＝ 「どこで使うか」を考える必要がある。
  S.energy = Math.min(energyCap(), Math.max(0, R.energy ?? BALANCE.startEnergy));
  setupWave(0);
  // 安全網：燐が尽きて「術がないと解けない盤面」で詰むのを防ぐ。足りない分だけ戻る
  if (S.energy < BALANCE.minStageEnergy) gainEnergy(BALANCE.minStageEnergy - S.energy, '残り火：');
  runHooks('stageStart');
  S.energy = Math.min(energyCap(), S.energy);
  syncEnergy();
}

/** 盤面の途中経過を、保存できる形にする（演出用の一時データは捨て、巻き戻し履歴は直近だけ残す） */
function packStage() {
  const S = G.stage;
  if (!S || S.done || S.dead) return null;
  return { ...S, fx: [], lastCells: [], history: S.history.slice(-12) };
}

/** 保存しておいた盤面の途中経過から再開する。なければ、その部屋を最初から始める */
function resumeStage() {
  const R = G.run;
  const saved = R.stageSave;
  R.stageSave = null;
  if (saved && saved.board && R.stageData) {
    G.stage = { ...saved, fx: [], lastCells: saved.board.cells.map((c, i) => i) };
    syncEnergy();
    return true;
  }
  beginStage();
  return false;
}

/** ステージ中の燐を、冒険全体の財布に書き戻す */
function syncEnergy() {
  if (G.stage && G.run) G.run.energy = G.stage.energy;
}

function setupWave(w) {
  const S = G.stage;
  const wd = G.run.stageData.waves[w];
  S.wave = w;
  S.spec = wd.spec;
  S.par = wd.par;
  S.board = cloneBoard(wd.board);
  if (hasRelic('brokenMirror')) {
    // 最短解の2手を自動で押す（解ける状態は壊さない）
    const sol = solveBoard(S.board);
    if (sol.parityOk) sol.presses.slice(0, 2).forEach(p => pressCells(S.board, p).forEach(j => cellToggle(j)));
  }
  S.init = cloneBoard(S.board);
  S.moves = Math.max(1, wd.par + wd.spec.slack + (hasRelic('crown') ? 2 : 0) - (hasCurse('heavyHand') ? 2 : 0));
  S.movesMax = S.moves;
  S.waveTaps = 0;
  S.uses = {}; // 術の使用回数制限は「1盤面（1幕）ごと」に数え直す
  S.flags.stepUsed = 0; // 影踏み：1盤面ごと
  S.history = [];
  S.hints = [];
  S.fixes = [];
  S.hintArea = [];
  S.erosionCount = 0;
  S.ruleCount = 0;
  S.mods = freshMods();
  S.clearing = null;
  runHooks('waveStart');
  if (hasSet('light', 3)) showHints(1, true);
}

/** 装備中のパッシブスキルの hooks[name] を順に呼ぶ */
function runHooks(name, arg) {
  for (const s of equippedSkills()) {
    const def = SKILLS[s.id];
    if (def.kind === 'passive' && def.hooks && def.hooks[name]) def.hooks[name](API, s.lv, arg);
  }
}

// ---------- マスを変化させる基本操作（ACT に記録する） ----------
function record(i, becameDark) {
  if (!ACT) return;
  ACT.changed = true;
  ACT.cells.push(i);
  if (becameDark) { ACT.darkened++; ACT.darkCells.push(i); } else { ACT.lit++; ACT.litCells.push(i); }
}

/** 反転（凍結・封印されていれば何もしない） */
function cellToggle(i) {
  const c = G.stage.board.cells[i];
  if (c.wall || c.seal || c.frozen > 0) return false;
  c.dark = !c.dark;
  record(i, c.dark);
  return true;
}

/** 強制的に灯す（封印も解く。凍結していても灯せる）— 蒼いランタンの力 */
function cellLight(i) {
  const c = G.stage.board.cells[i];
  if (c.wall) return false;
  c.seal = false;
  if (!c.dark) return false;
  c.dark = false;
  record(i, false);
  return true;
}

/** 強制的に闇に戻す */
function cellDarken(i) {
  const c = G.stage.board.cells[i];
  if (c.wall || c.dark) return false;
  c.dark = true;
  record(i, true);
  return true;
}

function freezeCell(i, n, shatter) {
  const c = G.stage.board.cells[i];
  if (c.wall) return;
  const dur = n + equippedLv('permafrost') + (hasSet('ice', 2) ? 1 : 0);
  c.frozen = Math.max(c.frozen, dur);
  if (shatter) c.shatter = true;
  if (ACT) { ACT.cells.push(i); ACT.changed = ACT.changed || false; }
}

/** ランダムな闇マスを n 個 */
function randomDark(n) {
  const b = G.stage.board;
  const dark = b.cells.map((c, i) => i).filter(i => !b.cells[i].wall && b.cells[i].dark);
  return rshuffle(G.run.rng, dark).slice(0, n);
}

/** ランダムな灯っているマスを n 個（凍結中は除く） */
function randomLitCells(n, exclude = []) {
  const b = G.stage.board;
  const ex = new Set(exclude);
  const lit = b.cells.map((c, i) => i)
    .filter(i => !ex.has(i) && !b.cells[i].wall && !b.cells[i].dark && b.cells[i].frozen === 0);
  return rshuffle(G.run.rng, lit).slice(0, n);
}

/** 闇マス t からつながっている闇マスを最大 n 個（幅優先探索） */
function connectedDark(t, n) {
  const b = G.stage.board;
  if (!b.cells[t].dark) return [];
  const seen = new Set([t]);
  const queue = [t];
  const out = [];
  while (queue.length && out.length < n) {
    const i = queue.shift();
    out.push(i);
    const [x, y] = xyOf(b, i);
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const j = idxOf(b, x + dx, y + dy);
      if (j >= 0 && !seen.has(j) && !b.cells[j].wall && b.cells[j].dark) {
        seen.add(j);
        queue.push(j);
      }
    }
  }
  return out;
}

/** 灯ったマスのとなり（上下左右）にある闇を、ランダムに n 個灯す */
function spreadFire(from, n) {
  const b = G.stage.board;
  const cand = new Set();
  for (const i of from) {
    const [x, y] = xyOf(b, i);
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const j = idxOf(b, x + dx, y + dy);
      if (j >= 0 && !b.cells[j].wall && b.cells[j].dark) cand.add(j);
    }
  }
  rshuffle(G.run.rng, [...cand]).slice(0, n).forEach(i => cellLight(i));
}

// ---------- 資源 ----------
function gainEnergy(n, src) {
  const S = G.stage;
  const before = S.energy;
  S.energy = Math.min(energyCap(), S.energy + n);
  if (S.energy > before) {
    toast(`${src ? src + ' ' : ''}燐+${S.energy - before}`, 'energy');
    fxPush({ t: 'energy', n: S.energy - before });
  }
}

function addMoves(n, alsoMax) {
  const S = G.stage;
  S.moves += n;
  if (alsoMax) S.movesMax += n;
  else toast(`手数+${n}`, 'moves');
}

function chainEvery() {
  let n = BALANCE.chainEvery;
  const cap = equippedLv('capacitor');
  n -= cap === 3 ? 2 : cap ? 1 : 0;
  if (hasRelic('chainCrown')) n--;
  if (hasSet('thunder', 2)) n--;
  return Math.max(3, n);
}

function chainGain() {
  return BALANCE.chainEnergy;
}

/** 連灯で燐をもらえるのは1ステージに何回までか */
function chainLimit() {
  return BALANCE.chainLimit + (equippedLv('capacitor') >= 2 ? 1 : 0);
}

function addChain(k) {
  const S = G.stage;
  for (let j = 0; j < k; j++) {
    S.chain++;
    S.bestChain = Math.max(S.bestChain, S.chain);
    G.run.stats.bestChain = Math.max(G.run.stats.bestChain, S.chain);
    if (S.chain % chainEvery() === 0) {
      fxPush({ t: 'chain', n: S.chain });
      // 連灯の燐は1ステージに chainLimit() 回まで（無限に湧かないように）
      if (S.chainPaid < chainLimit()) {
        S.chainPaid++;
        gainEnergy(chainGain(), `${S.chain}連灯！`);
      }
      sfx('chain');
      if (hasCombo('thunderfire')) randomDark(1).forEach(i => cellLight(i));
    }
    const tc = equippedLv('thunderclap');
    if (tc && S.chain % [4, 3, 2][tc - 1] === 0) addMoves(1);
  }
}

/** ダメージ。死んだら true */
function runDamage(n, canNegate = true) {
  const R = G.run;
  for (let k = 0; k < n; k++) {
    if (canNegate && hasSet('shadow', 2) && rchance(R.rng, 0.5)) {
      toast('影の加護：灯火は揺らがなかった', 'good');
      continue;
    }
    R.hp -= 1;
  }
  if (n > 0) sfx('hurt');
  if (R.hp <= 0) {
    if (hasRelic('phoenix')) {
      R.relics = R.relics.filter(r => r !== 'phoenix');
      R.hp = Math.min(5, R.maxHp);
      toast('不死鳥の羽が燃え、灯火がふたたび燃え上がった！', 'good');
      return false;
    }
    R.hp = 0;
    return true;
  }
  return false;
}

function stageDamage(n) {
  if (runDamage(n)) G.stage.dead = true;
}

/**
 * 手数切れのタップ。ふつうは灯火が削られるが、遺物や術で軽くできる。
 * 上から順に試し、どれかが肩代わりしたら削られない
 */
function overtimeHit() {
  const S = G.stage;
  const R = G.run;
  // 砂時計の欠片：2タップに1回
  if (hasRelic('hourglass') && bump(S, 'otTick') % 2 === 1) return;
  // 冬籠り：凍ったマスがある間
  const hb = equippedLv('hibernate');
  if (hb && S.board.cells.some(c => c.frozen > 0)) {
    if (bump(S, 'hibTick') % (hb + 1) !== 0) return;
  }
  // 長夜：灯火が半分以下なら2タップに1回
  if (hasCombo('longnight') && R.hp <= R.maxHp / 2 && bump(S, 'nightTick') % 2 === 1) return;
  // 影踏み：燐で払う
  const sh = equippedLv('shadowstep');
  if (sh && S.energy > 0 && (S.flags.stepUsed || 0) < sh + 1) {
    S.energy--;
    bump(S, 'stepUsed');
    toast('影踏み：灯火の代わりに燐を払った', 'energy');
    return;
  }
  stageDamage(BALANCE.overtimeHp);
}

/** 宿した術の属性が何種類あるか（無属性は数えない）。七色の灯で使う */
function elementKinds() {
  return new Set(equippedSkills().map(s => SKILLS[s.id].el).filter(el => el !== 'none')).size;
}

/** 闇マス t から、dirs の向き（h=左右 / hv=上下左右）に闇が続くかぎりのマス（野火） */
function darkRun(t, dirs) {
  const b = G.stage.board;
  if (!b.cells[t] || !b.cells[t].dark) return [];
  const out = new Set([t]);
  const vecs = dirs === 'h' ? [[1, 0], [-1, 0]] : [[1, 0], [-1, 0], [0, 1], [0, -1]];
  for (const [dx, dy] of vecs) {
    let [x, y] = xyOf(b, t);
    // 輪廻の回廊（端がつながる盤面）でも、ひと回りしたら止まる
    for (let k = 0; k < b.w + b.h; k++) {
      x += dx; y += dy;
      const j = idxOf(b, x, y);
      if (j < 0 || out.has(j) || b.cells[j].wall || !b.cells[j].dark) break;
      out.add(j);
    }
  }
  return [...out];
}

/** 闇のかたまり（上下左右でつながった闇）の一覧（雷網） */
function darkIslands() {
  const b = G.stage.board;
  const seen = new Set();
  const out = [];
  b.cells.forEach((c, i) => {
    if (seen.has(i) || c.wall || !c.dark) return;
    const isl = connectedDark(i, Infinity);
    isl.forEach(j => seen.add(j));
    out.push(isl);
  });
  return out;
}

/** 時渡り：盤面と手数を、この盤面の始まりに戻す */
function timeWalk() {
  const S = G.stage;
  S.board = cloneBoard(S.init);
  S.moves = S.movesMax;
  S.mods = freshMods();
  S.chain = 0;
  S.erosionCount = 0;
  S.ruleCount = 0;
  S.history = [];
  S.hints = [];
  S.fixes = [];
  S.hintArea = [];
  if (hasCombo('rebirth')) S.waveTaps = 0; // 再誕：もう一度「無駄のない灯し」を狙える
  toast('時が、この盤面の始まりへ戻った', 'moves');
}

/**
 * ヒントを出す。
 *   n      : 正確に示す手の数
 *   vague  : true なら正確なマスではなく「この3×3のどこか」という範囲だけを示す
 */
function showHints(n, silent, vague = false) {
  const S = G.stage;
  const b = S.board;
  const sol = solveBoard(b);
  S.fixes = [];
  S.hintArea = [];
  if (!sol.parityOk) {
    // 解けない形：どのマスを1つ反転させれば「解ける形」に戻るかを探す
    S.hints = [];
    b.cells.forEach((c, i) => {
      if (c.wall || c.seal) return;
      c.dark = !c.dark;
      if (solveBoard(b).parityOk) S.fixes.push(i);
      c.dark = !c.dark;
    });
    if (!silent) {
      toast(S.fixes.length
        ? 'このままでは灯しきれない形。点線のマスを1つだけ反転すれば解ける形に戻る'
        : 'このままでは灯しきれない形。スキルで闇を減らそう', 'warn');
    }
    return;
  }
  if (vague) {
    // 答えのマスを中心にすると丸わかりなので、3×3の枠を答えからランダムにずらす
    S.hints = [];
    const p = sol.presses[0];
    if (p != null) {
      const [x, y] = xyOf(b, p);
      const cx = Math.max(1, Math.min(b.w - 2, x + rint(G.run.rng, -1, 1)));
      const cy = Math.max(1, Math.min(b.h - 2, y + rint(G.run.rng, -1, 1)));
      S.hintArea = areaCells(b, cy * b.w + cx, 'square');
    }
  } else {
    S.hints = sol.presses.slice(0, n);
  }
  if (sol.reason === 'seal' && !silent) toast('封じられた闇を解かないと灯しきれない', 'warn');
  if (!silent && !S.hints.length && !S.hintArea.length && sol.reason !== 'seal') toast('タップ不要：スキルで仕上げよう', 'warn');
}

// ---------- 巻き戻し用のスナップショット ----------
function makeSnap() {
  const S = G.stage;
  return {
    board: cloneBoard(S.board),
    moves: S.moves, movesMax: S.movesMax,
    mods: { ...S.mods }, chain: S.chain,
    erosionCount: S.erosionCount, staticCount: S.staticCount, waveTaps: S.waveTaps, ruleCount: S.ruleCount,
  };
}

function rewindOnce() {
  const S = G.stage;
  const snap = S.history.pop();
  if (!snap) return;
  S.board = snap.board;
  S.moves = snap.moves;
  S.movesMax = snap.movesMax;
  S.mods = snap.mods;
  S.chain = snap.chain;
  S.erosionCount = snap.erosionCount;
  S.staticCount = snap.staticCount;
  S.waveTaps = snap.waveTaps;
  S.ruleCount = snap.ruleCount;
  S.hints = [];
  S.fixes = [];
  S.hintArea = [];
  if (ACT) ACT.skipChain = true;
  if (hasCombo('timebolt') && snap.action && snap.action.skillId === 'bolt') {
    gainEnergy(snap.action.cost, '時の雷');
  }
}

// ============================================================
// スキル側から使える道具箱（data.js の use(S, lv, t) の S）
// ============================================================
const API = {
  cell: i => G.stage.board.cells[i],
  area: (i, shape) => areaCells(G.stage.board, i, shape),
  allCells: () => G.stage.board.cells.map((c, i) => i).filter(i => !G.stage.board.cells[i].wall),
  mirror: i => mirrorIndex(G.stage.board, i),
  light: i => cellLight(i),
  unseal: i => { G.stage.board.cells[i].seal = false; },
  energy: () => G.stage.energy,
  mirrorBoard: () => !!G.stage.board.mirrorTap,
  darken: i => cellDarken(i),
  toggle: i => cellToggle(i),
  freeze: (i, n, shatter) => freezeCell(i, n, shatter),
  randomDark: n => randomDark(n),
  randomLit: (n, exclude) => randomLitCells(n, exclude),
  connectedDark: (t, n) => connectedDark(t, n),
  gainEnergy: (n, src) => gainEnergy(n, src),
  addMoves: (n, alsoMax) => addMoves(n, alsoMax),
  addMod: (k, n) => { modsOf(G.stage)[k] += n; },
  darkRun: (t, dirs) => darkRun(t, dirs),
  darkIslands: () => darkIslands(),
  pickFrom: (list, n) => rshuffle(G.run.rng, list.slice()).slice(0, n),
  /** マス t を「タップしたのと同じ形」（盤面の法則どおり）のマス一覧 */
  pressShape: t => patternCells(G.stage.board, t, [G.stage.board.pattern]),
  timeWalk: () => timeWalk(),
  spread: (from, n) => spreadFire(from, n),
  maxHp: () => G.run.maxHp,
  addChain: n => addChain(n),
  showHints: (n, vague) => showHints(n, false, vague),
  rewind: () => rewindOnce(),
  historyLength: () => G.stage.history.length,
  damage: n => stageDamage(n),
  heal: (n, src) => { healRun(n); toast(`${src ? src + ' ' : ''}灯火+${n}`, 'good'); },
  hp: () => G.run.hp,
  moves: () => G.stage.moves,
  hasCombo: id => hasCombo(id),
  hasSet: (el, n) => hasSet(el, n),
  toast: t => toast(t),
  get flags() { return G.stage.flags; },
  get mods() { return G.stage.mods; },
};

// ============================================================
// 行動の共通入口
// ============================================================
function doAction(kind, info, fn) {
  const S = G.stage;
  if (!S || S.done || S.clearing) return false;
  const snap = info.noHistory ? null : makeSnap();
  const darkBefore = darkCount(S.board);
  ACT = { kind, lit: 0, darkened: 0, changed: false, cells: [], litCells: [], darkCells: [], skipChain: false, stopped: false };

  if (fn() === false) { ACT = null; return false; }
  if (kind === 'tap') afterTap();
  // 鏡写しの理：術や道具でマスが変わったら、点対称の位置も同じ状態にそろえる
  if (S.board.mirrorTap) symmetrize(ACT.cells.slice());

  // 連灯：タップで闇の数が減ったら+1、減らなかったら0に戻る。
  // スキル・アイテムは連灯を伸ばさない（術で燐を稼いで、また術を使う…という循環を断つ）
  if (kind === 'tap' && !ACT.skipChain && ACT.changed) {
    if (darkCount(S.board) < darkBefore) addChain(1);
    // 帯電：闇が減らなくても途切れない（前線のコンボなら、それでも+1）
    else if (ACT.charged) { if (hasCombo('stormfront')) addChain(1); }
    else S.chain = 0;
  }
  if (ACT.changed) {
    S.fixes = [];
    S.hintArea = [];
    if (kind !== 'tap') S.hints = [];
  }
  if (snap) {
    snap.action = { kind, skillId: info.skillId, cost: info.cost };
    S.history.push(snap);
    if (S.history.length > 40) S.history.shift();
  }
  runHooks('afterAction', { lit: ACT.lit, kind });
  S.lastCells = ACT.cells;
  syncEnergy();
  // 演出用：どこを起点に、どのマスが灯り／闇に戻ったか
  fxPush({ t: 'act', kind, origin: info.origin ?? null, el: info.el || null, lit: ACT.litCells, dark: ACT.darkCells });
  ACT = null;

  if (S.dead) {
    S.done = true;
    endRun(false, 'stage');
    return true;
  }
  checkClear();
  return true;
}

function afterTap() {
  const S = G.stage;
  const b = S.board;
  S.taps++;
  S.waveTaps++;
  G.run.stats.taps++;

  // 停滞：このタップでは闇の手・番人の理が起きない（残り回数はこのタップの最後に減らす）
  const still = modsOf(S).stasis > 0;
  // 凍結の残り時間を1減らす。氷葬のマスは解けると同時に砕けて灯る（凍てる刻：停滞中は減らない）
  const keepIce = still && hasCombo('frozentime');
  b.cells.forEach((c, i) => {
    if (c.frozen > 0 && !keepIce) {
      c.frozen--;
      if (c.frozen === 0 && c.shatter) { c.shatter = false; cellLight(i); }
    }
  });

  // 静電気（パッシブ）
  const st = equippedLv('staticField');
  if (st) {
    S.staticCount += (hasCombo('eternity') && ACT.stopped) || (hasCombo('livewire') && ACT.charged) ? 2 : 1;
    const every = [5, 4, 3][st - 1];
    while (S.staticCount >= every) {
      S.staticCount -= every;
      const t = randomDark(1);
      t.forEach(i => cellLight(i));
      if (t.length) toast('静電気が闇を照らした', 'energy');
    }
  }

  // 侵蝕：このタップで灯しきっていなければ、闇の手がどこかのマスを押す。
  // 1マスだけ闇に戻すと「解けない形」になりうるので、必ず「押す」ことで解ける状態を保つ。
  if (S.spec.erosion && !still && !isCleared(b, hasSet('ice', 3))) {
    S.erosionCount++;
    if (S.erosionCount % S.spec.erosion === 0) {
      const p = erosionPress();
      if (p >= 0) {
        pressCells(b, p).forEach(j => cellToggle(j));
        fxPush({ t: 'erosion', at: p });
        toast('闇の手が、どこかのマスを押した……', 'warn');
      }
    }
  }

  // 番人の理（鼓動・闇の核）
  if (!still) bossRuleTick();
  else S.mods.stasis--;
}

/**
 * 番人の理（鼓動・闇の核）。タップのたびに数え、決まった手数で発動する。
 * 灯しきったタップでは発動しない（クリアを邪魔しない）
 */
function bossRuleTick() {
  const S = G.stage;
  const b = S.board;
  const every = S.spec.heartEvery || S.spec.coreEvery;
  if (!every || isCleared(b, hasSet('ice', 3))) return;
  S.ruleCount++;
  if (S.ruleCount % every !== 0) return;

  // 鼓動：心臓のマスが脈打つ＝そのマスが押される（押すだけなので、必ず解ける形のまま）
  if (S.spec.heartEvery) {
    const h = b.cells.findIndex(c => c.heart);
    if (h >= 0) {
      pressCells(b, h).forEach(j => cellToggle(j));
      fxPush({ t: 'pulse', at: h });
      toast('番人の心臓が脈打った', 'warn');
    }
  }
  // 闇の核：闇のままの核のうち1つが、となりのマスを「押す」。
  // 押すだけなので必ず解ける形のまま。押されたマスを押し直せば元に戻る（手数は1かかる）
  if (S.spec.coreEvery) {
    const choices = [];
    b.cells.forEach((c, i) => {
      if (!c.core || !c.dark) return;
      const [x, y] = xyOf(b, i);
      const near = [[1, 0], [-1, 0], [0, 1], [0, -1]].map(([dx, dy]) => idxOf(b, x + dx, y + dy))
        .filter(j => j >= 0 && !b.cells[j].wall && !b.cells[j].lock && !b.cells[j].core);
      // 灯っているマスを優先して狙う（闇を広げようとする）
      const lit = near.filter(j => !b.cells[j].dark);
      if (near.length) choices.push([i, lit.length ? lit : near]);
    });
    if (choices.length) {
      const [i, near] = rpick(G.run.rng, choices);
      const j = rpick(G.run.rng, near);
      pressCells(b, j).forEach(k => cellToggle(k));
      S.ruleMark = j;
      fxPush({ t: 'core', at: i, to: j });
      toast('闇の核が脈動し、となりのマスを押した', 'warn');
    }
  }
}

/** 鏡写しの理：変化したマスの状態を、点対称の位置にも写す */
function symmetrize(cells) {
  const b = G.stage.board;
  const done = new Set();
  for (const i of cells) {
    if (done.has(i)) continue;
    const m = mirrorIndex(b, i);
    done.add(i); done.add(m);
    if (m === i || b.cells[m].wall) continue;
    const src = b.cells[i];
    const dst = b.cells[m];
    const wasDark = dst.dark;
    dst.seal = src.seal;
    dst.frozen = src.frozen;
    dst.shatter = src.shatter;
    dst.dark = src.dark;
    if (wasDark !== dst.dark) record(m, dst.dark);
  }
}

/** 刻限の理：手数を使い切っても灯しきれなかったら、盤面が最初に戻る */
function timeLimitCheck() {
  const S = G.stage;
  if (!S || !S.spec.timeLimit || S.clearing || S.done) return;
  if (S.moves > 0 || S.mods.stopwatch > 0) return;
  S.board = cloneBoard(S.init);
  S.moves = S.movesMax;
  S.history = [];
  S.hints = [];
  S.fixes = [];
  S.hintArea = [];
  S.chain = 0;
  S.ruleCount = 0;
  S.erosionCount = 0;
  S.mods = freshMods();
  S.lastCells = S.board.cells.map((c, i) => i);
  fxPush({ t: 'timeReset' });
  toast('刻喰らいが時を喰らった。盤面が最初に戻る（灯火-2）', 'warn');
  if (runDamage(2)) { S.done = true; endRun(false, 'timeReset'); }
}

/** 侵蝕が押すマス：押すと闇が増えるマスの中からランダムに選ぶ */
function erosionPress() {
  const b = G.stage.board;
  const cands = b.cells.map((c, i) => i).filter(i => !b.cells[i].wall && !b.cells[i].lock);
  const gain = cands.filter(i => {
    let d = 0;
    for (const j of pressCells(b, i)) {
      const c = b.cells[j];
      if (c.seal || c.frozen > 0) continue;
      d += c.dark ? -1 : 1;
    }
    return d > 0;
  });
  const pool = gain.length ? gain : cands;
  return pool.length ? rpick(G.run.rng, pool) : -1;
}

function checkClear() {
  const S = G.stage;
  if (!isCleared(S.board, hasSet('ice', 3))) return;
  // 最短手数（par）以内のタップで灯しきったら「無駄のない灯し」：その場で燐を得る。
  // 腕前がそのまま次の盤面（番人戦なら次の幕）で使える燐になる
  if (S.waveTaps <= S.par) {
    S.perfectWaves++;
    gainEnergy(BALANCE.perfectEnergy, '無駄のない灯し！');
    syncEnergy();
    const st = equippedLv('stillness');
    if (st && (S.flags.stillUsed || 0) < st) { bump(S, 'stillUsed'); healRun(1); toast('静謐：灯火+1', 'good'); }
  }
  S.clearing = S.wave + 1 < S.waves ? 'wave' : 'stage';
  const bossDown = S.clearing === 'stage' && S.kind === 'boss'; // 番人の最後の幕を灯した
  fxPush({ t: 'clear', mode: S.clearing, boss: bossDown });
  sfx(bossDown ? 'bossBreak' : S.clearing === 'wave' ? 'wave' : 'clear');
}

/** クリア演出の後に呼ばれる */
function continueAfterClear() {
  const S = G.stage;
  if (!S || !S.clearing) return;
  if (S.clearing === 'wave') {
    setupWave(S.wave + 1);
    toast(`第${S.wave + 1}幕 / ${S.waves}`, 'big');
    return;
  }
  S.done = true;
  runHooks('clear');
  syncEnergy();
  onStageCleared(S.moves);
}

// ============================================================
// プレイヤーの操作
// ============================================================
/**
 * タップの予告：マス i をタップしたら反転するマスの一覧（術の変形・鏡写しも反映）。
 * 盤面は変えない。画面側が「指を置いている間」に光らせるのに使う
 */
function tapPreview(i) {
  const S = G.stage;
  if (!S || !S.board) return [];
  const b = S.board;
  const c = b.cells[i];
  if (!c || c.wall || c.lock) return [];
  const { shapes } = tapShapes(S);
  const out = new Set(patternCells(b, i, shapes));
  if (S.mods.mirror > 0 || b.mirrorTap) {
    const m = mirrorIndex(b, i);
    if (m !== i && !b.cells[m].wall) patternCells(b, m, shapes).forEach(j => out.add(j));
  }
  // 封じられた闇・凍ったマスは反転しないので、予告にも出さない
  return [...out].filter(j => !b.cells[j].wall && !b.cells[j].seal && !(b.cells[j].frozen > 0));
}

function tapCell(i) {
  const S = G.stage;
  S.ruleMark = null; // 闇の核が押したマスの目印は、次のタップで消す
  const c = S.board.cells[i];
  if (c.wall) return false;
  if (c.lock) { toast('錠のかかったマスはタップできない', 'warn'); return false; }
  const darkB = darkCount(S.board);

  const ok = doAction('tap', { origin: i }, () => {
    let overtime = false;
    let spentMove = false;
    const mods = modsOf(S);
    ACT.charged = mods.charge > 0;
    if (mods.stopwatch > 0) {
      S.mods.stopwatch--;
      ACT.stopped = true;
    } else if (S.moves > 0) {
      S.moves--;
      spentMove = true;
      if (S.moves === 0 && hasSet('time', 3) && !S.flags.timeSave) {
        S.flags.timeSave = true;
        S.moves += 3;
        toast('時の加護：手数+3', 'moves');
      }
    } else {
      overtime = true;
    }

    const darkBefore = darkCount(S.board);
    const { shapes, shaped } = tapShapes(S);
    const usedHalo = mods.halo > 0;
    const usedLance = mods.lance > 0;
    patternCells(S.board, i, shapes).forEach(j => cellToggle(j));
    // 影写し（術）か、鏡写しの理：点対称の位置でも同じ形で押す
    if (S.mods.mirror > 0 || S.board.mirrorTap) {
      const m = mirrorIndex(S.board, i);
      if (m !== i && !S.board.cells[m].wall) patternCells(S.board, m, shapes).forEach(j => cellToggle(j));
    }
    for (const k of ['diagonal', 'lance', 'halo', 'sweep', 'mirror', 'charge']) if (mods[k] > 0) mods[k]--;

    // 極光（光環＋霜の守り）：光環のタップで灯ったマスは、次の1手のあいだ凍る
    // （凍結はこのタップの終わりにも1減るので、2を入れておく）
    if (usedHalo && hasCombo('aurora')) ACT.litCells.slice().forEach(j => freezeCell(j, 2, false));

    // 残光：形を変えたタップで闇を大きく減らせたら、手数を返す
    const ag = equippedLv('afterglow');
    if (ag && shaped && spentMove) {
      const need = usedLance && hasCombo('sunspear') ? 1 : [4, 3, 2][ag - 1];
      if (darkBefore - darkCount(S.board) >= need) { S.moves++; toast('残光：手数を消費しなかった', 'moves'); }
    }

    // 貪光の理：闇を増やすタップは、手数がさらに1減る（手数がなければ灯火が削れる）。停滞中は起きない
    if (S.spec.devour && !(mods.stasis > 0) && darkCount(S.board) > darkBefore) {
      if (S.moves > 0) S.moves--; else stageDamage(1);
      fxPush({ t: 'devour', at: i });
      toast('黒い太陽が光を喰らった（手数-1）', 'warn');
    }

    if (overtime) overtimeHit();
    // ヒントどおりに押したらそのヒントを消す。違うところを押したらヒントは古くなるので全部消す
    if (S.hints.includes(i)) S.hints = S.hints.filter(h => h !== i);
    else S.hints = [];
  });
  // タップ音：灯しきりに近いほど高く、闇を増やしてしまったら低くこもった音
  if (ok) sfx('tap', { dark: darkCount(S.board), total: S.board.cells.filter(x => !x.wall).length, worse: darkCount(S.board) > darkB });
  if (ok) timeLimitCheck();
  return ok;
}

function skillCost(inst) {
  const def = SKILLS[inst.id];
  const base = def.cost[inst.lv - 1];
  let c = base;
  if (def.el === 'fire' && hasSet('fire', 2)) c--;
  if (inst.id === 'pinpoint' && hasCombo('mirrorlight') && G.stage && G.stage.mods.mirror > 0) c--;
  if (inst.id === 'invert' && hasCombo('whitenight')) c--;
  if (def.el === 'fire' && hasCombo('blazeclock') && G.stage && modsOf(G.stage).stopwatch > 0) c--;
  const pr = equippedLv('prism');
  if (pr && elementKinds() >= (pr === 1 ? 4 : 3)) c--;
  const ls = equippedLv('lastStand');
  if (ls && G.run.hp <= G.run.maxHp * [0.5, 0.6, 0.7][ls - 1]) c--;
  if (hasRelic('cursedRing')) c--;
  const floor = Math.min(base, def.minCost ?? 1);
  return Math.max(floor, c);
}

/** 今そのスキルを使えないなら理由を返す。使えるなら null */
function skillBlockReason(inst) {
  const S = G.stage;
  const def = SKILLS[inst.id];
  if (def.kind !== 'active') return '常時発動のスキル';
  const limit = def.limit ? def.limit[inst.lv - 1] : 0;
  if (limit && (S.uses[inst.uid] || 0) >= limit) return 'この盤面ではもう使えない';
  if (skillCost(inst) > S.energy) return '燐が足りない';
  if (def.canUse) return def.canUse(API, inst.lv);
  return null;
}

function useSkill(uid, target) {
  const S = G.stage;
  const inst = G.run.skills.find(s => s.uid === uid);
  if (!inst) return false;
  const def = SKILLS[inst.id];
  const reason = skillBlockReason(inst);
  if (reason) { toast(reason, 'warn'); return false; }
  if (def.target === 'cell') {
    const c = S.board.cells[target];
    if (!c || c.wall) return false;
    if ((inst.id === 'chainBolt' || def.needsDark) && !c.dark) { toast('闇のマスを選んでください', 'warn'); return false; }
  }
  const cost = skillCost(inst);
  const ok = doAction('skill', { skillId: inst.id, cost, noHistory: def.noHistory, origin: target, el: def.el }, () => {
    S.energy -= cost;
    S.uses[uid] = (S.uses[uid] || 0) + 1;
    G.run.stats.skills++;
    def.use(API, inst.lv, target);
    // 延焼（パッシブ）：炎の術で灯したマスのとなりの闇に燃え移る
    const kd = equippedLv('kindling');
    if (def.el === 'fire' && kd && ACT.litCells.length) spreadFire(ACT.litCells.slice(), kd * (inst.id === 'wildfire' && hasCombo('wildland') ? 2 : 1));
    // 陽炎：炎の術のあと、手数を消費しないタップ
    const hh = equippedLv('heatHaze');
    if (def.el === 'fire' && hh) S.mods.stopwatch += hh;
    if (def.el === 'fire' && hasSet('fire', 3)) randomDark(1).forEach(i => cellLight(i));
    if (def.el === 'thunder' && hasSet('thunder', 3) && ACT.lit > 0) addChain(1);
  });
  if (ok) sfx('skill', def.el);
  return ok;
}

function useItem(index, target) {
  const S = G.stage;
  const id = G.run.items[index];
  const def = ITEMS[id];
  if (!def) return false;
  if (def.target === 'cell') {
    const c = S.board.cells[target];
    if (!c || c.wall) return false;
  }
  const ok = doAction('item', { itemId: id, origin: target, el: 'item' }, () => {
    G.run.items.splice(index, 1);
    def.use(API, target);
  });
  if (ok) sfx('skill', 'none');
  return ok;
}

/** 盤面を最初の状態に戻す（手数は戻らない） */
function resetBoard() {
  const S = G.stage;
  if (!S || S.clearing) return;
  S.board = cloneBoard(S.init);
  S.hints = [];
  S.fixes = [];
  S.hintArea = [];
  S.history = [];
  S.chain = 0;
  S.erosionCount = 0;
  S.ruleCount = 0;
  S.mods = freshMods();
  S.lastCells = S.board.cells.map((c, i) => i);
}

/** 今のステージが塔の頂の番人か */
function isFinalBoss() {
  return !!G.stage && G.stage.kind === 'boss' && G.run.floor >= TOTAL_FLOORS;
}

/** 撤退：灯火を削って報酬なしで次の階へ */
function retreatStage() {
  const S = G.stage;
  // 最後の楔の番人からは退けない（退くと塔の外＝「踏破」扱いになってしまうため）
  if (isFinalBoss()) { toast('最後の番人からは、もう退けない', 'warn'); return; }
  const cost = S.kind === 'boss' ? BALANCE.retreatHpBoss : BALANCE.retreatHp;
  S.done = true;
  syncEnergy();
  if (S.kind === 'boss') (G.run.stats.fled = G.run.stats.fled || []).push(G.run.stageData.boss);
  if (runDamage(cost, false)) { endRun(false, 'retreat'); return; }
  G.stage = null;
  finishRoom();
}
