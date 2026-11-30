// =============================================================
//  data_epi_life.js … 実際に歩んだ人生の傾向から、エピローグを選び直す
//
//  エピローグの「トラック」（恋人として生きる・別れの後で・敗者の春 など）は結末で決まるが、
//  同じ結末でも、どう生きてきたか・どう戦ったかで、その後の人生は違って当然。ここでは次の傾向を見る。
//
//   生まれと進路  … 魔術の家の生まれか、一般人か、魔術から離れたか、代行者か（G.flags.rebel / churchPath / pursue）
//                  一般の生まれでも、回路の目覚め・系統の修得があり、魔力50以上なら「独学の魔術師」として扱う
//                  → 一般人が当然のように時計塔へ行ったり、街の霊脈を守り続けたりしない。選べる仕事も生まれで変わる
//   英霊との絆    … 絆が浅いまま別れたなら、形見を磨き続けたり、三十年後に泣いたりはしない（懐かしみ方を控えめに）
//   脱落の仕方    … 早くに脱落した → 「戦いの外で」（lost_early）：何もできないまま、聖杯戦争に翻弄された冬
//                    あと一歩で脱落した → 「燻る火」（lost_smolder）：届かなかった悔しさが、長く燻る
//   手を汚したか  … マスター殺し・令呪の強奪・魂喰い・悪の選択（G.masterKills / sealTakes / soul / darkWar）
//                    → 後悔して背負う人生か、何とも思わない人生か（属性が「悪」なら後者）
//
//  使う場所：data_epilogue.js の epiTrackOf（lostTrack）・startEpilogue（lifeEpiAdjust）・epiFinale（lifeGrade・lifeNote）
// =============================================================

// ---- 悪の選択を数える（聖杯戦争中だけ） ----
tone = (function (orig) {
  return function (t) { if (t === 'evil' && G && G.phase === 'war') G.darkWar = (G.darkWar || 0) + 1; return orig.apply(this, arguments); };
})(tone);

// ---- 人生の傾向 ----
function lifeProf() {
  const b = birthOf() || {}; const f = G.flags;
  const special = isFuji() || isShirou() || isKishi();
  // 一般の生まれでも、回路が目覚めたり系統を修めたりして、魔力50以上の魔術師になっていれば「独学の魔術師」
  const schools = G.magic ? Object.keys(G.magic.schools || {}).length : 0;
  const self = !b.magic && !special && !f.churchPath && (schools > 0 || !!f.awakened) && G.master.stats.mag >= 50;
  const mage = !!(b.magic && !f.rebel) || !!f.churchPath || special || self;   // 魔術の世界で生きていく人
  const civ = !mage && !f.pursue;                                    // 魔術と無縁に生きてきた人（一般人・魔術から離れた人・孤児院から普通の道へ）
  const bv = G.servant ? G.servant.bond : 0;
  const bondT = (G.servant && G.servant.special) || bv >= 70 ? 'deep' : bv >= 40 ? 'mid' : 'thin';
  const s = G.soul || {};
  const mk = G.masterKills || 0, st = G.sealTakes || 0;
  const dark = mk * 4 + st * 2 + (s.ever ? 3 + Math.min(5, s.days || 0) : 0) + Math.floor((G.darkWar || 0) / 3);
  const evil = G.master.align.good <= -ALIGN_LINE;
  return { birth: b.id, mage, self, civ, rebel: !!(b.magic && f.rebel), pursue: !!f.pursue, church: !!f.churchPath, bondT,
    mk, st, soul: !!s.ever, dark, isDark: dark >= 4, cold: dark >= 4 && evil, day: G.day, kills: G.kills || 0 };
}
function lp() { return G.lifeProf || (G.lifeProf = lifeProf()); }

// ---- 脱落の仕方 ----
function lostTrack() {
  G.lifeProf = lifeProf();
  if (isFuji() || isShirou()) return 'lost';   // 歴戦のマスター・士郎には、それぞれの敗北の後がある
  const hostile = (G.rivals || []).filter(r => r.alive && !r.ally).length;
  if (G.day >= FINAL_DAY - 2 || G.kills >= 3 || hostile <= 1) return 'lost_smolder';   // あと一歩だった（終盤・最後の一陣営・三陣営以上を倒した）
  if (G.day <= 4 && !G.kills) return 'lost_early';                                    // 何もできないうちに
  return 'lost';
}
EPI_TITLES.lost_early = '戦いの外で';
EPI_TITLES.lost_smolder = '燻る火';

