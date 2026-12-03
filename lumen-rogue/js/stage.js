// ============================================================
// stage.js — パズル（ステージ）中のルール
// ------------------------------------------------------------
// プレイヤーの行動は3種類だけです。
//   1. マスをタップ（手数を1使う）
//   2. スキルを使う（エナジー◆を使う。手数は使わない）
//   3. アイテムを使う（何も消費しない。使い切り）
// どの行動も doAction() を通ります。doAction は
//   ・巻き戻し用に状態を保存
//   ・チェイン（連続で光を減らした回数）の計算
//   ・パッシブスキルの発動
//   ・クリア判定
// をまとめて面倒見てくれる「共通の入口」です。
// ============================================================

let ACT = null; // 今まさに処理中の行動の記録（何マス消えたか など）

// ---------- 開始 ----------
function beginStage() {
  const R = G.run;
  const sd = R.stageData;
  G.stage = {
    kind: sd.kind, name: sd.name,
    wave: 0, waves: sd.waves.length,
    board: null, init: null, spec: null, par: 0,
    moves: 0, movesMax: 0,
    energy: 0, chain: 0, bestChain: 0,
    mods: { diagonal: 0, lance: 0, mirror: 0, stopwatch: 0 },
    flags: { bloodstorm: false, timeSave: false, otTick: 0 },
    uses: {}, history: [], hints: [], fixes: [],
    taps: 0, erosionCount: 0, staticCount: 0,
    lastCells: [], clearing: null, dead: false, done: false,
  };
  const S = G.stage;
  S.energy = BALANCE.startEnergy
    + (isUnlocked('up_energy') ? 1 : 0)
    + (hasRelic('battery') ? 1 : 0)
    - (hasCurse('drain') ? 1 : 0)
    + (hasSet('thunder', 2) ? 1 : 0);
  S.energy = Math.max(0, S.energy);
  setupWave(0);
  runHooks('stageStart');
  S.energy = Math.min(BALANCE.maxEnergy, S.energy);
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
    if (sol.parityOk) sol.presses.slice(0, 2).forEach(p => patternCells(S.board, p, [S.board.pattern]).forEach(j => cellToggle(j)));
  }
  S.init = cloneBoard(S.board);
  S.moves = Math.max(1, wd.par + wd.spec.slack + (hasRelic('crown') ? 2 : 0) - (hasCurse('heavyHand') ? 2 : 0));
  S.movesMax = S.moves;
  S.history = [];
  S.hints = [];
  S.fixes = [];
  S.erosionCount = 0;
  S.mods = { diagonal: 0, lance: 0, mirror: 0, stopwatch: 0 };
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
function record(i, turnedOn) {
  if (!ACT) return;
  ACT.changed = true;
  ACT.cells.push(i);
  if (turnedOn) ACT.on++; else ACT.off++;
}

/** 反転（凍結・封印されていれば何もしない） */
function cellToggle(i) {
  const c = G.stage.board.cells[i];
  if (c.wall || c.seal || c.frozen > 0) return false;
  c.on = !c.on;
  record(i, c.on);
  return true;
}

/** 強制的に消灯（封印も解く。凍結していても消せる） */
function cellOff(i) {
  const c = G.stage.board.cells[i];
  if (c.wall) return false;
  c.seal = false;
  if (!c.on) return false;
  c.on = false;
  record(i, false);
  return true;
}

/** 強制的に点灯 */
function cellOn(i) {
  const c = G.stage.board.cells[i];
  if (c.wall || c.on) return false;
  c.on = true;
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

function randomLit(n) {
  const b = G.stage.board;
  const lit = b.cells.map((c, i) => i).filter(i => !b.cells[i].wall && b.cells[i].on);
  return rshuffle(G.run.rng, lit).slice(0, n);
}

function randomOffCells(n, exclude = []) {
  const b = G.stage.board;
  const ex = new Set(exclude);
  const offs = b.cells.map((c, i) => i)
    .filter(i => !ex.has(i) && !b.cells[i].wall && !b.cells[i].on && b.cells[i].frozen === 0);
  return rshuffle(G.run.rng, offs).slice(0, n);
}

/** 点灯マス t からつながっている点灯マスを最大 n 個（幅優先探索） */
function connectedLit(t, n) {
  const b = G.stage.board;
  if (!b.cells[t].on) return [];
  const seen = new Set([t]);
  const queue = [t];
  const out = [];
  while (queue.length && out.length < n) {
    const i = queue.shift();
    out.push(i);
    const [x, y] = xyOf(b, i);
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const j = idxOf(b, x + dx, y + dy);
      if (j >= 0 && !seen.has(j) && !b.cells[j].wall && b.cells[j].on) {
        seen.add(j);
        queue.push(j);
      }
    }
  }
  return out;
}

