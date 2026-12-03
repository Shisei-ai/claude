// ============================================================
// tests/run-tests.js — 自動テスト（node tests/run-tests.js で実行）
// ------------------------------------------------------------
// ブラウザ用のスクリプトを Node.js の vm（仮想の実行環境）に読み込んで、
//   1. ソルバーが本当に盤面を解けるか
//   2. 盤面生成がすべての階で動くか
//   3. 「ボット」に何百回も冒険させて、エラーで止まらないか
// を確かめます。
// ============================================================
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const root = path.join(__dirname, '..');
const store = {};
const ctx = vm.createContext({
  console, Math, JSON, Date, Set, Map, Uint8Array, Object, Array, Number, String, Boolean,
  localStorage: {
    getItem: k => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
    removeItem: k => { delete store[k]; },
  },
  toast: () => {},
});
for (const f of ['config', 'rng', 'board', 'solver', 'data', 'meta', 'run', 'stage', 'audio']) {
  vm.runInContext(fs.readFileSync(path.join(root, 'js', f + '.js'), 'utf8'), ctx, { filename: f + '.js' });
}
const run = code => vm.runInContext(code, ctx);

let failures = 0;
function check(name, cond, extra = '') {
  if (!cond) { failures++; console.log('  ✗ ' + name + ' ' + extra); }
}

// ---------- 1. ソルバー ----------
console.log('1. ソルバー');
run(`
  var solverResults = [];
  const r = makeRng(12345);
  for (let t = 0; t < 400; t++) {
    const w = rint(r, 3, 7), h = rint(r, 3, 7);
    const spec = { w, h, presses: rint(r, 1, w * h), walls: rint(r, 0, 3), locks: rint(r, 0, 2),
      seals: 0, noise: 0, pattern: rchance(r, .3) ? 'x' : 'cross', wrap: rchance(r, .3) };
    const g = genBoard(r, spec);
    const b = cloneBoard(g.board);
    const sol = solveBoard(b);
    if (sol.parityOk) {
      for (const p of sol.presses) for (const c of patternCells(b, p, [b.pattern])) b.cells[c].dark = !b.cells[c].dark;
    }
    solverResults.push({ ok: sol.parityOk && isCleared(b), par: g.par, n: sol.presses.length, spec });
  }
`);
const sr = run('solverResults');
check('生成した盤面(封印・ノイズなし)はすべてソルバーで解ける', sr.every(x => x.ok), JSON.stringify(sr.find(x => !x.ok)));
check('最短手数は押した回数以下', sr.every(x => x.n === x.par || x.par === 1));
console.log(`  ${sr.length}盤面を検証`);

// SOLVABLE_SIZES の表が本当に「どんな形でも解ける」か
run(`
  var sizeBad = [];
  const r3 = makeRng(2024);
  for (const [key, list] of Object.entries(SOLVABLE_SIZES)) {
    const [pattern, wrap] = [key.split('+')[0], key.includes('wrap')];
    for (const [w, h] of list) {
      const b = newBoard(w, h, pattern, wrap);
      for (let t = 0; t < 40; t++) {
        b.cells.forEach(c => { c.dark = rchance(r3, 0.5); });
        if (!solveBoard(b).parityOk) { sizeBad.push(key + ' ' + w + 'x' + h); break; }
      }
    }
  }
`);
check('SOLVABLE_SIZES はすべて完全に解けるサイズ', run('sizeBad').length === 0, run('sizeBad').join(','));

// 解けない盤面（ノイズ）の判定
run(`
  var noiseUnsolvable = 0, noiseTotal = 0;
  const r2 = makeRng(999);
  for (let t = 0; t < 200; t++) {
    const g = genBoard(r2, { w: 5, h: 5, presses: 7, noise: 1 }); // 5×5は解けない形がある特殊サイズ
    noiseTotal++;
    if (!solveBoard(g.board).parityOk) noiseUnsolvable++;
  }
`);
console.log(`  5×5 ノイズ1：普通のタップでは解けない盤面 ${run('noiseUnsolvable')}/${run('noiseTotal')}`);

