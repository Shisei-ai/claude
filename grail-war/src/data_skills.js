// =============================================================
//  data_skills.js … サーヴァントのスキル（FGOを参考元に、このゲームの仕組みに合わせたもの）
//
//  ・保有スキル（3種）：戦闘中に1つずつ選んで使う。1回の戦闘で各スキル1回まで。
//      行動（白兵戦・宝具など）と一緒に使い、その手番から効果が出る
//  ・クラススキル：常に働く（対魔力・騎乗・単独行動・陣地作成・気配遮断・狂化 など）
//  ・敵のサーヴァントも、自分のスキルを使ってくる
//
//  書式：'クラススキル（名前＋ランク、読点区切り）|保有スキル（名前:ランク[:効果]、読点区切り）'
//   クラススキルを省略すると、クラスの標準のものになる
//   効果を省略すると、スキル名から自動で決まる（SKILL_AUTO）
// =============================================================

// ---- 保有スキルの効果（v はランクから決まる強さ） ----
const SKILL_FX = {
  str:     { tag: '白兵強化', desc: v => `3手番、白兵戦+${v}` },
  agi:     { tag: '機動強化', desc: v => `3手番、機動戦+${v}` },
  mag:     { tag: '魔術強化', desc: v => `3手番、魔術戦+${v}` },
  atk:     { tag: '攻撃強化', desc: v => `3手番、すべての攻撃+${Math.ceil(v * 0.7)}` },
  np:      { tag: '宝具強化', desc: v => `3手番、宝具+${Math.round(v * 1.5)}・魔力+10` },
  charge:  { tag: '魔力充填', desc: v => `魔力+${v * 3}` },
  def:     { tag: '防御強化', desc: v => `3手番、受けるダメージ-${Math.ceil(v * 0.8)}` },
  evade:   { tag: '回避', desc: () => '次に受ける攻撃を1回無効にする' },
  guts:    { tag: '戦闘続行', desc: () => 'この戦闘中、一度だけHP0から20で踏みとどまる' },
  heal:    { tag: '回復', desc: v => `HP+${v * 3}` },
  crit:    { tag: '会心', desc: v => `3手番、会心率+${v * 3}%` },
  debuff:  { tag: '弱体', desc: v => `3手番、敵の判定-${v}` },
  charm:   { tag: '行動封じ', desc: () => '敵の次の手番を、6割の確率で封じる' },
  pierce:  { tag: '防御貫通', desc: v => `3手番、敵の防御を貫き攻撃+${Math.ceil(v / 2)}` },
  insight: { tag: '看破', desc: v => `敵の次の手を確実に読み、次の攻撃+${v}` },
  master:  { tag: '対マスター', desc: v => `3手番、敵マスター狙い+${v * 2}` },
  // FGOらしい効果（宝具の効果の処理を使う）
  dispel:  { tag: '強化解除', desc: () => '敵の強化（回避・戦闘続行を含む）をすべて消す' },
  cleanse: { tag: '弱体解除', desc: v => `自分の弱体・行動封じを消し、HP+${v * 2}` },
  drain:   { tag: '魔力奪取', desc: v => `敵の魔力-${Math.round(v * 2.5)}` },
  sure:    { tag: '必中', desc: v => `3手番、攻撃が必中（回避を無視）・すべての攻撃+${Math.ceil(v / 3)}` },
  regen:   { tag: '継続回復', desc: v => `4手番、毎手番HP+${Math.ceil(v * 0.7)}` },
  expose:  { tag: '防御弱体', desc: v => `3手番、敵の受けるダメージ+${Math.ceil(v / 2)}` },
};
// 札に出す短い名前と色（up：自分を強める／guard：守る・癒やす／foe：敵に働く）
const SKILL_SHORT = {
  str: ['白兵', 'up'], agi: ['機動', 'up'], mag: ['魔術', 'up'], atk: ['攻撃', 'up'], np: ['宝具', 'up'], charge: ['魔力', 'up'], crit: ['会心', 'up'],
  pierce: ['貫通', 'up'], insight: ['看破', 'up'], master: ['対主', 'up'], sure: ['必中', 'up'],
  def: ['防御', 'guard'], evade: ['回避', 'guard'], guts: ['続行', 'guard'], heal: ['回復', 'guard'], regen: ['再生', 'guard'], cleanse: ['浄化', 'guard'],
  debuff: ['弱体', 'foe'], charm: ['封じ', 'foe'], dispel: ['解除', 'foe'], drain: ['奪取', 'foe'], expose: ['脆弱', 'foe'],
};
// 2つ目の効果は、1つ目の6割の強さ
function skillV2(v) { return Math.max(3, Math.round(v * 0.6)); }
// スキル名から効果を推測する（上から順に、名前に含まれる言葉で判定）
const SKILL_AUTO = [
  ['戦闘続行', 'guts'], ['仕切り直し', 'heal'], ['直感', 'insight'], ['啓示', 'insight'], ['千里眼', 'insight'], ['看破', 'insight'], ['観察', 'insight'],
  ['心眼', 'evade'], ['矢避け', 'evade'], ['透化', 'def'], ['魔力放出', 'str'], ['怪力', 'str'], ['勇猛', 'str'], ['武練', 'str'], ['鬼種', 'str'],
  ['カリスマ', 'atk'], ['皇帝特権', 'atk'], ['軍略', 'np'], ['黄金律', 'charge'], ['高速', 'charge'], ['吸血', 'charge'], ['魔術', 'mag'], ['ルーン', 'debuff'],
  ['魅了', 'charm'], ['黒子', 'charm'], ['魔眼', 'charm'], ['美貌', 'charm'], ['話術', 'debuff'], ['拷問', 'debuff'], ['破壊工作', 'debuff'], ['無辜', 'debuff'],
  ['天性の肉体', 'heal'], ['再生', 'heal'], ['治癒', 'heal'], ['加護', 'def'], ['守護', 'def'], ['変化', 'def'], ['縮地', 'agi'], ['騎射', 'agi'], ['早撃ち', 'agi'],
];
function skillCode(name) { for (const [k, c] of SKILL_AUTO) if (name.includes(k)) return c; return 'atk'; }
// ランク → 強さ
function skillV(rank) {
  if (rank === '－') return 10;   // ランクのないスキル（FGOで「－」）
  const m = /^(EX|[A-E])([+\-]*)$/.exec(rank || 'C'); if (!m) return 6;
  const base = { EX: 12, A: 10, B: 8, C: 6, D: 4, E: 3 }[m[1]];
  return base + (m[2].match(/\+/g) || []).length - (m[2].match(/-/g) || []).length;
}

