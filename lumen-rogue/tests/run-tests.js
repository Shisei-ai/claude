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

// ---------- 1.7 ルート分岐と番人の理 ----------
run(`
  var bossT = { solvable: [], mirrorSym: [], heartOk: true, coreOk: true, mirrorSkillOk: true };
  G.meta = loadMeta();
  const symmetric = b => b.cells.every((c, i) => { const m = mirrorIndex(b, i); return c.dark === b.cells[m].dark; });
  // 番人の部屋に入る
  function bossStage(route, act) {
    newRun({ charId: 'miko', asc: 0 });
    G.run.route = route;
    G.run.floor = act * BALANCE.floorsPerAct;
    G.run.hp = 99; G.run.maxHp = 99;
    prepareStage({ type: 'boss' });
    return G.stage;
  }
  // すべての番人の、すべての幕が（封を破れば）解ける
  for (const [route, act, bid] of [[['ash'],1,'keeper'], [['ash','mirror'],2,'twin'], [['ash','clock'],2,'devourer'], [['ash','mirror','night'],3,'emperor'], [['ash','clock','sun'],3,'blacksun']]) {
    for (let t = 0; t < 6; t++) {
      const S = bossStage(route, act);
      bossT.solvable.push({ bid, ok: G.run.stageData.boss === bid });
      G.run.stageData.waves.forEach(w => {
        const b = cloneBoard(w.board);
        b.cells.forEach(c => { if (c.seal) { c.seal = false; c.dark = false; } });
        bossT.solvable.push({ bid, ok: solveBoard(b).parityOk });
        if (bid === 'twin') bossT.mirrorSym.push(symmetric(w.board));
      });
    }
  }
  // 鼓動：適当に押し続けても、心臓が脈打っても、必ず解ける形のまま
  for (let t = 0; t < 5; t++) {
    const S = bossStage(['ash'], 1);
    const r = makeRng(t + 5);
    for (let k = 0; k < 12 && !S.clearing; k++) {
      const cand = S.board.cells.map((c, i) => i).filter(i => !S.board.cells[i].wall && !S.board.cells[i].lock);
      tapCell(rpick(r, cand));
      if (!S.clearing && !solveBoard(S.board).parityOk) bossT.heartOk = false;
    }
    if (S.ruleCount === 0) bossT.heartOk = false;
  }
  // 闇の核：核がとなりを押しても解ける形のまま（灯しきれる）
  for (let t = 0; t < 5; t++) {
    const S = bossStage(['ash','mirror','night'], 3);
    const r = makeRng(t + 50);
    const lit0 = S.board.cells.filter(c => !c.dark).length;
    for (let k = 0; k < 9 && !S.clearing; k++) {
      const cand = S.board.cells.map((c, i) => i).filter(i => !S.board.cells[i].wall);
      tapCell(rpick(r, cand));
      const b = cloneBoard(S.board); b.cells.forEach(c => { if (c.seal) { c.seal = false; c.dark = false; } });
      if (!S.clearing && !solveBoard(b).parityOk) bossT.coreOk = false;
    }
  }
  // 鏡写し：タップも術も点対称に起きる。術を使っても解ける形のまま
  {
    const S = bossStage(['ash','mirror'], 2);
    const ember = G.run.skills.find(s => s.id === 'ember');
    G.stage.energy = 5;
    const d = S.board.cells.findIndex(c => c.dark);
    useSkill(ember.uid, d);
    bossT.mirrorAfterSkill = symmetric(S.board) && solveBoard(S.board).parityOk;
    const tapI = S.board.cells.findIndex(c => !c.wall);
    tapCell(tapI);
    bossT.mirrorAfterTap = symmetric(S.board);
    // 影写しの術は鏡写しの盤面では使えない
    gainSkill('mirror'); const ms = G.run.skills.find(s => s.id === 'mirror');
    G.run.equipped.push(ms.uid);
    bossT.mirrorSkillBlocked = !!skillBlockReason(ms);
  }
  // 刻限：手数を使い切って灯しきれないと、盤面が最初に戻って灯火-2
  {
    const S = bossStage(['ash','clock'], 2);
    const hp = G.run.hp;
    const init = JSON.stringify(S.init.cells.map(c => c.dark));
    S.moves = 1;
    // 最短の答え以外の場所を押す（灯しきらないように）
    const sol = solveBoard(S.board);
    const t = S.board.cells.findIndex((c, i) => !c.wall && !c.lock && !sol.presses.includes(i));
    tapCell(t);
    bossT.timeReset = G.run.hp === hp - 2 && S.moves === S.movesMax && JSON.stringify(S.board.cells.map(c => c.dark)) === init;
  }
  // 貪光：闇を増やすタップは手数がさらに1減る
  {
    const S = bossStage(['ash','clock','sun'], 3);
    const b = S.board;
    const t = b.cells.findIndex((c, i) => {
      if (c.wall || c.lock) return false;
      let d = 0; for (const j of pressCells(b, i)) { const x = b.cells[j]; if (x.seal || x.frozen > 0) continue; d += x.dark ? -1 : 1; }
      return d > 0;
    });
    const before = S.moves;
    tapCell(t);
    bossT.devour = S.moves === before - 2;
  }
  // 分かれ道：選んだ道の層・番人に進む。選ばなければ霧が決める
  {
    newRun({ charId: 'miko', asc: 0 });
    G.run.floor = 3;
    G.run.event = { id: 'branch', depth: 2, result: null };
    G.run.phase = 'event';
    eventChoose(1);
    bossT.branchPick = G.run.route[1] === ROUTES[1][1];
    newRun({ charId: 'miko', asc: 0 });
    G.run.floor = BALANCE.floorsPerAct + 1;
    genRooms();
    bossT.fogPick = ROUTES[1].includes(G.run.route[1]);
    // 分かれ道の扉が、道の決まっていない層の前に出ることがある
    let seen = 0;
    for (let k = 0; k < 60; k++) { newRun({ charId: 'miko', asc: 0 }); G.run.floor = 3; genRooms(); if (G.run.rooms.some(r => r.branch)) seen++; }
    bossT.branchSeen = seen;
  }
`);
const bt = run('bossT');
check('すべての番人の盤面が（封を破れば）解ける', bt.solvable.every(x => x.ok), JSON.stringify(bt.solvable.filter(x => !x.ok).slice(0, 3)));
check('鏡写しの盤面は点対称', bt.mirrorSym.every(Boolean));
check('鼓動：心臓が脈打っても解ける形のまま', bt.heartOk);
check('闇の核：核がとなりを押しても解ける形のまま', bt.coreOk);
check('鏡写し：術を使っても点対称で解ける形のまま', bt.mirrorAfterSkill && bt.mirrorAfterTap, JSON.stringify(bt));
check('鏡写しの盤面では影写しの術は使えない', bt.mirrorSkillBlocked);
check('刻限：手数切れで盤面が最初に戻り灯火-2', bt.timeReset);
check('貪光：闇を増やすタップで手数がさらに1減る', bt.devour);
check('分かれ道で選んだ道に進む', bt.branchPick);
check('分かれ道を選ばなければ霧が道を決める', bt.fogPick);
check('分かれ道の扉が出現する', bt.branchSeen > 3 && bt.branchSeen < 60, String(bt.branchSeen));
console.log(`  番人の理・分かれ道を検証（分かれ道の扉：60回中${bt.branchSeen}回）`);