// ---- 生まれと進路で選べる、その後の仕事 ----
function lifeCareerChoices() {
  const p = lp(); const C = [];
  const add = (label, hint, gain, mark, text) => C.push({ label, hint, run: () => epiGain(gain, mark) || text });
  const b = p.birth;
  if (p.church) {
    add('代行者として、教会の任務に就く', '遺したもの↑↑', { legacy: 3 }, '代行者として生きた', `${CAST.sister}に推薦状を書いてもらい、聖堂教会の任務に就いた。祈りと戦いの日々が、また始まった。`);
    add('教会を離れ、普通に暮らす', '幸福↑↑', { joy: 3 }, '教会を離れ、普通に暮らした', '祭服を畳んで、箱の奥にしまった。朝、目覚ましの音で起きる暮らしは、思っていたより悪くなかった。');
  } else if (p.self) {
    add('独学の魔術師として、時計塔の門を叩く', '遺したもの↑↑', { legacy: 3 }, '一般の生まれの魔術師として、時計塔に進んだ', '家の後ろ盾もない、一般の生まれの魔術師。時計塔では珍しがられ、時に見下された。それでも、あの冬を生き延びた腕は本物だった。');
    add('表向きは便利屋、本当は街の魔術の揉め事を引き受ける', '遺したもの・幸福↑', { legacy: 2, joy: 1 }, '便利屋の看板の裏で、街の魔術の揉め事を片付けた', '看板には「便利屋」とだけ書いた。迷い猫も、雨漏りも、夜ごと鳴る古井戸も――どれも、あなたの仕事だ。');
    add('魔術は胸にしまい、普通に働く', '幸福↑↑', { joy: 3 }, '魔術を胸にしまって、普通に働いた', '魔術は、人前では使わないと決めた。……ただ、誰かの失くし物を探す時だけ、こっそり指先に灯りをともす。');
  } else if (p.rebel) {
    add('魔術から離れて、普通に働く', '幸福↑↑', { joy: 3 }, '魔術から離れて生きた', '家の書斎には、もう何年も入っていない。満員電車に揺られる毎日が、あなたの選んだ人生だった。');
    add('……やはり、魔術の道へ戻る', '遺したもの↑↑', { legacy: 3 }, '一度離れた魔術の道へ戻った', 'あの冬で、思い知らされた。自分の血は、魔術から逃げられない。あなたは、家の工房の扉を、もう一度開けた。');
  } else if (b === 'mercenary') {
    add('傭兵稼業に戻る', '遺したもの↑↑', { legacy: 3 }, '魔術使いの傭兵として生きた', '使い込んだナイフを腰に差して、次の仕事へ向かった。聖杯戦争の生き残りという評判は、報酬を少しだけ吊り上げた。');
    add('足を洗い、普通の仕事に就く', '幸福↑↑', { joy: 3 }, '傭兵から足を洗った', '銃を手放し、小さな修理屋で働き始めた。夜中に跳ね起きる癖が抜けるまで、三年かかった。');
  } else if (b === 'shrine') {
    add('天降神社を継ぐ', '遺したもの↑↑', { legacy: 3 }, '天降神社を継いだ', '祖父から、神社の鍵を受け取った。山の霊脈と、この街の祈りを、これからはあなたが守る。');
    add('神職の資格だけ取り、街で働く', '幸福↑↑', { joy: 3 }, '神職の資格を取り、街で働いた', '平日は街で働き、祭りの日だけ装束に袖を通す。それくらいが、ちょうどいい。');
  } else if (p.mage) {
    add('時計塔で、魔術の道を極める', '遺したもの↑↑', { legacy: 3 }, '時計塔で魔術の道を歩んだ', '時計塔の門を叩いた。聖杯戦争の生き残りという肩書きは、思った以上に重く、そして役に立った。');
    add(b === 'fallen' ? '一族の再興に、生涯を懸ける' : '家の工房を継ぎ、深見に根を下ろす', '遺したもの・絆↑', { legacy: 2, bond: 1 }, b === 'fallen' ? '一族の再興に生涯を懸けた' : '家の工房を継いだ',
      b === 'fallen' ? '雨漏りのする屋敷を、少しずつ直していった。借金も、少しずつ返していった。家名が戻るのは、まだ先のことだ。' : '古い工房の埃を払い、家の研究を引き継いだ。窓の外には、あの冬に駆けた街が見える。');
  } else {
    add('大学に戻り、学び直す', '幸福・遺したもの↑', { joy: 2, legacy: 1 }, '大学で学び直した', '講義に出て、レポートに追われ、試験前に徹夜する。あの冬のことなど、誰も知らないキャンパスで。');
    add('働き始める', '幸福↑↑', { joy: 3 }, '働き始めた', '最初の給料で、家族に小さな贈り物を買った。ありふれた日々が、少しずつ自分の形になっていく。');
    if (G.flags.awakened) add('目覚めた回路と、向き合ってみる', '遺したもの・絆↑', { legacy: 2, bond: 1 }, '目覚めた魔術回路と、少しずつ向き合った', `子どもの頃に目覚めた回路は、今も時々、熱を持つ。${CAST.sister}に頼み込んで、基礎の基礎から教わることにした。魔術師になれるかは分からない。ただ、自分の体のことを、知っておきたかった。`);
    if (p.pursue) add('あの冬の謎を、追い続ける', '遺したもの・絆↑', { legacy: 2, bond: 1 }, 'あの冬の謎を追い続けた', '郷土資料室の古い記録と、あの冬に見たものを、一つずつ照らし合わせていった。魔術師にはなれなくても、知ることはできる。');
  }
  if (!p.civ) C.push({ label: 'この街の守り手になる', hint: '遺したもの・絆↑', run: () => epiGain({ legacy: 2, bond: 1 }, '深見の守り手になった') || `${CAST.sister}${mikoHere() ? `と${CAST.miko}` : ''}に協力し、街の霊脈を見守り続けることにした。${SV()}が守った街だから。` });
  return C;
}

// ---- 絆が浅いまま別れた人の章 ----
const LIFE_NOSTALGIC = ['形見の手入れ', '面影', '召喚陣の夢'];
const LIFE_FAR = { y: 30, title: '遠い冬',
  text: () => `三十年が過ぎた。あの冬のことは、今では遠い昔話のようだ。<br>${SV()}と過ごしたのは、ほんの短い間だった。顔も声も、正直に言えば、もうはっきりとは思い出せない。`,
  choices: [
    { label: '「それでいい」と思う', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'あの冬を、遠い昔話にした') || '忘れていくことは、薄情なことではない。あの冬の先にも、人生はちゃんと続いていたのだから。' },
    { label: '古いアルバムのように、時々ひらく', hint: '絆↑', run: () => epiGain({ bond: 2 }, '初雪の日にだけ、あの冬を思い出した') || '年に一度、初雪の日にだけ、あの冬を思い出すことにしている。それくらいの距離が、ちょうどよかった。' },
  ] };
const LIFE_THIN_FINAL = { y: 60, title: '最期の日', final: true,
  text: () => `${epiAgeLabel()}。長い人生の終わりに、あなたは静かに目を閉じた。<br>最期に思い浮かんだのは、家族や友人の顔、積み重ねてきた日々のこと。――そして、ほんの一瞬だけ、あの冬の、${SV()}の背中。`,
  choices: [
    { label: '「いい人生だった」', hint: '最後の言葉', run: () => epiGain({ joy: 3 }, '「いい人生だった」と笑った') || 'あの冬は、人生のほんの一頁だった。けれど、その頁がなければ、この人生もなかった。' },
    { label: '「あの冬にも、ありがとう」', hint: '最後の言葉', run: () => epiGain({ bond: 2, legacy: 1 }, 'あの冬に、最後の礼を言った') || '短い縁だった。それでも、命を預け合った相手だった。まぶたの裏で、遠い背中が、少しだけ振り返った気がした。' },
  ] };

