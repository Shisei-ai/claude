// =============================================================
//  data_element.js … 魔術属性と魔術回路の、ゲーム上の意味
//
//  魔術属性（生まれた時に決まる）
//   ・相性の良い魔術の系統がある（data_magecraft.js）
//       「魔術の道」で、相性の良い系統が候補に出やすい
//       相性の良い系統の技は、オドの消費が2少なく、威力・効果が上がる
//   ・戦闘や日々の暮らしに、属性ごとの小さな効果がある
//       火 … 攻めの魔術（強化魔術の補正+3・系統の技のダメージ+3）
//       水 … 癒やしの魔術（治癒魔術・治癒の霊薬・止血の軟膏の回復+8）
//       風 … 速さ（撤退の判定+15）
//       地 … 守り（拠点での迎撃戦の補正+4）
//       空 … 豊かなオド（オドの上限+6・毎日のオドの回復+6）
//       虚数 … 影と虚ろ（敵の構えを読みやすい）
//       五大元素 … すべての系統と相性が良い（効果は半分）・オドの上限+3
//  魔術回路の本数（生まれた時に決まる）
//   ・衛宮士郎の27本が「平均以上・多め」。本数に応じて、オドの上限が増減する（20本を基準に、1本あたり0.4）
// =============================================================

const ELEMENT_FX = {
  '火': { aff: ['jewel', 'rune', 'reinforce', 'beast'], tip: '攻めの魔術に強い（強化魔術の補正+3・系統の技のダメージ+3）' },
  '水': { aff: ['healing', 'mercury', 'alchemy', 'butterfly'], tip: '癒やしの魔術に強い（治癒魔術・霊薬・軟膏の回復+8）' },
  '風': { aff: ['familiar', 'suggestion', 'astro', 'atlas'], tip: '速さに優れる（撤退の判定+15）' },
  '地': { aff: ['bounded', 'golem', 'puppet', 'shinto'], tip: '守りに強い（拠点での迎撃戦の補正+4）' },
  '空': { aff: ['evocation', 'necro', 'sacrament', 'time'], tip: 'オドに恵まれる（オドの上限+6・毎日のオドの回復+6）' },
  '虚数': { aff: ['imaginary', 'worms', 'curse', 'time'], tip: '影と虚ろに通じる（敵の構えを読みやすい）' },
  '五大元素（アベレージ・ワン）': { aff: 'all', half: true, tip: 'すべての系統と相性が良い（相性の効果は半分）・オドの上限+3' },
  '剣': { aff: ['projection', 'reinforce'], tip: '剣に特化した異端の属性（投影と強化に通じる）' },
  '霊子': { aff: ['codecast'], tip: '霊子の扱いに長ける（コードキャストと相性が良い）' },
};
const elemName = () => (G && G.master && G.master.element) || '';
const elemIs = (...names) => names.includes(elemName());
function elemFx() { return ELEMENT_FX[elemName()] || null; }
// その系統は、属性と相性が良いか（0：なし / 0.5：五大元素 / 1：相性が良い）
function elemAff(id) { const e = elemFx(); if (!e) return 0; if (e.aff === 'all') return 0.5; return e.aff.includes(id) ? 1 : 0; }
function elemTip() { const e = elemFx(); return e ? e.tip : ''; }
function elemLabel() { const t = elemTip(); return t ? `${elemName()}<small class="elem-tip">${t}</small>` : elemName(); }

// ---- 魔術回路 ----
function circuitLabel(n) { return n <= 10 ? 'とても少ない' : n <= 16 ? '少なめ' : n <= 22 ? '平均的' : n <= 30 ? '平均以上・多め' : n <= 40 ? '非常に多い' : '稀有な数'; }
function circuitOd() { const n = G && G.master ? G.master.circuits || 20 : 20; return Math.round((n - 20) * 0.4); }
function circuitText(n) { const d = Math.round((n - 20) * 0.4); return `${n}本（${circuitLabel(n)}${d ? `・オドの上限${d > 0 ? '+' : ''}${d}` : ''}）`; }

// ---- 戦闘・暮らしでの効果 ----
function elemOdMax() { return elemIs('空') ? 6 : elemIs('五大元素（アベレージ・ワン）') ? 3 : 0; }
function elemOdDaily() { return elemIs('空') ? 6 : 0; }
function elemBoost() { return elemIs('火') ? 3 : 0; }            // 強化魔術の補正
function elemSpellDmg() { return elemIs('火') ? 3 : 0; }         // 系統の技のダメージ
function elemHeal() { return elemIs('水') ? 8 : 0; }             // 治癒魔術・霊薬・軟膏
function elemFlee() { return elemIs('風') ? 15 : 0; }            // 撤退
function elemDefend() { return elemIs('地') ? 4 : 0; }           // 迎撃戦
function elemSee() { return elemIs('虚数') ? 0.12 : 0; }          // 敵の構えを読む