// ---------- 1.75 遊びやすさ：タップの予告・途中保存 ----------
run(`
  var qolT = { preview: true, resume: false };
  newRun({ charId: 'apprentice', asc: 0 });
  // タップの予告は、実際にタップして反転したマスと一致する（斜め・鏡写しも）
  for (const [route, floor, type, mod] of [[['ash'], 3, 'battle', null], [['ash','mirror'], 9, 'battle', 'diagonal'], [['ash','mirror'], 14, 'boss', null]]) {
    newRun({ charId: 'apprentice', asc: 0 });
    G.run.route = route; G.run.floor = floor; G.run.hp = 99;
    if (type === 'boss') prepareStage({ type: 'boss' });
    else prepareStage({ type: 'battle', spec: makeSpec('battle', actOf(floor), localOf(floor)) });
    const S = G.stage;
    if (mod) S.mods[mod] = 3;
    S.spec.devour = false; S.spec.heartEvery = 0; S.spec.coreEvery = 0;
    for (let t = 0; t < 4 && !S.clearing; t++) {
      const i = S.board.cells.findIndex((c, k) => !c.wall && !c.lock && k >= t * 3);
      const pv = tapPreview(i).sort((a, b) => a - b);
      const before = S.board.cells.map(c => c.dark);
      tapCell(i);
      if (S.clearing) break;
      const changed = S.board.cells.map((c, k) => (c.dark !== before[k] ? k : -1)).filter(k => k >= 0);
      if (JSON.stringify(pv) !== JSON.stringify(changed)) qolT.preview = false;
    }
  }
  // 盤面の途中で保存 → 読み込み → 同じ盤面・同じ手数から再開
  {
    newRun({ charId: 'apprentice', asc: 0 });
    G.run.floor = 4;
    prepareStage({ type: 'battle', spec: makeSpec('battle', 1, 4) });
    const S = G.stage;
    const i = S.board.cells.findIndex(c => !c.wall && !c.lock);
    tapCell(i);
    const want = JSON.stringify({ d: S.board.cells.map(c => c.dark), m: S.moves, h: G.run.hp });
    saveRun();
    G.run = loadRun(); G.stage = null;
    resumeStage();
    const got = JSON.stringify({ d: G.stage.board.cells.map(c => c.dark), m: G.stage.moves, h: G.run.hp });
    qolT.resume = want === got && G.stage.history.length > 0;
  }
`);
const qt = run('qolT');
check('タップの予告と、実際に反転したマスが一致する', qt.preview);
check('盤面の途中で保存して、同じ状態から再開できる', qt.resume);
console.log('  タップの予告・途中保存を検証');