// ---- クラスの標準のクラススキル ----
const CLASS_SKILL_DEFAULT = {
  'セイバー': '対魔力B,騎乗B', 'アーチャー': '対魔力D,単独行動B', 'ランサー': '対魔力C', 'ライダー': '対魔力C,騎乗B',
  'キャスター': '陣地作成B,道具作成B', 'アサシン': '気配遮断B', 'バーサーカー': '狂化B', 'ルーラー': '対魔力A,真名看破B',
  'アヴェンジャー': '復讐者B,忘却補正B,自己回復（魔力）C', 'アルターエゴ': '対魔力C,女神の神核C', 'ムーンキャンサー': '対魔力C,陣地作成A',
  'フォーリナー': '領域外の生命B,神性B', 'シールダー': '対魔力A,騎乗C', 'プリテンダー': '対魔力C,陣地作成B',
};
// ---- クラススキルの効果（常に働く） ----
const CLASS_FX = {
  '対魔力':   { desc: v => `敵の魔術戦-${Math.ceil(v / 2)}・弱体や行動封じを${v * 5}%で防ぐ` },
  '騎乗':     { desc: v => `機動戦+${Math.ceil(v / 3)}` },
  '単独行動': { desc: v => `毎日、魔力+${Math.ceil(v / 2)}` },
  '陣地作成': { desc: v => `拠点での迎撃+${Math.ceil(v / 2)}` },
  '道具作成': { desc: v => `毎日${10 + v}%で治癒の霊薬を作る` },
  '気配遮断': { desc: v => `奇襲の初撃+${v}・敵マスター狙い+${Math.ceil(v / 2)}` },
  '狂化':     { desc: v => `すべての攻撃+${Math.ceil(v / 2)}・受けるダメージ+${Math.ceil(v / 4)}` },
  '神性':     { desc: v => `すべての攻撃+${Math.ceil(v / 4)}` },
  '女神の神核': { desc: v => `すべての攻撃+${Math.ceil(v / 4)}・受けるダメージ-${Math.ceil(v / 4)}` },
  '真名看破': { desc: () => '対面した敵の真名を見抜く' },
  '復讐者':   { desc: v => `HPが半分を切ると、すべての攻撃+${Math.ceil(v / 2)}` },
  '忘却補正': { desc: v => `会心率+${v}%` },
  '自己回復（魔力）': { desc: v => `毎手番、魔力+${Math.ceil(v / 3)}` },
  '領域外の生命': { desc: v => `受けるダメージ-${Math.ceil(v / 4)}・弱体を${v * 5}%で防ぐ` },
};

