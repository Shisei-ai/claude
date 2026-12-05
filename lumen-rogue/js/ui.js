// ============================================================
// ui.js — 画面の描画と操作
// ------------------------------------------------------------
// 仕組みはシンプルです:
//   1. 状態（G.run や G.stage）を変える
//   2. render() で今の画面を丸ごと HTML 文字列から作り直す
// ボタンには data-act="名前" を付けておき、クリックされたら
// ACTIONS[名前] を呼ぶ（イベント委譲）。これで onclick をたくさん書かずに済みます。
// ============================================================

const UI = {
  screen: 'title',     // 今の画面
  sel: null,           // ステージで選択中のスキル/アイテム { kind:'skill'|'item', id }
  info: null,          // 情報バーに出す説明 { title, text }
  modal: null,         // モーダル（ダイアログ） { title, body, buttons }
  codexTab: 'skills',
  charId: 'apprentice',
  asc: 0,
  daily: false,
  shopMsg: '',
  prevHp: null,        // 前回描いたときの灯火（増減の演出用）
  prevEnergy: null,    // 前回描いたときの燐（増えた点を光らせる）
  lastFloor: null,     // 前回描いたときの階（階が変わったら移行の演出）
  tale: 'done',        // 結末の「顛末」の見せ方：'play'＝1行ずつ浮かべ中 / 'all'＝早送り / 'done'＝結果画面
  taleAt: 0,           // 顛末を出しはじめた時刻（ms）
  taleBase: 0.6,       // 1行目が浮かぶまでの待ち時間（秒）。直前に幕の演出があるときは長くする
};
const TALE_STEP = 1.1; // 顛末の1行ごとの間隔（秒）

// ---------- 小道具 ----------
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const $ = sel => document.querySelector(sel);

function elBadge(el, big) {
  const e = ELEMENTS[el];
  return `<span class="badge${big ? ' big' : ''}" style="--c:${e.color}">${e.name}</span>`;
}

function toast(text, kind = '') {
  if (typeof document === 'undefined') return;
  const box = $('#toasts');
  if (!box) return;
  const d = document.createElement('div');
  d.className = 'toast ' + kind;
  d.textContent = text;
  box.appendChild(d);
  setTimeout(() => d.remove(), kind === 'big' ? 1600 : 1900);
  while (box.children.length > 4) box.firstChild.remove();
}

function hpBar() {
  const R = G.run;
  const pct = Math.max(0, R.hp / R.maxHp) * 100;
  const low = R.hp <= Math.max(2, R.maxHp * 0.3);
  return `<div class="hp ${low ? 'low' : ''}" aria-label="灯火 ${R.hp}/${R.maxHp}">
    <span class="lbl flame" aria-hidden="true"></span>
    <span class="bar"><i style="width:${pct}%"></i></span>
    <b>${R.hp}<small>/${R.maxHp}</small></b></div>`;
}

function topBar() {
  const R = G.run;
  const act = actOf(Math.min(R.floor, TOTAL_FLOORS));
  const local = localOf(Math.min(R.floor, TOTAL_FLOORS));
  return `<header class="top">
    ${hpBar()}
    <div class="gold" aria-label="油 ${R.gold}"><span class="coin" aria-hidden="true"></span>${R.gold}</div>
    ${G.stage ? '' : `<div class="rin" aria-label="燐 ${R.energy ?? 0}/${energyCap()}"><span class="rin-i" aria-hidden="true"></span>${R.energy ?? 0}<small>/${energyCap()}</small></div>`}
    <div class="floor"><small>${actInfo(act).name}</small> <b>${local}</b>/${BALANCE.floorsPerAct}</div>
  </header>`;
}

function skillCard(id, lv, opts = {}) {
  const def = SKILLS[id];
  const owned = G.run && G.run.skills.find(s => s.id === id);
  const upgrade = opts.showUpgrade && owned;
  const showLv = upgrade ? Math.min(3, owned.lv + 1) : lv;
  return `<div class="card skill r-${def.rarity}" style="--c:${ELEMENTS[def.el].color}">
    <div class="card-h">${elBadge(def.el)}<b>${def.name}</b>
      <span class="lv">Lv${showLv}</span>
      ${upgrade ? '<span class="tag up">強化</span>' : '<span class="tag kind-skill">術</span>'}
    </div>
    <div class="card-meta">${def.kind === 'active' ? `燐${def.cost[showLv - 1]}` : '常時'} ・ ${RARITY_NAME[def.rarity]}${def.target === 'cell' ? ' ・ マス指定' : ''}</div>
    <p>${esc(def.desc(showLv))}</p>
    ${upgrade && showLv !== lv ? `<p class="diff">現在 Lv${owned.lv}：${esc(def.desc(owned.lv))}</p>` : ''}
    ${opts.showUpgrade && !owned ? synergyLine(id) : ''}
  </div>`;
}

/**
 * 「今のビルドに合うか」をひと目で。報酬や店で術を選ぶときに表示する。
 *   - 封じられた闇を破れるか（深い階で必須）
 *   - 宿すと属性のセット効果に近づくか
 *   - 持っている術とコンボになるか
 */
function synergyLine(id) {
  if (!G.run) return '';
  const def = SKILLS[id];
  const out = [];
  if (def.breaksSeal) out.push('<span class="syn seal">封じを破る</span>');
  if (SETS[def.el]) {
    const n = setCount(def.el);
    if (n >= 1) out.push(`<span class="syn set" style="--c:${ELEMENTS[def.el].color}">${ELEMENTS[def.el].name} ${n}→${Math.min(3, n + 1)}セット</span>`);
  }
  COMBOS.forEach(c => {
    const other = c.a === id ? c.b : c.b === id ? c.a : null;
    if (other && G.run.skills.some(s => s.id === other)) {
      const known = G.meta.discovered.combos.includes(c.id);
      out.push(`<span class="syn combo">${known ? `コンボ「${c.name}」` : `${SKILLS[other].name}とコンボの気配`}</span>`);
    }
  });
  return out.length ? `<div class="syns">${out.join('')}</div>` : '';
}

function optionCard(opt) {
  if (opt.kind === 'skill') return skillCard(opt.id, 1, { showUpgrade: true });
  if (opt.kind === 'item') {
    const it = ITEMS[opt.id];
    return `<div class="card item"><div class="card-h"><span class="badge" style="--c:#e3c07a">品</span><b>${it.name}</b><span class="tag kind-item">道具</span></div><p>${esc(it.desc)}</p></div>`;
  }
  const r = RELICS[opt.id];
  return `<div class="card relic"><div class="card-h"><span class="badge" style="--c:#7fd8ff">遺</span><b>${r.name}</b><span class="tag kind-relic">遺物</span></div><p>${esc(r.desc)}</p></div>`;
}

// ============================================================
// 各画面
// ============================================================
const SCREENS = {};

SCREENS.title = () => {
  const M = G.meta;
  const saved = loadRun();
  const canContinue = saved && saved.phase !== 'over';
  const dailyDone = M.daily.date === todayStr() ? `今日の最高 ${M.daily.best}階` : '未挑戦';
  return `<div class="screen title-screen">
    <div class="tower" aria-hidden="true">${titleTower()}</div>
    <h1>蒼灯<small>AZURE LANTERN ─ 楔の塔へ</small></h1>
    <p class="lead">闇に沈んだ世界で、ただ一人「灯す」者。</p>
    <div class="menu">
      ${canContinue ? `<button class="btn primary" data-act="continue">続きから <small>第${actOf(saved.floor)}層 ${localOf(saved.floor)}階</small></button>` : ''}
      <button class="btn ${canContinue ? '' : 'primary'}" data-act="go" data-to="chars">塔へ挑む</button>
      <button class="btn" data-act="daily">今宵の塔 <small>${dailyDone}</small></button>
      <div class="row2">
        <button class="btn" data-act="go" data-to="lab">残り火の里 <small>陽の欠片 ${M.shards}</small></button>
        <button class="btn" data-act="go" data-to="codex">図鑑</button>
      </div>
      <div class="row2">
        <button class="btn ghost" data-act="go" data-to="howto">遊び方</button>
        <button class="btn ghost" data-act="go" data-to="prologue">はじまり</button>
      </div>
      <div class="row2 sound-row">
        <button class="btn ghost small" data-act="vol" data-k="bgm">音楽 ${VOL_NAMES[M.settings.bgm]}</button>
        <button class="btn ghost small" data-act="vol" data-k="se">効果音 ${VOL_NAMES[M.settings.se]}</button>
      </div>
    </div>
    <p class="stats">挑戦 ${M.runs}回 ・ 踏破 ${M.wins}回 ・ 最高到達 ${M.bestFloor}階 ・ 最大連灯 ${M.bestChain}</p>
  </div>`;
};

function titleTower() {
  // 塔（世界の楔）のシルエットと、手前で揺れる蒼いランタン（SVG）
  // 塔の窓は「まだ灯っていない闇」。ところどころ蒼く灯りはじめている
  let wins = '';
  for (let y = 0; y < 7; y++) {
    for (let x = 0; x < 3; x++) {
      const on = (x * 5 + y * 3 + x * y) % 4 === 0;
      wins += `<rect x="${80 + x * 9}" y="${44 + y * 19}" width="6" height="9" rx="3" class="${on ? 'won' : 'woff'}" style="animation-delay:${(x + y) * 0.5}s"/>`;
    }
  }
  return `<svg viewBox="0 0 180 210" width="180" height="210">
    <defs>
      <radialGradient id="lg" cx="50%" cy="50%" r="50%">
        <stop offset="0" stop-color="#bfeaff" stop-opacity=".9"/>
        <stop offset=".35" stop-color="#4cc3ff" stop-opacity=".35"/>
        <stop offset="1" stop-color="#2b7fff" stop-opacity="0"/>
      </radialGradient>
    </defs>
    <path d="M90 4 L92 20 L110 34 L106 34 L112 196 L68 196 L74 34 L70 34 L88 20 Z" class="tw"/>
    <path d="M30 200 Q90 186 150 200 L150 206 L30 206 Z" class="tw"/>
    ${wins}
    <g class="lantern" transform="translate(40 150)">
      <circle r="34" fill="url(#lg)" class="halo"/>
      <path d="M-6 -22 Q0 -30 6 -22" class="ln-h"/>
      <rect x="-9" y="-20" width="18" height="4" rx="1.5" class="ln-f"/>
      <rect x="-8" y="-16" width="16" height="24" rx="4" class="ln-g"/>
      <path d="M0 -10 Q5 -3 0 4 Q-5 -3 0 -10 Z" class="ln-fire"/>
      <rect x="-9" y="8" width="18" height="4" rx="1.5" class="ln-f"/>
    </g></svg>`;
}