// ---- 早くに脱落した人生：戦いの外で ----
EPI.lost_early = [
  { y: 0, title: '終わらない冬',
    text: () => {
      const p = lp();
      return `${SV()}が消えたのは、聖杯戦争が始まって、まだ${Math.max(1, G.day)}日目のことだった。右手の令呪は、もう光らない。<br>` +
        (G.flags.registered ? `教会に保護されたあなたに、${CAST.sister}は「戦いが終わるまで、ここを出てはいけません」とだけ告げた。` : '傷の手当てもそこそこに、あなたは家に逃げ帰った。') +
        '<br>けれど、戦いは終わらなかった。夜ごとに遠くで爆音が響き、ニュースは「原因不明のガス爆発」「集団昏睡」を伝え続けた。' +
        (p.self ? '<br>独学で積み上げてきた魔術は、本物の聖杯戦争の前では、ほとんど役に立たなかった。' : p.mage ? '<br>魔術師の家の者が、開幕早々に脱落した――その噂は、すぐに魔術の世界に広まった。' : '<br>あなたには、もう何もできない。ただ、窓の外の夜が明けるのを待つしかなかった。');
    },
    choices: [
      { label: '布団をかぶって、冬が終わるのを待つ', hint: '幸福↑', run: () => epiGain({ joy: 2 }, '冬が終わるのを、ただ待った') || '眠れない夜を、いくつも数えた。ある朝、遠くの爆音は止んでいた。誰が勝ったのかも、知らないまま。' },
      { label: '誰かに、本当のことを話そうとする', hint: '遺したもの↑', run: () => epiGain({ legacy: 1, joy: 1 }, '誰にも信じてもらえなかった') || '「英霊が」「聖杯が」と話すあなたを、友達は笑い、家族は心配そうな顔で見た。……本当のことは、誰にも届かなかった。' },
      { label: '教会に、保護を求める', hint: '遺したもの↑', cond: () => !G.flags.registered, run: () => epiGain({ legacy: 2 }, '教会に保護を求めた') || `${CAST.sister}は、あなたを黙って迎え入れた。「あなたはもう、ただの人です。……生き延びたことを、恥じる必要はありません」` },
    ] },
  { y: 1, title: '報道されない真実',
    text: () => '一年が過ぎた。あの冬の騒ぎは、「連続ガス漏れ事故」として片付けられた。<br>街はもう、何もなかったような顔をしている。本当のことを知っているのは、あなたを含めて、ほんの一握りだけだ。',
    choices: [
      { label: '忘れることにする', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'あの冬を、忘れることにした') || '知らない方が、ずっと楽だった。あなたは、普通の人として生きていくことにした。' },
      { label: '見たことを、ノートに書き留めておく', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, 'あの冬に見たことを書き留めた') || '覚えていることを、全部書いた。誰に見せるあてもない。けれど、なかったことには、したくなかった。' },
    ] },
  { y: 3, title: '自分の道',
    text: () => '三年が過ぎた。何もできなかったあの冬を思い出して、自分を責める夜もあった。<br>けれど、生きていく道は、自分で選ばなければならない。',
    choices: () => lifeCareerChoices() },
  { y: 15, title: '薄れていく痣',
    text: () => `十五年が過ぎた。右手の痣は、もうほとんど見えない。<br>${SV()}の顔も、正直に言えば、もうはっきりとは思い出せない。……ほんの数日、一緒にいただけなのだから。`,
    choices: [
      { label: '「それでいい」と思う', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'あの冬を、過去にした') || '巻き込まれて、何もできずに終わった冬。それでも、生き延びた。それだけで、十分だった。' },
      { label: '時々、あの冬を思い出してみる', hint: '絆↑', run: () => epiGain({ bond: 2 }, '時々、あの冬の英霊を思い出した') || `ほんの数日。けれど、${SV()}は確かに、あなたを守ろうとしてくれた。` },
    ] },
  { y: 60, title: '最期の日', final: true,
    text: () => `${epiAgeLabel()}。あなたの人生は、聖杯戦争とは何の関係もない、ありふれた、けれど確かな人生だった。<br>あの冬のことを思い出すのは、もう、初雪の日くらいだ。`,
    choices: [
      { label: '「巻き込まれただけの冬だったけど」', hint: '最後の言葉', run: () => epiGain({ joy: 2, legacy: 1 }, '戦いの外で、生き抜いた') || '何もできなかった。けれど、生き延びて、ここまで来た。それもまた、一つの人生だった。' },
      { label: 'あの英霊の名を、最後に呼ぶ', hint: '最後の言葉', run: () => epiGain({ bond: 2 }, '最後に、あの冬の英霊の名を呼んだ') || 'はっきりとは思い出せない顔が、少しだけ笑った気がした。' },
    ] },
];

