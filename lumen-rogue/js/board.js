// ============================================================
// board.js — 盤面（ライツアウト）のデータと操作
// ------------------------------------------------------------
// 闇に覆われた世界で、マスに灯をともしていくパズルです。
// 普通のライツアウトは「全部消す」のが目的ですが、このゲームは逆で
// 「全部灯す（闇を0にする）」のが目的です。仕組みはまったく同じです。
//
// 盤面は「w×h 個のマス（cell）の配列」で表します。
// マス i の座標は x = i % w, y = floor(i / w) です。
//
// 各マスが持つ情報:
//   dark    : 闇か（true = まだ灯っていない）
//   wall    : 壁。存在しないマス扱い（タップも反転もしない）
//   lock    : 錠。タップできないが、周りのタップでは反転する
//   seal    : 封じられた闇。反転しない。「灯す」系スキルでしか解けない
//   frozen  : 凍結の残り手数。0より大きい間は反転しない
//   shatter : 凍結が解けたときに砕けて灯るか（氷葬）
//   heart   : 番人の心臓（鼓動の理）。決まった手数ごとに脈打って押される
//   core    : 闇の核（闇の核の理）。闇のままだと、となりの灯を闇に染める
// 盤面そのものが持つ情報:
//   mirrorTap : 鏡写しの理。押すと点対称の位置も同時に押される
// ============================================================

function newBoard(w, h, pattern = 'cross', wrap = false) {
  const cells = [];
  for (let i = 0; i < w * h; i++) {
    cells.push({ dark: false, wall: false, lock: false, seal: false, frozen: 0, shatter: false });
  }
  return { w, h, pattern, wrap, cells };
}

/** 盤面の深いコピー（巻き戻し・リセット用） */
function cloneBoard(b) {
  return { w: b.w, h: b.h, pattern: b.pattern, wrap: b.wrap, mirrorTap: !!b.mirrorTap, cells: b.cells.map(c => ({ ...c })) };
}

function xyOf(b, i) {
  return [i % b.w, Math.floor(i / b.w)];
}

/** 座標→番号。範囲外は -1。ループ盤面では反対側につながる */
function idxOf(b, x, y) {
  if (b.wrap) {
    x = (x + b.w) % b.w;
    y = (y + b.h) % b.h;
  }
  if (x < 0 || y < 0 || x >= b.w || y >= b.h) return -1;
  return y * b.w + x;
}

// タップの形。cross = 十字（普通のライツアウト）、x = ×字
const OFFSETS = {
  cross: [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]],
  x: [[0, 0], [1, 1], [1, -1], [-1, 1], [-1, -1]],
};

/**
 * マス i をタップしたときに反転するマスの一覧。
 * shapes は ['cross'] や ['x', 'lance'] のような配列で、複数あれば合体する。
 *   lance = そのマスの行と列すべて（光槍スキル）
 */
function patternCells(b, i, shapes) {
  const [x, y] = xyOf(b, i);
  const set = new Set();
  for (const s of shapes) {
    if (s === 'lance') {
      for (let k = 0; k < b.w; k++) set.add(y * b.w + k);
      for (let k = 0; k < b.h; k++) set.add(k * b.w + x);
    } else {
      for (const [dx, dy] of OFFSETS[s]) {
        const j = idxOf(b, x + dx, y + dy);
        if (j >= 0) set.add(j);
      }
    }
  }
  return [...set].filter(j => !b.cells[j].wall);
}

/**
 * マス i を「押した」ときに反転するマス（盤面の法則どおり）。
 * 鏡写しの盤面では、点対称の位置も同時に押されるので、2つの形を重ねる
 * （両方に含まれるマスは2回反転＝元のまま）。
 * ソルバー・盤面生成・闇の手など「押す」処理はすべてこれを使う。
 */
function pressCells(b, i) {
  const base = patternCells(b, i, [b.pattern]);
  if (!b.mirrorTap) return base;
  const m = mirrorIndex(b, i);
  if (m === i || b.cells[m].wall) return base;
  const set = new Set(base);
  for (const j of patternCells(b, m, [b.pattern])) {
    if (set.has(j)) set.delete(j); else set.add(j);
  }
  return [...set];
}