// ---- 全サーヴァントのスキル ----
const SKILL_DATA = {
  // セイバー
  artoria: '対魔力A,騎乗B|理想郷の騎士:EX:atk+charge,竜の炉心:B:str+np,輝ける路:EX:charge',
  nero: '対魔力C,騎乗B|富の杯:B:charge+mag,皇帝特権（喝采）:EX:atk+def,三度、落陽を迎えても:EX:guts+cleanse',
  siegfried: '騎乗B|貪欲なる黄金:A:charge+atk,仕切り直し:A:cleanse,竜殺し:A++:str+atk',
  mordred: '対魔力B,騎乗B|赤雷の騎士:A+:str+crit,シガレット・ライオン:B+:crit,不貞隠しの兜:EX:cleanse+def',
  okita: '対魔力E,騎乗E|縮地:B+:agi+atk,絶刀:A:crit+charge,心眼（偽）:A:evade+crit',
  musashi: '対魔力A|第五勢:A+:def,天眼:A+:np+pierce,無空:A:evade+cleanse',
  gawain: '対魔力B,騎乗B|聖者の数字:EX:str+atk,不夜のカリスマ:B:atk,ベルシラックの帯:EX:guts+charge',
  deon: '対魔力C,騎乗B|心眼（真）:C:evade+def,白百合に輝きを:A+:cleanse+mag,麗しの風貌:C:heal',
  rama: '対魔力A,騎乗A+,神性A|武の祝福:A:crit,カリスマ:B:atk,再縁の夢:EX:guts+heal',
  bedivere: '対魔力B,騎乗A|騎士の軍略:B:np+charge,沈着冷静:B:charge,守護の誓約:B:def',
  lancelot_saber: '対魔力B,騎乗B|湖の騎士:A:charge,無窮の武練:A+:insight+crit,騎士は徒手にて死せず:A++:crit',
  munenori: '対魔力C,騎乗B|新陰流:A++:mag+crit,水月:B++:evade+atk,無刀取り:A:debuff+charge',
  suzuka: '対魔力A,騎乗B,神性A|神通力（ＪＫ）:B+:str+crit,魔眼:B+:charm+debuff,才知の祝福:C:sure+charge',
  tsuna: '対魔力A,騎乗B|無窮の武練（対魔）:A-:crit,水天の徒:A:np+evade,一条戻橋の腕斬:EX:sure+str',
  artoria_alter: '対魔力B|魔力放出（逆鱗）:A:str+charge,宵闇の星:A:charge,カリスマ:E:atk',
  fergus: '対魔力B,騎乗B|勇猛:A:atk,勇士の矜持:A:str+crit,心眼（真）:A:evade+def',
  charlemagne: '対魔力A,騎乗A|王道踏破:C+:evade,聖騎士帝:EX:atk+charge,魔力放出（光）:A:agi+crit',
  muramasa: '対魔力B,陣地作成A|様物:B+:atk+agi,業の目:A:pierce+evade,焔:EX:charge',
  saito: '対魔力D,単独行動C|抜刀自在:B:mag+str,心眼（真）:B:evade+def,無敵の剣:A+:crit+atk',
  altera: '対魔力B,騎乗A,神性B|神の鞭:A:dispel+np,完全構造体:EX:heal+charge,星の紋章:EX:atk',
  // アーチャー
  emiya: '対魔力D,単独行動B|心眼（真）:EX:evade+atk,鷹の目:B+:crit,回路接続:EX:atk+agi',
  gilgamesh: '対魔力E,単独行動A+,神性B|すべてを見たもの:EX:atk+np,黄金律:A:charge,バビロンの蔵:EX:crit+charge',
  atalante: '対魔力D,単独行動A|アルカディア越え:A:agi,追い込みの美学:C:crit,カリュドーン狩り:EX:evade+charge',
  robin: '対魔力D,単独行動A|破壊工作:A:debuff,森の賢者:D:charge+mag,皐月の王:B:sure+evade',
  nobunaga: '対魔力B,単独行動B|信長タクティクス:B:np+str,天下布武:A:pierce+atk,魔王:A:crit',
  arash: '対魔力C,単独行動C|頑健:EX:def,千里眼:A:crit,弓矢作成:A:charge+heal',
  tristan: '対魔力B,単独行動B|声高らかに愛を讃えん:A:cleanse+agi,祝福されぬ生誕:B:charge,騎士王への諫言:B:dispel+debuff',
  euryale: '対魔力A,単独行動A+,女神の神核EX|吸血:C:drain+charge,魅惑の美声:A:charm,女神のきまぐれ:A:mag',
  arjuna: '対魔力C,単独行動A,神性B|千里眼（射手）:B+:crit,授かりの英雄:A+:regen+charge,炎神の咆哮:EX:np+mag',
  napoleon: '対魔力C,単独行動C|凱旋のカリスマ:B:atk,グランダルメ:A:np,可能性の光:B:charge+pierce',
  ishtar: '対魔力A,単独行動A,女神の神核B|美の顕現:B:atk+crit,輝ける大王冠:A:charge+pierce,絶対豪運宝石圏:A:str+atk',
  tomoe: '対魔力B,単独行動A,狂化E|鬼種の魔:B:atk+np,乱戦の心得:B++:crit+charge,血脈励起:A:guts+heal',
  billy: '単独行動A,騎乗C+|射撃:A++:crit,クイックドロウ:A+:charge,少年悪漢王:EX:evade+crit',
  chiron: '対魔力B,単独行動A,神性C|心眼（真）:A:evade+def,永生の奉献:EX:crit,神授の智慧:A+:atk+agi',
  tesla: '対魔力C,単独行動B|テスラコイル:A++:charge,天賦の叡智:EX:guts+def,星の開拓者:EX:pierce+charge',
  tawara: '対魔力C,単独行動B|龍神の加護:C:str+heal,矢避けの加護:C:evade+def,無尽俵:EX:heal+str',
  // ランサー
  cuchulainn: '対魔力C,神性B|四枝の浅瀬:A:guts,矢避けの加護:B:evade+def,仕切り直し:C:cleanse',
  diarmuid: '対魔力B|心眼（真）:B:evade+def,愛の黒子:C:debuff,悲恋繚乱:A:agi+mag',
  scathach: '対魔力A|魔境の智慧:A+:crit+evade,原初のルーン:－:agi+charge,神殺し:EX:pierce+atk',
  karna: '対魔力C,騎乗A,神性A|貧者の見識:A:drain,太陽神の閃光:EX:np+agi,喜捨の末:－:charge+crit',
  leonidas: '対魔力C|殿の矜持:EX:atk+charge,三百の奮闘:A+:guts,戦士の雄叫び:B:str',
  elizabeth: '対魔力A,陣地作成B|嗜虐のカリスマ:A:atk,チェイテの夜:B:expose+drain,熱血のアンコール:A:guts+charge',
  hector: '対魔力B,騎乗B|トロイアの守護者:A:def+np,友誼の証明:C:charm+drain,守勢のカリスマ:A:atk+cleanse',
  brynhild: '対魔力B,騎乗A,神性E|魔力放出（炎）:B:str+np,原初のルーン:－:charge+debuff,英雄の介添:C++:crit+heal',
  inshun: '対魔力D+|宗和の心得:B:sure,生死流転の武:A:agi+mag,先の先:B+:drain+expose',
  shobun: '対魔力D|中国武術（六合大槍）:A+++:sure+crit,圏境:B:evade+crit,絶招:B++:pierce+mag',
  romulus: '対魔力B|浪漫の風:B+:heal+charge,皇帝特権:EX:atk+def,七つの丘:EX:guts+str',
  vlad_lancer: '対魔力C|信仰の加護:A+++:heal+def,悪魔の軍略:A:np+str,無辜の怪物:A:crit',
  kagetora: '対魔力C,騎乗C,神性C|運は天に在り:A+:mag+crit,鎧は胸に在り:A:evade+charge,手柄は足に在り:A:atk+crit',
  parvati: '対魔力A,女神の神核B|イマジナリ・アラウンド:EX:agi+charge,カーマの灰:EX:def+atk,女神の恩恵:EX:charge+heal',
  finn: '対魔力B,神性D|千里眼（麗）:B++:crit+charge,華麗奔放:A:evade+charge,魔術:B:mag',
  // ライダー
  medusa: '対魔力B,騎乗A+,単独行動C,神性E-|魔眼:A+:charm,蛇怪変生:B:atk+crit,鮮血神殿:B:charge',
  iskandar: '対魔力D,騎乗A+,神性C|彼方に向かう者たち:A:atk+pierce,制圧軍略:A:np+crit,雷の征服者:EX:str',
  astolfo: '対魔力A,騎乗A+,単独行動B|怪力:C-:atk,触れれば転倒！:D:charm,理性蒸発:D+:crit+charge',
  ushiwakamaru: '対魔力C,騎乗A+|天狗の兵法:EX:agi+charge,六韜秘術・迅雷風烈:A:atk+crit,燕の早業:B:evade',
  drake: '対魔力D,騎乗B|未踏の先へ:A:np+atk,駆け抜ける黄金律:A:pierce+charge,星の開拓者:EX:charge+pierce',
  marie: '対魔力C,騎乗A+|王統の音色:B+:charm+atk,麗しの姫君:A:evade+regen,神の恩寵:B:heal',
  achilles: '対魔力C,騎乗A+,神性C|彗星走法:A+:agi+crit,勇者の不凋花:B:evade+def,宙駆ける星の穂先:B+:charge',
  ozymandias: '対魔力B,騎乗A+,神性B|熱砂の神王:A:atk+crit,皇帝特権:A:heal+atk,太陽神の加護:A:charge',
  georgios: '対魔力A,騎乗B|守護騎士:A+:def,殉教者の魂:B+:heal,戦闘続行:A:guts',
  teach: '対魔力E|嵐の航海者:A:np+atk,海賊の誉れ:B:guts+atk,紳士的な愛:C:heal',
  columbus: '対魔力D,騎乗B|嵐の航海者:B:np+atk,不屈の意志:C:guts+charge,コンキスタドール:EX:str',
  medb: '対魔力B,騎乗A|女王の躰:A+:regen+charge,女王の躾:A:atk+heal,愛しき私の蜂蜜酒:C:charm+expose',
  boudica: '対魔力D,騎乗A|勝利の女王:A:crit+atk,戦場の糧:A+:guts+heal,アンドラスタの加護:A:mag',
  taikobo: '騎乗A+|原始兵法:A+:agi+atk,封神執行:B:drain+atk,思想鍵紋:EX:charge',
  ryoma: '対魔力C,騎乗A+,神性B-|カリスマ:C+:atk,船中八策:A:charge,維新の英雄:A:mag',
  nemo: '騎乗A+,神性A|波影の潜航者:A:np+atk,不撓不屈:B+:guts+charge,旅の導き:C++:mag',
  // キャスター
  medea: '陣地作成A,道具作成A|高速神言:A:charge,金羊の皮:－:heal,コルキスの魔女:A:mag+np',
  gilles: '陣地作成B|精神汚染:A:def,冒涜審美:C+++:expose+debuff,深淵の邪視:B+++:charm+expose',
  tamamo: '陣地作成C,神性A|呪層・廣日照:A:drain+np,那須野に謡う:EX:def+charge,狐の嫁入り:EX:mag+heal',
  merlin: '陣地作成C,道具作成C|夢幻のカリスマ:A:atk+charge,幻術:A+:evade+crit,英雄作成:EX:str+heal',
  zhuge: '陣地作成A,道具作成B|時計塔の奇宝:EX:np+crit,軍師の忠言:A+:def+charge,軍師の指揮:A+:atk+charge',
  andersen: '陣地作成D,道具作成C|人間観察:A++:crit+charge,高速詠唱:E:charge,人魚姫の愛:EX:np+charge',
  cu_caster: '陣地作成B,神性B|原初のルーン:－:crit+charge,矢避けの加護:A:evade+def,泉にて:EX:cleanse+atk',
  shakespeare: '陣地作成C|エンチャント:A:str,弱強五歩格:A+:evade+heal,国王一座:C:charge',
  nursery: '陣地作成A|自己改造:A:crit,トミー・サムの秘密の絵本:A:def+mag,一方その頃:A:cleanse+charge',
  blavatsky: '陣地作成A,道具作成B|魔力同調:C:charge,マハトマ:A++:np+charge,未知への探求:B:atk+agi',
  murasaki: '陣地作成C+,道具作成C|歌仙の詩歌:A:expose+atk,呪術（詞）:D+:drain+charge,紫式部日記:B++:def+atk',
  paracelsus: '陣地作成A,道具作成EX|高速詠唱:A:charge,エレメンタル:A+:mag,賢者の石:A+:guts+charge',
  avicebron: '陣地作成B,道具作成B+|数秘術:B:atk+mag,高速詠唱:B+:charge,平穏の無花果:EX:guts+evade',
  sanzang: '陣地作成A+,神性D|高速読経:A:charge+np,妖惹の紅顔:A+:def+atk,三蔵の教え:A:cleanse+charge',
  skadi: '陣地作成EX,道具作成A,女神の神核A|原初のルーン:－:agi+crit,凍える吹雪:B:expose+debuff,大神の叡智:B+:charge',
  medea_lily: '陣地作成B,道具作成B|高速神言:A:charge,耐毒:A++:cleanse,うたかたの恋:EX:heal',
  mozart: '陣地作成B|アマデウス:EX:mag+charge,天使の調べ:A:debuff+expose,小さな夜の曲:EX:crit',
  artoria_caster: '対魔力A,陣地作成EX|希望のカリスマ:B:atk+charge,湖の加護:A:charge,選定の剣:EX:evade+mag',
  davinci: '陣地作成A,道具作成A|聡明叡知:EX:np+def,モナ・リザ:A+:regen+charge,星の開拓者:EX:charge+pierce',
  // アサシン
  kojiro: '気配遮断D|心眼（偽）:A:evade+crit,透化:A+:cleanse+expose,宗和の心得:B++:sure+crit',
  hassan: '気配遮断A+|投擲／回収:A:agi,自己改造:C:crit,風除けの加護:A:evade',
  jack: '気配遮断A+|霧夜の殺人:EX:np+agi,情報抹消:B:dispel+debuff,外科手術:E:heal',
  jingke: '気配遮断B|抑制:A:crit,十歩殺一人:B+:expose+atk,傍若無人:A:agi+crit',
  shiki: '気配遮断C,単独行動A|直死の魔眼:A:pierce+mag,雨に出遭う:B:evade+crit,陰陽魚:B:charge',
  serenity: '気配遮断A+,単独行動A|変化（潜入特化）:C:drain+debuff,毒の刃:C++:debuff,青ざめた死の舞踏:A:mag',
  hundred: '気配遮断A|蔵知の司書:B:charge+crit,専科百般:A+:atk+agi,戦闘撤退:B:heal',
  carmilla: '気配遮断D|吸血:C:drain+charge,拷問技術:A:expose,鮮血の湯浴み:A:debuff',
  shuten: '気配遮断C,神性C|果実の酒気:A:charm+expose,鬼種の魔:A:atk+np,鬼の首:EX:guts+charge',
  kotaro: '気配遮断A+|破壊工作:B+:debuff,忍術:A+++:evade,風声鶴唳:C++:expose',
  danzo: '気配遮断A|人造四肢（絡繰）:A++:atk+agi,忍術:A:agi+evade,絡繰幻法:B+:evade',
  izo: '気配遮断B|人斬り:A:crit+atk,心眼（偽）:C:evade+crit,撃剣矯捷なること隼の如し:A+:mag+crit',
  mata_hari: '気配遮断C|バンセンヌに陽は落ちる:EX:crit,耽溺の芳甘:A:charm+expose,ダブルクロス:B:expose+drain',
  yan_qing: '気配遮断C|燕青拳:EX:atk+crit,ドッペルゲンガー:B+:agi+crit,天巧星:A+:crit',
  wu_zetian: '気配遮断D|焦骨牡丹:A+:expose,女中英主:B+:heal+atk,女帝のカリスマ:A:atk+agi',
  // バーサーカー
  heracles: '狂化B,神性A|勇猛:A+:atk,心眼（偽）:B:evade+crit,不撓不屈:A:guts',
  lancelot: '狂化C,対魔力E|無窮の武練:A+:insight+crit,精霊の加護:A:crit,魔力逆流:A:charge+crit',
  lubu: '狂化A|勇猛:B:atk,反骨の相:B:def,乱世の梟雄:A:np+crit',
  frankenstein: '狂化D|ガルバニズム:B:charge,虚ろなる生者の嘆き:C:charm+expose,オーバーロード:C:np',
  kintoki: '狂化E,神性D|怪力:A+:atk,動物会話:C:charge,天性の肉体:A:heal',
  spartacus: '狂化EX|被虐の誉れ:B+:regen,不屈の意志:A:guts+charge,剣の凱旋:B:str+heal',
  kiyohime: '狂化EX|変化（火竜）:C+:def,スーパーポジティブストーカー:A+:expose+atk,焔色の接吻:A:cleanse+str',
  tamamo_cat: '狂化C|おかえりキャット:A:atk+crit,呪層・猫日照:B:evade+drain,変化（ランチ）:A:def+heal',
  beowulf: '狂化E-|ベルセルク:A:np+atk,奮起の勇者:A+:crit,堅忍の老境:A:guts+crit',
  caligula: '狂化A+|加虐体質:A:atk,皇帝特権:A:heal+atk,在りし日の栄光:B:str',
  darius: '狂化B|神の門は閉ざされず:A:charge+str,仕切り直し:A:cleanse,アケメネスの誇り:A+:guts+expose',
  vlad_berserker: '狂化EX|吸血:A:drain+charge,鮮血の伝承:A+:atk+def,戦慄の不死者:A+:guts+charge',
  ibaraki: '狂化B|鬼種の魔:A:atk+np,大江の鬼あばれ:A+:cleanse+crit,変化:A:def',
  raikou: '対魔力D,狂化EX,騎乗A+,神性C|源氏の武練:EX:crit,雷神の顕:A+:str+evade,神秘殺し:A:pierce+atk',
  hijikata: '狂化D+|戦場の鬼:B:str,凄烈たる道行き:B+:guts+cleanse,局中法度:EX:crit+charge',
  nightingale: '狂化EX|鋼の看護:A+:heal,人体理解:A:def+atk,天使の叫び:EX:str+crit',
  penthesilea: '狂化EX,神性B|アマゾネスの女王:A:atk+charge,黄金律（美）:A:charge,軍神咆哮:A+:str+atk',
  // エクストラクラス
  jeanne: '対魔力EX,真名看破B|清冽なる祈りの果てに:EX:mag+charge,燦然たる聖光の復権:A:expose+debuff,神明裁決:A:charm',
  amakusa: '対魔力A,真名看破B|長き旅路への祈り:A:crit+charge,熾天の杯:EX:drain+expose,神明裁決（偽）:C++:charm+str',
  martha_ruler: '対魔力EX,真名看破D|水辺の聖女:B+:charge+atk,天性の肉体（海）:A:heal,ヤコブの手足:B:pierce+atk',
  holmes: '陣地作成EX,真名看破EX|天賦の見識:A+++:drain+expose,明かす者:EX:charge+crit,バリツ:B++:evade+mag',
  jalter: '復讐者B,忘却補正A,自己回復（魔力）A+|自己改造:EX:crit,竜の魔女:EX:atk,うたかたの夢:EX:str+evade',
  edmond: '復讐者A,忘却補正B,自己回復（魔力）D|鋼鉄の決意:EX:pierce+atk,モンテ・クリストの秘宝:A+:charge+dispel,窮地の智慧:A:cleanse+drain',
  gorgon: '復讐者B,忘却補正C,自己回復（魔力）A|巨怪蹂躙:EX:atk+crit,変転の魔:B++:guts+crit,魔眼:A++:charm',
  salieri: '復讐者C,忘却補正B,自己回復（魔力）C|無辜の怪物:EX:crit,慟哭外装:A:mag,おぞましき燎原の火:A+:expose+crit',
  meltryllis: '対魔力B,騎乗B,単独行動A,女神の神核B|クライム・バレエ:A+:evade+charge,加虐体質:A+:atk+crit,メルトウイルス:EX:np+debuff',
  passionlip: '対魔力C,単独行動C,気配遮断A+,女神の神核C|ブレスト・バレー:A+:def+str,被虐体質:A+:atk+def,トラッシュ＆クラッシュ:EX:pierce+atk',
  okita_alter: '対魔力B,単独行動A|極地:A+:agi+str,不断:B+:charge+crit,無辺:A+:np+evade',
  doman: '陣地作成B,道具作成A,対魔力A|リディクールキャット:EX:debuff+expose,黒き命:A:guts+crit,道満の呪:A++:charge+atk',
  bb: '陣地作成A,領域外の生命B,女神の神核A|自己改造（愛）:EX:crit+atk,黄金の豚の杯:A:charge+heal,無貌の月:EX:insight',
  abigail: '領域外の生命EX,神性B|深淵にて光となれり:A:np+charge,正気喪失:B:expose+charm,セイレムの魔女:A++:drain+debuff',
  hokusai: '領域外の生命EX,道具作成B,陣地作成D,神性B|森羅万象:A+:evade+charge,父娘の絆:A:mag,雅号・異星蛸:A:expose+crit',
  mash: '対魔力A,騎乗C|誉れ高き雪花の盾:B:def+charge,時に煙る白亜の壁:A:evade+charge,奮い断つ決意の盾:A:charge',
  oberon: '陣地作成E-,道具作成A+,騎乗A|夜のとばり:EX:np+charge,朝のひばり:EX:charge,夢のおわり:EX:str',
};