// ---- あと一歩で脱落した人生：燻る火 ----
EPI.lost_smolder = [
  { y: 0, title: '届かなかった手',
    text: () => `${G.day}日目。あと少しだった。……${SV()}の霊基が砕けたのは、勝利まで、ほんの一歩のところだった。<br>聖杯戦争は、あなたを置いて終わった。あの夜、倒しきれなかった陣営が、最後まで残った。`,
    choices: [
      { label: '負けを、認める', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, '敗北を受け入れた') || 'やれることは、全部やった。それでも届かなかった。……それなら、仕方がない。そう思えるまで、一冬かかった。' },
      { label: '「次は、勝つ」と誓う', hint: '遺したもの↑↑', run: () => { G.epi.ember = true; return epiGain({ legacy: 3 }, '「次は勝つ」と誓った') || '右手の令呪の痕を、強く握りしめた。この悔しさは、忘れない。忘れてたまるものか。'; } },
      { label: () => `${SVN()}に、謝る`, hint: '絆↑↑', run: () => epiGain({ bond: 3 }, '届かなかったことを、英霊に謝った') || `誰もいない拠点で、${SV()}の名前を呼んで、謝った。返事はない。……あと一歩だったのに。` },
    ] },
  { y: 3, title: '燻り',
    text: () => '三年が過ぎた。何をしていても、あの冬の最後の夜がよみがえる。<br>あと一手。あと一画の令呪。答えの出ない「もしも」を、何千回も繰り返した。',
    choices: () => {
      const p = lp(); const C = [];
      if (p.mage) C.push({ label: '次の聖杯戦争に向けて、魔術を鍛え直す', hint: '遺したもの↑↑', run: () => { G.epi.ember = true; return epiGain({ legacy: 3 }, '次の聖杯戦争に向けて、己を鍛え直した') || '工房に籠もり、あの冬の戦いを一つずつ検証した。どこで間違えたのか。何が足りなかったのか。'; } });
      else C.push({ label: '別の場所で、一番を目指す', hint: '遺したもの・幸福↑', run: () => { G.epi.ember = true; return epiGain({ legacy: 2, joy: 1 }, '別の場所で、一番を目指した') || '仕事に、勉強に、がむしゃらに打ち込んだ。あの冬に届かなかった分を、どこかで取り返したかった。'; } });
      C.push({ label: '「もしも」を考えるのを、やめる', hint: '幸福↑↑', run: () => { G.epi.ember = false; return epiGain({ joy: 3 }, '「もしも」を手放した') || 'ある朝、ふと、もう考えるのをやめようと思った。あの冬は、終わったのだ。'; } });
      C.push({ label: () => `${SVN()}なら、どうしたか考える`, hint: '絆↑↑', run: () => epiGain({ bond: 3 }, '英霊ならどうしたかを考え続けた') || `迷うたびに、${SV()}ならどうしたかを考えた。……答えは、いつも少しだけ、前を向いていた。` });
      return C;
    } },
  { y: 12, title: '勝者の噂',
    text: () => lp().mage
      ? 'とある魔術の集まりで、あの冬の勝者の噂を聞いた。聖杯を手にしたマスターは、今では魔術の世界で、それなりの地位にいるらしい。<br>――あの場所に立っていたのは、自分だったかもしれないのに。'
      : 'ある夜、ニュースの片隅に、深見の名前を見つけた。あの冬の「ガス漏れ事故」から十二年、という小さな記事だった。<br>――あの冬の本当の結末を知っているのは、勝った誰かと、負けた自分だけだ。',
    choices: [
      { label: '悔しさを、噛みしめる', hint: '遺したもの↑', run: () => epiGain({ legacy: 2 }, 'あの冬の悔しさを、もう一度噛みしめた') || '胸の奥の火が、また少しだけ赤くなった。' },
      { label: '「おめでとう」と、心の中で言う', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'あの冬の勝者を、心の中で祝った') || '言ってみると、思っていたよりも、ずっと楽になった。' },
    ] },
  { y: 30, title: '消えない火',
    text: () => G.epi.ember
      ? '三十年が過ぎた。あなたは、まだ燻っていた。<br>次の聖杯戦争まで、あと三十年。――けれど、その頃の自分に、戦う力は残っているだろうか。'
      : '三十年が過ぎた。あの冬の悔しさは、もう胸を焼かない。<br>それでも時々、冬の夜空を見上げると、あと一歩の距離を思い出す。',
    choices: [
      { label: '若い誰かに、あの冬の続きを託す', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, 'あの冬の続きを、若い世代に託した') || (lp().mage ? '才能のある若い魔術師に、あの冬の戦いのすべてを教えた。「――あと一歩を、お前が埋めてくれ」' : '後輩に、ずっと言えなかった話をした。「あと一歩で負けたことがある。だから、お前は諦めるな」') },
      { label: 'ようやく、火を消す', hint: '幸福↑↑', run: () => { G.epi.ember = false; return epiGain({ joy: 3 }, 'あの冬の火を、ようやく消した') || '負けたことも含めて、あの冬は、自分の人生だった。ようやく、そう思えた。'; } },
    ] },
  { y: 60, title: '最期の日', final: true,
    text: () => `${epiAgeLabel()}。人生の終わりに思い出したのは、やはり、あの冬の最後の夜だった。<br>` + (G.epi.ember ? 'あと一歩。その距離を、とうとう生涯、埋められなかった。' : 'あと一歩。けれど今は、その一歩の手前まで行けたことを、少しだけ誇らしく思う。'),
    choices: [
      { label: '「あと一歩、だったな」', hint: '最後の言葉', run: () => epiGain({ bond: 2, legacy: 1 }, '「あと一歩だった」と呟いた') || `まぶたの裏で、${SV()}が、悔しそうに、けれど笑っていた。` },
      { label: '「悔しかった。でも、楽しかった」', hint: '最後の言葉', run: () => epiGain({ joy: 3 }, '悔しさごと、あの冬を抱きしめた') || '燻り続けた火は、最後に、温かい灯りになった。' },
    ] },
];