SCREENS.chars = () => {
  const M = G.meta;
  const list = Object.entries(CHARS).map(([id, c]) => {
    const unlocked = isCharUnlocked(id);
    const sel = UI.charId === id;
    return `<button class="char ${sel ? 'sel' : ''} ${unlocked ? '' : 'locked'}" data-act="pickChar" data-id="${id}" ${unlocked ? '' : 'disabled'}>
      <div class="char-h"><b>${c.name}</b><span>灯火 ${c.hp}</span></div>
      ${unlocked ? `<p>${esc(c.desc)}</p>
      <div class="chips">${c.skills.map(s => `<span class="chip">${elBadge(SKILLS[s].el)}${SKILLS[s].name}</span>`).join('')}</div>`
        : `<p>残り火の里で解放（陽の欠片 ${UNLOCKS.find(u => u.target === id).cost}）</p>`}
    </button>`;
  }).join('');
  const ascOpts = ASCENSIONS.slice(0, M.maxAsc + 1).map((a, i) =>
    `<button class="pill ${UI.asc === i ? 'sel' : ''}" data-act="pickAsc" data-i="${i}">${i === 0 ? '宵' : '夜深' + i}</button>`).join('');
  return `<div class="screen">
    <h2>灯芯を選ぶ</h2>
    <p class="note">蒼いランタンに挿す芯によって、はじめに宿る術が変わる。</p>
    <div class="chars">${list}</div>
    <h3>夜の深さ</h3>
    <div class="pills">${ascOpts}</div>
    <p class="note">${esc(ASCENSIONS[UI.asc])}${UI.asc > 1 ? '（それより浅い夜の効果もすべて含む）' : ''}${M.maxAsc === 0 ? ' ・ 塔の頂に灯をともすと、より深い夜に挑めます' : ''}</p>
    <div class="bottom-btns">
      <button class="btn ghost" data-act="go" data-to="title">戻る</button>
      <button class="btn primary" data-act="startRun">塔へ</button>
    </div>
  </div>`;
};

// ---------- マップの部品 ----------
// 盤面の大きさを、小さなマス目で見せる（「どのくらい広いか」が一目でわかる）
function miniGrid(spec, k = 0) {
  let cells = '';
  for (let j = 0; j < spec.w * spec.h; j++) cells += '<i></i>';
  return `<span class="mg ${spec.pattern === 'x' ? 'mg-x' : ''} ${spec.wrap ? 'mg-wrap' : ''}" style="--w:${spec.w};--k:${k}">${cells}</span>`;
}

// 闇の深さ（危険度）を5つの点で
function dangerPips(n) {
  let s = '';
  for (let k = 1; k <= 5; k++) s += `<i class="${k <= n ? 'on' : ''}"></i>`;
  return `<span class="danger" aria-label="闇の深さ ${n}/5"><small>深さ</small>${s}</span>`;
}

// 盤面の脅威（封じ・錠・ルール変化）。封じがあるときは、今の装備で破れるかも示す
function threatList(specs) {
  const seals = specs.reduce((a, s) => a + s.seals, 0);
  const locks = specs.reduce((a, s) => a + s.locks, 0);
  const mods = [...new Set(specs.flatMap(s => s.mods))];
  const out = [];
  if (seals) out.push(`<span class="th th-seal">封<b>${seals}</b></span>`);
  if (locks) out.push(`<span class="th th-lock">錠<b>${locks}</b></span>`);
  mods.forEach(m => out.push(`<span class="th th-mod">${MODIFIERS[m].short}</span>`));
  let check = '';
  if (seals) {
    const n = sealBreakers().length;
    check = n ? `<span class="breaker ok">破る手段 ${n}</span>` : '<span class="breaker ng">破る手段なし</span>';
  }
  return (out.length ? `<span class="threats">${out.join('')}</span>` : '<span class="threats calm">素直な盤面</span>') + check;
}

function roomGate(room, i) {
  const t = ROOM_TYPES[room.type];
  let body;
  if (room.spec) {
    body = `${miniGrid(room.spec)}
      <span class="gate-size">${room.spec.w}×${room.spec.h}</span>
      ${dangerPips(specDanger(room.spec))}
      ${threatList([room.spec])}`;
  } else if (room.type === 'boss') {
    const act = actOf(G.run.floor);
    const bid = actInfo(act).boss;
    const boss = BOSSES[bid];
    const specs = bossSpecs(bid);
    body = `<span class="gate-boss">${esc(boss.name)}</span>
      <span class="boss-rule"><b>理：${esc(boss.rule)}</b>${esc(boss.ruleDesc)}</span>
      <span class="mgs">${specs.map((sp, k) => miniGrid(sp, k)).join('')}</span>
      <span class="gate-size">${specs.length}幕</span>
      ${dangerPips(Math.min(5, 2 + act))}
      ${threatList(specs)}`;
  } else if (room.branch) {
    // 分かれ道：次の層の候補を見せる
    const next = ROUTES[actOf(G.run.floor)];
    return `<button class="gate g-branch" data-act="room" data-i="${i}" style="--rc:#8fe3c8;--k:${i}">
      <span class="gate-arch" aria-hidden="true"><span class="gate-mark">岐</span></span>
      <b class="gate-name">分かれ道</b>
      <span class="gate-desc">道が二つに分かれている。どちらの層へ進むかを選べる</span>
      <span class="branch-opts">${next.map(id => `<span>${esc(ACTS[id].name)}</span>`).join('<i>／</i>')}</span>
      <span class="gate-reward"><small>得るもの</small>次の層と番人を選ぶ</span>
    </button>`;
  } else {
    body = `<span class="gate-desc">${esc(t.desc)}</span>`;
  }
  return `<button class="gate g-${room.type}" data-act="room" data-i="${i}" style="--rc:${t.color};--k:${i}">
    <span class="gate-arch" aria-hidden="true"><span class="gate-mark">${t.mark}</span></span>
    <b class="gate-name">${t.name}</b>
    ${body}
    <span class="gate-reward"><small>得るもの</small>${esc(t.reward)}</span>
  </button>`;
}

// 塔の進み具合。層ごとに区切り、番人の階は菱形で示す
function towerTrack(R) {
  const acts = [];
  for (let a = 1; a <= BALANCE.acts; a++) {
    let nodes = '';
    for (let l = 1; l <= BALANCE.floorsPerAct; l++) {
      const f = (a - 1) * BALANCE.floorsPerAct + l;
      const cls = f < R.floor ? 'done' : f === R.floor ? 'now' : '';
      nodes += `<i class="${cls} ${l === BALANCE.floorsPerAct ? 'boss' : ''}"></i>`;
    }
    const cur = actOf(R.floor) === a;
    // まだ道が決まっていない層は「？」と候補を出す
    const label = routeOf(a, R) ? actInfo(a, R).name : `？<em>${ROUTES[a - 1].map(id => ACTS[id].name).join('か')}</em>`;
    acts.push(`<div class="seg ${cur ? 'cur' : ''} ${routeOf(a, R) ? '' : 'undecided'}"><div class="nodes">${nodes}</div><small>${label}</small></div>`);
  }
  const toBoss = BALANCE.floorsPerAct - localOf(R.floor);
  return `<div class="track" aria-label="塔の進み具合">${acts.join('')}</div>
    <p class="track-note">${toBoss > 0 ? `楔の番人まで あと<b>${toBoss}</b>階` : '<b>この先に、楔の番人</b>'}</p>`;
}

SCREENS.map = () => {
  const R = G.run;
  const rooms = R.rooms.map((room, i) => roomGate(room, i)).join('');
  const equipped = equippedSkills().map(s => `<span class="chip">${elBadge(SKILLS[s.id].el)}${SKILLS[s.id].name}<small>${s.lv}</small></span>`).join('');
  const sets = activeSets().map(s => `<span class="chip set">${elBadge(s.el)}${s.n}セット</span>`).join('');
  const combos = activeCombos().map(c => `<span class="chip combo">${c.name}</span>`).join('');
  // 各層の1階目では、その層の情景を語る
  const act = actOf(R.floor);
  const actIntro = localOf(R.floor) === 1
    ? `<div class="act-intro"><small>第${act}層</small><b>${actInfo(act).name}</b><p>${esc(actInfo(act).text)}</p></div>` : '';
  return `<div class="screen map">
    ${topBar()}
    ${towerTrack(R)}
    ${actIntro}
    <h2 class="center path-h">ランタンが照らす先</h2>
    <div class="gates" style="--n:${R.rooms.length === 4 ? 2 : R.rooms.length}">${rooms}</div>
    <div class="panel" data-act="go" data-to="loadout" role="button">
      <div class="panel-h"><b>宿した術 ${R.equipped.length}/${R.slots}</b><span class="link">付け替える ›</span></div>
      <div class="chips">${equipped || '<span class="muted">なし</span>'}${sets}${combos}</div>
    </div>
    <div class="panel relic-panel" data-act="go" data-to="relics" role="button">
      <div class="panel-h"><b>光の遺物 ${R.relics.length}</b><span class="link">効果を見る ›</span></div>
      <div class="chips">
        ${R.relics.map(id => `<span class="chip relic"><i class="gem"></i>${RELICS[id].name}</span>`).join('') || '<span class="muted">まだない（深い闇・楔の番人・光の遺物の部屋で手に入る）</span>'}
      </div>
    </div>
    <div class="panel" data-act="go" data-to="bag" role="button">
      <div class="panel-h"><b>持ち物 ${R.items.length}/${R.itemCap}</b><span class="link">見る・使う ›</span></div>
      <div class="chips">
        ${R.items.map(id => `<span class="chip item">${ITEMS[id].name}</span>`).join('')}
        ${R.curses.map(id => `<span class="chip curse">${CURSES[id].name}</span>`).join('')}
        ${!R.items.length && !R.curses.length ? '<span class="muted">なし</span>' : ''}
      </div>
    </div>
    <div class="bottom-btns">
      <button class="btn ghost small" data-act="go" data-to="title">中断する</button>
      <button class="btn ghost small" data-act="soundMenu">音の設定</button>
      <button class="btn ghost small" data-act="abandon">灯を手放す</button>
    </div>
  </div>`;
};