// ---------- 1.77 油売り：他の棚を見る ----------
run(`
  var shopT = { base: 0, changed: false, keep: false, empty: '', key: 0, keyInShop: 0, resumed: 0 };
  newRun({ charId: 'apprentice', asc: 0 });
  G.run.floor = 5; G.run.gold = 999;
  genShop();
  shopT.base = shopRerollsLeft();
  const before = JSON.stringify([G.run.shop.skills, G.run.shop.items, G.run.shop.relic].map(x => JSON.stringify(x)));
  G.run.shop.healSold = true;
  shopBuy('skill', 0);
  shopT.changed = shopReroll() === null && JSON.stringify([G.run.shop.skills, G.run.shop.items, G.run.shop.relic].map(x => JSON.stringify(x))) !== before;
  // サービスの売り切れはそのまま、術の売り切れ枠は新しい品になる
  shopT.keep = G.run.shop.healSold === true && G.run.shop.skills.every(e => !e.sold);
  shopT.empty = shopReroll() || '';
  // 遺物「蔵の合鍵」：次の店から +2、店の中で買えばその場で +2
  gainRelic('storeKey');
  shopT.keyInShop = shopRerollsLeft();
  genShop();
  shopT.key = shopRerollsLeft();
  // セーブして読み込んでも、残り回数は保たれる
  shopReroll(); saveRun(); G.run = loadRun();
  shopT.resumed = shopRerollsLeft();
`);
const sh = run('shopT');
check('油売り：「他の棚を見る」は基本1回', sh.base === 1);
check('油売り：引き直すと品揃えが変わる', sh.changed);
check('油売り：サービスの売り切れは残り、術の枠は新しい品になる', sh.keep);
check('油売り：回数を使い切ると引き直せない', sh.empty !== '');
check('遺物「蔵の合鍵」：店の中で買うとその場で+2', sh.keyInShop === 2);
check('遺物「蔵の合鍵」：次の店から3回', sh.key === 3);
check('油売り：残り回数はセーブ・読み込みで保たれる', sh.resumed === 2);
console.log('  油売りの「他の棚を見る」を検証');