// ---------- 資源 ----------
function gainEnergy(n, src) {
  const S = G.stage;
  const before = S.energy;
  S.energy = Math.min(BALANCE.maxEnergy, S.energy + n);
  if (S.energy > before) toast(`${src ? src + ' ' : ''}◆+${S.energy - before}`, 'energy');
}

function addMoves(n, alsoMax) {
  const S = G.stage;
  S.moves += n;
  if (alsoMax) S.movesMax += n;
  else toast(`手数+${n}`, 'moves');
}

function chainEvery() {
  let n = BALANCE.chainEvery;
  if (equippedLv('capacitor') >= 2) n--;
  if (hasRelic('chainCrown')) n--;
  return Math.max(2, n);
}

function chainGain() {
  const cap = equippedLv('capacitor');
  return BALANCE.chainEnergy + (cap === 3 ? 2 : cap ? 1 : 0);
}

function addChain(k) {
  const S = G.stage;
  for (let j = 0; j < k; j++) {
    S.chain++;
    S.bestChain = Math.max(S.bestChain, S.chain);
    G.run.stats.bestChain = Math.max(G.run.stats.bestChain, S.chain);
    if (S.chain % chainEvery() === 0) {
      gainEnergy(chainGain(), `${S.chain}チェイン！`);
      sfx('chain');
      if (hasCombo('thunderfire')) randomLit(1).forEach(i => cellOff(i));
    }
  }
}