SCREENS.loadout = () => {
  const R = G.run;
  const slots = [];
  for (let k = 0; k < R.slots; k++) {
    const uid = R.equipped[k];
    const s = uid && R.skills.find(x => x.uid === uid);
    slots.push(s
      ? `<button class="slot filled" data-act="unequip" data-uid="${uid}" style="--c:${ELEMENTS[SKILLS[s.id].el].color}">${elBadge(SKILLS[s.id].el)}<b>${SKILLS[s.id].name}</b><small>Lv${s.lv}</small></button>`
      : `<div class="slot empty">空き</div>`);
  }
  const stock = R.skills.map(s => {
    const eq = R.equipped.includes(s.uid);
    return `<button class="stock ${eq ? 'eq' : ''}" data-act="${eq ? 'unequip' : 'equip'}" data-uid="${s.uid}">
      ${skillCard(s.id, s.lv)}
      <span class="stock-tag">${eq ? '装備中（タップで外す）' : 'タップで装備'}</span>
    </button>`;
  }).join('');
  const sets = Object.keys(SETS).map(el => {
    const n = setCount(el);
    return `<div class="setrow ${n >= 2 ? 'on' : ''}">${elBadge(el)}<span>${n}/3</span>
      <small class="${n >= 2 ? 'hit' : ''}">2: ${SETS[el][2]}</small>
      <small class="${n >= 3 ? 'hit' : ''}">3: ${SETS[el][3]}</small></div>`;
  }).join('');
  const combos = COMBOS.filter(c => R.skills.some(s => s.id === c.a) || R.skills.some(s => s.id === c.b))
    .map(c => {
      const on = hasCombo(c.id);
      const known = G.meta.discovered.combos.includes(c.id) || on;
      const other = R.skills.some(s => s.id === c.a) ? c.b : c.a;
      return `<div class="comborow ${on ? 'on' : ''}"><b>${known ? c.name : '？？？'}</b>
        <small>${known ? esc(c.desc) : `「${SKILLS[other].name}」と組み合わせると……？`}</small></div>`;
    }).join('');
  return `<div class="screen">
    ${topBar()}
    <h2>術の付け替え</h2>
    <div class="slots">${slots.join('')}</div>
    <h3>セット効果（同じ属性を2つ・3つ装備）</h3>
    <div class="sets">${sets}</div>
    ${combos ? `<h3>コンボ</h3><div class="combos">${combos}</div>` : ''}
    <h3>覚えた術（${R.skills.length}）</h3>
    <div class="stocks">${stock}</div>
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="map">決定</button></div>
  </div>`;
};

// 光の遺物：持っているだけで効く宝。道具（使うと消える）とは性質が違うので画面を分ける
function relicCards(R) {
  return R.relics.map((id, k) => `<div class="relic-card" style="--k:${k}">
    <span class="relic-gem" aria-hidden="true"></span>
    <div><b>${RELICS[id].name}</b><p>${esc(RELICS[id].desc)}</p></div>
  </div>`).join('');
}

SCREENS.relics = () => {
  const R = G.run;
  return `<div class="screen relics">
    ${topBar()}
    <h2>光の遺物 <small>${R.relics.length}</small></h2>
    <p class="note">光の時代に作られた品。持っているだけで、ずっと効き続ける。</p>
    <div class="relic-list">${relicCards(R) || '<p class="muted">まだ遺物はない。深い闇・楔の番人・光の遺物の部屋・油売り・囁きで手に入る。</p>'}</div>
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="map">戻る</button></div>
  </div>`;
};

SCREENS.bag = () => {
  const R = G.run;
  const items = R.items.map((id, i) => `<div class="card item"><div class="card-h"><span class="badge" style="--c:#e3c07a">品</span><b>${ITEMS[id].name}</b>
    ${ITEMS[id].anywhere ? `<button class="btn tiny" data-act="mapItem" data-i="${i}">使う</button>` : ''}</div><p>${esc(ITEMS[id].desc)}</p></div>`).join('');
  const curses = R.curses.map(id => `<div class="card curse"><div class="card-h"><span class="badge" style="--c:#9b6bff">呪</span><b>${CURSES[id].name}</b></div><p>${esc(CURSES[id].desc)}</p></div>`).join('');
  return `<div class="screen">
    ${topBar()}
    <h2>持ち物</h2>
    <p class="note">道具は使うとなくなる。光の遺物は<button class="linkbtn" data-act="go" data-to="relics">遺物の一覧</button>から確認できる。</p>
    <h3>道具（${R.items.length}/${R.itemCap}）</h3><div class="cards">${items || '<p class="muted">まだない</p>'}</div>
    ${curses ? `<h3>呪い</h3><div class="cards">${curses}</div>` : ''}
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="map">戻る</button></div>
  </div>`;
};

SCREENS.stage = () => {
  const R = G.run;
  const S = G.stage;
  const b = S.board;
  const pop = new Set(S.lastCells);
  const hints = new Set(S.hints);
  const fixes = new Set(S.fixes || []);
  const hintArea = new Set(S.hintArea || []);
  const selSkill = UI.sel && UI.sel.kind === 'skill' ? R.skills.find(s => s.uid === UI.sel.id) : null;
  const selItem = UI.sel && UI.sel.kind === 'item' ? ITEMS[R.items[UI.sel.id]] : null;
  const targeting = (selSkill && SKILLS[selSkill.id].target === 'cell') || (selItem && selItem.target === 'cell');

  // 直前の行動の演出イベント（fx.js も同じものを読む）
  const evs = S.fx || [];
  const actEv = [...evs].reverse().find(e => e.t === 'act');
  const clearEv = evs.find(e => e.t === 'clear');
  const chainEv = evs.some(e => e.t === 'chain');
  const origin = actEv ? actEv.origin : null;
  const [cx, cy] = [(b.w - 1) / 2, (b.h - 1) / 2];

  // 番人の理（鼓動・闇の核）が次に起きるまでの手数
  const ruleEvery = S.spec.heartEvery || S.spec.coreEvery || 0;
  const ruleLeft = ruleEvery ? ruleEvery - (S.ruleCount % ruleEvery) : 0;
  const boss = S.kind === 'boss' && G.run.stageData && G.run.stageData.boss ? BOSSES[G.run.stageData.boss] : null;

  const cells = b.cells.map((c, i) => {
    if (c.wall) return '<div class="cell wall"></div>';
    const cls = ['cell', c.dark ? 'dark' : 'lit'];
    if (c.lock) cls.push('lock');
    if (c.seal) cls.push('seal');
    if (c.frozen > 0) cls.push('frozen');
    if (c.shatter) cls.push('shatter');
    if (c.heart) cls.push('heart');
    if (c.core) cls.push('core');
    if (S.ruleMark === i) cls.push('rule-mark');
    if (hints.has(i)) cls.push('hint');
    if (fixes.has(i)) cls.push('fix');
    if (hintArea.has(i)) cls.push('harea');
    let delay = 0;
    if (pop.has(i)) {
      // 灯ったマスは「ふわっと灯る」、闇に戻ったマスは「ふっと消える」。起点から波のように順に
      cls.push(c.dark ? 'pd' : 'pl');
      delay = typeof FX !== 'undefined' ? FX.delayOf(b, i, origin) : 0;
    }
    if (clearEv) {
      // 全灯：盤面の中心から外へ、光の波が走る
      cls.push('cl');
      const [x, y] = xyOf(b, i);
      delay = Math.round(Math.hypot(x - cx, y - cy) * 80);
    }
    if (targeting) cls.push('target');
    return `<button class="${cls.join(' ')}" style="--d:${delay}ms" data-act="cell" data-i="${i}" aria-label="マス${i + 1} ${c.dark ? '闇' : '灯'}">
      ${c.seal ? '<span class="seal-m">封</span>' : ''}${!c.dark ? '<span class="flm"></span>' : ''}${pop.has(i) && c.dark ? '<span class="snuff"></span>' : ''}${c.lock ? '<span class="lock-m"></span>' : ''}${c.frozen > 0 ? `<span class="frz">${c.frozen}</span>` : ''}${c.heart ? `<span class="heart-m">${ruleLeft}</span>` : ''}${c.core ? '<span class="core-m">核</span>' : ''}</button>`;
  }).join('');
  S.lastCells = [];

  const dark = darkCount(b);
  const total = b.cells.filter(c => !c.wall).length;
  const litPct = Math.round(((total - dark) / total) * 100);
  const over = S.moves === 0 && S.mods.stopwatch === 0;
  const tags = [];
  if (b.pattern === 'x') tags.push(`<span class="tag mod">${MODIFIERS.x.name}</span>`);
  if (b.wrap) tags.push(`<span class="tag mod">${MODIFIERS.wrap.name}</span>`);
  if (S.spec.erosion) tags.push(`<span class="tag mod warn">闇の手 ${S.spec.erosion - (S.erosionCount % S.spec.erosion)}手後</span>`);
  if (S.mods.diagonal) tags.push(`<span class="tag buff">斜光×${S.mods.diagonal}</span>`);
  if (S.mods.lance) tags.push(`<span class="tag buff">光槍×${S.mods.lance}</span>`);
  if (S.mods.mirror) tags.push(`<span class="tag buff">影写し×${S.mods.mirror}</span>`);
  if (S.mods.stopwatch) tags.push(`<span class="tag buff">手数不要×${S.mods.stopwatch}</span>`);
  if (S.mods.halo) tags.push(`<span class="tag buff">光環×${S.mods.halo}</span>`);
  if (S.mods.sweep) tags.push(`<span class="tag buff">横薙ぎ×${S.mods.sweep}</span>`);
  if (S.mods.charge) tags.push(`<span class="tag buff">帯電×${S.mods.charge}</span>`);
  if (S.mods.stasis) tags.push(`<span class="tag buff">停滞×${S.mods.stasis}</span>`);
  if (S.flags.bloodstorm) tags.push('<span class="tag buff">血の嵐</span>');
  if (S.spec.heartEvery) tags.push(`<span class="tag rule">鼓動 ${ruleLeft}手後</span>`);
  if (S.spec.coreEvery) tags.push(`<span class="tag rule">核の脈動 ${ruleLeft}手後</span>`);
  if (b.mirrorTap) tags.push('<span class="tag rule">鏡写し</span>');
  if (S.spec.timeLimit) tags.push('<span class="tag rule">刻限</span>');
  if (S.spec.devour) tags.push('<span class="tag rule">貪光</span>');

  const actives = equippedSkills().filter(s => SKILLS[s.id].kind === 'active');
  const passives = equippedSkills().filter(s => SKILLS[s.id].kind === 'passive');
  const skillBtns = actives.map(s => {
    const def = SKILLS[s.id];
    const cost = skillCost(s);
    const block = skillBlockReason(s);
    const limit = def.limit ? def.limit[s.lv - 1] : 0;
    const left = limit ? `<small class="uses">残${limit - (S.uses[s.uid] || 0)}</small>` : '';
    const sel = UI.sel && UI.sel.kind === 'skill' && UI.sel.id === s.uid;
    let costPips = '';
    for (let k = 0; k < cost; k++) costPips += `<i class="${k < S.energy ? 'have' : ''}"></i>`;
    const why = block === '燐が足りない' ? '燐不足' : block === 'この盤面ではもう使えない' ? '使用済' : block ? '不可' : '';
    return `<button class="sk ${sel ? 'sel' : ''} ${block ? 'dim' : 'ready'}" data-act="skill" data-uid="${s.uid}" style="--c:${ELEMENTS[def.el].color}">
      <span class="sk-el">${ELEMENTS[def.el].name}</span>
      <span class="sk-n">${def.name}<small>${s.lv > 1 ? 'Lv' + s.lv : ''}</small></span>
      <span class="sk-c" aria-label="燐${cost}">${costPips}${why ? `<em>${why}</em>` : ''}</span>${left}</button>`;
  }).join('');
  const passiveChips = passives.map(s => `<button class="chip pas" data-act="passiveInfo" data-uid="${s.uid}">${elBadge(SKILLS[s.id].el)}${SKILLS[s.id].name}${s.lv > 1 ? s.lv : ''}</button>`).join('');
  const itemBtns = R.items.map((id, i) => {
    const sel = UI.sel && UI.sel.kind === 'item' && UI.sel.id === i;
    return `<button class="it ${sel ? 'sel' : ''}" data-act="item" data-i="${i}">${ITEMS[id].name}</button>`;
  }).join('');

  // 情報バー：選択中のスキルの説明 / チュートリアル / 手数切れの警告
  let info;
  if (selSkill) {
    const def = SKILLS[selSkill.id];
    const block = skillBlockReason(selSkill);
    info = `<div class="info sel" style="--c:${ELEMENTS[def.el].color}"><div><b>${def.name} Lv${selSkill.lv}</b>（燐${skillCost(selSkill)}）<br>${esc(def.desc(selSkill.lv))}</div>
      ${block ? `<span class="warn-t">${esc(block)}</span>` : def.target === 'cell' ? `<span class="hint-t">対象の${def.needsDark || selSkill.id === 'chainBolt' ? '闇' : 'マス'}をタップ</span>` : '<button class="btn small primary" data-act="fireSel">発動</button>'}
      <button class="x" data-act="cancelSel" aria-label="選択解除">×</button></div>`;
  } else if (selItem) {
    info = `<div class="info sel"><div><b>${selItem.name}</b><br>${esc(selItem.desc)}</div>
      ${selItem.target === 'cell' ? '<span class="hint-t">対象のマスをタップ</span>' : '<button class="btn small primary" data-act="fireSel">使う</button>'}
      <button class="x" data-act="cancelSel" aria-label="選択解除">×</button></div>`;
  } else if (UI.info) {
    info = `<div class="info"><div><b>${esc(UI.info.title)}</b><br>${esc(UI.info.text)}</div><button class="x" data-act="cancelSel" aria-label="閉じる">×</button></div>`;
  } else if (over) {
    info = `<div class="info danger"><div><b>手数切れ</b><br>この先は灯すたびに、ランタンの灯火が${BALANCE.overtimeHp}ずつ削れる。術で決めるか、退くことも考えよう。</div></div>`;
  } else if (boss && !over) {
    // 番人戦：その番人の理と攻略のヒント
    info = `<div class="info rule"><div><b>理：${esc(boss.rule)}</b> ─ ${esc(boss.ruleDesc)}<br><small>${esc(boss.tip)}</small></div></div>`;
  } else if (R.floor === 1 && G.meta.runs <= 1) {
    info = `<div class="info"><div><b>灯し方</b><br>マスをタップすると、そのマスと上下左右の「灯/闇」が入れ替わる。すべてのマスを灯せばクリア。指を置くと入れ替わるマスが光り、盤の外へずらして離せば取り消せる。燐は冒険全体で持ち越す貴重品。術は「ここぞ」で使おう。</div></div>`;
  } else {
    info = `<div class="info muted"><div>術を選ぶと説明が出ます。燐は持ち越し制：クリアで+、最短手数（${S.par}手）以内で灯せばさらに+。</div></div>`;
  }

  return `<div class="screen stage ${S.clearing ? 'clearing' : ''}">
    ${topBar()}
    <div class="stage-h">
      <div class="moves ${over ? 'over' : S.moves <= 2 ? 'low' : ''}"><small>手数</small><b>${S.moves}</b><small>/${S.movesMax}</small></div>
      <div class="energy"><small>燐</small><span class="pips">${pips(S.energy, UI.prevEnergy)}</span></div>
      ${chainMeter(S, chainEv)}
    </div>
    <div class="litbar" aria-label="灯った割合 ${litPct}%"><i style="width:${litPct}%"></i></div>
    <div class="stage-sub">
      <span class="stage-name">${esc(S.name)}${S.waves > 1 ? ` ・ 第${S.wave + 1}幕/${S.waves}` : ''} ・ 闇 残り${dark}</span>
      ${tags.join('')}
    </div>
    <div class="board-wrap">
      <div class="board ${b.mirrorTap ? 'mirror-board' : ''} ${targeting ? 'targeting' : ''} ${actEv && actEv.kind !== 'tap' ? 'fx-skill' : ''}" style="--w:${b.w};--h:${b.h};--fx:${actEv && actEv.el && ELEMENTS[actEv.el] ? ELEMENTS[actEv.el].color : '#bfeaff'}">${cells}</div>
      ${S.clearing ? `<div class="clear-banner"><span>${S.clearing === 'wave' ? '闇が退いた' : S.kind === 'boss' && G.run.floor >= TOTAL_FLOORS ? '頂に、灯' : '全灯'}</span></div>` : ''}
    </div>
    ${info}
    <div class="skills">${skillBtns || '<span class="muted">使える術なし</span>'}</div>
    ${passiveChips || itemBtns ? `<div class="sub-row">${passiveChips}${itemBtns}</div>` : ''}
    <div class="stage-foot">
      <button class="btn ghost small" data-act="reset">リセット</button>
      ${R.relics.length ? `<button class="btn ghost small" data-act="relicInfo">遺物 ${R.relics.length}</button>` : ''}
      ${isFinalBoss() ? '<button class="btn ghost small" disabled>退けない<small>最後の番人</small></button>' : `<button class="btn ghost small" data-act="retreat">退く<small>灯火-${S.kind === 'boss' ? BALANCE.retreatHpBoss : BALANCE.retreatHp}</small></button>`}
    </div>
  </div>`;
};

