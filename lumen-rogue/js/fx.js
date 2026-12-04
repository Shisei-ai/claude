// ============================================================
// fx.js — 演出（火の粉・光の輪・画面のゆれ など）
// ------------------------------------------------------------
// ゲームのルール（stage.js）は「何が起きたか」を G.stage.fx に記録するだけです。
// このファイルは描画のあとにそれを読み、画面の上に重ねた透明な層（#fx）に
// 小さな要素を置いて、CSS アニメーションで動かします。
//
// 方針：「華美になりすぎない」
//   - 粒は小さく、数を絞る（同時に MAX 個まで）
//   - 色は世界観の蒼を基本に、術の属性色を少しだけ混ぜる
//   - 端末の「視差効果を減らす」設定がオンなら、演出はすべて止める
// ============================================================

const FX = (() => {
  const reduce = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const MAX = 90;
  let live = 0;

  const layer = () => document.getElementById('fx');
  const rnd = (a, b) => a + Math.random() * (b - a);
  const colorOf = el => (el && ELEMENTS[el] ? ELEMENTS[el].color : '#bfeaff');

  /** 粒を1つ置く。アニメーションが終わったら自動で消える */
  function spawn(cls, x, y, vars = {}, life = 1200) {
    const L = layer();
    if (!L || live >= MAX) return null;
    const d = document.createElement('i');
    d.className = cls;
    d.style.left = x + 'px';
    d.style.top = y + 'px';
    for (const k in vars) d.style.setProperty(k, vars[k]);
    L.appendChild(d);
    live++;
    let gone = false;
    const done = () => { if (!gone) { gone = true; d.remove(); live--; } };
    d.addEventListener('animationend', done);
    setTimeout(done, life + 400);
    return d;
  }

  /** 盤面のマス i の中心の画面座標 */
  function cellCenter(i) {
    const el = document.querySelector(`.board [data-i="${i}"]`);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width };
  }
  function centerOf(sel) {
    const el = document.querySelector(sel);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, r };
  }

  // ---------- 部品 ----------
  /** 火の粉：灯ったマスから、蒼白い粒がふわりと昇る */
  function embers(x, y, n, delay = 0, color = '#d9f3ff') {
    for (let k = 0; k < n; k++) {
      spawn('fx-ember', x + rnd(-8, 8), y + rnd(-6, 6), {
        '--dx': rnd(-16, 16) + 'px', '--dy': rnd(-34, -62) + 'px',
        '--s': rnd(2, 4).toFixed(1) + 'px', '--c': color,
        '--t': rnd(700, 1100).toFixed(0) + 'ms', '--delay': delay + rnd(0, 80) + 'ms',
      });
    }
  }
  /** 煙：闇に戻ったマスから、くすんだ紫の煙が沈む */
  function smoke(x, y, delay = 0) {
    spawn('fx-smoke', x + rnd(-4, 4), y + rnd(-4, 4), {
      '--dx': rnd(-10, 10) + 'px', '--dy': rnd(6, 16) + 'px', '--delay': delay + 'ms',
    });
  }
  /** 光の輪：起点から広がるリング */
  function ring(x, y, color, size = 120, t = 600) {
    spawn('fx-ring', x, y, { '--c': color, '--size': size + 'px', '--t': t + 'ms' }, t);
  }
  /** 盤面を横切る光の帯（対象を選ばない術） */
  function sweep(color) {
    const b = centerOf('.board');
    if (!b) return;
    const d = spawn('fx-sweep', b.r.left, b.r.top, { '--c': color, '--w': b.r.width + 'px', '--h': b.r.height + 'px' }, 700);
    if (d) d.style.transform = 'none';
  }
  /** 文字がふわっと浮かぶ（「+1」など） */
  function floatText(x, y, text, cls = '') {
    const d = spawn('fx-text ' + cls, x, y, {}, 1000);
    if (d) d.textContent = text;
  }
  /** 画面の縁の色づき（被ダメージ・回復） */
  function vignette(kind) {
    const L = layer();
    if (!L) return;
    spawn('fx-vig ' + kind, 0, 0, {}, 700);
  }
  /** 小さなゆれ */
  function shake(sel, cls = 'fx-shake') {
    const el = document.querySelector(sel);
    if (!el) return;
    el.classList.remove(cls);
    void el.offsetWidth; // アニメーションを最初からやり直すためのおまじない
    el.classList.add(cls);
    setTimeout(() => el.classList.remove(cls), 450);
  }

  // ---------- 盤面のイベントを演出に変える ----------
  /** 起点からの距離に応じた遅れ（ms）。光が波のように広がって見える */
  function delayOf(b, i, origin) {
    if (origin == null || origin < 0) return (i % b.w) * 25;
    const [x1, y1] = xyOf(b, i);
    const [x2, y2] = xyOf(b, origin);
    return Math.round(Math.hypot(x1 - x2, y1 - y2) * 55);
  }

  function stageEvents(S, evs) {
    const b = S.board;
    for (const e of evs) {
      if (e.t === 'act') {
        const col = e.el && e.el !== 'item' ? colorOf(e.el) : '#bfeaff';
        // 灯ったマス：火の粉（多すぎないよう、1回の行動で最大14マスぶん）
        e.lit.slice(0, 14).forEach(i => {
          const c = cellCenter(i);
          if (c) embers(c.x, c.y, e.kind === 'tap' ? 2 : 3, delayOf(b, i, e.origin));
        });
        e.dark.slice(0, 10).forEach(i => {
          const c = cellCenter(i);
          if (c) smoke(c.x, c.y, delayOf(b, i, e.origin));
        });
        if (e.kind === 'tap') {
          const c = e.origin != null && cellCenter(e.origin);
          if (c) ring(c.x, c.y, 'rgba(191,234,255,.7)', c.w * 1.9, 450);
        } else {
          const c = e.origin != null && cellCenter(e.origin);
          if (c) { ring(c.x, c.y, col, c.w * 3.2, 650); ring(c.x, c.y, col, c.w * 1.6, 420); } else sweep(col);
        }
      } else if (e.t === 'chain') {
        const c = centerOf('.chain');
        if (c) { ring(c.x, c.y, '#4cc3ff', 90, 600); floatText(c.x, c.y - 26, `${e.n}連灯`, 'chainT'); }
      } else if (e.t === 'energy') {
        const c = centerOf('.energy');
        if (c) floatText(c.x, c.y - 22, `燐+${e.n}`, 'energyT');
      } else if (e.t === 'pulse') {
        // 鼓動：心臓から赤い波紋が二重に広がる
        const c = cellCenter(e.at);
        if (c) { ring(c.x, c.y, '#ff6b7a', c.w * 3.4, 700); ring(c.x, c.y, '#ff6b7a', c.w * 1.8, 450); }
        shake('.board', 'fx-tremble');
      } else if (e.t === 'core') {
        // 闇の核：核から染められたマスへ、紫の煙が流れる
        const c = cellCenter(e.at);
        const d = cellCenter(e.to);
        if (c) ring(c.x, c.y, '#9d6bff', c.w * 2, 600);
        if (d) smoke(d.x, d.y, 120);
      } else if (e.t === 'devour') {
        const c = cellCenter(e.at);
        if (c) { ring(c.x, c.y, '#2a1630', c.w * 2.6, 650); floatText(c.x, c.y - 20, '手数-1', 'devourT'); }
      } else if (e.t === 'timeReset') {
        const bc = centerOf('.board');
        if (bc) ring(bc.x, bc.y, '#86e0c4', bc.r.width * 1.2, 900);
        shake('#app');
      } else if (e.t === 'erosion') {
        const c = cellCenter(e.at);
        if (c) ring(c.x, c.y, '#9d6bff', c.w * 3, 700);
        shake('.board', 'fx-tremble');
      } else if (e.t === 'clear') {
        // 全灯：盤面全体から火の粉が昇り、中心から大きな光の輪が広がる
        const bc = centerOf('.board');
        if (bc && e.boss) {
          // 番人を鎮めた：紫の闇が砕けて散り、盤面がひときわ強く輝く
          ring(bc.x, bc.y, '#9d6bff', bc.r.width * 1.1, 700);
          setTimeout(() => ring(bc.x, bc.y, '#ffffff', bc.r.width * 1.8, 1100), 250);
          shake('.board', 'fx-tremble');
          const bd = document.querySelector('.board');
          if (bd) bd.classList.add('boss-break');
          for (let k = 0; k < 14; k++) {
            const a = (k / 14) * Math.PI * 2;
            spawn('fx-shard', bc.x, bc.y, {
              '--dx': Math.cos(a) * rnd(90, 170) + 'px', '--dy': Math.sin(a) * rnd(90, 170) + 'px',
              '--r': rnd(-200, 200).toFixed(0) + 'deg', '--delay': rnd(0, 120).toFixed(0) + 'ms',
            }, 1100);
          }
        }
        if (bc) {
          ring(bc.x, bc.y, '#bfeaff', bc.r.width * 1.3, 900);
          const cells = b.cells.map((c, i) => i).filter(i => !b.cells[i].wall);
          const step = Math.max(1, Math.floor(cells.length / 26));
          for (let k = 0; k < cells.length; k += step) {
            const c = cellCenter(cells[k]);
            if (c) embers(c.x, c.y, 1, 150 + Math.random() * 500, '#ffffff');
          }
        }
      }
    }
  }

  // ---------- 階層移行 ----------
  const KANJI = ['一', '二', '三', '四', '五'];

  /** 画面全体を覆う幕を出す。一定時間で消える。tapToSkip ならタップで早送りできる */
  function veil(cls, html, life, tapToSkip) {
    document.querySelectorAll('.veil').forEach(v => v.remove());
    const v = document.createElement('div');
    v.className = 'veil ' + cls;
    v.setAttribute('aria-live', 'polite');
    v.innerHTML = html;
    document.body.appendChild(v);
    let closed = false;
    const close = () => {
      if (closed) return;
      closed = true;
      v.classList.add('out');
      setTimeout(() => v.remove(), 450);
    };
    if (tapToSkip) v.addEventListener('click', close);
    setTimeout(close, life);
    return v;
  }

  /** 次の階へ：古い階数が上へ抜け、新しい階数が下から昇ってくる */
  function floorCard(floor) {
    const act = actOf(floor);
    const local = localOf(floor);
    const boss = local === BALANCE.floorsPerAct;
    veil(`floor-veil ${boss ? 'boss' : ''}`, `
      <div class="fv-in">
        <i class="fv-line"></i>
        <small>第${act}層 ・ ${actInfo(act).name}</small>
        <div class="fv-num"><span class="roll"><span>${local - 1}</span><span>${local}</span></span><em>階</em></div>
        ${boss ? `<p class="fv-boss">${BOSSES[actInfo(act).boss].name}が、待っている<br><small>理：${BOSSES[actInfo(act).boss].rule}</small></p>` : ''}
      </div>`, boss ? 1700 : 1250, false);
    sfx('ascend');
  }

  /** 新しい層へ：暗転して、層の名前と情景が浮かび上がる */
  function actCard(act) {
    veil('act-veil', `
      <div class="av-in">
        <i class="av-light"></i>
        <small>第${KANJI[act - 1]}層</small>
        <b>${actInfo(act).name}</b>
        <p>${actInfo(act).text}</p>
        <span class="av-skip">タップで進む</span>
      </div>`, 3600, true);
    sfx('act');
    BGM.duck(0.45, 2.2);
  }

  // ---------- 番人の撃破・冒険の結末 ----------
  /** 直前の盤面の写しを、幕の上の同じ位置に置く（画面が切り替わっても、盤面が続いて見える） */
  function boardGhost(v, boardEl) {
    const r = boardEl.getBoundingClientRect();
    const g = boardEl.cloneNode(true);
    g.classList.add('ghost-board');
    Object.assign(g.style, { position: 'fixed', left: r.left + 'px', top: r.top + 'px', width: r.width + 'px', height: r.height + 'px', margin: 0 });
    g.querySelectorAll('[data-act]').forEach(c => c.removeAttribute('data-act'));
    v.prepend(g);
    return g;
  }

  /** 番人を鎮めた：番人の名が砕け、「鎮」の印が押され、楔がひとつ解ける */
  function bossDown(id, act) {
    const B = BOSSES[id];
    const v = veil('boss-veil', `
      <div class="bd-in">
        <i class="bd-light"></i>
        <small>第${KANJI[act - 1]}層の楔</small>
        <div class="bd-name"><b>${B.name}</b><em class="bd-seal">鎮</em></div>
        <p class="bd-fall">${B.fall}</p>
        <span class="bd-sub">楔が、ひとつ解けた</span>
        <span class="av-skip">タップで進む</span>
      </div>`, 4200, true);
    if (!reduce && v) {
      for (let k = 0; k < 10; k++) {
        const s = document.createElement('i');
        s.className = 'bd-shard';
        s.style.setProperty('--dx', rnd(-150, 150).toFixed(0) + 'px');
        s.style.setProperty('--dy', rnd(-120, 80).toFixed(0) + 'px');
        s.style.setProperty('--r', rnd(-260, 260).toFixed(0) + 'deg');
        s.style.setProperty('--delay', (1100 + rnd(0, 150)).toFixed(0) + 'ms');
        v.querySelector('.bd-name').appendChild(s);
      }
    }
    sfx('bossDown');
    BGM.duck(0.25, 3.6);
  }

  /** 灯火が尽きた：盤面の灯がひとつずつ消え、画面が闇に沈む */
  function fall(boardEl) {
    const v = veil('fall-veil', `<div class="fl-in"><i class="fl-ember"></i><b>灯火、尽きる</b></div>`, 3000, true);
    const g = boardGhost(v, boardEl);
    g.querySelectorAll('.cell').forEach(c => c.style.setProperty('--fd', Math.round(rnd(0, 1300)) + 'ms'));
    sfx('fall');
  }

  /** 塔の頂を灯した：盤面から光があふれ、画面が白く染まる */
  function dawn(boardEl) {
    const v = veil('dawn-veil', `<i class="dw-light"></i><div class="dw-in"><small>楔の頂</small><b>蒼い灯が、ともる</b></div>`, 3200, true);
    const g = boardGhost(v, boardEl);
    g.querySelectorAll('.cell').forEach(c => c.style.setProperty('--fd', Math.round(rnd(0, 500)) + 'ms'));
    sfx('dawn');
  }

  return {
    reduce,
    bossDown,
    fall,
    dawn,
    delayOf,
    /** 階が変わったときに呼ぶ。層の始まりなら大きな演出、それ以外は小さな演出 */
    floorChange(floor) {
      if (localOf(floor) === 1) actCard(actOf(floor));
      else if (!reduce) floorCard(floor);
    },
    /** render() のあとに呼ぶ。たまった演出イベントを処理する */
    afterRender() {
      const S = G.stage;
      const evs = S && S.fx ? S.fx : [];
      if (S) S.fx = [];
      if (reduce || !evs.length || UI.screen !== 'stage') return;
      // レイアウトが確定してから座標を測る
      requestAnimationFrame(() => stageEvents(S, evs));
    },
    hurt() { if (!reduce) { vignette('hurt'); shake('#app'); } },
    heal() { if (!reduce) vignette('heal'); },
  };
})();