// ---- 手を汚した人生 ----
function lifeDeeds() {
  const p = lp(); const d = [];
  if (p.mk) d.push(p.mk === 1 ? '一人のマスターを、手にかけた' : `${p.mk}人のマスターを、手にかけた`);
  if (p.st) d.push('敗れた相手から、令呪を奪い取った');
  if (p.soul) d.push('街の人々の命を、英霊に喰わせた');
  if (!d.length) d.push('勝つために、手段を選ばなかった');
  return d.join('。');
}
const lifeWon = () => !/^lost/.test(G.epi ? G.epi.track : '');
const LIFE_DARK = {
  regret1: { y: 2, title: '消えない手触り',
    text: () => { const p = lp();
      return `あの冬、あなたは${lifeDeeds()}。${lifeWon() ? '勝つためだった。' : '勝つためだった。……それでも、勝てなかった。'}<br>そう自分に言い聞かせても、` +
        (p.mk ? '眠りに落ちる直前、あの夜のマスターの顔が浮かぶ。' : p.soul ? '病院の前を通るたびに、あの冬、目を覚まさなかった人々のことを思い出す。' : '時々、自分の手を、じっと見つめてしまう。'); },
    choices: [
      { label: '教会に、すべてを告白する', hint: '遺したもの・絆↑', run: () => { G.epi.atoned = true; return epiGain({ legacy: 2, bond: 1 }, 'あの冬の罪を、教会に告白した') || `${CAST.sister}は、最後まで黙って聞いていた。「……告白は、赦しではありません。けれど、背負うと決めた人の言葉です」`; } },
      { label: '誰にも言わず、背負って生きる', hint: '遺したもの・絆↑', run: () => epiGain({ legacy: 1, bond: 1 }, 'あの冬の罪を、一人で背負った') || '誰にも話さないと決めた。この重さは、自分だけのものだ。' },
      { label: '忘れようと、仕事に打ち込む', hint: '幸福↑', run: () => epiGain({ joy: 2 }, 'あの冬を忘れようと、働き続けた') || '朝から晩まで働いた。考える暇を作らなければ、思い出さずに済む。……少なくとも、昼の間は。' },
    ] },
  regret2: { y: 20, title: '残された者',
    text: () => lp().mk
      ? '見知らぬ若者が、あなたを訪ねてきた。あの冬、あなたが命を奪ったマスターの、遺された家族だった。<br>「……あの人が、なぜ帰ってこなかったのか。知っているのは、あなただけだと聞きました」'
      : `二十年が過ぎた。あの冬に、あなたが何をしたのかを知る者は、もうほとんどいない。<br>けれど、あなた自身は、一日も忘れたことがない。`,
    choices: () => lp().mk ? [
      { label: '真実を話し、頭を下げる', hint: '遺したもの↑↑', run: () => { G.epi.atoned = true; return epiGain({ legacy: 3 }, '遺された家族に、真実を話して頭を下げた') || '若者は、最後まで泣かなかった。帰り際に、一度だけ振り返って言った。「……話してくれて、ありがとうございました」その言葉が、何より重かった。'; } },
      { label: '「知らない」と答える', hint: '幸福↑', run: () => epiGain({ joy: 1 }, '遺された家族に、嘘をついた') || '若者は、長い間あなたの目を見て、それから黙って去っていった。その背中を、あなたは生涯忘れなかった。' },
    ] : [
      { label: '人知れず、誰かを助け続ける', hint: '遺したもの↑↑', run: () => { G.epi.atoned = true; return epiGain({ legacy: 3 }, '人知れず、償いを続けた') || '名前を出さずに寄付をし、困っている人がいれば手を貸した。帳消しにはならない。分かっていて、続けた。'; } },
      { label: 'それでも、自分の人生を生きる', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, '罪を抱えたまま、自分の人生を生きた') || '罪は消えない。それでも、生きることをやめる理由にはならなかった。' },
    ] },
  cold1: { y: 2, title: '勝者の流儀',
    text: () => `あの冬、あなたは${lifeDeeds()}。` + (lifeWon() ? '後悔は、ない。勝ったのは、自分だ。' : '負けはした。だが、やったことを悔やむ気持ちは、少しも湧かなかった。') + '<br>眠れない夜など、一度もなかった。',
    choices: [
      { label: '手に入れたものを足がかりに、上を目指す', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, '手段を選ばず、上を目指した') || (lp().mage ? 'あの冬を生き延びたという事実は、魔術の世界で何よりの武器になった。邪魔をする者は、あの冬と同じやり方で退けた。' : '欲しいものは、手段を選ばずに手に入れた。あの冬に覚えたやり方は、どの世界でも通用した。') },
      { label: 'あの冬のことは、もう考えない', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'あの冬を、振り返らなかった') || '過ぎたことだ。あなたは、一度も振り返らなかった。' },
    ] },
  cold2: { y: 20, title: '冷たい手',
    text: () => lp().mk
      ? 'あの冬、あなたが命を奪ったマスターの家族だという若者が、訪ねてきた。震える声で、「なぜ」と問う。'
      : '二十年が過ぎた。あの冬のやり方は、今もあなたの中で、何一つ変わっていない。',
    choices: () => lp().mk ? [
      { label: '「勝つためだった」とだけ答える', hint: '遺したもの・幸福↑', run: () => epiGain({ legacy: 1, joy: 1 }, '遺された家族を、冷たく追い返した') || '若者は何か言いかけて、やめた。あなたは、その背中を見送りもせずに、扉を閉めた。' },
      { label: '何も答えず、追い返す', hint: '幸福↑↑', run: () => epiGain({ joy: 2 }, '遺された家族に、何も答えなかった') || '扉の向こうで、しばらく足音が止まっていた。やがて、それも遠ざかった。' },
    ] : [
      { label: '「間違っていなかった」と確かめる', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, '自分のやり方を、最後まで貫いた') || '振り返れば、あの冬がすべての始まりだった。あなたは、それを誇りにさえ思っていた。' },
      { label: '少しだけ、昔の自分を思い出す', hint: '絆・幸福↑', run: () => epiGain({ bond: 1, joy: 1 }, 'ほんの少しだけ、あの冬の前の自分を思い出した') || `あの冬の前の自分は、どんな顔をしていただろう。……思い出せないまま、${SV()}の声だけが、少し遠くで聞こえた気がした。` },
    ] },
};