/** 燐の点。prev より増えた分は「new」で光らせる */
function pips(n, prev) {
  const from = prev == null ? 0 : prev;
  let s = '';
  for (let k = 0; k < energyCap(); k++) {
    const isNew = k < n && k >= from;
    s += `<i class="${k < n ? 'on' : ''} ${isNew ? 'new' : ''}" style="--k:${Math.max(0, k - from)}"></i>`;
  }
  return s + `<b>${n}</b>`;
}

/** 連灯メーター：あと何回で燐が湧くかを、区切りのあるゲージで見せる */
function chainMeter(S, burst) {
  const every = chainEvery();
  const fill = S.chain % every;
  let seg = '';
  for (let k = 0; k < every; k++) seg += `<i class="${k < fill ? 'on' : ''}"></i>`;
  return `<div class="chain ${S.chain ? 'on' : ''} ${burst ? 'burst' : ''}">
    <small>連灯</small><b>${S.chain}</b>
    <span class="cmeter">${seg}</span>
    <small class="cnext">${S.chainPaid >= chainLimit() ? '燐は受取済' : `あと${every - fill}で燐`}</small></div>`;
}

SCREENS.reward = () => {
  const R = G.run;
  const rw = R.reward;
  const step = rw.steps[rw.step];
  const opts = step ? step.options.map((o, i) => {
    const full = o.kind === 'item' && R.items.length >= R.itemCap;
    return `<button class="pick" data-act="pick" data-i="${i}">${optionCard(o)}${full ? '<span class="stock-tag">持ち物と入れ替え</span>' : ''}</button>`;
  }).join('') : '';
  return `<div class="screen reward">
    ${topBar()}
    <h2 class="glow">${esc(rw.title)}</h2>
    ${rw.step === 0 ? `<ul class="lines">${rw.lines.map(l => `<li>${esc(l)}</li>`).join('')}</ul>` : ''}
    ${step ? `<h3>${esc(step.title)}</h3><div class="picks">${opts}</div>
      <div class="bottom-btns"><button class="btn ghost" data-act="skipPick">見送る（油+${BALANCE.skipGold}）</button></div>`
      : `<div class="bottom-btns"><button class="btn primary" data-act="rewardDone">進む</button></div>`}
  </div>`;
};

SCREENS.shop = () => {
  const R = G.run;
  const S = R.shop;
  const buyBtn = (kind, i, price, sold) =>
    `<button class="btn small ${R.gold >= price && !sold ? 'primary' : ''}" data-act="buy" data-kind="${kind}" data-i="${i}" ${sold ? 'disabled' : ''}>${sold ? '売り切れ' : `油${price}`}</button>`;
  const skills = S.skills.map((e, i) => `<div class="ware">${skillCard(e.id, 1, { showUpgrade: true })}${buyBtn('skill', i, e.price, e.sold)}</div>`).join('');
  const items = S.items.map((e, i) => `<div class="ware">${optionCard({ kind: 'item', id: e.id })}${buyBtn('item', i, e.price, e.sold)}</div>`).join('');
  const relic = S.relic ? `<div class="ware">${optionCard({ kind: 'relic', id: S.relic.id })}${buyBtn('relic', 0, S.relic.price, S.relic.sold)}</div>` : '';
  const left = shopRerollsLeft();
  // 引き直した直後だけ、品が並び直る動き
  const fresh = Date.now() - (UI.restockAt || 0) < 500 ? ' restock' : '';
  return `<div class="screen shop">
    ${topBar()}
    <h2>油売り</h2>
    <p class="note">「……蒼い火か。珍しいね。燃やすものなら、なんでも揃ってるよ」 ${UI.shopMsg ? `<b class="warn-t">${esc(UI.shopMsg)}</b>` : ''}</p>
    <div class="reroll-row">
      <button class="btn ghost small" data-act="reroll" ${left > 0 ? '' : 'disabled'}>他の棚を見る <small>残り${left}</small></button>
    </div>
    <h3>術の書</h3><div class="wares${fresh}">${skills}</div>
    <h3>道具・光の遺物</h3><div class="wares${fresh}">${items}${relic}</div>
    <h3>サービス</h3>
    <div class="wares">
      <div class="ware"><div class="card"><div class="card-h"><b>油を注ぐ</b></div><p>灯火を4取り戻す</p></div>${buyBtn('heal', 0, priceOf(BALANCE.prices.heal), S.healSold)}</div>
      ${R.curses.length ? `<div class="ware"><div class="card curse"><div class="card-h"><b>お祓い</b></div><p>呪い「${CURSES[R.curses[0]].name}」を祓う</p></div>${buyBtn('cleanse', 0, priceOf(BALANCE.prices.cleanse), S.cleanseSold)}</div>` : ''}
    </div>
    <div class="bottom-btns sticky"><button class="btn ghost" data-act="go" data-to="loadout">装備</button><button class="btn primary" data-act="leaveShop">店を出る</button></div>
  </div>`;
};