// ---------- 1.8 撃破の記録と、冒険の顛末 ----------
run(`
  var taleT = {};
  {
    // 番人（灯籠守）を鎮める → 記録と撃破の幕の合図
    const S = bossStage(['ash','mirror','night'], 1);
    G.run.stageData.kind = 'boss';
    onStageCleared(0);
    taleT.beatenRec = G.run.stats.beaten.includes('keeper') && G.bossDown && G.bossDown.id === 'keeper';
    G.bossDown = null;
  }
  {
    // 踏破：辿った層と、鎮めた番人それぞれの一文が入る
    newRun({ charId: 'miko', asc: 0 });
    G.run.route = ['ash', 'clock', 'sun'];
    G.run.routeHow = ['start', 'chose', null];
    G.run.stats.beaten = ['keeper', 'devourer', 'blacksun'];
    endRun(true);
    const t = G.lastRun.tale.join('\\n');
    taleT.win = t.includes('刻の書庫') && t.includes('選んだ') && t.includes('霧に導かれる') && t.includes(BOSSES.devourer.fall) && t.includes(BOSSES.blacksun.fall) && G.lastRun.tale[G.lastRun.tale.length - 1] === LORE.victory[LORE.victory.length - 1];
  }
  {
    // 番人の前で倒れる：どこで・どの番人に・何幕目で、が入る
    const S = bossStage(['ash','mirror','night'], 2);
    G.run.stats.beaten = ['keeper'];
    endRun(false, 'stage');
    const t = G.lastRun.tale.join('\\n');
    taleT.loseBoss = t.includes(BOSSES.keeper.fall) && t.includes('双鏡の魔女') && t.includes('第一幕') && t.includes(BOSSES.twin.triumph) && !G.lastRun.win;
  }
  {
    // 番人から退いた → 顛末に「横を抜けた」、そのあと道中で倒れる
    const S = bossStage(['ash','mirror','night'], 1);
    G.run.hp = 10;
    retreatStage();
    const fled = G.run.stats.fled.includes('keeper');
    G.run.floor = BALANCE.floorsPerAct + 2;
    G.run.stageData = { kind: 'battle', name: '闇の部屋', boss: null };
    endRun(false, 'stage');
    const t = G.lastRun.tale.join('\\n');
    taleT.fled = fled && t.includes('横を抜けた') && t.includes('2階') && t.includes('闇の盤面を灯しきれず');
  }
  {
    // 自分でやめた
    newRun({ charId: 'miko', asc: 0 });
    G.run.floor = 2;
    endRun(false, 'abandon');
    taleT.abandon = G.lastRun.tale.join('').includes('自らランタンの灯を伏せた');
  }
`);
const tt = run('taleT');
check('番人を鎮めると記録され、撃破の幕の合図が立つ', tt.beatenRec);
check('顛末（踏破）：辿った層・選び方・番人ごとの一文', tt.win);
check('顛末（番人の前で倒れる）', tt.loseBoss);
check('顛末（番人から退いたあと道中で倒れる）', tt.fled);
check('顛末（自分でやめた）', tt.abandon);
console.log('  冒険の顛末の文を検証');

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
        // 最後の番人からは退けないので、灯火が尽きるまで押し続ける
        if (!isFinalBoss() && (guard > 60 || G.run.hp > 6)) { retreatStage(); break; }
        const cells = S.board.cells.map((c, i) => i).filter(i => !S.board.cells[i].wall && !S.board.cells[i].lock);
        tapTarget = rpick(BOT, cells);
      }
      tapCell(tapTarget);
    }
    if (G.stage && !G.stage.done && !G.stage.clearing && G.run.phase === 'stage') {
      if (isFinalBoss()) { G.run.hp = 0; endRun(false); } else retreatStage();
    }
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
          if (rint(BOT, 0, 1)) shopReroll();
          shopBuy('skill', 0); shopBuy('item', 0); shopBuy('relic', 0); shopBuy('heal', 0); shopBuy('cleanse', 0);
          finishRoom(); break;
        case 'rest':
          if (R.hp < R.maxHp * 0.7) restHeal();
          else { const s = R.skills.find(x => x.lv < 3); s ? restUpgrade(s.uid) : restHeal(); }
          break;
        case 'event': {
          if (R.event.id === 'branch') {
            // 分かれ道：ランダムに道を選ぶ（霧に任せることもある）
            eventChoose(rint(BOT, 0, branchOptions(R.event.depth).length - 1));
            R.routesSeen = (R.routesSeen || 0) + 1;
            finishRoom();
            break;
          }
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
