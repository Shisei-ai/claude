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
  artoria: '対魔力A,騎乗B|理想郷の騎士:EX:atk,竜の炉心:B:str,輝ける路:EX:charge',
  nero: '対魔力C,騎乗B|富の杯:B:charge,皇帝特権（喝采）:EX:atk,三度、落陽を迎えても:EX:guts',
  siegfried: '騎乗B|貪欲なる黄金:A:charge,仕切り直し:A:cleanse,竜殺し:A++:str',
  mordred: '対魔力B,騎乗B|赤雷の騎士:A+:str,シガレット・ライオン:B+:crit,不貞隠しの兜:EX:cleanse',
  okita: '対魔力E,騎乗E|縮地:B+:agi,絶刀:A:crit,心眼（偽）:A:evade',
  musashi: '対魔力A|第五勢:A+:def,天眼:A+:np,無空:A:evade',
  gawain: '対魔力B,騎乗B|聖者の数字:EX:str,不夜のカリスマ:B:atk,ベルシラックの帯:EX:guts',
  deon: '対魔力C,騎乗B|心眼（真）:C:evade,白百合に輝きを:A+:cleanse,麗しの風貌:C:heal',
  rama: '対魔力A,騎乗A+,神性A|武の祝福:A:crit,カリスマ:B:atk,再縁の夢:EX:guts',
  bedivere: '対魔力B,騎乗A|騎士の軍略:B:np,沈着冷静:B:charge,守護の誓約:B:def',
  lancelot_saber: '対魔力B,騎乗B|湖の騎士:A:charge,無窮の武練:A+:insight,騎士は徒手にて死せず:A++:crit',
  munenori: '対魔力C,騎乗B|新陰流:A++:mag,水月:B++:evade,無刀取り:A:debuff',
  suzuka: '対魔力A,騎乗B,神性A|神通力（ＪＫ）:B+:str,魔眼:B+:charm,才知の祝福:C:sure',
  tsuna: '対魔力A,騎乗B|無窮の武練（対魔）:A-:crit,水天の徒:A:np,一条戻橋の腕斬:EX:sure',
  artoria_alter: '対魔力B|魔力放出（逆鱗）:A:str,宵闇の星:A:charge,カリスマ:E:atk',
  fergus: '対魔力B,騎乗B|勇猛:A:atk,勇士の矜持:A:str,心眼（真）:A:evade',
  charlemagne: '対魔力A,騎乗A|王道踏破:C+:evade,聖騎士帝:EX:atk,魔力放出（光）:A:agi',
  muramasa: '対魔力B,陣地作成A|様物:B+:atk,業の目:A:pierce,焔:EX:charge',
  saito: '対魔力D,単独行動C|抜刀自在:B:mag,心眼（真）:B:evade,無敵の剣:A+:crit',
  altera: '対魔力B,騎乗A,神性B|神の鞭:A:dispel,完全構造体:EX:heal,星の紋章:EX:atk',
  // アーチャー
  emiya: '対魔力D,単独行動B|心眼（真）:EX:evade,鷹の目:B+:crit,回路接続:EX:atk',
  gilgamesh: '対魔力E,単独行動A+,神性B|すべてを見たもの:EX:atk,黄金律:A:charge,バビロンの蔵:EX:crit',
  atalante: '対魔力D,単独行動A|アルカディア越え:A:agi,追い込みの美学:C:crit,カリュドーン狩り:EX:evade',
  robin: '対魔力D,単独行動A|破壊工作:A:debuff,森の賢者:D:charge,皐月の王:B:sure',
  nobunaga: '対魔力B,単独行動B|信長タクティクス:B:np,天下布武:A:pierce,魔王:A:crit',
  arash: '対魔力C,単独行動C|頑健:EX:def,千里眼:A:crit,弓矢作成:A:charge',
  tristan: '対魔力B,単独行動B|声高らかに愛を讃えん:A:cleanse,祝福されぬ生誕:B:charge,騎士王への諫言:B:dispel',
  euryale: '対魔力A,単独行動A+,女神の神核EX|吸血:C:drain,魅惑の美声:A:charm,女神のきまぐれ:A:mag',
  arjuna: '対魔力C,単独行動A,神性B|千里眼（射手）:B+:crit,授かりの英雄:A+:regen,炎神の咆哮:EX:np',
  napoleon: '対魔力C,単独行動C|凱旋のカリスマ:B:atk,グランダルメ:A:np,可能性の光:B:charge',
  ishtar: '対魔力A,単独行動A,女神の神核B|美の顕現:B:atk,輝ける大王冠:A:charge,絶対豪運宝石圏:A:str',
  tomoe: '対魔力B,単独行動A,狂化E|鬼種の魔:B:atk,乱戦の心得:B++:crit,血脈励起:A:guts',
  billy: '単独行動A,騎乗C+|射撃:A++:crit,クイックドロウ:A+:charge,少年悪漢王:EX:evade',
  chiron: '対魔力B,単独行動A,神性C|心眼（真）:A:evade,永生の奉献:EX:crit,神授の智慧:A+:atk',
  tesla: '対魔力C,単独行動B|テスラコイル:A++:charge,天賦の叡智:EX:guts,星の開拓者:EX:pierce',
  tawara: '対魔力C,単独行動B|龍神の加護:C:str,矢避けの加護:C:evade,無尽俵:EX:heal',
  // ランサー
  cuchulainn: '対魔力C,神性B|四枝の浅瀬:A:guts,矢避けの加護:B:evade,仕切り直し:C:cleanse',
  diarmuid: '対魔力B|心眼（真）:B:evade,愛の黒子:C:debuff,悲恋繚乱:A:agi',
  scathach: '対魔力A|魔境の智慧:A+:crit,原初のルーン:－:agi,神殺し:EX:pierce',
  karna: '対魔力C,騎乗A,神性A|貧者の見識:A:drain,太陽神の閃光:EX:np,喜捨の末:－:charge',
  leonidas: '対魔力C|殿の矜持:EX:atk,三百の奮闘:A+:guts,戦士の雄叫び:B:str',
  elizabeth: '対魔力A,陣地作成B|嗜虐のカリスマ:A:atk,チェイテの夜:B:expose,熱血のアンコール:A:guts',
  hector: '対魔力B,騎乗B|トロイアの守護者:A:def,友誼の証明:C:charm,守勢のカリスマ:A:atk',
  brynhild: '対魔力B,騎乗A,神性E|魔力放出（炎）:B:str,原初のルーン:－:charge,英雄の介添:C++:crit',
  inshun: '対魔力D+|宗和の心得:B:sure,生死流転の武:A:agi,先の先:B+:drain',
  shobun: '対魔力D|中国武術（六合大槍）:A+++:sure,圏境:B:evade,絶招:B++:pierce',
  romulus: '対魔力B|浪漫の風:B+:heal,皇帝特権:EX:atk,七つの丘:EX:guts',
  vlad_lancer: '対魔力C|信仰の加護:A+++:heal,悪魔の軍略:A:np,無辜の怪物:A:crit',
  kagetora: '対魔力C,騎乗C,神性C|運は天に在り:A+:mag,鎧は胸に在り:A:evade,手柄は足に在り:A:atk',
  parvati: '対魔力A,女神の神核B|イマジナリ・アラウンド:EX:agi,カーマの灰:EX:def,女神の恩恵:EX:charge',
  finn: '対魔力B,神性D|千里眼（麗）:B++:crit,華麗奔放:A:evade,魔術:B:mag',
  // ライダー
  medusa: '対魔力B,騎乗A+,単独行動C,神性E-|魔眼:A+:charm,蛇怪変生:B:atk,鮮血神殿:B:charge',
  iskandar: '対魔力D,騎乗A+,神性C|彼方に向かう者たち:A:atk,制圧軍略:A:np,雷の征服者:EX:str',
  astolfo: '対魔力A,騎乗A+,単独行動B|怪力:C-:atk,触れれば転倒！:D:charm,理性蒸発:D+:crit',
  ushiwakamaru: '対魔力C,騎乗A+|天狗の兵法:EX:agi,六韜秘術・迅雷風烈:A:atk,燕の早業:B:evade',
  drake: '対魔力D,騎乗B|未踏の先へ:A:np,駆け抜ける黄金律:A:pierce,星の開拓者:EX:charge',
  marie: '対魔力C,騎乗A+|王統の音色:B+:charm,麗しの姫君:A:evade,神の恩寵:B:heal',
  achilles: '対魔力C,騎乗A+,神性C|彗星走法:A+:agi,勇者の不凋花:B:evade,宙駆ける星の穂先:B+:charge',
  ozymandias: '対魔力B,騎乗A+,神性B|熱砂の神王:A:atk,皇帝特権:A:heal,太陽神の加護:A:charge',
  georgios: '対魔力A,騎乗B|守護騎士:A+:def,殉教者の魂:B+:heal,戦闘続行:A:guts',
  teach: '対魔力E|嵐の航海者:A:np,海賊の誉れ:B:guts,紳士的な愛:C:heal',
  columbus: '対魔力D,騎乗B|嵐の航海者:B:np,不屈の意志:C:guts,コンキスタドール:EX:str',
  medb: '対魔力B,騎乗A|女王の躰:A+:regen,女王の躾:A:atk,愛しき私の蜂蜜酒:C:charm',
  boudica: '対魔力D,騎乗A|勝利の女王:A:crit,戦場の糧:A+:guts,アンドラスタの加護:A:mag',
  taikobo: '騎乗A+|原始兵法:A+:agi,封神執行:B:drain,思想鍵紋:EX:charge',
  ryoma: '対魔力C,騎乗A+,神性B-|カリスマ:C+:atk,船中八策:A:charge,維新の英雄:A:mag',
  nemo: '騎乗A+,神性A|波影の潜航者:A:np,不撓不屈:B+:guts,旅の導き:C++:mag',
  // キャスター
  medea: '陣地作成A,道具作成A|高速神言:A:charge,金羊の皮:－:heal,コルキスの魔女:A:mag',
  gilles: '陣地作成B|精神汚染:A:def,冒涜審美:C+++:expose,深淵の邪視:B+++:charm',
  tamamo: '陣地作成C,神性A|呪層・廣日照:A:drain,那須野に謡う:EX:def,狐の嫁入り:EX:mag',
  merlin: '陣地作成C,道具作成C|夢幻のカリスマ:A:atk,幻術:A+:evade,英雄作成:EX:str',
  zhuge: '陣地作成A,道具作成B|時計塔の奇宝:EX:np,軍師の忠言:A+:def,軍師の指揮:A+:atk',
  andersen: '陣地作成D,道具作成C|人間観察:A++:crit,高速詠唱:E:charge,人魚姫の愛:EX:np',
  cu_caster: '陣地作成B,神性B|原初のルーン:－:crit,矢避けの加護:A:evade,泉にて:EX:cleanse',
  shakespeare: '陣地作成C|エンチャント:A:str,弱強五歩格:A+:evade,国王一座:C:charge',
  nursery: '陣地作成A|自己改造:A:crit,トミー・サムの秘密の絵本:A:def,一方その頃:A:cleanse',
  blavatsky: '陣地作成A,道具作成B|魔力同調:C:charge,マハトマ:A++:np,未知への探求:B:atk',
  murasaki: '陣地作成C+,道具作成C|歌仙の詩歌:A:expose,呪術（詞）:D+:drain,紫式部日記:B++:def',
  paracelsus: '陣地作成A,道具作成EX|高速詠唱:A:charge,エレメンタル:A+:mag,賢者の石:A+:guts',
  avicebron: '陣地作成B,道具作成B+|数秘術:B:atk,高速詠唱:B+:charge,平穏の無花果:EX:guts',
  sanzang: '陣地作成A+,神性D|高速読経:A:charge,妖惹の紅顔:A+:def,三蔵の教え:A:cleanse',
  skadi: '陣地作成EX,道具作成A,女神の神核A|原初のルーン:－:agi,凍える吹雪:B:expose,大神の叡智:B+:charge',
  medea_lily: '陣地作成B,道具作成B|高速神言:A:charge,耐毒:A++:cleanse,うたかたの恋:EX:heal',
  mozart: '陣地作成B|アマデウス:EX:mag,天使の調べ:A:debuff,小さな夜の曲:EX:crit',
  artoria_caster: '対魔力A,陣地作成EX|希望のカリスマ:B:atk,湖の加護:A:charge,選定の剣:EX:evade',
  davinci: '陣地作成A,道具作成A|聡明叡知:EX:np,モナ・リザ:A+:regen,星の開拓者:EX:charge',
  // アサシン
  kojiro: '気配遮断D|心眼（偽）:A:evade,透化:A+:cleanse,宗和の心得:B++:sure',
  hassan: '気配遮断A+|投擲／回収:A:agi,自己改造:C:crit,風除けの加護:A:evade',
  jack: '気配遮断A+|霧夜の殺人:EX:np,情報抹消:B:dispel,外科手術:E:heal',
  jingke: '気配遮断B|抑制:A:crit,十歩殺一人:B+:expose,傍若無人:A:agi',
  shiki: '気配遮断C,単独行動A|直死の魔眼:A:pierce,雨に出遭う:B:evade,陰陽魚:B:charge',
  serenity: '気配遮断A+,単独行動A|変化（潜入特化）:C:drain,毒の刃:C++:debuff,青ざめた死の舞踏:A:mag',
  hundred: '気配遮断A|蔵知の司書:B:charge,専科百般:A+:atk,戦闘撤退:B:heal',
  carmilla: '気配遮断D|吸血:C:drain,拷問技術:A:expose,鮮血の湯浴み:A:debuff',
  shuten: '気配遮断C,神性C|果実の酒気:A:charm,鬼種の魔:A:atk,鬼の首:EX:guts',
  kotaro: '気配遮断A+|破壊工作:B+:debuff,忍術:A+++:evade,風声鶴唳:C++:expose',
  danzo: '気配遮断A|人造四肢（絡繰）:A++:atk,忍術:A:agi,絡繰幻法:B+:evade',
  izo: '気配遮断B|人斬り:A:crit,心眼（偽）:C:evade,撃剣矯捷なること隼の如し:A+:mag',
  mata_hari: '気配遮断C|バンセンヌに陽は落ちる:EX:crit,耽溺の芳甘:A:charm,ダブルクロス:B:expose',
  yan_qing: '気配遮断C|燕青拳:EX:atk,ドッペルゲンガー:B+:agi,天巧星:A+:crit',
  wu_zetian: '気配遮断D|焦骨牡丹:A+:expose,女中英主:B+:heal,女帝のカリスマ:A:atk',
  // バーサーカー
  heracles: '狂化B,神性A|勇猛:A+:atk,心眼（偽）:B:evade,不撓不屈:A:guts',
  lancelot: '狂化C,対魔力E|無窮の武練:A+:insight,精霊の加護:A:crit,魔力逆流:A:charge',
  lubu: '狂化A|勇猛:B:atk,反骨の相:B:def,乱世の梟雄:A:np',
  frankenstein: '狂化D|ガルバニズム:B:charge,虚ろなる生者の嘆き:C:charm,オーバーロード:C:np',
  kintoki: '狂化E,神性D|怪力:A+:atk,動物会話:C:charge,天性の肉体:A:heal',
  spartacus: '狂化EX|被虐の誉れ:B+:regen,不屈の意志:A:guts,剣の凱旋:B:str',
  kiyohime: '狂化EX|変化（火竜）:C+:def,スーパーポジティブストーカー:A+:expose,焔色の接吻:A:cleanse',
  tamamo_cat: '狂化C|おかえりキャット:A:atk,呪層・猫日照:B:evade,変化（ランチ）:A:def',
  beowulf: '狂化E-|ベルセルク:A:np,奮起の勇者:A+:crit,堅忍の老境:A:guts',
  caligula: '狂化A+|加虐体質:A:atk,皇帝特権:A:heal,在りし日の栄光:B:str',
  darius: '狂化B|神の門は閉ざされず:A:charge,仕切り直し:A:cleanse,アケメネスの誇り:A+:guts',
  vlad_berserker: '狂化EX|吸血:A:drain,鮮血の伝承:A+:atk,戦慄の不死者:A+:guts',
  ibaraki: '狂化B|鬼種の魔:A:atk,大江の鬼あばれ:A+:cleanse,変化:A:def',
  raikou: '対魔力D,狂化EX,騎乗A+,神性C|源氏の武練:EX:crit,雷神の顕:A+:str,神秘殺し:A:pierce',
  hijikata: '狂化D+|戦場の鬼:B:str,凄烈たる道行き:B+:guts,局中法度:EX:crit',
  nightingale: '狂化EX|鋼の看護:A+:heal,人体理解:A:def,天使の叫び:EX:str',
  penthesilea: '狂化EX,神性B|アマゾネスの女王:A:atk,黄金律（美）:A:charge,軍神咆哮:A+:str',
  // エクストラクラス
  jeanne: '対魔力EX,真名看破B|清冽なる祈りの果てに:EX:mag,燦然たる聖光の復権:A:expose,神明裁決:A:charm',
  amakusa: '対魔力A,真名看破B|長き旅路への祈り:A:crit,熾天の杯:EX:drain,神明裁決（偽）:C++:charm',
  martha_ruler: '対魔力EX,真名看破D|水辺の聖女:B+:charge,天性の肉体（海）:A:heal,ヤコブの手足:B:pierce',
  holmes: '陣地作成EX,真名看破EX|天賦の見識:A+++:drain,明かす者:EX:charge,バリツ:B++:evade',
  jalter: '復讐者B,忘却補正A,自己回復（魔力）A+|自己改造:EX:crit,竜の魔女:EX:atk,うたかたの夢:EX:str',
  edmond: '復讐者A,忘却補正B,自己回復（魔力）D|鋼鉄の決意:EX:pierce,モンテ・クリストの秘宝:A+:charge,窮地の智慧:A:cleanse',
  gorgon: '復讐者B,忘却補正C,自己回復（魔力）A|巨怪蹂躙:EX:atk,変転の魔:B++:guts,魔眼:A++:charm',
  salieri: '復讐者C,忘却補正B,自己回復（魔力）C|無辜の怪物:EX:crit,慟哭外装:A:mag,おぞましき燎原の火:A+:expose',
  meltryllis: '対魔力B,騎乗B,単独行動A,女神の神核B|クライム・バレエ:A+:evade,加虐体質:A+:atk,メルトウイルス:EX:np',
  passionlip: '対魔力C,単独行動C,気配遮断A+,女神の神核C|ブレスト・バレー:A+:def,被虐体質:A+:atk,トラッシュ＆クラッシュ:EX:pierce',
  okita_alter: '対魔力B,単独行動A|極地:A+:agi,不断:B+:charge,無辺:A+:np',
  doman: '陣地作成B,道具作成A,対魔力A|リディクールキャット:EX:debuff,黒き命:A:guts,道満の呪:A++:charge',
  bb: '陣地作成A,領域外の生命B,女神の神核A|自己改造（愛）:EX:crit,黄金の豚の杯:A:charge,無貌の月:EX:insight',
  abigail: '領域外の生命EX,神性B|深淵にて光となれり:A:np,正気喪失:B:expose,セイレムの魔女:A++:drain',
  hokusai: '領域外の生命EX,道具作成B,陣地作成D,神性B|森羅万象:A+:evade,父娘の絆:A:mag,雅号・異星蛸:A:expose',
  mash: '対魔力A,騎乗C|誉れ高き雪花の盾:B:def,時に煙る白亜の壁:A:evade,奮い断つ決意の盾:A:charge',
  oberon: '陣地作成E-,道具作成A+,騎乗A|夜のとばり:EX:np,朝のひばり:EX:charge,夢のおわり:EX:str',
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
  const act = (a || '').split(',').filter(Boolean).map(t => { const [name, rank, code] = t.split(':'); return { name, rank, code: code || skillCode(name), v: skillV(rank) }; });
  return (SKILL_CACHE[sv.id] = { cls, act });
}
function classSkillV(sv, name) { const c = skillsOf(sv).cls.find(x => x.name === name); return c ? c.v : 0; }
function skillDesc(s) { return SKILL_FX[s.code].desc(s.v); }
function classDesc(c) { return CLASS_FX[c.name] ? CLASS_FX[c.name].desc(c.v) : '―'; }
// ステータス画面用
function skillListHTML(sv) {
  const s = skillsOf(sv);
  return `<div class="skill-list">${s.act.map(x => `<div><b>${x.name}</b><em>${x.rank}</em><span>${SKILL_FX[x.code].tag}：${skillDesc(x)}</span></div>`).join('')}</div>` +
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
  let t = '';
  switch (s.code) {
    case 'heal': if (side === 'me') shp(s.v * 3); else B.r.hp = Math.min(B.r.hpMax, B.r.hp + s.v * 3); t = `HP+${s.v * 3}`; break;
    case 'charge': if (side === 'me') mp(s.v * 3); else B.r.mp = Math.min(100, B.r.mp + s.v * 3); t = `魔力+${s.v * 3}`; break;
    case 'guts': B.guts[side] = (B.guts[side] || 0) + 1; t = '戦闘続行の加護'; break;
    case 'evade': B.evade[side]++; t = '次の攻撃を回避する構え'; break;
    case 'insight': if (side === 'me') { B.sure = true; B.charge += s.v; } else B.echarge += s.v; t = '相手の動きを見切った'; break;
    case 'charm': if (resist()) t = '――だが、対魔力に阻まれた'; else { B.stun[foe] = Math.random() < 0.6; t = B.stun[foe] ? '相手の動きを封じた！' : '……相手は踏みとどまった'; } break;
    case 'debuff': if (resist()) { t = '――だが、対魔力に阻まれた'; break; } B.buf[side].push({ code: 'debuff', v: s.v, turns: 3 }); t = SKILL_FX.debuff.desc(s.v); break;
    case 'dispel': case 'drain': case 'cleanse': {
      const o = []; npApply(side, { code: s.code, v: Math.round(s.v * 2.5) }, o);
      if (s.code === 'cleanse') { const h = s.v * 2; if (side === 'me') shp(h); else B.r.hp = Math.min(B.r.hpMax, B.r.hp + h); o.push(`HP+${h}`); }
      t = o.join('・'); break;
    }
    case 'expose': if (resist()) { t = '――だが、対魔力に阻まれた'; break; } B.buf[side].push({ code: 'expose', v: Math.ceil(s.v / 2), turns: 3 }); t = SKILL_FX.expose.desc(s.v); break;
    case 'regen': B.buf[side].push({ code: 'regen', v: Math.ceil(s.v * 0.7), turns: 5 }); t = SKILL_FX.regen.desc(s.v); break;   // 次の手番から4手番
    case 'sure': B.buf[side].push({ code: 'sure', v: 1, turns: 3 }); B.buf[side].push({ code: 'atk', v: Math.ceil(s.v / 3), turns: 3 }); t = SKILL_FX.sure.desc(s.v); break;
    case 'np': B.buf[side].push({ code: 'np', v: Math.round(s.v * 1.5), turns: 3 }); if (side === 'me') mp(10); else B.r.mp = Math.min(100, B.r.mp + 10); t = SKILL_FX.np.desc(s.v); break;
    default: B.buf[side].push({ code: s.code, v: s.code === 'atk' ? Math.ceil(s.v * 0.7) : s.code === 'def' ? Math.ceil(s.v * 0.8) : s.code === 'crit' ? s.v * 3 : s.code === 'pierce' ? Math.ceil(s.v / 2) : s.code === 'master' ? s.v * 2 : s.v, turns: 3 }); t = skillDesc(s);
  }
  log.push(`<span class="skill-use ${side}">【スキル】${who}「${s.name}」${s.rank}――${t}</span>`);
  if (B.fxq) B.fxq.push({ type: 'sfx', name: s.code === 'heal' ? 'heal' : 'skill' });
}
// 敵のスキル：ときどき使う（HPが減ると回復・戦闘続行を優先）
function enemySkillAI(log) {
  if (B.beast || B.boss) { if (Math.random() < 0.25) { B.buf.en.push({ code: 'atk', v: 6, turns: 2 }); log.push(`<span class="skill-use en">【スキル】${enemyName()}の霊基が膨れ上がる――攻撃強化</span>`); } return; }
  const list = skillsOf(sideSv('en')).act.map((s, i) => ({ s, i })).filter(x => !B.sk.en[x.i] && x.s.code !== 'master');
  if (!list.length || Math.random() > 0.3) return;
  const low = B.r.hp < B.r.hpMax * 0.45;
  const pref = low ? list.find(x => ['heal', 'guts', 'def'].includes(x.s.code)) : null;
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
// 戦闘画面のスキル欄
function skillRowHTML() {
  const s = skillsOf(servantOf(G)).act; if (!s.length) return '';
  return `<div class="mact"><div class="mact-head">${SV()}のスキル <span>1戦闘に各1回・行動と一緒に使う</span></div><div class="mact-row">` +
    `<button class="chip ${B.skill == null ? 'on' : ''}" data-skill="-1" aria-pressed="${B.skill == null}">使わない<small></small></button>` +
    s.map((x, i) => `<button class="chip ${B.skill === i ? 'on' : ''}" data-skill="${i}" ${B.sk.me[i] ? 'disabled' : ''} aria-pressed="${B.skill === i}">${x.name}<small>${x.rank}・${SKILL_FX[x.code].tag}${B.sk.me[i] ? '（使用済み）' : ''}</small></button>`).join('') +
    `</div><p class="skill-sel">${B.skill != null && s[B.skill] ? `<b>${s[B.skill].name} ${s[B.skill].rank}</b>：${skillDesc(s[B.skill])}` : 'スキルを選ぶと、ここに効果が表示される'}</p></div>`;
}