SCREENS.rest = () => {
  const R = G.run;
  const heal = Math.ceil(R.maxHp * BALANCE.restHealRate);
  const ups = R.skills.filter(s => s.lv < 3);
  return `<div class="screen rest">
    ${topBar()}
    <h2>灯の間</h2>
    <p class="note">誰かが遺した小さな燭台に、まだ火が残っている。ここなら少し、息がつける。</p>
    <div class="choices">
      <button class="choice" data-act="restHeal"><b>火に当たる</b><span>灯火を${heal}取り戻す</span></button>
      <button class="choice" data-act="restUpgradeMenu" ${ups.length ? '' : 'disabled'}><b>芯を整える</b><span>術を1つ選んでLv+1</span></button>
    </div>
  </div>`;
};

/** 分かれ道：次の層の候補を、層の特徴と待っている番人つきで並べる */
function branchScreen(R) {
  const opts = branchOptions(R.event.depth);
  const body = R.event.result
    ? `<p class="result">${esc(R.event.result)}</p><div class="bottom-btns"><button class="btn primary" data-act="eventDone">進む</button></div>`
    : `<div class="routes">${opts.map((o, i) => {
      if (!o.route) {
        return `<button class="route fog" data-act="eventOpt" data-i="${i}"><b>霧に任せる</b><span>どちらに進むかは、その時の霧が決める。油+${BALANCE.branchSkipGold}</span></button>`;
      }
      const a = ACTS[o.route];
      const boss = BOSSES[a.boss];
      return `<button class="route" data-act="eventOpt" data-i="${i}">
        <small>第${R.event.depth}層</small><b>${esc(a.name)}</b>
        <span class="route-t">${esc(a.teaser)}</span>
        <span class="route-boss"><em>番人</em>${esc(boss.name)}<i>理：${esc(boss.rule)}</i></span>
        <span class="route-rule">${esc(boss.ruleDesc)}</span>
      </button>`;
    }).join('')}</div>`;
  return `<div class="screen event branch">
    ${topBar()}
    <h2>分かれ道</h2>
    <p class="story">灰に埋もれた道標が、二つの道を指している。蒼いランタンの炎が、どちらにも同じだけ揺れた。選んだ道の先で、別の番人が待っている。</p>
    ${body}
  </div>`;
}

SCREENS.event = () => {
  const R = G.run;
  if (R.event.id === 'branch') return branchScreen(R);
  const ev = EVENTS.find(e => e.id === R.event.id);
  const opts = R.event.result
    ? `<p class="result">${esc(R.event.result)}</p><div class="bottom-btns"><button class="btn primary" data-act="eventDone">進む</button></div>`
    : `<div class="choices">${ev.options.map((o, i) => {
      const ok = !o.cond || o.cond(R);
      return `<button class="choice" data-act="eventOpt" data-i="${i}" ${ok ? '' : 'disabled'}><b>${esc(o.label)}</b></button>`;
    }).join('')}</div>`;
  return `<div class="screen event">
    ${topBar()}
    <h2>${esc(ev.title)}</h2>
    <p class="story">${esc(ev.text)}</p>
    ${opts}
  </div>`;
};

/** 顛末：冒険の物語を1行ずつ浮かべる（タップで早送り → もう一度タップで結果へ） */
function taleScreen(L) {
  const lines = L.tale || [];
  const n = lines.length;
  const afterDawn = L.win && UI.taleBase > 1 && UI.tale === 'play';
  return `<div class="screen tale ${L.win ? 'win' : 'lose'} ${UI.tale === 'all' ? 'skip' : ''} ${afterDawn ? 'after-dawn' : ''}" data-act="taleNext" style="--base:${UI.taleBase}s;--step:${TALE_STEP}s">
    <div class="tale-sky"></div>
    <div class="tale-lantern"><i class="tl-body"></i><i class="tl-flame"></i><i class="tl-glow"></i></div>
    <small class="tale-h">── 冒険の顛末 ──</small>
    <div class="tale-lines">${lines.map((t, k) => `<p style="--k:${k}">${esc(t)}</p>`).join('')}</div>
    <button class="btn primary tale-btn" style="--k:${n}" data-act="taleDone">${L.win ? '夜明けを見届ける' : '結果を見る'}</button>
    <span class="tale-skip">タップで早送り</span>
  </div>`;
}

/** 顛末の行が浮かぶ時刻に合わせて、その行までスクロールする */
let taleTimers = [];
function followTale() {
  taleTimers.forEach(clearTimeout);
  taleTimers = [];
  const items = [...document.querySelectorAll('.tale-lines p, .tale-btn')];
  const passed = Date.now() - UI.taleAt;
  items.forEach((el, k) => {
    const at = (UI.taleBase + k * TALE_STEP) * 1000 + 300 - passed;
    if (at < 0) return;
    taleTimers.push(setTimeout(() => {
      if (!el.isConnected || UI.tale !== 'play') return;
      const r = el.getBoundingClientRect();
      if (r.bottom > window.innerHeight - 12) window.scrollBy({ top: r.bottom - window.innerHeight + 48, behavior: 'smooth' });
    }, at));
  });
}

/** 結果画面の「辿った道」：層ごとに、番人を鎮めた／退いた／そこで倒れた／未踏 */
function trailHtml(L) {
  const R = L.run;
  const beaten = R.stats.beaten || [];
  const fled = R.stats.fled || [];
  const fellAct = L.win ? 0 : actOf(R.fall ? R.fall.floor : Math.max(1, R.floor));
  const steps = [];
  for (let act = 1; act <= BALANCE.acts; act++) {
    const id = routeOf(act, R);
    let st, label, name, boss;
    if (id) { name = ACTS[id].name; boss = BOSSES[ACTS[id].boss].name; } else { name = '？'; boss = '──'; }
    if (id && beaten.includes(ACTS[id].boss)) { st = 'beaten'; label = '鎮めた'; }
    else if (act === fellAct) { st = 'fell'; label = '倒れた'; }
    else if (id && fled.includes(ACTS[id].boss)) { st = 'fled'; label = '退いた'; }
    else { st = 'unseen'; label = '未踏'; }
    steps.push(`<div class="trail-step ${st}"><small>第${act}層</small><b>${esc(name)}</b><span>${esc(boss)}</span><em>${label}</em></div>`);
  }
  return `<div class="trail">${steps.join('<i class="trail-arrow">›</i>')}</div>`;
}

SCREENS.over = () => {
  const L = G.lastRun;
  const R = L.run;
  const M = G.meta;
  if (UI.tale !== 'done') return taleScreen(L);
  const next = UNLOCKS.filter(u => !isUnlocked(u.id) && (!u.req || isUnlocked(u.req))).sort((a, b) => a.cost - b.cost)[0];
  return `<div class="screen over ${L.win ? 'win' : 'lose'}">
    <h2 class="glow">${L.win ? '夜明けの兆し' : '灯火、尽きる'}</h2>
    <h3 class="trail-h">辿った道</h3>
    ${trailHtml(L)}
    <p class="lead">${L.win ? 'より深い夜（夜深）に挑めるようになった。' : `${CHARS[R.charId].name}の灯は、${actInfo(actOf(Math.max(1, R.floor)), R).name} ${localOf(Math.max(1, R.floor))}階で尽きた。`}</p>
    <div class="result-grid">
      <div><small>到達</small><b>${L.cleared}</b><small>階</small></div>
      <div><small>退けた番人</small><b>${R.stats.bosses}</b></div>
      <div><small>最大連灯</small><b>${R.stats.bestChain}</b></div>
      <div><small>タップ</small><b>${R.stats.taps}</b></div>
      <div><small>術の使用</small><b>${R.stats.skills}</b></div>
      <div><small>陽の欠片</small><b class="gold-t">+${L.shards}</b></div>
    </div>
    ${R.daily ? `<p class="note">今宵の塔 最高記録：${M.daily.best}階</p>` : ''}
    <div class="panel">
      <div class="panel-h"><b>陽の欠片 ${M.shards}</b></div>
      ${next ? `<p>${M.shards >= next.cost ? `「${esc(next.name)}」を残り火の里で解放できる！` : `次の解放「${esc(next.name)}」まで あと${next.cost - M.shards}`}</p>
        <div class="bar long"><i style="width:${Math.min(100, (M.shards / next.cost) * 100)}%"></i></div>` : '<p>すべて解放済み</p>'}
    </div>
    <h3>最後に宿していた術</h3>
    <div class="chips">${R.equipped.map(uid => R.skills.find(s => s.uid === uid)).filter(Boolean).map(s => `<span class="chip">${elBadge(SKILLS[s.id].el)}${SKILLS[s.id].name}<small>${s.lv}</small></span>`).join('')}
</div>
    ${R.relics.length ? `<h3>持っていた光の遺物</h3><div class="chips">${R.relics.map(id => `<span class="chip relic"><i class="gem"></i>${RELICS[id].name}</span>`).join('')}</div>` : ''}
    <div class="bottom-btns">
      <button class="btn" data-act="go" data-to="lab">残り火の里へ</button>
      <button class="btn primary" data-act="go" data-to="chars">もう一度、塔へ</button>
    </div>
    <div class="row-btns">
      <button class="btn ghost small" data-act="taleAgain">顛末をもう一度</button>
      <button class="btn ghost small" data-act="go" data-to="title">タイトルへ</button>
    </div>
  </div>`;
};

SCREENS.lab = () => {
  const M = G.meta;
  const rows = UNLOCKS.map(u => {
    const done = isUnlocked(u.id);
    const reqOk = !u.req || isUnlocked(u.req);
    let desc = '';
    if (u.type === 'char') desc = CHARS[u.target].desc;
    if (u.type === 'skill') desc = SKILLS[u.target].desc(1);
    return `<div class="labrow ${done ? 'done' : ''}">
      <div><b>${esc(u.name)}</b>${desc ? `<small>${esc(desc)}</small>` : ''}</div>
      ${done ? '<span class="tag">解放済み</span>' : `<button class="btn small ${M.shards >= u.cost && reqOk ? 'primary' : ''}" data-act="unlock" data-id="${u.id}" ${reqOk ? '' : 'disabled'}>欠片 ${u.cost}</button>`}
    </div>`;
  }).join('');
  return `<div class="screen">
    <h2>残り火の里</h2>
    <p class="note">塔の麓で、人々が小さな火を守って暮らす里。塔から持ち帰った「陽の欠片」を捧げると、里の人々が新しい灯芯や術を授けてくれる。欠片は到達した階・退けた番人・深い闇の数で増える。</p>
    <p class="big-num">陽の欠片 <b>${M.shards}</b></p>
    <div class="labrows">${rows}</div>
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="title">戻る</button></div>
  </div>`;
};

