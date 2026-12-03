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
};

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
  return `<div class="hp" aria-label="HP ${R.hp}/${R.maxHp}">
    <span class="lbl">HP</span>
    <span class="bar"><i style="width:${pct}%"></i></span>
    <b>${R.hp}<small>/${R.maxHp}</small></b></div>`;
}

function topBar() {
  const R = G.run;
  const act = actOf(Math.min(R.floor, TOTAL_FLOORS));
  const local = localOf(Math.min(R.floor, TOTAL_FLOORS));
  return `<header class="top">
    ${hpBar()}
    <div class="gold"><span class="coin"></span>${R.gold}</div>
    <div class="floor">第${act}層 <b>${local}</b>/${BALANCE.floorsPerAct}</div>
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
      ${upgrade ? '<span class="tag up">強化</span>' : ''}
    </div>
    <div class="card-meta">${def.kind === 'active' ? `◆${def.cost[showLv - 1]}` : '常時'} ・ ${RARITY_NAME[def.rarity]}${def.target === 'cell' ? ' ・ マス指定' : ''}</div>
    <p>${esc(def.desc(showLv))}</p>
    ${upgrade && showLv !== lv ? `<p class="diff">現在 Lv${owned.lv}：${esc(def.desc(owned.lv))}</p>` : ''}
  </div>`;
}