// ---- 解釈 ----
const SKILL_CACHE = {};
function skillsOf(sv) {
  if (!sv) return { cls: [], act: [] };
  if (SKILL_CACHE[sv.id]) return SKILL_CACHE[sv.id];
  const raw = SKILL_DATA[sv.id] || '|';
  const [c, a] = raw.split('|');
  const clsStr = c || CLASS_SKILL_DEFAULT[sv.cls] || '';
  const cls = clsStr.split(',').filter(Boolean).map(t => { const m = /^(.+?)(EX|[A-E][+\-]*)$/.exec(t.trim()); return m ? { name: m[1], rank: m[2], v: skillV(m[2]) } : null; }).filter(Boolean);
  // 効果は「code」または「code+code」（2つまで）
  const act = (a || '').split(',').filter(Boolean).map(t => {
    const [name, rank, code] = t.split(':'); const codes = (code || skillCode(name)).split('+').filter(c => SKILL_FX[c]).slice(0, 2);
    const v = skillV(rank); return { name, rank, code: codes[0], codes, v, v2: skillV2(v) };
  });
  return (SKILL_CACHE[sv.id] = { cls, act });
}
function classSkillV(sv, name) { const c = skillsOf(sv).cls.find(x => x.name === name); return c ? c.v : 0; }
function skillDesc(s) { return s.codes.map((c, k) => SKILL_FX[c].desc(k ? s.v2 : s.v)).join('／'); }
function skillTag(s) { return s.codes.map(c => SKILL_FX[c].tag).join('＋'); }
// 効果の小さな札（色つき）
function skillChips(s) { return s.codes.map(c => `<i class="fx-chip ${SKILL_SHORT[c][1]}">${SKILL_SHORT[c][0]}</i>`).join(''); }
// 効果ごとの説明（行に分けて）
function skillLines(s) { return s.codes.map((c, k) => `<span class="sk-line"><i class="fx-chip ${SKILL_SHORT[c][1]}">${SKILL_SHORT[c][0]}</i>${SKILL_FX[c].desc(k ? s.v2 : s.v)}</span>`).join(''); }
function classDesc(c) { return CLASS_FX[c.name] ? CLASS_FX[c.name].desc(c.v) : '―'; }
// ステータス画面用
function skillListHTML(sv) {
  const s = skillsOf(sv);
  return `<div class="skill-list">${s.act.map(x => `<div><b>${x.name}</b><em>${x.rank}</em><span class="sk-lines">${skillLines(x)}</span></div>`).join('')}</div>` +
    (s.cls.length ? `<div class="skill-list cls">${s.cls.map(x => `<div><b>${x.name}</b><em>${x.rank}</em><span>${classDesc(x)}</span></div>`).join('')}</div>` : '');
}