SCREENS.codex = () => {
  const D = G.meta.discovered;
  const tab = UI.codexTab;
  let body = '';
  if (tab === 'skills') {
    body = Object.keys(SKILLS).map(id => D.skills.includes(id) ? skillCard(id, 1)
      : `<div class="card unknown"><div class="card-h">${elBadge(SKILLS[id].el)}<b>？？？</b></div><p>まだ出会っていない</p></div>`).join('');
  } else if (tab === 'relics') {
    body = Object.keys(RELICS).map(id => D.relics.includes(id) ? optionCard({ kind: 'relic', id })
      : '<div class="card unknown"><div class="card-h"><b>？？？</b></div><p>まだ出会っていない</p></div>').join('');
  } else {
    body = COMBOS.map(c => D.combos.includes(c.id)
      ? `<div class="card combo"><div class="card-h"><b>${c.name}</b></div><div class="card-meta">${SKILLS[c.a].name} ＋ ${SKILLS[c.b].name}</div><p>${esc(c.desc)}</p></div>`
      : `<div class="card unknown"><div class="card-h"><b>？？？</b></div><p>2つの術を同時に宿すと見つかる</p></div>`).join('');
  }
  const total = Object.keys(SKILLS).length + Object.keys(RELICS).length + COMBOS.length;
  const found = D.skills.length + D.relics.length + D.combos.length;
  return `<div class="screen">
    <h2>図鑑 <small>${found}/${total}</small></h2>
    <div class="pills">
      <button class="pill ${tab === 'skills' ? 'sel' : ''}" data-act="codexTab" data-tab="skills">術 ${D.skills.length}/${Object.keys(SKILLS).length}</button>
      <button class="pill ${tab === 'relics' ? 'sel' : ''}" data-act="codexTab" data-tab="relics">遺物 ${D.relics.length}/${Object.keys(RELICS).length}</button>
      <button class="pill ${tab === 'combos' ? 'sel' : ''}" data-act="codexTab" data-tab="combos">コンボ ${D.combos.length}/${COMBOS.length}</button>
    </div>
    <div class="cards">${body}</div>
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="title">戻る</button></div>
  </div>`;
};

SCREENS.howto = () => `<div class="screen howto">
  <h2>遊び方</h2>
  <div class="how">
    <h3>1. 闇を灯す</h3>
    <p>マスをタップすると、<b>そのマスと上下左右</b>の「灯」と「闇」が入れ替わります。盤面の<b>すべてのマスを灯せば</b>その部屋は「全灯」。</p>
    <div class="mini">${miniDemo()}</div>
    <p>マスに指を置くと、入れ替わるマスが光ります。指を離すと確定、<b>盤面の外まで指をずらして離せば取り消し</b>です。</p>
    <h3>2. 手数と灯火</h3>
    <p>タップには<b>手数</b>が必要です。手数が尽きても灯すことはできますが、そのたびにランタンの<b>灯火</b>（体力）が削れます。灯火が0になると、冒険は終わり。</p>
    <h3>3. 術と燐</h3>
    <p>術（スキル）は手数を使わず、<b>燐</b>を燃やして使います。燐は<b>冒険全体で持ち越す</b>貴重品で、ステージの中ではほとんど湧きません。</p>
    <p>燐を得る主な方法は、<b>ステージをクリアすること</b>。さらに、盤面を<b>最短手数以内</b>で灯しきると「無駄のない灯し」として、その場で燐が湧きます（番人戦なら幕ごと）。タップで闇を続けて減らす「連灯」でも、1ステージに1度だけ燐が湧きます。灯の間で火に当たっても回復します。</p>
    <p>つまり、<b>腕前で燐を稼ぎ、詰まったときや強敵で術を切る</b>のが基本の流れです。</p>
    <p>塔を登るほど、ふつうのタップでは<b>絶対に灯しきれない盤面</b>が現れます。封じられた闇（「封」）、錠（タップ不可）、×字の法則、輪廻の回廊、闇の手……。術で法則をねじ曲げて、押し通りましょう。「封」は<b>先に破ってから</b>タップすると、最短手数で解ける形に戻ります。</p>
    <h3>4. 付け替えと組み合わせ</h3>
    <p>宿せる術は4つまで（増やせます）。同じ属性を2つ・3つ宿すと<b>セット効果</b>、特定の2つを組み合わせると<b>コンボ</b>が起こります。同じ術をもう一度覚えるとレベルアップ。</p>
    <h3>5. 分かれ道と楔の番人</h3>
    <p>囁きの部屋が<b>「分かれ道」</b>になっていることがあります。選んだ道によって、次に進む<b>層</b>と、その奥で待つ<b>楔の番人</b>が変わります。選ばなければ、道は霧が決めます。</p>
    <p>番人はそれぞれ固有の<b>「理（ことわり）」</b>を持ちます。心臓が脈打つ、すべてが鏡写しになる、手数切れで時が戻る……。扉に書かれた理を読んで、備えてから挑みましょう。最後の番人からは退けません。</p>
    <h3>6. 何度でも</h3>
    <p>冒険は<b>いつでも中断できます</b>。アプリを閉じても、次に開いたとき「続きから」で盤面の途中から再開できます。</p>
    <p>灯火が尽きても、塔で拾った「陽の欠片」は持ち帰れます。<b>残り火の里</b>に捧げると新しい灯芯や術が手に入ります。日付ごとに同じ塔へ挑める「今宵の塔」も。</p>
  </div>
  <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="title">わかった</button></div>
</div>`;

// はじまりの物語（初回起動時と、タイトルの「はじまり」から）
SCREENS.prologue = () => `<div class="screen prologue">
  <div class="pro-lantern" aria-hidden="true">${titleTower()}</div>
  <div class="lore">${LORE.prologue.map((t, k) => `<p style="animation-delay:${0.4 + k * 1.1}s">${esc(t)}</p>`).join('')}</div>
  <div class="bottom-btns"><button class="btn primary" data-act="prologueDone" style="animation-delay:1.6s">導きに従う</button></div>
</div>`;

function miniDemo() {
  // 3×3 で中央をタップした例
  const before = [0, 1, 0, 1, 1, 1, 0, 1, 0];
  // 1 = 闇、0 = 灯。中央をタップすると十字の5マスが入れ替わって、すべて灯る
  const cell = v => `<i class="${v ? '' : 'lit'}"></i>`;
  return `<div class="minib">${before.map(cell).join('')}</div><span>中央をタップ →</span><div class="minib">${before.map(() => cell(0)).join('')}</div>`;
}

// ============================================================
// モーダル（確認ダイアログ）
// ============================================================
function openModal(m) { UI.modal = m; renderModal(); }

/**
 * 道具を持ちきれないとき：どれを手放して入れ替えるかを選ぶ。
 *   newId  : 新しく手に入れる道具
 *   onSwap : 手放す道具の番号を受け取る（その番号の場所に新しい道具が入る）
 *   note   : 買い物なら値段など、補足
 * 「その場で使える道具」（灯油の小瓶）は、手放す代わりに使って空けることもできる
 */
function itemSwapModal(newId, onSwap, note = '', { onCancel = null, sticky = false } = {}) {
  const R = G.run;
  const it = ITEMS[newId];
  const held = R.items.map(id => `<li><b>${ITEMS[id].name}</b><small>${esc(ITEMS[id].desc)}</small></li>`).join('');
  const buttons = [];
  R.items.forEach((id, i) => {
    if (ITEMS[id].anywhere) buttons.push({ label: `${ITEMS[id].name}をここで使う`, fn: () => { healRun(3); toast('灯火+3', 'good'); onSwap(i); } });
    buttons.push({ label: `${ITEMS[id].name}を手放す`, fn: () => onSwap(i) });
  });
  buttons.push({ label: `${it.name}をあきらめる`, fn: () => onCancel && onCancel() });
  openModal({
    cls: 'swap',
    title: `持ち物がいっぱい（${R.items.length}/${R.itemCap}）`,
    body: `<div class="swap-new"><small>新しい道具${note ? `・${esc(note)}` : ''}</small><b>${it.name}</b><p>${esc(it.desc)}</p></div>
      <p class="swap-q">入れ替えるなら、手放す道具を選ぶ</p><ul class="swap-held">${held}</ul>`,
    buttons,
    // 囁きの部屋などで手に入れた道具は、背景を押して閉じても、もう一度尋ねる
    onClose: sticky ? () => showPendingItems() : null,
  });
}

/** 判断待ちの道具（持ちきれなかった分）があれば、入れ替えを尋ねる */
function showPendingItems() {
  const R = G.run;
  if (!R || !R.pendingItems || !R.pendingItems.length || UI.modal) return;
  itemSwapModal(R.pendingItems[0], k => { resolvePendingItem(k); sfx('buy'); render(); }, '持ちきれない', {
    onCancel: () => { resolvePendingItem(null); render(); },
    sticky: true,
  });
}
function closeModal() { UI.modal = null; renderModal(); }

function renderModal() {
  const box = $('#modal');
  if (!box) return;
  if (!UI.modal) { box.innerHTML = ''; box.className = ''; return; }
  const m = UI.modal;
  box.className = 'show';
  box.innerHTML = `<div class="modal-bg" data-act="modalClose"></div>
    <div class="modal-card ${m.cls || ''}" role="dialog" aria-modal="true">
      <h3>${esc(m.title)}</h3>
      <div class="modal-body">${m.body}</div>
      <div class="modal-btns">${m.buttons.map((b, i) => `<button class="btn ${b.primary ? 'primary' : 'ghost'}" data-act="modalBtn" data-i="${i}">${esc(b.label)}</button>`).join('')}</div>
    </div>`;
}

// ============================================================
// 描画
// ============================================================
let clearTimer = null;