// ---- 章を、人生の傾向に合わせて直す ----
function lifeFixChapter(st, track) {
  const p = lp();
  const t = st.title;
  if (t === '新しい日々' && track === 'parted') return { ...st, choices: lifeCareerChoices() };
  if (/^lost/.test(track) && p.civ) {
    if (t === 'あの冬の勝者') return null;   // 魔術の学会には、一般人は出ない
    if (t === '再起') return { ...st, choices: st.choices.map(c => c.label === '魔術を一から鍛え直す'
      ? { label: '二度と何もできないままでいたくない――自分を鍛え直す', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, '自分を鍛え直した') || '体を鍛え、勉強をやり直した。魔術は使えない。けれど、次に何かが起きた時、ただ震えているだけの自分ではいたくなかった。' } : c) };
    if (t === '次の六十年') return { ...st, text: () => '三十年が過ぎた。深見に住む古い友人から、天降山のあたりで、また妙な噂が立ち始めていると聞いた。<br>あの冬と、同じような噂だった。' };
  }
  // 一般人が英霊と暮らす人生：魔術は「続ける」のではなく、一から学ぶもの
  if (p.civ && t === '二人の暮らし') return { ...st, choices: st.choices.map(c => c.label === '魔術師として生きる道を選ぶ'
    ? { label: () => `${SVN()}に教わり、魔術を一から学ぶ`, hint: '遺したもの↑', run: () => epiGain({ legacy: 3 }, '英霊に教わり、魔術を一から学んだ') || `${SV()}に教わりながら、一から魔術を学び始めた。才能がないと笑われながら、それでも続けた。……十年かけて、ようやく指先に小さな灯りがともった。` } : c) };
  if (p.civ && t === '主の道') return { ...st, choices: st.choices.map(c => c.label === '魔術の家を興す'
    ? { label: '英霊と共に、街の相談所を開く', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, '英霊と共に、街の相談所を開いた') || `魔術は使えない。けれど、${SV()}の力と、あなたの顔の広さがある。困りごとを持ち込まれる小さな相談所は、いつの間にか街の名物になった。` } : c) };
  // 災厄を招き、何とも思わない人：償いの人生にはならない
  if (p.cold && track === 'ruin') {
    if (t === '災厄の朝') return { ...st, choices: st.choices.filter(c => c.label !== '真実を、教会に告白する') };
    if (t === '償いの日々') return { ...st, title: '二十五年後',
      text: () => '二十五年が過ぎた。あの災厄を覚えている人も、少なくなった。<br>あの夜のことで、あなたが眠れなくなったことは、一度もない。',
      choices: [
        { label: '災厄を「教訓」として語る', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 3 }, 'あの災厄を、教訓として語った') || '「聖杯は、願う者の覚悟を試す器だ」――あなたの言葉は、若い魔術師たちの間で重みを持った。それが自分の話だとは、誰にも言わなかった。' },
        { label: '慰霊の日も、いつも通りに過ごす', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, '慰霊の日も、いつも通りに過ごした') || '街が黙祷している時間、あなたは、いつも通りに紅茶を淹れていた。' },
      ] };
    if (st === EPI.ruin[EPI.ruin.length - 1]) return { ...st, text: () => st.text().replace('償いの人生を終えようとしていた', '長い人生を終えようとしていた'),
      choices: st.choices.map(c => c.label === '「少しは、償えただろうか」'
        ? { label: '「後悔は、ない」', hint: '最後の言葉', run: () => epiGain({ legacy: 2, bond: 1 }, '「後悔はない」と言って、生涯を終えた') || '本心だった。窓の外の灯りは、何も答えなかった。' } : c) };
  }
  if (p.civ && t === '街の再建') return { ...st, choices: st.choices.map(c => /研究/.test(typeof c.label === 'function' ? '研究' : c.label) ? { ...c, label: () => `${mikoOr('宮司')}の手伝いをする`, hint: '遺したもの・絆↑' } : c) };
  if (p.bondT === 'thin' && track === 'parted') {
    if (t === '冬の終わり') return { ...st, choices: st.choices.filter(c => c.label !== '思い切り泣く').concat([{ label: '空に向かって、小さく頭を下げる', hint: '絆・幸福↑', run: () => epiGain({ bond: 1, joy: 1 }, '短い縁の英霊を、静かに見送った') || '短い間だった。それでも、命を預け合った相手だった。あなたは、空に向かって小さく頭を下げた。' }]) };
    if (st === EPI.parted[EPI.parted.length - 1]) return LIFE_THIN_FINAL;   // 別れの後の、もとの最期の章だけ（ヒロインが主役の最期は変えない）
  }
  return st;
}
function lifeInsert(arr, ch) { const i = arr.findIndex(s => s.y > ch.y || s.final); arr.splice(i < 0 ? arr.length : i, 0, ch); }

function lifeEpiAdjust(kind, track, steps) {
  if (isKishi() || /^kishi_|^kami_|^mash_/.test(track)) return steps;
  G.lifeProf = lifeProf(); const p = G.lifeProf;
  const hero = lifeHeroine(kind);
  let out = steps.map(st => lifeFixChapter(st, track)).filter(Boolean).map(lifeFixHeroine);
  // ヒロインが主役の人生：その後の仕事を、ヒロインとの会話で決める（仕事の章が無い人生だけ。桜守になった人は除く）
  if ((hero || G.route3 === 'friend' || G.route3 === 'miko') && !/^together_/.test(track) && kind !== 'skBear' && !out.some(st => ['新しい日々', '自分の道', '再起', '燻り'].includes(st.title))) lifeInsert(out, hero ? LIFE_HERO_CAREER[hero] : LIFE_CAREER_PLAIN);
  // 絆が浅いまま別れた：形見・面影・召喚陣の夢・英霊ごとの思い出の章は外し、遠い冬として振り返る
  if (p.bondT === 'thin' && !/^together_/.test(track)) {
    const svCh = typeof EPI_SV_CH !== 'undefined' && G.servant ? EPI_SV_CH[G.servant.id] : null;
    const hadDream = out.some(st => st.title === '召喚陣の夢');
    out = out.filter(st => !LIFE_NOSTALGIC.includes(st.title) && st !== svCh);
    if (hadDream) lifeInsert(out, LIFE_FAR);
  }
  // 手を汚した：後悔して背負うか、何とも思わないか
  if (p.isDark && track !== 'abstain') {
    const H = LIFE_HERO_DARK;   // ヒロインが主役なら、最初に気づくのはヒロイン
    if (p.cold) { lifeInsert(out, hero ? H[hero + 'Cold'] : LIFE_DARK.cold1); lifeInsert(out, LIFE_DARK.cold2); }
    else { lifeInsert(out, hero ? H[hero + 'Regret'] : LIFE_DARK.regret1); lifeInsert(out, LIFE_DARK.regret2); }
  }
  return out;
}