/** スキルの効果範囲（ループ盤面でも端はつながらない、見た目どおりの範囲） */
function areaCells(b, i, shape) {
  const [x, y] = xyOf(b, i);
  const out = new Set();
  const add = (xx, yy) => {
    if (xx >= 0 && yy >= 0 && xx < b.w && yy < b.h) {
      const j = yy * b.w + xx;
      if (!b.cells[j].wall) out.add(j);
    }
  };
  switch (shape) {
    case 'one': add(x, y); break;
    case 'cross': for (const [dx, dy] of OFFSETS.cross) add(x + dx, y + dy); break;
    case 'x': for (const [dx, dy] of OFFSETS.x) add(x + dx, y + dy); break;
    case 'square':
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) add(x + dx, y + dy);
      break;
    case 'row': for (let k = 0; k < b.w; k++) add(k, y); break;
    case 'col': for (let k = 0; k < b.h; k++) add(x, k); break;
    case 'rowcol':
      for (let k = 0; k < b.w; k++) add(k, y);
      for (let k = 0; k < b.h; k++) add(x, k);
      break;
  }
  return [...out];
}

/** 点対称の位置（影写しスキル用） */
function mirrorIndex(b, i) {
  const [x, y] = xyOf(b, i);
  return (b.h - 1 - y) * b.w + (b.w - 1 - x);
}

/** 闇のマスの数 */
function darkCount(b) {
  let n = 0;
  for (const c of b.cells) if (!c.wall && c.dark) n++;
  return n;
}

/** クリア判定（闇が0）。frozenCountsLit=true なら凍ったマスは灯っている扱い（氷のセット効果） */
function isCleared(b, frozenCountsLit = false) {
  return b.cells.every(c => c.wall || !c.dark || (frozenCountsLit && c.frozen > 0 && !c.seal));
}