function render() {
  const app = $('#app');
  // 進行状況に合わせて画面を自動で切り替える
  if (G.run) {
    const p = G.run.phase;
    if (p === 'over') UI.screen = 'over';
    else if (p === 'stage' && G.stage) UI.screen = 'stage';
    else if (['reward', 'shop', 'rest', 'event'].includes(p)) {
      if (!(UI.screen === 'loadout' && p === 'shop')) UI.screen = p;
    } else if (p === 'map' && !['map', 'loadout', 'bag', 'relics', 'title'].includes(UI.screen)) UI.screen = 'map';
  }
  // 盤面の途中経過を、操作のたびに保存する（電話や通知で中断されても続きから遊べるように）
  if (UI.screen === 'stage' && G.run && G.run.phase === 'stage' && G.stage && !G.stage.done) saveRun();
  // 冒険が終わった瞬間：直前の盤面を使って、倒れる／夜明けの演出を出し、顛末を始める
  if (UI.screen === 'over' && app.dataset.screen !== 'over' && G.lastRun) {
    const board = app.dataset.screen === 'stage' ? app.querySelector('.board') : null;
    UI.tale = 'play';
    UI.taleAt = Date.now();
    UI.taleBase = 0.6;
    if (board && !FX.reduce) {
      if (G.lastRun.win) FX.dawn(board); else FX.fall(board);
      UI.taleBase = 3.0;
    }
  }
  // 場面に合わせて曲を変える（結末は、倒れる／夜明けの演出が終わるころに始める）
  const [song, lv] = sceneMusic();
  BGM.set(song, lv, UI.screen === 'over' && app.dataset.screen !== 'over' && UI.taleBase > 1 ? { delay: 2.4, fadeOut: 0.8, fadeIn: 2.5 } : {});
  const fn = SCREENS[UI.screen] || SCREENS.title;
  app.innerHTML = fn();
  // 画面が切り替わったときだけフェードインさせる（タップのたびにちらつかないように）
  if (app.dataset.screen !== UI.screen) app.firstElementChild?.classList.add('enter');
  app.dataset.screen = UI.screen;
  renderModal();
  // 持ちきれなかった道具があれば、入れ替えるかどうかを尋ねる（パズル中は邪魔しない）
  if (G.run && G.run.pendingItems && G.run.pendingItems.length && UI.screen !== 'stage' && UI.screen !== 'over') showPendingItems();

  // 灯火が減った／増えたら、画面の縁を色づける
  if (G.run && G.run.phase !== 'over') {
    if (UI.prevHp != null && G.run.hp < UI.prevHp) FX.hurt();
    else if (UI.prevHp != null && G.run.hp > UI.prevHp) FX.heal();
    UI.prevHp = G.run.hp;
  } else UI.prevHp = null;
  UI.prevEnergy = UI.screen === 'stage' && G.stage ? G.stage.energy : null;
  // 階が変わった（＝次の階・次の層へ進んだ）ら、移行の演出を出す
  if (G.run && G.run.phase !== 'over') {
    if (UI.lastFloor != null && G.run.floor !== UI.lastFloor) FX.floorChange(G.run.floor);
    UI.lastFloor = G.run.floor;
  }
  FX.afterRender();
  // 顛末：行が浮かぶたびに、その行が画面に入るようにスクロールする（小さい画面向け）
  if (UI.screen === 'over' && UI.tale === 'play') followTale();
  // 番人を鎮めた直後（報酬画面に移ったところ）で、撃破の幕を出す
  if (G.bossDown && UI.screen === 'reward') {
    const b = G.bossDown;
    G.bossDown = null;
    FX.bossDown(b.id, b.act);
  }

  // クリア演出のあと、自動で次へ進む
  if (UI.screen === 'stage' && G.stage && G.stage.clearing && !clearTimer) {
    clearTimer = setTimeout(() => {
      clearTimer = null;
      UI.sel = null;
      continueAfterClear();
      render();
      window.scrollTo(0, 0);
    }, G.stage.clearing === 'wave' ? 900 : G.stage.kind === 'boss' ? (G.run.floor >= TOTAL_FLOORS ? 2200 : 1700) : 1300);
  }
}

function go(screen) {
  UI.screen = screen;
  UI.sel = null;
  UI.info = null;
  UI.shopMsg = '';
  if (screen === 'map' && G.run && G.run.phase === 'shop') { UI.screen = 'shop'; }
  render();
  window.scrollTo(0, 0);
}

// ============================================================
// 操作（data-act の名前 → 処理）
// ============================================================
const ACTIONS = {
  go: d => {
    // 終わったランの画面から離れるときは、ランを片付ける
    if (G.run && G.run.phase === 'over') { G.run = null; G.stage = null; }
    if (d.to === 'title' && G.run) { saveRun(); G.stage = null; G.run = null; }
    go(d.to);
  },
  // 顛末：1回目のタップで残りの行を一度に出し、全部出ていたら結果画面へ
  taleNext: () => {
    const L = G.lastRun;
    const total = (UI.taleBase + (L.tale.length + 1) * TALE_STEP) * 1000;
    if (UI.tale === 'play' && Date.now() - UI.taleAt < total) UI.tale = 'all';
    else UI.tale = 'done';
    render();
  },
  taleDone: () => { UI.tale = 'done'; render(); window.scrollTo(0, 0); },
  taleAgain: () => { UI.tale = 'play'; UI.taleAt = Date.now(); UI.taleBase = 0.6; render(); window.scrollTo(0, 0); },
  // 音量：タップするたびに 切→小→中→大→切… と切り替える（data-l があればその段階にする）
  vol: d => {
    const st = G.meta.settings;
    st[d.k] = d.l != null ? Number(d.l) : (st[d.k] + 1) % VOL_LEVELS.length;
    saveMeta();
    unlockAudio();
    BGM.refresh();
    if (d.k === 'se') sfx('pick');
    if (UI.modal && UI.modal.sound) soundMenu(); else render();
  },
  soundMenu: () => soundMenu(),
  continue: () => {
    const saved = loadRun();
    if (!saved) return;
    G.run = saved;
    if (!saved.route) saved.route = ['ash', 'mirror', 'night']; // ルート分岐より前の古いセーブ
    if (saved.energy == null) saved.energy = BALANCE.startEnergy; // 燐を持ち越す前の古いセーブ
    UI.lastFloor = saved.floor; // 続きからは演出なし
    if (saved.phase === 'stage' && resumeStage()) toast('盤面の続きから', '');
    go(saved.phase === 'stage' ? 'stage' : saved.phase);
  },
  daily: () => {
    const start = () => { newRun({ charId: 'apprentice', asc: 0, daily: true }); UI.lastFloor = 0; go('map'); };
    if (loadRun()) {
      openModal({ title: '今宵の塔', body: '<p>進行中の冒険は失われます。よろしいですか？</p>', buttons: [{ label: 'やめる' }, { label: '挑戦する', primary: true, fn: start }] });
    } else start();
  },
  pickChar: d => { UI.charId = d.id; render(); },
  pickAsc: d => { UI.asc = Number(d.i); render(); },
  startRun: () => {
    const start = () => { newRun({ charId: UI.charId, asc: UI.asc, daily: false }); UI.lastFloor = 0; go('map'); };
    if (loadRun()) {
      openModal({ title: '塔へ挑む', body: '<p>進行中の冒険は失われます。よろしいですか？</p>', buttons: [{ label: 'やめる' }, { label: '塔へ', primary: true, fn: start }] });
    } else start();
  },
  room: d => {
    UI.sel = null; UI.info = null;
    enterRoom(Number(d.i));
    render();
    window.scrollTo(0, 0);
  },
  equip: d => {
    const before = activeCombos().length;
    if (!equip(Number(d.uid))) toast('装備枠がいっぱい。先に外してください', 'warn');
    else if (activeCombos().length > before) toast('コンボ発動！', 'good');
    sfx('ui');
    saveRun(); render();
  },
  unequip: d => { unequip(Number(d.uid)); sfx('ui'); saveRun(); render(); },
  mapItem: d => {
    const i = Number(d.i);
    const id = G.run.items[i];
    if (id === 'potion') { healRun(3); G.run.items.splice(i, 1); toast('灯火+3', 'good'); saveRun(); render(); }
  },
  abandon: () => openModal({
    title: '灯を手放す', body: '<p>この冒険を終了します。陽の欠片は到達階に応じて持ち帰れます。</p>',
    buttons: [{ label: 'やめる' }, { label: '終了する', primary: true, fn: () => { endRun(false, 'abandon'); go('over'); } }],
  }),

  // ---- ステージ ----
  cell: d => {
    const i = Number(d.i);
    if (UI.sel) {
      if (UI.sel.kind === 'skill') {
        const inst = G.run.skills.find(s => s.uid === UI.sel.id);
        if (inst && SKILLS[inst.id].target === 'cell') {
          if (useSkill(inst.uid, i)) UI.sel = null;
          render();
          return;
        }
      } else if (UI.sel.kind === 'item') {
        const it = ITEMS[G.run.items[UI.sel.id]];
        if (it && it.target === 'cell') {
          if (useItem(UI.sel.id, i)) UI.sel = null;
          render();
          return;
        }
      }
      UI.sel = null;
    }
    UI.info = null;
    tapCell(i);
    render();
  },
  skill: d => {
    const uid = Number(d.uid);
    UI.info = null;
    if (UI.sel && UI.sel.kind === 'skill' && UI.sel.id === uid) UI.sel = null;
    else UI.sel = { kind: 'skill', id: uid };
    sfx('ui');
    render();
  },
  item: d => {
    const i = Number(d.i);
    UI.info = null;
    if (UI.sel && UI.sel.kind === 'item' && UI.sel.id === i) UI.sel = null;
    else UI.sel = { kind: 'item', id: i };
    render();
  },
  fireSel: () => {
    if (!UI.sel) return;
    if (UI.sel.kind === 'skill') { if (useSkill(UI.sel.id, null)) UI.sel = null; }
    else if (useItem(UI.sel.id, null)) UI.sel = null;
    render();
  },
  cancelSel: () => { UI.sel = null; UI.info = null; render(); },
  passiveInfo: d => {
    const s = G.run.skills.find(x => x.uid === Number(d.uid));
    UI.sel = null;
    UI.info = { title: `${SKILLS[s.id].name} Lv${s.lv}（常時発動）`, text: SKILLS[s.id].desc(s.lv) };
    render();
  },
  reset: () => openModal({
    title: '盤面リセット', body: '<p>盤面を最初の状態に戻します。<b>使った手数と燐は戻りません。</b></p>',
    buttons: [{ label: 'やめる' }, { label: 'リセット', primary: true, fn: () => { resetBoard(); sfx('rewind'); UI.sel = null; render(); } }],
  }),
  retreat: () => {
    const cost = G.stage.kind === 'boss' ? BALANCE.retreatHpBoss : BALANCE.retreatHp;
    openModal({
      title: '退く', body: `<p>灯火を${cost}失い、報酬なしで次の階へ進みます。${G.run.hp <= cost ? '<br><b class="warn-t">このままだと倒れます！</b>' : ''}</p>`,
      buttons: [{ label: 'やめる' }, { label: '退く', primary: true, fn: () => { retreatStage(); UI.sel = null; render(); window.scrollTo(0, 0); } }],
    });
  },

  // ---- 報酬・店・休憩・イベント ----
  pick: d => {
    const i = Number(d.i);
    const done = () => { sfx('buy'); render(); window.scrollTo(0, 0); };
    if (pickReward(i) === false) {
      const opt = G.run.reward.steps[G.run.reward.step].options[i];
      itemSwapModal(opt.id, k => { pickReward(i, k); done(); });
      return;
    }
    done();
  },
  skipPick: () => { skipReward(); render(); window.scrollTo(0, 0); },
  rewardDone: () => { finishRoom(); render(); window.scrollTo(0, 0); },
  buy: d => {
    const err = shopBuy(d.kind, Number(d.i));
    if (err === 'アイテムがいっぱい') {
      const e = G.run.shop.items[Number(d.i)];
      itemSwapModal(e.id, k => { shopBuy('item', Number(d.i), k); UI.shopMsg = ''; sfx('buy'); render(); }, `油${e.price}で買う`);
      return;
    }
    UI.shopMsg = err || '';
    if (!err) sfx('buy');
    render();
  },
  reroll: () => {
    const err = shopReroll();
    UI.shopMsg = err || '';
    if (!err) UI.restockAt = Date.now();
    render();
  },
  leaveShop: () => { UI.shopMsg = ''; finishRoom(); render(); window.scrollTo(0, 0); },
  restHeal: () => { restHeal(); render(); window.scrollTo(0, 0); },
  restUpgradeMenu: () => {
    const ups = G.run.skills.filter(s => s.lv < 3);
    openModal({
      title: '整える術を選ぶ',
      body: `<div class="modal-list">${ups.map(s => `<button class="pick" data-act="restUpgrade" data-uid="${s.uid}">${skillCard(s.id, s.lv, { showUpgrade: true })}</button>`).join('')}</div>`,
      buttons: [{ label: 'やめる' }],
    });
  },
  restUpgrade: d => { closeModal(); restUpgrade(Number(d.uid)); sfx('buy'); render(); window.scrollTo(0, 0); },
  eventOpt: d => { eventChoose(Number(d.i)); render(); },
  eventDone: () => { finishRoom(); render(); window.scrollTo(0, 0); },

  // ---- メタ ----
  unlock: d => {
    const err = buyUnlock(d.id);
    if (err) toast(err, 'warn'); else { toast('里の人々が、新しい灯を授けてくれた', 'good'); sfx('buy'); }
    render();
  },
  codexTab: d => { UI.codexTab = d.tab; render(); },
  relicInfo: () => openModal({
    title: `光の遺物（${G.run.relics.length}）`,
    body: `<div class="relic-list">${relicCards(G.run)}</div>`,
    buttons: [{ label: '閉じる', primary: true }],
  }),
  prologueDone: () => {
    // 初めての人は、物語のあと遊び方へ
    if (!G.meta.seenHowto) { G.meta.seenHowto = true; saveMeta(); go('howto'); } else go('title');
  },

  // ---- モーダル ----
  modalClose: () => { const m = UI.modal; closeModal(); if (m && m.onClose) m.onClose(); },
  modalBtn: d => {
    const b = UI.modal && UI.modal.buttons[Number(d.i)];
    closeModal();
    if (b && b.fn) b.fn();
  },
};