// =============================================================
//  戦闘での処理
//   side は 'me'（自分のサーヴァント）か 'en'（敵）
// =============================================================
function sideSv(side) { return side === 'me' ? servantOf(G) : servantOf(B.r); }
function skillInit() { B.sk = { me: {}, en: {} }; B.buf = { me: [], en: [] }; B.guts = { me: 0, en: 0 }; B.npUsed = { me: false, en: false }; B.evade = { me: 0, en: 0 }; B.stun = { me: false, en: false }; B.skill = null; }
function buffSum(side, code) { return (B.buf[side] || []).filter(b => b.code === code).reduce((s, b) => s + b.v, 0); }
// スキルを使う
function skillActivate(side, idx, log) {
  const sv = sideSv(side); const s = skillsOf(sv).act[idx]; if (!s || B.sk[side][idx]) return;
  B.sk[side][idx] = true;
  const who = side === 'me' ? servantOf(G).short : enemyName(); const foe = side === 'me' ? 'en' : 'me';
  const resist = () => { const t = sideSv(foe); const v = classSkillV(t, '対魔力') + classSkillV(t, '領域外の生命'); return Math.random() * 100 < v * 5; };
  const t = s.codes.map((c, k) => skillApply(side, c, k ? s.v2 : s.v, resist, foe)).join('／');
  log.push(`<span class="skill-use ${side}">【スキル】${who}「${s.name}」${s.rank}――${t}</span>`);
  if (B.fxq) B.fxq.push({ type: 'sfx', name: s.codes.some(c => c === 'heal' || c === 'regen') ? 'heal' : 'skill' });
}
// 効果1つ分を働かせて、ログ用の短い説明を返す
function skillApply(side, code, v, resist, foe) {
  let t = '';
  switch (code) {
    case 'heal': if (side === 'me') shp(v * 3); else B.r.hp = Math.min(B.r.hpMax, B.r.hp + v * 3); t = `HP+${v * 3}`; break;
    case 'charge': if (side === 'me') mp(v * 3); else B.r.mp = Math.min(100, B.r.mp + v * 3); t = `魔力+${v * 3}`; break;
    case 'guts': B.guts[side] = (B.guts[side] || 0) + 1; t = '戦闘続行の加護'; break;
    case 'evade': B.evade[side]++; t = '次の攻撃を回避する構え'; break;
    case 'insight': if (side === 'me') { B.sure = true; B.charge += v; } else B.echarge += v; t = '相手の動きを見切った'; break;
    case 'charm': if (resist()) t = '――だが、対魔力に阻まれた'; else { B.stun[foe] = Math.random() < 0.6; t = B.stun[foe] ? '相手の動きを封じた！' : '……相手は踏みとどまった'; } break;
    case 'debuff': if (resist()) { t = '――だが、対魔力に阻まれた'; break; } B.buf[side].push({ code: 'debuff', v: v, turns: 3 }); t = SKILL_FX.debuff.desc(v); break;
    case 'dispel': case 'drain': case 'cleanse': {
      const o = []; npApply(side, { code: code, v: Math.round(v * 2.5) }, o);
      if (code === 'cleanse') { const h = v * 2; if (side === 'me') shp(h); else B.r.hp = Math.min(B.r.hpMax, B.r.hp + h); o.push(`HP+${h}`); }
      t = o.join('・'); break;
    }
    case 'expose': if (resist()) { t = '――だが、対魔力に阻まれた'; break; } B.buf[side].push({ code: 'expose', v: Math.ceil(v / 2), turns: 3 }); t = SKILL_FX.expose.desc(v); break;
    case 'regen': B.buf[side].push({ code: 'regen', v: Math.ceil(v * 0.7), turns: 5 }); t = SKILL_FX.regen.desc(v); break;   // 次の手番から4手番
    case 'sure': B.buf[side].push({ code: 'sure', v: 1, turns: 3 }); B.buf[side].push({ code: 'atk', v: Math.ceil(v / 3), turns: 3 }); t = SKILL_FX.sure.desc(v); break;
    case 'np': B.buf[side].push({ code: 'np', v: Math.round(v * 1.5), turns: 3 }); if (side === 'me') mp(10); else B.r.mp = Math.min(100, B.r.mp + 10); t = SKILL_FX.np.desc(v); break;
    default: B.buf[side].push({ code: code, v: code === 'atk' ? Math.ceil(v * 0.7) : code === 'def' ? Math.ceil(v * 0.8) : code === 'crit' ? v * 3 : code === 'pierce' ? Math.ceil(v / 2) : code === 'master' ? v * 2 : v, turns: 3 }); t = SKILL_FX[code].desc(v);
  }
  return t;
}