// ---------- 1.5 封印：破れば「最短手数で解ける形」に戻る ----------
run(`
  var sealResults = [];
  const rs = makeRng(777);
  for (let t = 0; t < 200; t++) {
    const spec = { w: 6, h: 6, presses: rint(rs, 4, 12), walls: 0, locks: 0,
      seals: rint(rs, 1, 2), noise: 0, pattern: 'cross', wrap: false };
    const g = genBoard(rs, spec);
    const b = cloneBoard(g.board);
    b.cells.forEach(c => { if (c.seal) { c.seal = false; c.dark = false; } }); // 封を破って灯す
    const sol = solveBoard(b);
    sealResults.push({ ok: sol.solvable && sol.presses.length <= g.par });
  }
`);
check('封を灯して破れば、最短手数（par）以内で解ける', run('sealResults').every(x => x.ok));

// ---------- 1.6 燐の経済 ----------
run(`
  var econ = {};
  G.meta = loadMeta();
  newRun({ charId: 'miko', asc: 0 });
  // 燐は冒険全体で1つの財布
  econ.start = G.run.energy;
  // 戦いの部屋を用意して入る
  const room = { type: 'battle', spec: makeSpec('battle', 1, 2) };
  prepareStage(room);
  econ.stageStart = G.stage.energy;
  // 灯点し（術）で闇を灯しても連灯は伸びない
  const ember = G.run.skills.find(s => s.id === 'ember');
  const dark = G.stage.board.cells.findIndex(c => c.dark && !c.wall);
  G.stage.chain = 0;
  useSkill(ember.uid, dark);
  econ.chainAfterSkill = G.stage.chain;
  econ.energyAfterSkill = G.stage.energy;
  econ.runEnergyAfterSkill = G.run.energy;    // ステージ中の消費は財布に書き戻される
  econ.usesAfter = G.stage.uses[ember.uid];
  // 使用回数は盤面ごとに数え直す
  setupWave(0);
  econ.usesReset = G.stage.uses[ember.uid] || 0;
  // 安全網：燐0で始めても1は戻る
  G.run.energy = 0;
  prepareStage(room);
  econ.floor = G.stage.energy;
  // 連灯の燐は1ステージ1回まで
  G.stage.energy = 0;
  for (let k = 0; k < chainEvery() * 3; k++) addChain(1);
  econ.chainEnergy = G.stage.energy;
`);
const econ = run('econ');
check('冒険開始時の燐が設定どおり', econ.start === run('BALANCE.startEnergy'), JSON.stringify(econ));
check('ステージには財布の燐をそのまま持ち込む（ステージ開始ボーナスなし。集中Lv1の安全網は2）', econ.stageStart === Math.max(econ.start, 2), JSON.stringify(econ));
check('術では連灯が伸びない', econ.chainAfterSkill === 0, JSON.stringify(econ));
check('ステージ中の燐の消費が財布に反映される', econ.runEnergyAfterSkill === econ.energyAfterSkill, JSON.stringify(econ));
check('使用回数の制限は盤面ごとに数え直す', econ.usesAfter === 1 && econ.usesReset === 0, JSON.stringify(econ));
check('燐が尽きていてもステージ開始時に安全網が働く', econ.floor >= 1, JSON.stringify(econ));
check('連灯の燐は1ステージ1回まで', econ.chainEnergy === run('BALANCE.chainEnergy'), JSON.stringify(econ));
console.log('  燐の経済・封印を検証');