// ボタンごとの効果音（書いていないボタンは、ごく小さな「カチッ」）
const ACT_SFX = {
  room: 'select', startRun: 'select', continue: 'select', daily: 'select',
  pick: 'pick', restHeal: 'heal', pickChar: 'pick', reroll: 'restock',
  eventOpt: () => (G.run && G.run.event && G.run.event.id === 'branch' ? 'branch' : 'pick'),
};
// 自分で音を鳴らすボタン・音のいらない操作
const NO_UI_SFX = new Set(['cell', 'skill', 'unequip', 'buy', 'restUpgrade', 'unlock', 'vol', 'taleNext', 'modalClose', 'fireSel']);

// ------------------------------------------------------------
// タップの予告（押す前に分かる）
//   指を置く   → 反転するマスを光らせる（闇→灯は蒼く、灯→闇は暗く）
//   指をずらす → 予告も一緒に動く（狙い直せる）
//   指を離す   → そのマスをタップ（確定）
//   盤面の外へずらして離す → 取り消し（誤タップの防止）
// パソコンでは、マウスを乗せるだけで予告が出る
// ------------------------------------------------------------
const PV = { id: null, i: -1, committedAt: 0 };

/** 指の位置にあるマス。マスとマスのすき間なら -2（盤面の上）、盤面の外なら -1 */
function cellAt(x, y) {
  const el = document.elementFromPoint(x, y);
  const c = el && el.closest('.board .cell[data-act=cell]');
  if (c) return Number(c.dataset.i);
  return el && el.closest('.board') ? -2 : -1;
}

function showPreview(i) {
  clearPreview();
  const board = $('.board');
  if (!board || i < 0 || !G.stage || G.stage.clearing) return;
  const origin = board.querySelector(`[data-i="${i}"]`);
  if (origin) origin.classList.add('pv-origin');
  board.classList.add('previewing');
  // 術・道具でマスを狙っているときは、狙うマスだけを示す（効果は術の説明のとおり）
  if (UI.sel) return;
  tapPreview(i).forEach(j => {
    const el = board.querySelector(`[data-i="${j}"]`);
    if (el) el.classList.add(G.stage.board.cells[j].dark ? 'pv-on' : 'pv-off');
  });
}

function clearPreview() {
  document.querySelectorAll('.board .pv-on, .board .pv-off, .board .pv-origin').forEach(el => el.classList.remove('pv-on', 'pv-off', 'pv-origin'));
  const board = $('.board');
  if (board) board.classList.remove('previewing');
}

function bindPreview() {
  document.addEventListener('pointerdown', e => {
    if (UI.screen !== 'stage' || !G.stage || UI.modal) return;
    const c = e.target.closest('.board .cell[data-act=cell]');
    if (!c || (e.pointerType === 'mouse' && e.button !== 0)) return;
    PV.id = e.pointerId;
    PV.i = Number(c.dataset.i);
    showPreview(PV.i);
  });
  document.addEventListener('pointermove', e => {
    if (UI.screen !== 'stage' || !G.stage) return;
    if (PV.id === null) {
      // マウスを乗せているだけ：その場の予告
      if (e.pointerType === 'mouse') { const j = Math.max(-1, cellAt(e.clientX, e.clientY)); if (j !== PV.i) { PV.i = j; showPreview(j); } }
      return;
    }
    if (e.pointerId !== PV.id) return;
    const j = cellAt(e.clientX, e.clientY);
    if (j === -2) return; // すき間の上では、直前のマスの予告のまま
    if (j !== PV.i) { PV.i = j; showPreview(j); }
  });
  const end = (e, commit) => {
    if (PV.id === null || e.pointerId !== PV.id) return;
    let i = commit ? cellAt(e.clientX, e.clientY) : -1;
    if (i === -2) i = PV.i; // すき間で離した → 直前のマス
    PV.id = null;
    PV.i = -1;
    clearPreview();
    // 確定でも取消でも、直後にブラウザが送ってくる click は無視する（二重押し・取消の素通りを防ぐ）
    PV.committedAt = Date.now();
    if (i >= 0) ACTIONS.cell({ i });
    else if (commit) toast('タップを取り消した', '');
  };
  document.addEventListener('pointerup', e => end(e, true));
  document.addEventListener('pointercancel', e => end(e, false));
}

function bindUI() {
  bindPreview();
  // スマホは「画面に触れた瞬間」でないと音を出せないので、最初に触れたときに音の準備をする
  const unlock = () => unlockAudio();
  // アプリが裏に回る・閉じられるときにも保存する
  const stash = () => { if (G.run && G.run.phase !== 'over') saveRun(); };
  document.addEventListener('visibilitychange', () => { if (document.hidden) stash(); });
  window.addEventListener('pagehide', stash);
  document.addEventListener('pointerdown', unlock);
  document.addEventListener('keydown', unlock);
  document.addEventListener('click', e => {
    unlockAudio();
    const el = e.target.closest('[data-act]');
    if (!el || el.disabled) return;
    const act = el.dataset.act;
    // マスのタップは、指を離したとき（予告の確定）にもう処理している
    if (act === 'cell' && Date.now() - PV.committedAt < 600) return;
    const fn = ACTIONS[act];
    if (!NO_UI_SFX.has(act)) {
      const s = ACT_SFX[act];
      sfx(typeof s === 'function' ? s() : s || 'ui');
    }
    if (fn) fn(el.dataset, el);
  });
}

/** 音の設定（冒険の途中でも変えられるように、地図画面から開く） */
function soundMenu() {
  const st = G.meta.settings;
  const row = (k, label) => `<div class="vol-row"><span>${label}</span><div class="vol-btns">${VOL_NAMES.map((n, l) =>
    `<button class="btn small ${st[k] === l ? 'primary' : 'ghost'}" data-act="vol" data-k="${k}" data-l="${l}">${n}</button>`).join('')}</div></div>`;
  openModal({
    sound: true,
    title: '音の設定',
    body: `${row('bgm', '音楽')}${row('se', '効果音')}<p class="note">音楽は場面ごとに変わります。盤面に入ると、層の曲に太鼓や低音が加わります。</p>`,
    buttons: [{ label: '閉じる', primary: true }],
  });
}

/** 今の場面に合う曲を選ぶ。[曲の名前, 強さ] */
function sceneMusic() {
  const s = UI.screen;
  if (s === 'over' && G.lastRun) return [G.lastRun.win ? 'dawn' : 'requiem', 0];
  if (['chars', 'lab', 'codex'].includes(s)) return ['village', 0];
  if (!G.run || ['title', 'prologue', 'howto'].includes(s)) return ['title', 0];
  const R = G.run;
  const route = routeOf(actOf(Math.max(1, R.floor)), R) || 'ash';
  if (s === 'stage' && G.stage) {
    if (G.stage.kind === 'boss' && R.stageData && R.stageData.boss) return ['boss_' + R.stageData.boss, G.stage.moves === 0 ? 3 : 1];
    const lv = G.stage.moves === 0 && G.stage.mods.stopwatch === 0 ? 3 : G.stage.kind === 'elite' ? 2 : 1;
    return [route, lv];
  }
  if (s === 'shop') return ['shop', 0];
  if (s === 'rest') return ['rest', 0];
  if (s === 'event') return ['event', R.event && R.event.id === 'branch' ? 1 : 0];
  return [route, 0];
}