// 敵のスキル：ときどき使う（HPが減ると回復・戦闘続行を優先）
function enemySkillAI(log) {
  if (B.beast || B.boss) { if (Math.random() < 0.25) { B.buf.en.push({ code: 'atk', v: 6, turns: 2 }); log.push(`<span class="skill-use en">【スキル】${enemyName()}の霊基が膨れ上がる――攻撃強化</span>`); } return; }
  const list = skillsOf(sideSv('en')).act.map((s, i) => ({ s, i })).filter(x => !B.sk.en[x.i] && !x.s.codes.includes('master'));
  if (!list.length || Math.random() > 0.3) return;
  const low = B.r.hp < B.r.hpMax * 0.45;
  const pref = low ? list.find(x => x.s.codes.some(c => ['heal', 'guts', 'def', 'regen', 'cleanse'].includes(c))) : null;
  skillActivate('en', (pref || pick(list)).i, log);
}
// 判定への補正（tac：その側の行動、foeTac：相手の行動）
function skillMod(side, tac, foeTac) {
  const sv = sideSv(side); const foe = side === 'me' ? 'en' : 'me';
  let m = 0; const atk = ['str', 'agi', 'mag'].includes(tac);
  if (atk) m += buffSum(side, tac) + buffSum(side, 'atk');
  if (tac === 'np') m += buffSum(side, 'np') + Math.round(buffSum(side, 'atk') / 2);
  if (tac === 'agi') m += Math.ceil(classSkillV(sv, '騎乗') / 3);
  if (atk || tac === 'np') {
    m += Math.ceil(classSkillV(sv, '狂化') / 2) + Math.ceil(classSkillV(sv, '神性') / 4) + Math.ceil(classSkillV(sv, '女神の神核') / 4);
    const hp = side === 'me' ? G.servant.hp / servantHpMax() : B.r.hp / B.r.hpMax;
    if (hp < 0.5) m += Math.ceil(classSkillV(sv, '復讐者') / 2);
    if (tac === 'agi' || tac === 'str' || tac === 'mag') if (buffSum(side, 'pierce') && foeTac === 'guard') m += buffSum(side, 'pierce');
  }
  if (tac === 'mag') m -= Math.ceil(classSkillV(sideSv(foe), '対魔力') / 2);   // 相手の対魔力
  m -= buffSum(foe, 'debuff');                                                // 相手から受けた弱体
  if (B.round === 1 && side === 'me' && B.opt.ambush) m += classSkillV(sv, '気配遮断');
  if (side === 'me' && B.opt.defend) m += Math.ceil(classSkillV(sv, '陣地作成') / 2);
  return m;
}
function skillCrit(side) { return buffSum(side, 'crit') + classSkillV(sideSv(side), '忘却補正'); }
function skillPierce(side) { return buffSum(side, 'pierce') > 0; }
// 受けるダメージの補正（回避・防御強化・狂化・女神の神核）
function skillDamage(side, d, log) {
  if (B.evade[side] > 0 && !B.sureHit) { B.evade[side]--; if (B.fxq) B.fxq.push({ type: 'sfx', name: 'evade' }); log.push(`<span class="note">${side === 'me' ? servantOf(G).short : enemyName()}は攻撃を見切ってかわした！</span>`); return 0; }
  const sv = sideSv(side);
  d = d + buffSum(side === 'me' ? 'en' : 'me', 'expose') - buffSum(side, 'def') + Math.ceil(classSkillV(sv, '狂化') / 4) - Math.ceil(classSkillV(sv, '女神の神核') / 4) - Math.ceil(classSkillV(sv, '領域外の生命') / 4);
  return Math.max(1, d);
}
// 手番の終わり：効果の残り手番を減らし、魔力の自己回復
function skillTick() {
  for (const side of ['me', 'en']) B.buf[side] = B.buf[side].map(b => ({ ...b, turns: b.turns - 1 })).filter(b => b.turns > 0);
  const v = classSkillV(servantOf(G), '自己回復（魔力）'); if (v) mp(Math.ceil(v / 3));
  const ev = classSkillV(servantOf(B.r), '自己回復（魔力）'); if (ev) B.r.mp = Math.min(100, B.r.mp + Math.ceil(ev / 3));
}
// 毎日：単独行動・道具作成
function skillDaily() {
  if (!G.servant) return;
  const sv = servantOf(G);
  const solo = classSkillV(sv, '単独行動'); if (solo) mp(Math.ceil(solo / 2));
  const craft = classSkillV(sv, '道具作成'); if (craft && Math.random() * 100 < 10 + craft && (G.items.potion || 0) < ITEM_MAX) { item('potion', 1); G.news.push(`${SV()}が、道具作成のスキルで治癒の霊薬を作っておいてくれた。（治癒の霊薬+1）`); }
}
// 戦闘画面のスキル欄：3つのスキルを同じ幅のカードで並べる。効果は色つきの札、詳しい説明は選んだときだけ下に出す
function skillRowHTML() {
  const s = skillsOf(servantOf(G)).act; if (!s.length) return '';
  const sel = B.skill != null ? s[B.skill] : null;
  return `<div class="mact sk"><div class="mact-head">${SV()}のスキル <span>各1回・行動と同時に発動</span></div><div class="sk-grid">` +
    s.map((x, i) => `<button class="sk-btn ${B.skill === i ? 'on' : ''}" data-skill="${i}" ${B.sk.me[i] ? 'disabled' : ''} aria-pressed="${B.skill === i}" aria-label="${x.name} ${x.rank}（${skillTag(x)}）${B.sk.me[i] ? '・使用済み' : ''}">` +
      `<span class="sk-name">${x.name}</span><span class="sk-foot"><em class="sk-rank">${x.rank}</em>${B.sk.me[i] ? '<span class="sk-used">使用済み</span>' : `<span class="sk-chips">${skillChips(x)}</span>`}</span></button>`).join('') +
    `</div><div class="skill-sel ${sel ? 'on' : ''}">${sel ? `<b>${sel.name} ${sel.rank}</b>${skillLines(sel)}<small>もう一度押すと取り消し</small>` : 'スキルを選ぶと、ここに効果が出る'}</div></div>`;
}