// ------------------------------------------------------------
// 盤面の自動生成
// ------------------------------------------------------------
// 「全部灯った状態」からランダムに presses 回タップして闇を作ります。
// こうすると、同じマスを押し直せば必ず元に戻せる＝必ず解ける盤面になります。
// そこに「封じられた闇」を足すと、普通のタップだけでは解けない盤面＝
// スキルが必要な盤面になります。
//
// spec の例:
//   { w:5, h:5, presses:7, walls:1, locks:0, seals:1, noise:0, pattern:'cross', wrap:false }
// ------------------------------------------------------------
function genBoard(rng, spec) {
  let best = null;
  for (let attempt = 0; attempt < 40; attempt++) {
    const b = newBoard(spec.w, spec.h, spec.pattern || 'cross', !!spec.wrap);
    if (spec.mirror) b.mirrorTap = true;
    const all = b.cells.map((_, i) => i);

    // 壁（盤面の形を変える）。最大で全体の2割まで
    const wallN = Math.min(spec.walls || 0, Math.floor(all.length * 0.2));
    for (const i of rshuffle(rng, all).slice(0, wallN)) b.cells[i].wall = true;

    const alive = all.filter(i => !b.cells[i].wall);
    for (const i of rshuffle(rng, alive).slice(0, spec.locks || 0)) b.cells[i].lock = true;

    // 押せるマスからランダムに選んでタップ
    // 鏡写しでは i と点対称のマスは同じボタンなので、片方だけを候補にする
    const pressable = alive.filter(i => !b.cells[i].lock && (!b.mirrorTap || mirrorIndex(b, i) >= i));
    const presses = Math.min(spec.presses, Math.floor(pressable.length * 0.65));
    // 「読める盤面」：押した跡（十字などの形）どうしが重なるマスを、spec.overlap マスまでに抑える。
    // 重ならない十字は「闇の十字の真ん中を押す」と見て解ける。重なりが増えるほど、
    // 形を頭の中でほどく必要が出てくる ＝ 深い階ほど重なりを許して、読みの難しさを上げる
    // spec.touch は「ほかの形ととなり合ってよい形」の数。0 なら、ひとつひとつの十字が
    // 離れた「闇の島」として見える（いちばん読みやすい）。となり合うと島がつながって、見分けが要る
    const budget = spec.overlap ?? Infinity;
    const touchMax = spec.touch ?? Infinity;
    let touched = 0;
    const cover = new Uint8Array(b.cells.length);
    const near = new Uint8Array(b.cells.length); // 形のマスと、その上下左右
    const P = [];
    let used = 0;
    for (const p of rshuffle(rng, pressable)) {
      if (P.length >= presses) break;
      const cells = pressCells(b, p);
      const ov = cells.filter(j => cover[j]).length;
      const touches = ov === 0 && cells.some(j => near[j]);
      if (used + ov > budget) continue;
      if (touches && touched >= touchMax) continue;
      P.push(p);
      used += ov;
      if (touches) touched++;
      cells.forEach(j => {
        cover[j]++;
        near[j] = 1;
        const [x, y] = xyOf(b, j);
        [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([dx, dy]) => {
          const k = idxOf(b, x + dx, y + dy);
          if (k >= 0) near[k] = 1;
        });
      });
    }
    for (const p of P) {
      for (const c of pressCells(b, p)) b.cells[c].dark = !b.cells[c].dark;
    }
    if (darkCount(b) < Math.min(3, alive.length)) continue;

    // ここまでの盤面は「P を押し直せば必ず解ける形」。これを覚えておく
    const cfgDark = b.cells.map(c => c.dark);

    // 封じられた闇：反転しない闇マス（「灯す」スキルが必要）。
    // 本来は「灯っている」マスに闇の封をかぶせる。だから封を破って灯せば、
    // 盤面は「P を押し直せば解ける形」にそのまま戻る（術を使った後も最短手数で解ける）。
    const litPool = alive.filter(i => !b.cells[i].dark && !b.cells[i].lock);
    const sealPool = litPool.length >= (spec.seals || 0) ? litPool : alive;
    for (const i of rshuffle(rng, sealPool).slice(0, spec.seals || 0)) {
      b.cells[i].seal = true;
      b.cells[i].dark = true;
    }
    // ノイズ：灯っているマスを1つだけ闇にする（盤面の形を乱す）。
    // これも「灯す」術で消せば、解ける形に戻る
    const noisable = alive.filter(i => !b.cells[i].seal && !b.cells[i].dark);
    for (const i of rshuffle(rng, noisable).slice(0, spec.noise || 0)) b.cells[i].dark = true;

    if (isCleared(b)) continue;

    // 番人の心臓：押せるマスから1つ（押される＝必ず解ける形を保つ）
    if (spec.heartEvery) {
      const cand = alive.filter(i => !b.cells[i].lock && !b.cells[i].seal);
      b.cells[rpick(rng, cand)].heart = true;
    }
    // 闇の核：封じられていないマスから。最初は闇のマスを優先（核を灯す、という目標が見えるように）
    if (spec.cores) {
      const darkC = alive.filter(i => b.cells[i].dark && !b.cells[i].seal && !b.cells[i].lock);
      const restC = alive.filter(i => !b.cells[i].dark && !b.cells[i].seal && !b.cells[i].lock);
      [...rshuffle(rng, darkC), ...rshuffle(rng, restC)].slice(0, spec.cores).forEach(i => { b.cells[i].core = true; });
    }

    // 最短手数（par）は「術を最小限だけ使った」ときの最短手数：
    //   1. そのまま解ける盤面 → その最短手数
    //   2. 封を破れば解ける盤面 → 封を灯した後の最短手数
    //   3. それでも解けない（ノイズが形を乱している）→ ノイズも灯した後の最短手数
    const sol = solveBoard(b);
    let par;
    if (sol.solvable) par = sol.presses.length;
    else {
      const unsealed = cloneBoard(b);
      unsealed.cells.forEach(c => { if (c.seal) { c.seal = false; c.dark = false; } });
      const usol = solveBoard(unsealed);
      if (usol.parityOk) par = usol.presses.length;
      else {
        const cfg = cloneBoard(b);
        cfg.cells.forEach((c, i) => { c.seal = false; c.dark = cfgDark[i]; });
        const csol = solveBoard(cfg);
        par = csol.parityOk ? csol.presses.length : P.length;
      }
    }
    const result = { board: b, par: Math.max(1, par), solvable: sol.solvable };
    // あまりに短手数で解ける盤面は作り直す（数回まで）
    if (par >= Math.ceil(P.length * 0.6) || attempt > 25) return result;
    if (!best || par > best.par) best = result;
  }
  if (best) return best;
  // 万一どうしても作れなかったときの保険：中央を1回押しただけの盤面
  const fb = newBoard(spec.w, spec.h);
  for (const c of patternCells(fb, Math.floor(fb.cells.length / 2), ['cross'])) fb.cells[c].dark = true;
  return { board: fb, par: 1, solvable: true };
}