/** ダメージ。死んだら true */
function runDamage(n, canNegate = true) {
  const R = G.run;
  for (let k = 0; k < n; k++) {
    if (canNegate && hasSet('shadow', 2) && rchance(R.rng, 0.5)) {
      toast('影の加護：ダメージ無効', 'good');
      continue;
    }
    R.hp -= 1;
  }
  if (n > 0) sfx('hurt');
  if (R.hp <= 0) {
    if (hasRelic('phoenix')) {
      R.relics = R.relics.filter(r => r !== 'phoenix');
      R.hp = Math.min(5, R.maxHp);
      toast('不死鳥の羽が燃え尽き、よみがえった！', 'good');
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

function showHints(n, silent) {
  const S = G.stage;
  const b = S.board;
  const sol = solveBoard(b);
  S.fixes = [];
  if (!sol.parityOk) {
    // 解けない形：どのマスを1つ反転させれば「解ける形」に戻るかを探す
    S.hints = [];
    b.cells.forEach((c, i) => {
      if (c.wall || c.seal) return;
      c.on = !c.on;
      if (solveBoard(b).parityOk) S.fixes.push(i);
      c.on = !c.on;
    });
    if (!silent) {
      toast(S.fixes.length
        ? '普通のタップでは解けない形。点線のマスを1つだけ反転/消灯すれば解ける形に戻る'
        : '普通のタップでは解けない形。スキルで光を減らそう', 'warn');
    }
    return;
  }
  S.hints = sol.presses.slice(0, n);
  if (sol.reason === 'seal' && !silent) toast('封印を解かないとクリアできない', 'warn');
  if (!silent && !S.hints.length && sol.reason !== 'seal') toast('タップ不要：スキルで仕上げよう', 'warn');
}

// ---------- 巻き戻し用のスナップショット ----------
function makeSnap() {
  const S = G.stage;
  return {
    board: cloneBoard(S.board),
    moves: S.moves, movesMax: S.movesMax,
    mods: { ...S.mods }, chain: S.chain,
    erosionCount: S.erosionCount, staticCount: S.staticCount,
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
  S.hints = [];
  S.fixes = [];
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
  off: i => cellOff(i),
  on: i => cellOn(i),
  toggle: i => cellToggle(i),
  freeze: (i, n, shatter) => freezeCell(i, n, shatter),
  randomLit: n => randomLit(n),
  randomOff: (n, exclude) => randomOffCells(n, exclude),
  connectedLit: (t, n) => connectedLit(t, n),
  gainEnergy: (n, src) => gainEnergy(n, src),
  addMoves: (n, alsoMax) => addMoves(n, alsoMax),
  addMod: (k, n) => { G.stage.mods[k] += n; },
  addChain: n => addChain(n),
  showHints: n => showHints(n),
  rewind: () => rewindOnce(),
  historyLength: () => G.stage.history.length,
  damage: n => stageDamage(n),
  heal: (n, src) => { healRun(n); toast(`${src ? src + ' ' : ''}HP+${n}`, 'good'); },
  hp: () => G.run.hp,
  moves: () => G.stage.moves,
  hasCombo: id => hasCombo(id),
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
  const litBefore = litCount(S.board);
  ACT = { kind, off: 0, on: 0, changed: false, cells: [], skipChain: false, stopped: false };

  if (fn() === false) { ACT = null; return false; }
  if (kind === 'tap') afterTap();

  // チェイン：光の数が減ったら+1、減らなかったら0に戻る
  if (!ACT.skipChain && ACT.changed) {
    if (litCount(S.board) < litBefore) addChain(1);
    else S.chain = 0;
  }
  if (ACT.changed) {
    S.fixes = [];
    if (kind !== 'tap') S.hints = [];
  }
  if (snap) {
    snap.action = { kind, skillId: info.skillId, cost: info.cost };
    S.history.push(snap);
    if (S.history.length > 40) S.history.shift();
  }
  runHooks('afterAction', { off: ACT.off, kind });
  S.lastCells = ACT.cells;
  ACT = null;

  if (S.dead) {
    S.done = true;
    endRun(false);
    return true;
  }
  checkClear();
  return true;
}

function afterTap() {
  const S = G.stage;
  const b = S.board;
  S.taps++;
  G.run.stats.taps++;

  // 凍結の残り時間を1減らす。氷葬のマスは解けると同時に砕けて消える
  b.cells.forEach((c, i) => {
    if (c.frozen > 0) {
      c.frozen--;
      if (c.frozen === 0 && c.shatter) { c.shatter = false; cellOff(i); }
    }
  });

  // 静電気（パッシブ）
  const st = equippedLv('staticField');
  if (st) {
    S.staticCount += hasCombo('eternity') && ACT.stopped ? 2 : 1;
    const every = [5, 4, 3][st - 1];
    while (S.staticCount >= every) {
      S.staticCount -= every;
      const t = randomLit(1);
      t.forEach(i => cellOff(i));
      if (t.length) toast('静電気', 'energy');
    }
  }

  // 侵蝕：このタップでクリアしていなければ、見えない手がどこかのマスを押す。
  // 1マスだけ点けると「解けない形」になりうるので、必ず「押す」ことで解ける状態を保つ。
  if (S.spec.erosion && !isCleared(b, hasSet('ice', 3))) {
    S.erosionCount++;
    if (S.erosionCount % S.spec.erosion === 0) {
      const p = erosionPress();
      if (p >= 0) {
        patternCells(b, p, [b.pattern]).forEach(j => cellToggle(j));
        toast('侵蝕……見えない手がマスを押した', 'warn');
      }
    }
  }
}

/** 侵蝕が押すマス：押すと灯りが増えるマスの中からランダムに選ぶ */
function erosionPress() {
  const b = G.stage.board;
  const cands = b.cells.map((c, i) => i).filter(i => !b.cells[i].wall && !b.cells[i].lock);
  const gain = cands.filter(i => {
    let d = 0;
    for (const j of patternCells(b, i, [b.pattern])) {
      const c = b.cells[j];
      if (c.seal || c.frozen > 0) continue;
      d += c.on ? -1 : 1;
    }
    return d > 0;
  });
  const pool = gain.length ? gain : cands;
  return pool.length ? rpick(G.run.rng, pool) : -1;
}

function checkClear() {
  const S = G.stage;
  if (!isCleared(S.board, hasSet('ice', 3))) return;
  S.clearing = S.wave + 1 < S.waves ? 'wave' : 'stage';
  sfx(S.clearing === 'wave' ? 'wave' : 'clear');
}

/** クリア演出の後に呼ばれる */
function continueAfterClear() {
  const S = G.stage;
  if (!S || !S.clearing) return;
  if (S.clearing === 'wave') {
    setupWave(S.wave + 1);
    toast(`WAVE ${S.wave + 1} / ${S.waves}`, 'big');
    return;
  }
  S.done = true;
  runHooks('clear');
  onStageCleared(S.moves);
}

// ============================================================
// プレイヤーの操作
// ============================================================
function tapCell(i) {
  const S = G.stage;
  const c = S.board.cells[i];
  if (c.wall) return false;
  if (c.lock) { toast('錠のかかったマスはタップできない', 'warn'); return false; }

  const ok = doAction('tap', {}, () => {
    let overtime = false;
    if (S.mods.stopwatch > 0) {
      S.mods.stopwatch--;
      ACT.stopped = true;
    } else if (S.moves > 0) {
      S.moves--;
      if (S.moves === 0 && hasSet('time', 3) && !S.flags.timeSave) {
        S.flags.timeSave = true;
        S.moves += 3;
        toast('時の加護：手数+3', 'moves');
      }
    } else {
      overtime = true;
    }

    const shapes = [S.mods.diagonal > 0 ? 'x' : S.board.pattern];
    if (S.mods.lance > 0) shapes.push('lance');
    patternCells(S.board, i, shapes).forEach(j => cellToggle(j));
    if (S.mods.mirror > 0) {
      const m = mirrorIndex(S.board, i);
      if (m !== i && !S.board.cells[m].wall) patternCells(S.board, m, shapes).forEach(j => cellToggle(j));
    }
    for (const k of ['diagonal', 'lance', 'mirror']) if (S.mods[k] > 0) S.mods[k]--;

    if (overtime && !(hasRelic('hourglass') && ++S.flags.otTick % 2 === 1)) {
      stageDamage(BALANCE.overtimeHp);
    }
    // ヒントどおりに押したらそのヒントを消す。違うところを押したらヒントは古くなるので全部消す
    if (S.hints.includes(i)) S.hints = S.hints.filter(h => h !== i);
    else S.hints = [];
  });
  if (ok) sfx('tap', litCount(S.board));
  return ok;
}

function skillCost(inst) {
  const def = SKILLS[inst.id];
  const base = def.cost[inst.lv - 1];
  let c = base;
  if ((inst.id === 'diagonal' || inst.id === 'lance') && hasSet('light', 2)) c--;
  if (inst.id === 'pinpoint' && hasCombo('mirrorlight') && G.stage && G.stage.mods.mirror > 0) c--;
  if (inst.id === 'invert' && hasCombo('whitenight')) c--;
  const ls = equippedLv('lastStand');
  if (ls && G.run.hp <= G.run.maxHp * (ls === 3 ? 0.7 : 0.5)) c--;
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
  if (limit && (S.uses[inst.uid] || 0) >= limit) return '今回はもう使えない';
  if (skillCost(inst) > S.energy) return '◆が足りない';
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
    if (inst.id === 'chainBolt' && !c.on) { toast('点灯しているマスを選んでください', 'warn'); return false; }
    if (inst.id === 'pinpoint' && c.seal) { toast('封印されたマスには効かない', 'warn'); return false; }
  }
  const cost = skillCost(inst);
  const ok = doAction('skill', { skillId: inst.id, cost, noHistory: def.noHistory }, () => {
    S.energy -= cost;
    S.uses[uid] = (S.uses[uid] || 0) + 1;
    G.run.stats.skills++;
    def.use(API, inst.lv, target);
    if (def.el === 'fire' && hasSet('fire', 2) && ACT.off >= 3) gainEnergy(1, '炎の加護');
    if (def.el === 'fire' && hasSet('fire', 3)) randomLit(1).forEach(i => cellOff(i));
    if (def.el === 'thunder' && hasSet('thunder', 3) && ACT.off > 0) addChain(1);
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
  const ok = doAction('item', { itemId: id }, () => {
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
  S.history = [];
  S.chain = 0;
  S.erosionCount = 0;
  S.mods = { diagonal: 0, lance: 0, mirror: 0, stopwatch: 0 };
  S.lastCells = S.board.cells.map((c, i) => i);
}

/** 撤退：HPを払って報酬なしで次の階へ */
function retreatStage() {
  const S = G.stage;
  const cost = S.kind === 'boss' ? BALANCE.retreatHpBoss : BALANCE.retreatHp;
  S.done = true;
  if (runDamage(cost, false)) { endRun(false); return; }
  G.stage = null;
  finishRoom();
}