// ---- 生涯の結びの一文と、人生の傾向 ----
function lifeGrade() {
  const p = G.lifeProf; const e = G.epi; if (!p || !e) return null;
  if (p.isDark && e.track !== 'abstain') return p.cold ? '――何一つ、悔いてはいない。それが、あなたという人間だった。'
    : e.atoned ? '――汚した手は、最後まで元には戻らなかった。それでも、償いながら生き抜いた。' : '――勝つために汚した手を、生涯、洗い流せなかった。';
  if (e.track === 'lost_smolder') return e.ember ? '――あの冬に灯った火は、最後まで燻り続けた。' : '――届かなかった冬を、ようやく思い出に変えて、生き抜いた。';
  if (e.track === 'lost_early') return '――戦いの外で、ただ生き延びた。けれど、それも一つの人生だった。';
  return null;
}
function lifeNote() {
  const p = G.lifeProf; const e = G.epi; if (!p || !e || isKishi()) return '';
  const a = [];
  a.push(p.church ? '代行者の道を選んだ' : p.self ? '一般の生まれから、魔術を修めた' : p.rebel ? '魔術の家に生まれ、魔術から離れた' : p.mage ? '魔術の世界に生きた' : p.pursue ? '一般人として、街の秘密を追った' : '一般人として生きた');
  if (e.track === 'lost_early') a.push(`${Math.max(1, p.day)}日目に脱落し、戦いの外で翻弄された`);
  else if (e.track === 'lost_smolder') a.push('勝利まであと一歩で脱落した');
  else if (/^lost/.test(e.track)) a.push('聖杯戦争の半ばで脱落した');
  else if (e.track === 'abstain') a.push('戦いから降りた');
  else a.push('聖杯戦争を最後まで戦い抜いた');
  if (p.isDark && e.track !== 'abstain') a.push(p.cold ? '手を汚し、悔いなかった' : '手を汚し、それを悔やんだ');
  if (e.track !== 'abstain') a.push({ deep: '英霊と深い絆を結んだ', mid: '英霊と信頼を築いた', thin: '英霊との縁は短かった' }[p.bondT]);
  return `<p class="note">人生の傾向：${a.join('／')}</p>`;
}

// =============================================================
//  ヒロインが主役のエピローグ（雫ルート・幼馴染ルート：data_route_epi.js）も、人生の傾向で直す
//   ・その後の仕事：ヒロインに「これから、どうするの？」と聞かれる章（生まれと進路で選べる道が変わる）
//   ・手を汚した：ヒロインが気づく。後悔していれば打ち明けるか隠すか、悔いていなければヒロインとの間に距離が生まれる
//   ・一般人：雫の「相棒の依頼」で、魔術ではなく、自分にできるやり方で手を貸す
//   ・英霊との縁が短かった：英霊ルートの「届かない便り」「同じ月」は外す
//   ・早くに脱落した：雫だけは、あの冬の本当のことを信じてくれる
// =============================================================
LIFE_NOSTALGIC.push('届かない便り', '同じ月');
// ヒロインが主役で、そのヒロインがあなたを覚えている人生か（'miko' / 'friend' / null）
function lifeHeroine(kind) {
  if (!G.route3 || isFuji() || isShirou() || isKishi()) return null;
  if (G.route3 === 'miko' && typeof mkMet === 'function' && mkMet() && mikoHere()) return 'miko';
  if (G.route3 === 'friend' && G.friend && ['skReturn', 'skBear'].includes(kind)) return 'friend';   // 散る桜は記憶を失い、花葬は幼馴染がいない
  return null;
}
const LIFE_HERO_CAREER = {
  miko: { y: 2, title: '自分の道',
    text: () => `二年が過ぎた。社務所の縁側で、${SHIZUKU()}が湯呑みを両手で包みながら聞いた。<br>「${mkCall()}は、これから、どうするんですか。……わたしは、この神社で生きていきます。花嫁じゃなくて、巫女として」`,
    choices: () => lifeCareerChoices() },
  friend: { y: 2, title: '自分の道',
    text: () => `二年が過ぎた。若木の桜の下で、${friendName()}が聞いた。${frTalk('「なあ。お前、これからどうすんの？」', '「ねえ。あなたは、これからどうするの？」')}<br>あの冬を越えた二人には、それぞれの「これから」がある。`,
    choices: () => lifeCareerChoices() },
};
const LIFE_CAREER_PLAIN = { y: 2, title: '自分の道',   // ヒロインのいない（覚えていない）ルートの人生
  text: () => '二年が過ぎた。あの冬を越えて、自分がこれからどう生きていくのかを、決めなければならない。',
  choices: () => lifeCareerChoices() };