// ---------- 2. ボットに冒険させる ----------
console.log('2. ボットによる通しプレイ');
run(`
  function botPickRoom() {
    const R = G.run;
    // 体力が少なければ休憩を優先、そうでなければランダム
    const restI = R.rooms.findIndex(x => x.type === 'rest');
    if (restI >= 0 && R.hp < R.maxHp * 0.6) return restI;
    return rint(BOT, 0, R.rooms.length - 1);
  }

  function botStage() {
    let guard = 0;
    while (G.stage && guard++ < 400) {
      const S = G.stage;
      if (S.clearing) { continueAfterClear(); continue; }
      if (S.done) break;
      // まずはランダムにスキルを試す（全スキルの動作確認を兼ねる）
      if (rchance(BOT, 0.35)) {
        const acts = equippedSkills().filter(s => SKILLS[s.id].kind === 'active' && !skillBlockReason(s));
        if (acts.length) {
          const s = rpick(BOT, acts);
          const cells = S.board.cells.map((c, i) => i).filter(i => !S.board.cells[i].wall);
          const lit = cells.filter(i => S.board.cells[i].dark);
          const t = SKILLS[s.id].target === 'cell' ? rpick(BOT, lit.length ? lit : cells) : null;
          useSkill(s.uid, t);
          continue;
        }
      }
      if (G.run.items.length && rchance(BOT, 0.1)) {
        const i = rint(BOT, 0, G.run.items.length - 1);
        const cells = S.board.cells.map((c, k) => k).filter(k => !S.board.cells[k].wall);
        useItem(i, rpick(BOT, cells));
        continue;
      }
      const sol = solveBoard(S.board);
      let tapTarget = null;
      if (sol.parityOk && sol.presses.length) tapTarget = sol.presses[0];
      if (tapTarget === null || S.board.cells[tapTarget].lock) {
        // 解けない：消灯スキルを探すか撤退
        if (guard > 60 || G.run.hp > 6) { retreatStage(); break; }
        const cells = S.board.cells.map((c, i) => i).filter(i => !S.board.cells[i].wall && !S.board.cells[i].lock);
        tapTarget = rpick(BOT, cells);
      }
      tapCell(tapTarget);
    }
    if (G.stage && !G.stage.done && !G.stage.clearing && G.run.phase === 'stage') retreatStage();
  }

  function botRun(seed, charId, asc) {
    Math.random = (() => { const r = makeRng(seed); return () => rnd(r); })();
    G.meta = loadMeta();
    G.meta.unlocked = UNLOCKS.map(u => u.id);
    newRun({ charId, asc });
    let guard = 0;
    while (G.run.phase !== 'over' && guard++ < 300) {
      const R = G.run;
      switch (R.phase) {
        case 'map': enterRoom(botPickRoom()); break;
        case 'stage': botStage(); break;
        case 'reward': {
          const step = R.reward.steps[R.reward.step];
          if (!step) { finishRoom(); break; }
          if (pickReward(rint(BOT, 0, step.options.length - 1)) === false) skipReward();
          break;
        }
        case 'shop':
          shopBuy('skill', 0); shopBuy('item', 0); shopBuy('relic', 0); shopBuy('heal', 0); shopBuy('cleanse', 0);
          finishRoom(); break;
        case 'rest':
          if (R.hp < R.maxHp * 0.7) restHeal();
          else { const s = R.skills.find(x => x.lv < 3); s ? restUpgrade(s.uid) : restHeal(); }
          break;
        case 'event': {
          const ev = EVENTS.find(e => e.id === R.event.id);
          const ok = ev.options.map((o, i) => i).filter(i => !ev.options[i].cond || ev.options[i].cond(R));
          eventChoose(rpick(BOT, ok));
          finishRoom();
          break;
        }
      }
      // 装備をランダムに入れ替えてセット・コンボも試す
      if (R.phase === 'map' && rchance(BOT, 0.3)) {
        R.equipped = rshuffle(BOT, R.skills.map(s => s.uid)).slice(0, R.slots);
      }
    }
    return { floor: G.lastRun ? G.lastRun.cleared : -1, win: G.lastRun && G.lastRun.win, guard };
  }
  var BOT = makeRng(42);
`);

const chars = ['apprentice', 'miko', 'clockmaker', 'cryomancer', 'pactbearer'];
const results = [];
let errors = 0;
for (let i = 0; i < Number(process.env.RUNS || 150); i++) {
  const charId = chars[i % chars.length];
  const asc = i % 6;
  try {
    const res = run(`botRun(${1000 + i}, '${charId}', ${asc})`);
    results.push(res);
    if (res.guard >= 300) check('ランが終わる', false, `seed ${1000 + i}`);
  } catch (e) {
    errors++;
    if (errors <= 5) console.log(`  ✗ seed ${1000 + i} ${charId}: ${e.stack.split('\n').slice(0, 4).join(' | ')}`);
  }
}
check('通しプレイでエラーが出ない', errors === 0, `${errors}件`);
const wins = results.filter(r => r.win).length;
const avg = results.reduce((s, r) => s + r.floor, 0) / Math.max(1, results.length);
console.log(`  ${results.length}ラン：平均到達 ${avg.toFixed(1)}階 / 踏破 ${wins}回（ボットは雑に遊ぶので参考値）`);

// 発見されたスキル・コンボ
const disc = run('G.meta.discovered');
console.log(`  図鑑：スキル${disc.skills.length} 秘宝${disc.relics.length} コンボ${disc.combos.length}`);

console.log(failures ? `\n失敗 ${failures}件` : '\nすべて成功');
process.exit(failures ? 1 : 0);
