// ============================================================
// rng.js — シード付き乱数
// ------------------------------------------------------------
// Math.random() は毎回ちがう結果になりますが、ローグライクでは
// 「同じシード（種）なら同じ展開になる」乱数が便利です。
//   ・デイリーチャレンジ（全員が同じ塔に挑む）が作れる
//   ・途中セーブ時に乱数の状態 { s: 数値 } を保存すれば続きが再現できる
// ここでは mulberry32 という軽量なアルゴリズムを使っています。
// ============================================================

/** 乱数生成器を作る。状態はただのオブジェクトなのでJSON保存できる */
function makeRng(seed) {
  return { s: seed >>> 0 };
}

/** 0以上1未満の小数を返す（Math.random の代わり） */
function rnd(r) {
  r.s = (r.s + 0x6D2B79F5) >>> 0;
  let t = r.s;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

/** a以上b以下の整数 */
function rint(r, a, b) {
  return a + Math.floor(rnd(r) * (b - a + 1));
}

/** 確率pでtrue */
function rchance(r, p) {
  return rnd(r) < p;
}

/** 配列から1つ選ぶ */
function rpick(r, arr) {
  return arr[Math.floor(rnd(r) * arr.length)];
}

/** 配列をシャッフルした新しい配列を返す（元の配列は変えない） */
function rshuffle(r, arr) {
  const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rnd(r) * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** 重み付き抽選。entries は [[値, 重み], ...] */
function rweighted(r, entries) {
  const total = entries.reduce((s, e) => s + e[1], 0);
  let x = rnd(r) * total;
  for (const [v, w] of entries) {
    if ((x -= w) < 0) return v;
  }
  return entries[entries.length - 1][0];
}

/** 文字列からシード値を作る（デイリーチャレンジ用） */
function hashSeed(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}