const LIFE_HERO_DARK = {
  mikoRegret: { y: 2, title: '巫女の前で',
    text: () => `あの冬、あなたは${lifeDeeds()}。<br>${SHIZUKU()}は、何も聞かなかった。けれど、ある夜、` +
      mkR({ lover: 'あなたの手を両手で包んで', sister: 'お茶を淹れながら', ally: '帳面から顔を上げずに', known: '社務所の帰り際に' }) + `、ぽつりと言った。「……${mkCall()}、時々、すごく遠い目をしますね」`,
    choices: [
      { label: 'すべてを、話す', hint: '遺したもの・絆↑', run: () => { G.epi.atoned = true; return epiGain({ legacy: 2, bond: 1 }, 'あの冬の罪を、雫に打ち明けた') || mkR({
        lover: `${SHIZUKU()}は、最後まで手を離さなかった。「……一緒に、背負います。巫女は、穢れを祓えても、なかったことにはできません。だから、一緒に」`,
        sister: `${SHIZUKU()}は、泣きそうな顔で首を振った。「……それでも、${mkCall()}は、わたしを助けてくれた人です。それは、変わりません」`,
        ally: `${SHIZUKU()}は、帳面を閉じた。「話してくれて、ありがとうございます。……相棒ですから。重いものは、半分ずつです」`,
        known: `${SHIZUKU()}は、深く頭を下げた。「……話してくれて、ありがとうございます。わたしに、祈らせてください。その人たちのためにも」` }); } },
      { label: '「何でもない」と笑う', hint: '遺したもの・絆↑', run: () => epiGain({ legacy: 1, bond: 1 }, 'あの冬の罪を、雫に隠した') || `${SHIZUKU()}は、それ以上は聞かなかった。……ただ、それからは、あなたが黙り込むたびに、そっと隣に座るようになった。` },
    ] },
  mikoCold: { y: 2, title: '巫女の目',
    text: () => `あの冬、あなたは${lifeDeeds()}。後悔は、ない。<br>けれど、${SHIZUKU()}は気づいていた。巫女の目は、人の纏う穢れを見てしまう。「……${mkCall()}。あなたの周りの空気、時々、ひどく冷たいです」`,
    choices: [
      { label: '「気のせいだ」と流す', hint: '幸福↑↑', run: () => epiGain({ joy: 2 }, '雫の問いを、はぐらかした') || mkR({ lover: `${SHIZUKU()}は、それ以上何も言わなかった。ただ、あなたの手を握る力が、少しだけ強くなった。`, known: `${SHIZUKU()}は、小さく頷いた。……それからは、前より少しだけ、距離を置くようになった。` }) },
      { label: '「勝つためだった」と答える', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 2 }, '雫に、あの冬のやり方を隠さなかった') || `${SHIZUKU()}は、長い間あなたを見つめて、それから目を伏せた。「……そうですか。わたしには、その答えを、祓うことはできません」` },
    ] },
  friendRegret: { y: 2, title: '同じ冬を戦った人',
    text: () => `あの冬、あなたは${lifeDeeds()}。<br>${friendName()}も、あの冬を戦った一人だ。だから、言わなくても、分かってしまう。${frTalk('「……お前も、何か抱えてんだろ」', '「……あなたも、何か抱えてるんでしょ」')}`,
    choices: [
      { label: '全部、話す', hint: '遺したもの・絆↑', run: () => { G.epi.atoned = true; return epiGain({ legacy: 1, bond: 2 }, 'あの冬の罪を、幼馴染に打ち明けた') || `${friendName()}は、黙って最後まで聞いて、それから、子どもの頃みたいに、あなたの背中を叩いた。${frTalk('「……一人で背負うなよ。半分、寄越せ」', '「……一人で背負わないで。半分、ちょうだい」')}`; } },
      { label: '「大丈夫」と笑う', hint: '幸福↑', run: () => epiGain({ joy: 2 }, '幼馴染に、あの冬の罪を隠した') || `${friendName()}は、それ以上は聞かなかった。……けれど、それからは、前より少しだけ、連絡が増えた。` },
    ] },
  friendCold: { y: 2, title: '変わった人',
    text: () => `あの冬、あなたは${lifeDeeds()}。後悔は、ない。<br>${friendName()}は、時々あなたを見て、言葉を探すような顔をする。${frTalk('「……お前、変わったな」', '「……あなた、変わったね」')}`,
    choices: [
      { label: '「そうかもな」と答える', hint: '幸福↑↑', run: () => epiGain({ joy: 2 }, '幼馴染の言葉を、受け流した') || `${friendName()}は、寂しそうに笑った。……あの冬の前の二人には、もう戻れないのかもしれない。` },
      { label: '「勝つためだった」と言い切る', hint: '遺したもの↑↑', run: () => epiGain({ legacy: 2 }, '幼馴染に、あの冬のやり方を隠さなかった') || `${friendName()}は、何も言い返さなかった。ただ、桜の下で、あなたの隣に座る距離が、ほんの少しだけ空いた。` },
    ] },
};
// ヒロインの章を、人生の傾向に合わせて直す
function lifeFixHeroine(st) {
  const p = lp();
  if (typeof RE_MK !== 'undefined' && st === RE_MK.allyJob && p.civ) return { ...st, choices: st.choices.map((c, i) => i !== 0 ? c : { ...c,
    run: () => epiGain({ legacy: 3 }, '雫と組んで、霊脈の乱れを鎮めた') || `北の沢では、あの冬に散った魔力の澱が、小さな祟りになりかけていた。${SHIZUKU()}が鈴で道を開き、あなたは地図と懐中電灯で、澱の溜まる場所まで${SHIZUKU()}を導いた。<br>魔術は使えない。それでも、${SHIZUKU()}は言った。「……${mkCall()}が後ろにいると、怖くないんです」` }) };
  if (typeof RE_SV !== 'undefined' && st === RE_SV.letter && p.civ) return { ...st, text: () => st.text().replace('魔術絡みの小さな事件を片付けるたびに', '小さな困りごとを片付けるたびに') };
  if (st === EPI.lost_early[0] && G.route3 === 'miko' && mkMet() && mikoHere()) return { ...st, choices: st.choices.map(c => c.label !== '誰かに、本当のことを話そうとする' ? c
    : { ...c, run: () => epiGain({ legacy: 1, bond: 1 }, '雫だけが、あの冬の話を信じてくれた') || `「英霊が」「聖杯が」と話すあなたを、友達は笑い、家族は心配そうな顔で見た。<br>……${SHIZUKU()}だけが、笑わずに、最後まで聞いてくれた。「信じます。わたしも、あの冬の中にいましたから」` }) };
  return st;
}
