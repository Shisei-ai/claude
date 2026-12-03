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
      } else if (e.t === 'erosion') {
        const c = cellCenter(e.at);
        if (c) ring(c.x, c.y, '#9d6bff', c.w * 3, 700);
        shake('.board', 'fx-tremble');
      } else if (e.t === 'clear') {
        // 全灯：盤面全体から火の粉が昇り、中心から大きな光の輪が広がる
        const bc = centerOf('.board');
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

  return {
    reduce,
    delayOf,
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