function optionCard(opt) {
  if (opt.kind === 'skill') return skillCard(opt.id, 1, { showUpgrade: true });
  if (opt.kind === 'item') {
    const it = ITEMS[opt.id];
    return `<div class="card item"><div class="card-h"><span class="badge" style="--c:#e9b949">品</span><b>${it.name}</b><span class="tag">アイテム</span></div><p>${esc(it.desc)}</p></div>`;
  }
  const r = RELICS[opt.id];
  return `<div class="card relic"><div class="card-h"><span class="badge" style="--c:#ff9b6a">宝</span><b>${r.name}</b><span class="tag">秘宝</span></div><p>${esc(r.desc)}</p></div>`;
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
    <h1>消灯の塔<small>LUMEN ROGUE</small></h1>
    <p class="lead">灯りを消せ。法則を、力ずくで曲げてでも。</p>
    <div class="menu">
      ${canContinue ? `<button class="btn primary" data-act="continue">続きから <small>第${actOf(saved.floor)}層 ${localOf(saved.floor)}階</small></button>` : ''}
      <button class="btn ${canContinue ? '' : 'primary'}" data-act="go" data-to="chars">新しく塔に登る</button>
      <button class="btn" data-act="daily">今日の塔 <small>${dailyDone}</small></button>
      <div class="row2">
        <button class="btn" data-act="go" data-to="lab">研究所 <small>欠片 ${M.shards}</small></button>
        <button class="btn" data-act="go" data-to="codex">図鑑</button>
      </div>
      <div class="row2">
        <button class="btn ghost" data-act="go" data-to="howto">遊び方</button>
        <button class="btn ghost" data-act="sound">音 ${M.settings.sound ? 'オン' : 'オフ'}</button>
      </div>
    </div>
    <p class="stats">挑戦 ${M.runs}回 ・ 踏破 ${M.wins}回 ・ 最高到達 ${M.bestFloor}階 ・ 最大チェイン ${M.bestChain}</p>
  </div>`;
};

function titleTower() {
  // 塔のシルエットと窓の灯り（SVG）。窓はランダムに点灯
  let wins = '';
  for (let y = 0; y < 6; y++) {
    for (let x = 0; x < 3; x++) {
      const on = (x * 7 + y * 3 + y * x) % 3 !== 0;
      wins += `<rect x="${44 + x * 14}" y="${40 + y * 20}" width="8" height="11" rx="2" class="${on ? 'won' : 'woff'}" style="animation-delay:${(x + y) * 0.4}s"/>`;
    }
  }
  return `<svg viewBox="0 0 140 180" width="140" height="180">
    <path d="M70 6 L98 30 L94 30 L96 170 L44 170 L46 30 L42 30 Z" class="tw"/>
    <rect x="30" y="168" width="80" height="8" rx="2" class="tw"/>
    ${wins}</svg>`;
}

SCREENS.chars = () => {
  const M = G.meta;
  const list = Object.entries(CHARS).map(([id, c]) => {
    const unlocked = isCharUnlocked(id);
    const sel = UI.charId === id;
    return `<button class="char ${sel ? 'sel' : ''} ${unlocked ? '' : 'locked'}" data-act="pickChar" data-id="${id}" ${unlocked ? '' : 'disabled'}>
      <div class="char-h"><b>${c.name}</b><span>HP ${c.hp}</span></div>
      ${unlocked ? `<p>${esc(c.desc)}</p>
      <div class="chips">${c.skills.map(s => `<span class="chip">${elBadge(SKILLS[s].el)}${SKILLS[s].name}</span>`).join('')}</div>`
        : `<p>研究所で解放（星の欠片 ${UNLOCKS.find(u => u.target === id).cost}）</p>`}
    </button>`;
  }).join('');
  const ascOpts = ASCENSIONS.slice(0, M.maxAsc + 1).map((a, i) =>
    `<button class="pill ${UI.asc === i ? 'sel' : ''}" data-act="pickAsc" data-i="${i}">${i === 0 ? '通常' : '深度' + i}</button>`).join('');
  return `<div class="screen">
    <h2>灯守を選ぶ</h2>
    <div class="chars">${list}</div>
    <h3>難しさ</h3>
    <div class="pills">${ascOpts}</div>
    <p class="note">${esc(ASCENSIONS[UI.asc])}${UI.asc > 1 ? '（それ以下の深度の効果もすべて含む）' : ''}${M.maxAsc === 0 ? ' ・ 塔を踏破すると深度が解放されます' : ''}</p>
    <div class="bottom-btns">
      <button class="btn ghost" data-act="go" data-to="title">戻る</button>
      <button class="btn primary" data-act="startRun">出発する</button>
    </div>
  </div>`;
};

SCREENS.map = () => {
  const R = G.run;
  const track = [];
  for (let f = 1; f <= TOTAL_FLOORS; f++) {
    const cls = f < R.floor ? 'done' : f === R.floor ? 'now' : '';
    const boss = localOf(f) === BALANCE.floorsPerAct;
    track.push(`<i class="${cls} ${boss ? 'boss' : ''}"></i>`);
  }
  const rooms = R.rooms.map((room, i) => {
    const t = ROOM_TYPES[room.type];
    let detail = esc(t.desc);
    if (room.spec) {
      const s = room.spec;
      const parts = [`${s.w}×${s.h}`];
      s.mods.forEach(m => parts.push(MODIFIERS[m].name));
      if (s.seals) parts.push(`封印${s.seals}`);
      if (s.locks) parts.push(`錠${s.locks}`);
      detail = `${parts.join(' ・ ')}`;
    }
    if (room.type === 'boss') detail = `${BOSSES[room.boss].name}：${esc(BOSSES[room.boss].desc)}`;
    return `<button class="room room-${room.type}" data-act="room" data-i="${i}">
      <span class="mark">${t.mark}</span>
      <span class="room-t"><b>${t.name}</b><small>${detail}</small></span>
    </button>`;
  }).join('');
  const equipped = equippedSkills().map(s => `<span class="chip">${elBadge(SKILLS[s.id].el)}${SKILLS[s.id].name}<small>${s.lv}</small></span>`).join('');
  const sets = activeSets().map(s => `<span class="chip set">${elBadge(s.el)}${s.n}セット</span>`).join('');
  const combos = activeCombos().map(c => `<span class="chip combo">${c.name}</span>`).join('');
  return `<div class="screen map">
    ${topBar()}
    <div class="track" aria-label="進行状況">${track.join('')}</div>
    <h2 class="center">次の部屋を選ぶ</h2>
    <div class="rooms">${rooms}</div>
    <div class="panel" data-act="go" data-to="loadout" role="button">
      <div class="panel-h"><b>装備スキル ${R.equipped.length}/${R.slots}</b><span class="link">付け替える ›</span></div>
      <div class="chips">${equipped || '<span class="muted">なし</span>'}${sets}${combos}</div>
    </div>
    <div class="panel" data-act="go" data-to="bag" role="button">
      <div class="panel-h"><b>持ち物</b><span class="link">見る ›</span></div>
      <div class="chips">
        ${R.relics.map(id => `<span class="chip relic">${RELICS[id].name}</span>`).join('')}
        ${R.items.map(id => `<span class="chip item">${ITEMS[id].name}</span>`).join('')}
        ${R.curses.map(id => `<span class="chip curse">${CURSES[id].name}</span>`).join('')}
        ${!R.relics.length && !R.items.length && !R.curses.length ? '<span class="muted">なし</span>' : ''}
      </div>
    </div>
    <div class="bottom-btns">
      <button class="btn ghost small" data-act="go" data-to="title">中断する</button>
      <button class="btn ghost small" data-act="abandon">あきらめる</button>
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
    <h2>スキルの付け替え</h2>
    <div class="slots">${slots.join('')}</div>
    <h3>セット効果（同じ属性を2つ・3つ装備）</h3>
    <div class="sets">${sets}</div>
    ${combos ? `<h3>コンボ</h3><div class="combos">${combos}</div>` : ''}
    <h3>所持スキル（${R.skills.length}）</h3>
    <div class="stocks">${stock}</div>
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="map">決定</button></div>
  </div>`;
};

SCREENS.bag = () => {
  const R = G.run;
  const relics = R.relics.map(id => `<div class="card relic"><div class="card-h"><span class="badge" style="--c:#ff9b6a">宝</span><b>${RELICS[id].name}</b></div><p>${esc(RELICS[id].desc)}</p></div>`).join('');
  const items = R.items.map((id, i) => `<div class="card item"><div class="card-h"><span class="badge" style="--c:#e9b949">品</span><b>${ITEMS[id].name}</b>
    ${ITEMS[id].anywhere ? `<button class="btn tiny" data-act="mapItem" data-i="${i}">使う</button>` : ''}</div><p>${esc(ITEMS[id].desc)}</p></div>`).join('');
  const curses = R.curses.map(id => `<div class="card curse"><div class="card-h"><span class="badge" style="--c:#9b6bff">呪</span><b>${CURSES[id].name}</b></div><p>${esc(CURSES[id].desc)}</p></div>`).join('');
  return `<div class="screen">
    ${topBar()}
    <h2>持ち物</h2>
    <h3>秘宝</h3><div class="cards">${relics || '<p class="muted">まだない</p>'}</div>
    <h3>アイテム（${R.items.length}/${R.itemCap}）</h3><div class="cards">${items || '<p class="muted">まだない</p>'}</div>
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
  const selSkill = UI.sel && UI.sel.kind === 'skill' ? R.skills.find(s => s.uid === UI.sel.id) : null;
  const selItem = UI.sel && UI.sel.kind === 'item' ? ITEMS[R.items[UI.sel.id]] : null;
  const targeting = (selSkill && SKILLS[selSkill.id].target === 'cell') || (selItem && selItem.target === 'cell');

  const cells = b.cells.map((c, i) => {
    if (c.wall) return '<div class="cell wall"></div>';
    const cls = ['cell', c.on ? 'on' : 'off'];
    if (c.lock) cls.push('lock');
    if (c.seal) cls.push('seal');
    if (c.frozen > 0) cls.push('frozen');
    if (c.shatter) cls.push('shatter');
    if (hints.has(i)) cls.push('hint');
    if (fixes.has(i)) cls.push('fix');
    if (pop.has(i)) cls.push('pop');
    if (targeting) cls.push('target');
    return `<button class="${cls.join(' ')}" data-act="cell" data-i="${i}" aria-label="マス${i + 1} ${c.on ? '点灯' : '消灯'}">
      ${c.seal ? '<span class="seal-m">封</span>' : ''}${c.lock ? '<span class="lock-m"></span>' : ''}${c.frozen > 0 ? `<span class="frz">${c.frozen}</span>` : ''}</button>`;
  }).join('');
  S.lastCells = [];

  const lit = litCount(b);
  const over = S.moves === 0 && S.mods.stopwatch === 0;
  const tags = [];
  if (b.pattern === 'x') tags.push(`<span class="tag mod">${MODIFIERS.x.name}</span>`);
  if (b.wrap) tags.push(`<span class="tag mod">${MODIFIERS.wrap.name}</span>`);
  if (S.spec.erosion) tags.push(`<span class="tag mod warn">侵蝕 ${S.spec.erosion - (S.erosionCount % S.spec.erosion)}手後</span>`);
  if (S.mods.diagonal) tags.push(`<span class="tag buff">斜光×${S.mods.diagonal}</span>`);
  if (S.mods.lance) tags.push(`<span class="tag buff">光槍×${S.mods.lance}</span>`);
  if (S.mods.mirror) tags.push(`<span class="tag buff">影写し×${S.mods.mirror}</span>`);
  if (S.mods.stopwatch) tags.push(`<span class="tag buff">時止め×${S.mods.stopwatch}</span>`);
  if (S.flags.bloodstorm) tags.push('<span class="tag buff">血の嵐</span>');

  const actives = equippedSkills().filter(s => SKILLS[s.id].kind === 'active');
  const passives = equippedSkills().filter(s => SKILLS[s.id].kind === 'passive');
  const skillBtns = actives.map(s => {
    const def = SKILLS[s.id];
    const cost = skillCost(s);
    const block = skillBlockReason(s);
    const limit = def.limit ? def.limit[s.lv - 1] : 0;
    const left = limit ? `<small class="uses">残${limit - (S.uses[s.uid] || 0)}</small>` : '';
    const sel = UI.sel && UI.sel.kind === 'skill' && UI.sel.id === s.uid;
    return `<button class="sk ${sel ? 'sel' : ''} ${block ? 'dim' : ''}" data-act="skill" data-uid="${s.uid}" style="--c:${ELEMENTS[def.el].color}">
      <span class="sk-el">${ELEMENTS[def.el].name}</span>
      <span class="sk-n">${def.name}<small>${s.lv > 1 ? 'Lv' + s.lv : ''}</small></span>
      <span class="sk-c">◆${cost}</span>${left}</button>`;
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
    info = `<div class="info sel" style="--c:${ELEMENTS[def.el].color}"><div><b>${def.name} Lv${selSkill.lv}</b>（◆${skillCost(selSkill)}）<br>${esc(def.desc(selSkill.lv))}</div>
      ${block ? `<span class="warn-t">${esc(block)}</span>` : def.target === 'cell' ? '<span class="hint-t">対象のマスをタップ</span>' : '<button class="btn small primary" data-act="fireSel">発動</button>'}
      <button class="x" data-act="cancelSel" aria-label="選択解除">×</button></div>`;
  } else if (selItem) {
    info = `<div class="info sel"><div><b>${selItem.name}</b><br>${esc(selItem.desc)}</div>
      ${selItem.target === 'cell' ? '<span class="hint-t">対象のマスをタップ</span>' : '<button class="btn small primary" data-act="fireSel">使う</button>'}
      <button class="x" data-act="cancelSel" aria-label="選択解除">×</button></div>`;
  } else if (UI.info) {
    info = `<div class="info"><div><b>${esc(UI.info.title)}</b><br>${esc(UI.info.text)}</div><button class="x" data-act="cancelSel" aria-label="閉じる">×</button></div>`;
  } else if (over) {
    info = `<div class="info danger"><div><b>手数切れ</b><br>この先はタップするたびにHPを${BALANCE.overtimeHp}失う。スキルで決めるか、撤退も考えよう。</div></div>`;
  } else if (R.floor === 1 && G.meta.runs <= 1) {
    info = `<div class="info"><div><b>遊び方</b><br>マスをタップすると、そのマスと上下左右が反転する。すべての灯りを消せばクリア。光を減らし続けると「チェイン」で◆が貯まる。</div></div>`;
  } else {
    info = `<div class="info muted"><div>スキルを選ぶと説明が出ます。◆はチェイン（${chainEvery()}回連続で光を減らす）で回復。</div></div>`;
  }

  return `<div class="screen stage ${S.clearing ? 'clearing' : ''}">
    ${topBar()}
    <div class="stage-h">
      <div class="moves ${over ? 'over' : S.moves <= 2 ? 'low' : ''}"><small>手数</small><b>${S.moves}</b><small>/${S.movesMax}</small></div>
      <div class="energy"><small>エナジー</small><span class="pips">${pips(S.energy)}</span></div>
      <div class="chain ${S.chain ? 'on' : ''}"><small>チェイン</small><b>${S.chain}</b><small>/${chainEvery()}</small></div>
    </div>
    <div class="stage-sub">
      <span class="stage-name">${esc(S.name)}${S.waves > 1 ? ` ・ WAVE ${S.wave + 1}/${S.waves}` : ''} ・ 残り${lit}灯</span>
      ${tags.join('')}
    </div>
    <div class="board-wrap">
      <div class="board ${targeting ? 'targeting' : ''}" style="--w:${b.w};--h:${b.h}">${cells}</div>
      ${S.clearing ? `<div class="clear-banner">${S.clearing === 'wave' ? 'WAVE CLEAR' : '消灯'}</div>` : ''}
    </div>
    ${info}
    <div class="skills">${skillBtns || '<span class="muted">アクティブスキルなし</span>'}</div>
    ${passiveChips || itemBtns ? `<div class="sub-row">${passiveChips}${itemBtns}</div>` : ''}
    <div class="stage-foot">
      <button class="btn ghost small" data-act="reset">盤面リセット</button>
      <button class="btn ghost small" data-act="retreat">撤退（HP-${S.kind === 'boss' ? BALANCE.retreatHpBoss : BALANCE.retreatHp}）</button>
    </div>
  </div>`;
};

function pips(n) {
  let s = '';
  for (let k = 0; k < BALANCE.maxEnergy; k++) s += `<i class="${k < n ? 'on' : ''}"></i>`;
  return s + `<b>${n}</b>`;
}

SCREENS.reward = () => {
  const R = G.run;
  const rw = R.reward;
  const step = rw.steps[rw.step];
  const opts = step ? step.options.map((o, i) => {
    const full = o.kind === 'item' && R.items.length >= R.itemCap;
    return `<button class="pick" data-act="pick" data-i="${i}" ${full ? 'disabled' : ''}>${optionCard(o)}${full ? '<span class="stock-tag">持ちきれない</span>' : ''}</button>`;
  }).join('') : '';
  return `<div class="screen reward">
    ${topBar()}
    <h2 class="glow">${esc(rw.title)}</h2>
    ${rw.step === 0 ? `<ul class="lines">${rw.lines.map(l => `<li>${esc(l)}</li>`).join('')}</ul>` : ''}
    ${step ? `<h3>${esc(step.title)}</h3><div class="picks">${opts}</div>
      <div class="bottom-btns"><button class="btn ghost" data-act="skipPick">スキップ（+${BALANCE.skipGold}ゴールド）</button></div>`
      : `<div class="bottom-btns"><button class="btn primary" data-act="rewardDone">進む</button></div>`}
  </div>`;
};

SCREENS.shop = () => {
  const R = G.run;
  const S = R.shop;
  const buyBtn = (kind, i, price, sold) =>
    `<button class="btn small ${R.gold >= price && !sold ? 'primary' : ''}" data-act="buy" data-kind="${kind}" data-i="${i}" ${sold ? 'disabled' : ''}>${sold ? '売り切れ' : `${price}G`}</button>`;
  const skills = S.skills.map((e, i) => `<div class="ware">${skillCard(e.id, 1, { showUpgrade: true })}${buyBtn('skill', i, e.price, e.sold)}</div>`).join('');
  const items = S.items.map((e, i) => `<div class="ware">${optionCard({ kind: 'item', id: e.id })}${buyBtn('item', i, e.price, e.sold)}</div>`).join('');
  const relic = S.relic ? `<div class="ware">${optionCard({ kind: 'relic', id: S.relic.id })}${buyBtn('relic', 0, S.relic.price, S.relic.sold)}</div>` : '';
  return `<div class="screen shop">
    ${topBar()}
    <h2>灯具屋</h2>
    <p class="note">「いらっしゃい。灯りを消すための道具なら、なんでもあるよ」 ${UI.shopMsg ? `<b class="warn-t">${esc(UI.shopMsg)}</b>` : ''}</p>
    <h3>スキル</h3><div class="wares">${skills}</div>
    <h3>アイテム・秘宝</h3><div class="wares">${items}${relic}</div>
    <h3>サービス</h3>
    <div class="wares">
      <div class="ware"><div class="card"><div class="card-h"><b>手当て</b></div><p>HPを4回復する</p></div>${buyBtn('heal', 0, priceOf(BALANCE.prices.heal), S.healSold)}</div>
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
    <h2>灯の消えた休憩所</h2>
    <p class="note">静かな暗がり。ここでは灯りを消す必要はない。</p>
    <div class="choices">
      <button class="choice" data-act="restHeal"><b>休む</b><span>HPを${heal}回復する</span></button>
      <button class="choice" data-act="restUpgradeMenu" ${ups.length ? '' : 'disabled'}><b>鍛える</b><span>スキルを1つ選んでLv+1</span></button>
    </div>
  </div>`;
};

SCREENS.event = () => {
  const R = G.run;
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

SCREENS.over = () => {
  const L = G.lastRun;
  const R = L.run;
  const M = G.meta;
  const next = UNLOCKS.filter(u => !isUnlocked(u.id) && (!u.req || isUnlocked(u.req))).sort((a, b) => a.cost - b.cost)[0];
  return `<div class="screen over ${L.win ? 'win' : 'lose'}">
    <h2 class="glow">${L.win ? '塔の灯りはすべて消えた' : '灯りに呑まれた……'}</h2>
    <p class="lead">${L.win ? '踏破おめでとう。より深い闇（深度）が解放された。' : `${CHARS[R.charId].name}は第${actOf(Math.max(1, R.floor))}層 ${localOf(Math.max(1, R.floor))}階で倒れた。`}</p>
    <div class="result-grid">
      <div><small>到達</small><b>${L.cleared}</b><small>階</small></div>
      <div><small>撃破した主</small><b>${R.stats.bosses}</b></div>
      <div><small>最大チェイン</small><b>${R.stats.bestChain}</b></div>
      <div><small>タップ</small><b>${R.stats.taps}</b></div>
      <div><small>スキル使用</small><b>${R.stats.skills}</b></div>
      <div><small>獲得した欠片</small><b class="gold-t">+${L.shards}</b></div>
    </div>
    ${R.daily ? `<p class="note">今日の塔 最高記録：${M.daily.best}階</p>` : ''}
    <div class="panel">
      <div class="panel-h"><b>星の欠片 ${M.shards}</b></div>
      ${next ? `<p>${M.shards >= next.cost ? `「${esc(next.name)}」を研究所で解放できる！` : `次の解放「${esc(next.name)}」まで あと${next.cost - M.shards}`}</p>
        <div class="bar long"><i style="width:${Math.min(100, (M.shards / next.cost) * 100)}%"></i></div>` : '<p>すべて解放済み</p>'}
    </div>
    <h3>最後の装備</h3>
    <div class="chips">${R.equipped.map(uid => R.skills.find(s => s.uid === uid)).filter(Boolean).map(s => `<span class="chip">${elBadge(SKILLS[s.id].el)}${SKILLS[s.id].name}<small>${s.lv}</small></span>`).join('')}
      ${R.relics.map(id => `<span class="chip relic">${RELICS[id].name}</span>`).join('')}</div>
    <div class="bottom-btns">
      <button class="btn" data-act="go" data-to="lab">研究所へ</button>
      <button class="btn primary" data-act="go" data-to="chars">もう一度登る</button>
    </div>
    <button class="btn ghost small center-b" data-act="go" data-to="title">タイトルへ</button>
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
      ${done ? '<span class="tag">解放済み</span>' : `<button class="btn small ${M.shards >= u.cost && reqOk ? 'primary' : ''}" data-act="unlock" data-id="${u.id}" ${reqOk ? '' : 'disabled'}>欠片${u.cost}</button>`}
    </div>`;
  }).join('');
  return `<div class="screen">
    <h2>研究所</h2>
    <p class="note">塔で拾った「星の欠片」で、新しい灯守やスキルを解放できる。欠片は到達した階・倒した主・強敵の数で増える。</p>
    <p class="big-num">星の欠片 <b>${M.shards}</b></p>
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
      : `<div class="card unknown"><div class="card-h"><b>？？？</b></div><p>2つのスキルを同時に装備すると見つかる</p></div>`).join('');
  }
  const total = Object.keys(SKILLS).length + Object.keys(RELICS).length + COMBOS.length;
  const found = D.skills.length + D.relics.length + D.combos.length;
  return `<div class="screen">
    <h2>図鑑 <small>${found}/${total}</small></h2>
    <div class="pills">
      <button class="pill ${tab === 'skills' ? 'sel' : ''}" data-act="codexTab" data-tab="skills">スキル ${D.skills.length}/${Object.keys(SKILLS).length}</button>
      <button class="pill ${tab === 'relics' ? 'sel' : ''}" data-act="codexTab" data-tab="relics">秘宝 ${D.relics.length}/${Object.keys(RELICS).length}</button>
      <button class="pill ${tab === 'combos' ? 'sel' : ''}" data-act="codexTab" data-tab="combos">コンボ ${D.combos.length}/${COMBOS.length}</button>
    </div>
    <div class="cards">${body}</div>
    <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="title">戻る</button></div>
  </div>`;
};

SCREENS.howto = () => `<div class="screen howto">
  <h2>遊び方</h2>
  <div class="how">
    <h3>1. 灯りを消す</h3>
    <p>マスをタップすると、<b>そのマスと上下左右</b>の灯りが反転します。盤面の灯りをすべて消せばステージクリア。</p>
    <div class="mini">${miniDemo()}</div>
    <h3>2. 手数とHP</h3>
    <p>タップには<b>手数</b>が必要です。手数が尽きてもタップはできますが、そのたびに<b>HP</b>が減ります。HPが0になると冒険は終わり。</p>
    <h3>3. スキルとエナジー◆</h3>
    <p>スキルは手数を使わず、<b>◆</b>を使って発動します。光の数を<b>連続で減らす</b>と「チェイン」が伸び、一定数ごとに◆が回復します。</p>
    <p>深い階では、普通のタップでは<b>絶対に解けない盤面</b>が出てきます。封印（「封」）、錠（タップ不可）、×字盤面、ループ盤面、侵蝕……。スキルで法則を曲げて突破しましょう。</p>
    <h3>4. 付け替えと組み合わせ</h3>
    <p>装備できるスキルは4つまで（増やせます）。同じ属性を2つ・3つ装備すると<b>セット効果</b>、特定の2つを組み合わせると<b>コンボ</b>が発動します。同じスキルをもう一度手に入れるとレベルアップ。</p>
    <h3>5. 何度でも</h3>
    <p>倒れても「星の欠片」が手に入り、研究所で新しい灯守やスキルを解放できます。毎日同じ塔に挑める「今日の塔」も。</p>
  </div>
  <div class="bottom-btns sticky"><button class="btn primary" data-act="go" data-to="title">わかった</button></div>
</div>`;

function miniDemo() {
  // 3×3 で中央をタップした例
  const before = [0, 1, 0, 1, 1, 1, 0, 1, 0];
  const cell = v => `<i class="${v ? 'on' : ''}"></i>`;
  return `<div class="minib">${before.map(cell).join('')}</div><span>中央をタップ →</span><div class="minib">${before.map(() => cell(0)).join('')}</div>`;
}

// ============================================================
// モーダル（確認ダイアログ）
// ============================================================
function openModal(m) { UI.modal = m; renderModal(); }
function closeModal() { UI.modal = null; renderModal(); }

function renderModal() {
  const box = $('#modal');
  if (!box) return;
  if (!UI.modal) { box.innerHTML = ''; box.className = ''; return; }
  const m = UI.modal;
  box.className = 'show';
  box.innerHTML = `<div class="modal-bg" data-act="modalClose"></div>
    <div class="modal-card" role="dialog" aria-modal="true">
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
    } else if (p === 'map' && !['map', 'loadout', 'bag', 'title'].includes(UI.screen)) UI.screen = 'map';
  }
  const fn = SCREENS[UI.screen] || SCREENS.title;
  app.innerHTML = fn();
  // 画面が切り替わったときだけフェードインさせる（タップのたびにちらつかないように）
  if (app.dataset.screen !== UI.screen) app.firstElementChild?.classList.add('enter');
  app.dataset.screen = UI.screen;
  renderModal();

  // クリア演出のあと、自動で次へ進む
  if (UI.screen === 'stage' && G.stage && G.stage.clearing && !clearTimer) {
    clearTimer = setTimeout(() => {
      clearTimer = null;
      UI.sel = null;
      continueAfterClear();
      render();
      window.scrollTo(0, 0);
    }, G.stage.clearing === 'wave' ? 900 : 1300);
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
    if (d.to === 'title' && G.run) { G.stage = null; saveRun(); G.run = null; }
    go(d.to);
  },
  sound: () => { G.meta.settings.sound = !G.meta.settings.sound; saveMeta(); render(); },
  continue: () => {
    const saved = loadRun();
    if (!saved) return;
    G.run = saved;
    if (saved.phase === 'stage') beginStage();
    go(saved.phase === 'stage' ? 'stage' : saved.phase);
  },
  daily: () => {
    const start = () => { newRun({ charId: 'apprentice', asc: 0, daily: true }); go('map'); };
    if (loadRun()) {
      openModal({ title: '今日の塔', body: '<p>進行中の冒険は失われます。よろしいですか？</p>', buttons: [{ label: 'やめる' }, { label: '挑戦する', primary: true, fn: start }] });
    } else start();
  },
  pickChar: d => { UI.charId = d.id; render(); },
  pickAsc: d => { UI.asc = Number(d.i); render(); },
  startRun: () => {
    const start = () => { newRun({ charId: UI.charId, asc: UI.asc, daily: false }); go('map'); };
    if (loadRun()) {
      openModal({ title: '新しく登る', body: '<p>進行中の冒険は失われます。よろしいですか？</p>', buttons: [{ label: 'やめる' }, { label: '出発する', primary: true, fn: start }] });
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
    if (id === 'potion') { healRun(3); G.run.items.splice(i, 1); toast('HP+3', 'good'); saveRun(); render(); }
  },
  abandon: () => openModal({
    title: 'あきらめる', body: '<p>この冒険を終了します。星の欠片は到達階に応じてもらえます。</p>',
    buttons: [{ label: 'やめる' }, { label: '終了する', primary: true, fn: () => { endRun(false); go('over'); } }],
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
    title: '盤面リセット', body: '<p>盤面を最初の状態に戻します。<b>使った手数と◆は戻りません。</b></p>',
    buttons: [{ label: 'やめる' }, { label: 'リセット', primary: true, fn: () => { resetBoard(); UI.sel = null; render(); } }],
  }),
  retreat: () => {
    const cost = G.stage.kind === 'boss' ? BALANCE.retreatHpBoss : BALANCE.retreatHp;
    openModal({
      title: '撤退', body: `<p>HPを${cost}失い、報酬なしで次の階へ進みます。${G.run.hp <= cost ? '<br><b class="warn-t">このままだと倒れます！</b>' : ''}</p>`,
      buttons: [{ label: 'やめる' }, { label: '撤退する', primary: true, fn: () => { retreatStage(); UI.sel = null; render(); window.scrollTo(0, 0); } }],
    });
  },

  // ---- 報酬・店・休憩・イベント ----
  pick: d => {
    if (pickReward(Number(d.i)) === false) toast('持ちきれない', 'warn');
    sfx('buy');
    render();
    window.scrollTo(0, 0);
  },
  skipPick: () => { skipReward(); render(); window.scrollTo(0, 0); },
  rewardDone: () => { finishRoom(); render(); window.scrollTo(0, 0); },
  buy: d => {
    const err = shopBuy(d.kind, Number(d.i));
    UI.shopMsg = err || '';
    if (!err) sfx('buy');
    render();
  },
  leaveShop: () => { UI.shopMsg = ''; finishRoom(); render(); window.scrollTo(0, 0); },
  restHeal: () => { restHeal(); render(); window.scrollTo(0, 0); },
  restUpgradeMenu: () => {
    const ups = G.run.skills.filter(s => s.lv < 3);
    openModal({
      title: '鍛えるスキルを選ぶ',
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
    if (err) toast(err, 'warn'); else { toast('解放した！', 'good'); sfx('buy'); }
    render();
  },
  codexTab: d => { UI.codexTab = d.tab; render(); },

  // ---- モーダル ----
  modalClose: () => closeModal(),
  modalBtn: d => {
    const b = UI.modal && UI.modal.buttons[Number(d.i)];
    closeModal();
    if (b && b.fn) b.fn();
  },
};

function bindUI() {
  document.addEventListener('click', e => {
    const el = e.target.closest('[data-act]');
    if (!el || el.disabled) return;
    const fn = ACTIONS[el.dataset.act];
    if (fn) fn(el.dataset, el);
  });
}
