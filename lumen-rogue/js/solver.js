// ============================================================
// solver.js — ライツアウトの自動ソルバー
// ------------------------------------------------------------
// ライツアウトは「同じマスを2回押すと元に戻る」ので、
// 各マスは「押す(1) / 押さない(0)」の2択になります。
// これは 0 と 1 だけの世界（GF(2)、足し算は XOR）の連立一次方程式です。
//
//   各マスについて:  (そのマスを反転させるボタンを押した回数の合計) mod 2 = 今そのマスが闇か(1/0)
//
// これをガウスの消去法で解くと「どこを押せば全部灯るか」が分かります。
// 「導きの光」スキル（ヒント）や、盤面生成時の最短手数の計算に使っています。
// ============================================================

/**
 * 盤面を解く。
 * 戻り値:
 *   parityOk : 封じられた闇を無視すれば普通のタップで解けるか
 *   solvable : 封じられた闇も含めて、普通のタップだけで解けるか
 *   reason   : 解けない理由 'seal'（封じられた闇が残る）| 'parity'（手順では灯しきれない形）| null
 *   presses  : 押すべきマスの番号（最短のもの）
 *
 * ※ 一時的な凍結は「いずれ解ける」ものとして無視して計算します。
 */
function solveBoard(b) {
  const vars = []; // 押せるマス
  const eqs = [];  // 方程式を立てるマス（＝灯す必要があるマス）
  let sealedDark = false;

  b.cells.forEach((c, i) => {
    if (c.wall) return;
    // 押せるマスがボタンになる。鏡写しでは点対称のペアで1つのボタン
    if (!c.lock && (!b.mirrorTap || mirrorIndex(b, i) >= i)) vars.push(i);
    if (c.seal) {
      if (c.dark) sealedDark = true; // 封じられた闇は反転しないので方程式から外す
      return;
    }
    eqs.push(i);
  });

  const nv = vars.length;
  const ne = eqs.length;
  const rowOf = new Map(eqs.map((e, r) => [e, r]));

  // 拡大係数行列 M（各行 = 1つのマス、各列 = 1つのボタン、最後の列 = 右辺）
  const M = eqs.map(() => new Uint8Array(nv + 1));
  vars.forEach((v, j) => {
    for (const c of pressCells(b, v)) {
      const r = rowOf.get(c);
      if (r !== undefined) M[r][j] ^= 1;
    }
  });
  eqs.forEach((e, r) => { M[r][nv] = b.cells[e].dark ? 1 : 0; });

  // ガウス・ジョルダン消去（XORで行を足し引きする）
  const pivCol = [];
  let row = 0;
  for (let c = 0; c < nv && row < ne; c++) {
    let p = -1;
    for (let r = row; r < ne; r++) if (M[r][c]) { p = r; break; }
    if (p < 0) continue;
    [M[row], M[p]] = [M[p], M[row]];
    for (let r = 0; r < ne; r++) {
      if (r !== row && M[r][c]) {
        for (let k = c; k <= nv; k++) M[r][k] ^= M[row][k];
      }
    }
    pivCol.push(c);
    row++;
  }

  // 「0 = 1」という行が残ったら矛盾＝解なし
  for (let r = row; r < ne; r++) {
    if (M[r][nv]) return { parityOk: false, solvable: false, reason: 'parity', presses: [] };
  }

  // 自由変数（どちらでもよいボタン）は0として、まず1つの解を作る
  const isPiv = new Uint8Array(nv);
  pivCol.forEach(c => { isPiv[c] = 1; });
  const free = [];
  for (let c = 0; c < nv; c++) if (!isPiv[c]) free.push(c);

  const base = new Uint8Array(nv);
  pivCol.forEach((c, r) => { base[c] = M[r][nv]; });

  // 自由変数を動かすと別の解になる。全組み合わせを試して最短の解を探す
  // 高速化のため、0/1の並びを32ビット整数の配列（ビット列）に詰め直す
  const W = Math.ceil(nv / 32) || 1;
  const pack = v => {
    const out = new Uint32Array(W);
    for (let j = 0; j < nv; j++) if (v[j]) out[j >> 5] |= 1 << (j & 31);
    return out;
  };
  const popcount = x => {
    x -= (x >>> 1) & 0x55555555;
    x = (x & 0x33333333) + ((x >>> 2) & 0x33333333);
    return (((x + (x >>> 4)) & 0x0f0f0f0f) * 0x01010101) >>> 24;
  };
  const weight = v => { let w = 0; for (let k = 0; k < W; k++) w += popcount(v[k]); return w; };

  const basis = free.map(f => {
    const v = new Uint8Array(nv);
    v[f] = 1;
    pivCol.forEach((c, r) => { if (M[r][f]) v[c] = 1; });
    return pack(v);
  });

  let best = pack(base);
  let bestW = weight(best);
  if (free.length > 0 && free.length <= 16) {
    const cur = best.slice();
    for (let k = 1; k < (1 << free.length); k++) {
      // グレイコード順に1つずつ基底をXORしていく（効率のよい全探索）
      let bit = 0;
      while (!((k >> bit) & 1)) bit++;
      const v = basis[bit];
      for (let t = 0; t < W; t++) cur[t] ^= v[t];
      const w = weight(cur);
      if (w < bestW) { bestW = w; best = cur.slice(); }
    }
  }

  const presses = [];
  for (let j = 0; j < nv; j++) if ((best[j >> 5] >>> (j & 31)) & 1) presses.push(vars[j]);
  return {
    parityOk: true,
    solvable: !sealedDark,
    reason: sealedDark ? 'seal' : null,
    presses,
  };
}
