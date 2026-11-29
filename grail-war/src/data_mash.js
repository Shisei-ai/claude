// =============================================================
//  data_mash.js … 藤丸シナリオのマシュ・キリエライト
//
//  ・成長期の8月、マシュがカルデアから深見市へやって来る。藤丸のいる大学に、9月から編入する
//      このマシュは英霊の力を持たない、少し頑丈なだけの普通の女の子
//  ・8月〜10月：毎月、マシュとの場面がある。過ごし方に「マシュと過ごす」が加わる。マシュとの絆（G.mashH.bond）
//  ・準備期間・聖杯戦争：昼の行動「マシュに会う」、マシュとの出来事（人のマシュでいる間）
//  ・英霊召喚でマシュを選ぶと、マシュに英霊の力（シールダー・パラディーン）が再び宿る
//      「先輩のファーストサーヴァントとして、今一度、貴方の盾になります！」
//  ・結末：マシュは人なので、受肉は意味を成さない
//      英霊のマシュ：「マシュと、日常へ帰る」（英霊の力は座へ還り、マシュは人として隣に）。他の結末でも、マシュは消えない
//      エピローグは、マシュと生きる専用の章立て（mash_life）
//      人のマシュ（別の英霊を喚んだ時）：結末とエピローグに、マシュの章
// =============================================================

function mashH() { if (!G.mashH) G.mashH = { bond: 0, seen: [] }; return G.mashH; }
const mashArrived = () => !!G && isFuji() && !!G.flags.mashArrived;
const mashIsServant = () => !!G && isFuji() && !!G.servant && G.servant.id === 'mash';
const mashHuman = () => mashArrived() && !mashIsServant();
// マシュとの絆（0〜100）。上がった量の一文を返す
function mashBond(n) { const m = mashH(); m.bond = clamp(m.bond + n, 0, 100); return `<span class="note">（マシュとの絆+${n}）</span>`; }
function mashBondLabel() { if (typeof mashLover === 'function' && mashLover()) return '恋人'; const b = mashH().bond; return b >= 80 ? 'かけがえのない後輩' : b >= 55 ? '大切な後輩' : b >= 30 ? '頼れる後輩' : '久しぶりの後輩'; }
const mq = t => `<p class="quote">${t}</p>`;   // マシュの台詞（人のマシュ）

// ---------------- 過ごし方：マシュと過ごす（9月から） ----------------
FOCUS_F.mash = { name: 'マシュと過ごす', gains: { spi: 6, cha: 5 }, mash: 12, cond: () => mashArrived() };

// ---------------- 成長期：8月〜10月の、マシュとの場面 ----------------
function mashGrowthCheck(next) {
  if (!isFuji()) return next();
  const i = G.growth.stage;
  const then = () => (typeof mashMaybeConfess === 'function' ? mashMaybeConfess(next) : next());   // 絆70で、マシュからの問いかけ（data_mash_love.js）
  if (i === 5 && !G.flags.mashArrived) return mashArrival(then);
  if (i === 6 && mashArrived() && !G.used.mash_g6) return mashCampus(then);
  if (i === 7 && mashArrived() && !G.used.mash_g7) return mashAutumn(then);
  return then();
}
// 8月：夏の訪問者
function mashArrival(then) {
  G.flags.mashArrived = true; mashH().bond = 30 + (G.flags.mashWelcome ? 8 : 0);   // 7月に「来てくれたら嬉しい」と答えていれば（data_chaldea.js）
  addLog('8月、マシュがカルデアから深見市へやって来た。');
  dialog({ title: '夏の訪問者', sub: '夏・8月', then, steps: [
    { text: () => ['<p>八月の終わり。蝉の声がやかましい午後、アパートのチャイムが鳴った。</p>',
        '<p>ドアを開けると――大きな旅行鞄を両手で抱えた、見覚えのある少女が立っていた。薄紫の髪。眼鏡の奥の、真っ直ぐな瞳。</p>',
        mq('「先輩！ お久しぶりです。マシュ・キリエライト、本日付けでカルデアより着任――あ、いえ、違いました。……カルデアから、来ました！」')],
      choices: [
        { label: '「マシュ！？ どうしてここに」', reply: () => [mq('「ダ・ヴィンチちゃんが、手続きを全部してくれたんです。わたし、九月から、先輩と同じ大学に編入します。……書類上は「留学生」です。ふふ」')] },
        { label: '「……おかえり、かな」', reply: () => [mq('「……はい。ただいま、です。先輩」'), '<p>マシュは、少しだけ泣きそうな顔で笑った。</p>', mashBond(5)] },
      ] },
    { text: () => ['<p>部屋に上がると、マシュは、きょろきょろと六畳間を見回した。それから、少しだけ姿勢を正した。</p>',
        mq('「先輩には、先にお伝えしておきます。……わたしの中にいた英霊の力は、もうありません。盾も、霊基も。今のわたしは――少し頑丈なだけの、普通の女の子です」'),
        mq('「でも、それでいいんです。普通の女の子として、先輩と同じ景色を見てみたかったので」')],
      choices: [
        { label: '「一緒に、普通の毎日をやろう」', hint: '精神↑・マシュとの絆↑', run: () => gain('spi', 3), reply: () => [mq('「はい！ 普通の毎日、ですね。……講義に出て、学食に行って、帰りにコンビニに寄る。全部、楽しみです」'), '<span class="note">（精神+3）</span>', mashBond(6)] },
        { label: '「その鞄、重いでしょ。持つよ」', hint: '交渉↑', run: () => gain('cha', 3), reply: () => [mq('「あ、大丈夫です！ わたし、少し頑丈なので！」'), '<p>マシュは、自分の体ほどもある鞄を、片手でひょいと持ち上げてみせた。……少し、の基準が、どうも違う気がする。</p>', '<span class="note">（交渉+3）</span>', mashBond(4)] },
      ] },
    { text: () => ['<p>その夜は、二人で近所の定食屋に行った。マシュは、壁に貼られたメニューの写真を、まるで美術館の絵のように一枚ずつ眺めていた。</p>',
        mq('「先輩。……この街の夕焼け、とても綺麗です。カルデアの窓から見た、どの空とも違います」'),
        '<p class="note">マシュが深見市にやって来た。これから、マシュと過ごす日々が始まる。（過ごし方に「マシュと過ごす」が加わった）</p>'] },
  ] });
}
// 9月：キャンパスの後輩
function mashCampus(then) {
  G.used.mash_g6 = true; const deep = G.flags.lastFocus === 'mash';
  dialog({ title: 'キャンパスの後輩', sub: '秋・9月', then, steps: [
    { text: () => ['<p>後期の授業が始まった。編入してきた「留学生のマシュさん」は、あっという間に学部の有名人になっていた。</p>',
        '<p>昼休み。中庭のベンチで、マシュがノートを広げて、眉間に皺を寄せていた。</p>',
        mq('「先輩……。大学というところは、選択肢が多すぎます。サークルの勧誘が十二件、ゼミの見学の案内が五件、それから「合コン」というものに誘われました。合同の、コンパ……？ 何かの作戦会議でしょうか」'),
        deep ? '<p>このひと月、ほとんど毎日マシュと過ごしていたので、だいたいの困りごとは先回りして分かる。</p>' : ''],
      choices: [
        { label: '学内を案内する', hint: '交渉↑', run: () => gain('cha', 3), reply: () => ['<p>図書館、学食、購買、屋上の穴場。一通り歩いて回った。マシュは、手帳に地図を描きながらついてきた。</p>', mq('「先輩、この大学のことを、まるで自分の庭のように知っていますね。……カルデアでわたしが先輩を案内した時と、逆です」'), '<span class="note">（交渉+3）</span>', mashBond(5)] },
        { label: '一緒に図書館へ行く', hint: '知力↑', run: () => gain('int', 3), reply: () => ['<p>図書館に入った瞬間、マシュの目が輝いた。</p>', mq('「せ、先輩……！ 本が、こんなに……！ 全部、借りてもいいんでしょうか。一度に五冊まで？ ……では、厳選します。厳選、します……！」'), '<p>閉館の音楽が鳴るまで、マシュは書架の間から出てこなかった。</p>', '<span class="note">（知力+3）</span>', mashBond(5)] },
        { label: '「合コンは、断っていいよ」と教える', hint: '幸運↑', run: () => gain('luk', 3), reply: () => [mq('「そうなんですか？ ……では、先輩とご飯に行くので、と言ってお断りします」'), '<p>翌日、学部の噂話が一つ増えていた。</p>', '<span class="note">（幸運+3）</span>', mashBond(6)] },
      ] },
    { text: () => [mq(deep ? '「先輩。わたし、この一ヶ月で、「普通」が少しだけ分かってきた気がします。毎日、先輩が隣にいてくれたからです」' : '「先輩。わたし、少しずつですが、この街の「普通」に慣れてきました。……また、色々教えてくださいね」'),
        deep ? mashBond(4) : ''] },
  ] });
}
// 10月：秋の夜長
function mashAutumn(then) {
  G.used.mash_g7 = true;
  dialog({ title: '秋の夜長', sub: '秋・10月', then, steps: [
    { text: () => ['<p>十月。夕飯を作りに来てくれたマシュが、包丁を置いて、ふとあなたの右手を見た。</p>',
        '<p>手の甲が、また疼いていた。誰にも言っていなかったのに。</p>',
        mq('「……先輩。その手、時々押さえていますよね。――また、何かが始まろうとしているんですね」')],
      choices: [
        { label: '「……隠しても、無駄か」', reply: () => [mq('「はい。先輩の後輩ですから。……先輩が無理をする時の顔は、誰よりも知っています」')] },
        { label: '「何でもないよ」とごまかす', reply: () => [mq('「先輩。……嘘をつく時、先輩は少しだけ、右を見ます」'), '<p>マシュは、困ったように笑った。</p>'] },
      ] },
    { text: () => [mq('「今のわたしには、盾がありません。先輩と一緒に、戦うことはできない。……それが、こんなに悔しいなんて、思いませんでした」'),
        '<p>マシュは、自分の手をぎゅっと握りしめた。少し頑丈なだけの、普通の女の子の手だった。</p>'],
      choices: [
        { label: '「マシュは、普通に暮らしていて」', hint: '善・精神↑', run: () => { tone('good'); gain('spi', 3); G.flags.mashSafe = true; },
          reply: () => [mq('「……先輩は、ずるいです。そう言われたら、何も言えなくなります。――分かりました。でも、ご飯は作りに来ますからね。それは、譲りません」'), '<span class="note">（精神+3）</span>', mashBond(5)] },
        { label: '「隣にいてくれたら、それだけで心強い」', hint: '絆↑↑', run: () => { G.flags.mashTrust = true; },
          reply: () => [mq('「……はい。盾はなくても、わたしは先輩の後輩です。それだけは、何があっても変わりません」'), '<p>マシュは、眼鏡の奥で、少しだけ目を潤ませた。</p>', mashBond(9)] },
      ] },
    { text: () => ['<p>その夜、マシュが作った肉じゃがは、少しだけ甘すぎた。それでも、二人で全部食べた。</p>'] },
  ] });
}

// ---------------- 準備期間：後輩の決意（2日目の夜） ----------------
STORY.push({
  id: 'f_mash_prep', phase: 'prep', day: 2, slot: 1, after: 'hub', cond: () => mashHuman(),
  title: '後輩の決意',
  text: () => (typeof mashLover === 'function' && mashLover() ? '夜。召喚陣の下書きをしていると、マシュが差し入れを持って訪ねてきた。合鍵で入ってきて、当たり前のように隣に座る。' : '夜。召喚陣の下書きをしていると、マシュが差し入れを持って訪ねてきた。') + '床に広げた図面を見て、マシュは、しばらく黙っていた。<br>' +
    '<p class="quote">「……先輩。もし、もしもですよ。召喚陣の前に、わたしが立ったら――盾は、もう一度、応えてくれるでしょうか」</p>' +
    '<p class="quote">「分かっています。英霊の力は、もう、わたしの中にはありません。でも……先輩が呼んでくれるなら。その時は、きっと」</p>',
  choices: [
    { label: '「その時は、また一緒に戦ってほしい」', hint: 'マシュとの絆↑', run: () => { G.flags.mashCall = true; return ['<p class="quote">「はい……！ その時は、必ず」</p>', '<p class="note">英霊召喚の時、指名の一覧から「マシュ・キリエライト」を選べば、マシュに英霊の力が再び宿る。</p>', mashBond(6)]; } },
    { label: '「マシュには、普通の毎日にいてほしい」', hint: '精神↑', run: () => { G.flags.mashSafe = true; gain('spi', 3);
        return ['<p class="quote">「……先輩らしいです。分かりました。――でも、先輩が帰ってくる場所は、わたしが守ります。盾がなくても」</p>', '<span class="note">（精神+3）</span>', mashBond(4)]; } },
  ],
});

// ---------------- 昼の行動：マシュに会う（準備期間・聖杯戦争、人のマシュでいる間） ----------------
const MASH_VISIT = {
  prep: [
    ['大学の図書館', '図書館の窓際の席で、マシュと並んで本を読んだ。マシュが選んだのは、冬の星座の図鑑だった。「先輩、深見の冬は、星がよく見えるそうです」'],
    ['商店街', '商店街で、マシュの冬服を一緒に選んだ。マシュは、もこもこのマフラーを手に取って、真剣な顔で鏡を見ていた。「……これは、防御力が高そうです」'],
    ['アパートの台所', 'マシュが、カレーの作り方を教わりに来た。玉ねぎを刻みながら、マシュは、なぜか涙をこらえて笑っていた。「玉ねぎのせいです。……本当ですよ？」'],
  ],
  war: [
    ['大学の中庭', '昼休み、大学の中庭でマシュと会った。マシュは何も聞かずに、魔法瓶の温かいお茶を差し出してくれた。「先輩の顔、少し疲れています。……座ってください」'],
    ['駅前の喫茶店', '駅前の喫茶店で、マシュとケーキを分け合った。「ドクターが好きだったケーキに、少し似ています」マシュは、一口ずつ、大事そうに食べた。'],
    ['御影川の河川敷', '河川敷を、マシュと並んで歩いた。マシュは、何も聞かなかった。ただ、別れ際に「先輩、ちゃんと帰ってきてくださいね」とだけ言った。'],
    ['マシュの下宿', 'マシュの下宿で、救急箱の中身を一緒に確かめた。「止血の基本は、カルデアで習いました。……使わずに済むのが、一番ですけど」'],
    ['大学の図書館', '図書館で、マシュが深見の郷土史を調べてくれていた。「六十年前の冬の記録です。……先輩の役に立つかどうか、分かりませんけど」'],
  ],
};
function mashVisit() {
  if (typeof mashConfessReady === 'function' && mashConfessReady()) return mashConfession(advance);   // 絆70：マシュからの問いかけ（data_mash_love.js）
  actResult('マシュ', () => {
    if (typeof mashLover === 'function' && mashLover()) return mashLoverVisit();   // 恋人の時は、デートの場面
    const list = G.phase === 'war' ? MASH_VISIT.war : MASH_VISIT.prep; const m = mashH();
    const fresh = list.filter(x => !m.seen.includes(x[1])); const v = pick(fresh.length ? fresh : list); m.seen.push(v[1]);
    gain('spi', 2); hp(8); const n = G.phase === 'war' ? 6 : 7;
    const extra = G.phase === 'war' && v[0] === '大学の図書館' ? (lore(1), '（聖杯の手がかりを少し得た）') : '';
    return [`<b>${v[0]}</b>`, v[1], `（精神+2 HP+8）${extra}`, mashBond(n)];
  });
}
function mashVisitAction() { return mashHuman() ? [{ label: 'マシュに会う', hint: typeof mashConfessReady === 'function' && mashConfessReady() ? '何かが起きそうだ' : `マシュとの絆↑・精神↑（${mashBondLabel()}）`, icon: 'bond', fn: mashVisit }] : []; }

// ---------------- 聖杯戦争：人のマシュとの出来事 ----------------
EVENTS.push(
  { id: 'mash_bento', phase: 'war', time: 'day', once: true, weight: 3, cond: () => mashHuman(),
    title: '後輩のお弁当',
    text: () => '拠点に戻ると、玄関の前に、風呂敷包みが置かれていた。中には、手作りのお弁当が二つ。一つはあなたに、もう一つには、丁寧な字で「サーヴァントの方へ」と書いた付箋が貼ってあった。<br><p class="quote">「先輩へ。ちゃんと食べてください。それから、ちゃんと寝てください。マシュより」</p>',
    choices: [
      { label: () => `${SV()}と一緒に食べる`, hint: 'HP・英霊のHP↑・絆↑', run: () => { hp(15); shp(15); bond(3); return [`${SV()}は、付箋の字をしばらく眺めてから、「……良い後輩を持ったな」と言った。（HP+15 英霊のHP+15 絆+3）`, mashBond(4)]; } },
      { label: 'お礼の電話をかける', hint: '精神↑', run: () => { gain('spi', 3); return ['<p class="quote">「お、お礼なんていいんです！ ……でも、全部食べてくれたなら、嬉しいです」</p>', '（精神+3）', mashBond(6)]; } },
    ] },
  { id: 'mash_eye', phase: 'war', time: 'day', once: true, weight: 3, cond: () => mashHuman() && aliveRivals().some(r => r.intel >= 1 && r.intel < 3),
    title: '後輩の見立て',
    text: () => '敵のサーヴァントについて考え込んでいると、マシュが、遠慮がちに口を開いた。<br><p class="quote">「先輩。……カルデアの記録で、たくさんの英霊の伝承を読みました。わたしにも、何かお手伝いできるかもしれません」</p>',
    choices: [
      { label: '見た敵の特徴を話してみる', hint: '敵の情報↑', run: () => {
          const r = pick(aliveRivals().filter(x => x.intel >= 1 && x.intel < 3)); r.intel = Math.min(3, r.intel + 1);
          return [`<p class="quote">「その武器と戦い方なら……たぶん、あの英霊です。弱点は、伝承では――」</p>`, intelText(r), mashBond(5)]; } },
      { label: '「マシュは、巻き込みたくない」', hint: '善', run: () => { tone('good'); return ['<p class="quote">「……はい。でも、知っておいてください。わたしは、いつでも先輩の味方です」</p>', mashBond(3)]; } },
    ] },
  { id: 'mash_call', phase: 'war', time: 'night', once: true, weight: 3, cond: () => mashHuman(),
    title: '夜の電話',
    text: () => '夜更け、携帯が震えた。マシュからだった。<br><p class="quote">「先輩、起きていましたか。……すみません、声が聞きたくなって。――いえ、何でもないんです。ただ、先輩がちゃんと無事か、確かめたくて」</p>',
    choices: [
      { label: '「大丈夫。ちゃんと帰るよ」', hint: '精神↑', run: () => { gain('spi', 3); return ['<p class="quote">「……はい。約束ですよ、先輩。おやすみなさい」</p>', '（精神+3）', mashBond(5)]; } },
      { label: '少しだけ、話し込む', hint: '絆↑・魔力↑', run: () => { od(8); return ['他愛のない話をした。大学の課題のこと、学食の新メニューのこと。電話を切る頃には、張り詰めていた肩が、少しだけ軽くなっていた。（オド+8）', mashBond(6)]; } },
    ] },
);
// 狙われた後輩（5日目以降の昼）
STORY.push({
  id: 'f_mash_danger', phase: 'war', day: null, after: 'hub', title: '狙われた後輩', chapter: '第二幕　侵蝕',
  when: () => G.day >= 5 && !isNight() && engageable().length > 0 && !(typeof lastDayDue === 'function' && lastDayDue()),   // 最後の昼は「後輩と、最後の昼」に譲る
  cond: () => mashHuman(),
  text: () => {
    const r = G.storyRival = engageable().find(x => x.curator) || pick(engageable());
    return `大学の帰り道。携帯に、マシュから短いメッセージが届いた。「先輩、来ないでください」<br>胸騒ぎがして、城跡公園へ走った。<br>` +
      `公園の奥で、マシュが、泣いている小さな子どもを背中に庇って立っていた。その周りを、${rivalLabel(r)}陣営の使い魔たちが取り囲んでいる。使い魔の爪が、マシュの腕を掠めた。それでも、マシュは一歩も退かなかった。` +
      '<p class="quote">「……この子には、指一本、触れさせません。盾がなくても――わたしは、まだ、守れます」</p>' +
      (typeof mashLover === 'function' && mashLover() ? '<p>マシュのコートのポケットから、お揃いの小さな盾のキーホルダーが、ちらりと覗いていた。</p>' : '') +
      `少し頑丈なだけの、普通の女の子の背中だった。${esc(r.master)}の狙いは、あなたの弱みを握ることだったらしい。`;
  },
  choices: [
    { label: '「マシュから離れろ！」', hint: '戦闘', cls: 'danger', run: () => ({ text: [`${SV()}が、使い魔の群れを薙ぎ払った。物陰から、${esc(G.storyRival.master)}が舌打ちをして姿を現す。`, mashBond(8)], then: () => startBattle(G.storyRival, {}) }) },
    { label: 'マシュと子どもを連れて退く', hint: 'サーヴァント敏捷判定', run: () => {
        const c = schk(2, 55);
        if (c.ok) return [c.text, `${SV()}が使い魔を引きつける間に、二人を抱えて公園を抜けた。<p class="quote">「先輩……来ないでって、言ったのに。――ありがとう、ございます」</p>`, mashBond(10)];
        hp(-10); return [c.text, '使い魔の爪が、あなたの背を掠めた。それでも、二人を連れて逃げ切った。（HP-10）<p class="quote">「先輩！ ……どうして、そこまで」「後輩を守るのは、先輩の仕事だから」</p>', mashBond(12)];
      } },
  ],
});
// 決戦の前日の昼：後輩と
STORY.push({
  id: 'f_mash_last', phase: 'war', day: null, after: 'hub', title: '後輩と、最後の昼',
  when: () => typeof lastDayDue === 'function' && lastDayDue(),
  cond: () => mashHuman(),
  text: () => '決戦を明日に控えた昼。マシュが、大学の屋上で待っていた。冬の空が、高く澄んでいる。<br>' +
    '<p class="quote">「先輩。……明日なんですね。顔を見れば、分かります」</p>' +
    '<p class="quote">「わたしは、一緒には行けません。だから――ここで、先輩の帰りを待っています。カルデアで、何度もそうしてきたように。……あの頃と違うのは、今度は、わたしも「待つ人」の気持ちが分かる、ということです」</p>',
  choices: [
    { label: '「必ず帰る。約束する」', hint: '精神↑', run: () => { gain('spi', 4); G.flags.mashPromise = true; return ['マシュは、小指を差し出した。指切りなんて、何年ぶりだろう。<p class="quote">「約束です。破ったら、先輩の嫌いなピーマン料理を、一週間作ります」</p>（精神+4）', mashBond(8)]; } },
    { label: '「帰ったら、伝えたいことがある」', hint: '恋人として・精神↑', cond: () => typeof mashLover === 'function' && mashLover(), run: () => { gain('spi', 4); G.flags.mashPromise = true; G.flags.mashTellLater = true; return ['<p class="quote">「……ずるいです、先輩。そんなこと言われたら、明日まで、ずっと気になります」</p>マシュは、あなたのマフラーの端を、ぎゅっと握った。「だから、絶対に帰ってきて、教えてください。……約束です」（精神+4）', mashBond(8)]; } },
    { label: '「帰ったら、一緒に行きたい場所がある」', hint: '絆↑・幸運↑', run: () => { gain('luk', 4); G.flags.mashPromise = true; return ['<p class="quote">「……はい。どこへでも。先輩が連れて行ってくれるなら、どこへでも行きます」</p>マシュは、ノートの新しいページに、何かを書き込んだ。「世界の綺麗なもの」の、次の候補らしい。（幸運+4）', mashBond(8)]; } },
  ],
});

// ---------------- 召喚：マシュを選ぶと、英霊の力が再び宿る ----------------
FUJI_REUNION_SV.mash = '「先輩のファーストサーヴァントとして、今一度、貴方の盾になります！」';
{ const s = SERVANTS.find(x => x.id === 'mash');
  if (s) s.desc = 'カルデアの少女。かつて英霊の力を宿したデミ・サーヴァントとして、人理を巡る旅を先輩と共に戦い抜いた。旅の後、その力を失い、少し頑丈なだけの普通の女の子として深見の大学に編入した。先輩の召喚に応え、英霊の力が再びその身に宿る――シールダー・パラディーン。'; }
// 召喚の画面の一文（view.js から）
function mashSummonNote(sv) {
  if (!isFuji() || sv.id !== 'mash') return null;
  return `――召喚陣の光の中に立っていたのは、隣で見守っていたマシュ自身だった。眠っていた英霊の力が、もう一度、その身に宿る。白銀の鎧と、大きな盾。<b>シールダー・パラディーン</b>。（絆+${FUJI_MEMORY_BOND + mashSummonBond(sv)}）`;
}
// マシュを喚んだ時の、絆の上乗せ（人のマシュと過ごした日々のぶん）
function mashSummonBond(sv) { return isFuji() && sv && sv.id === 'mash' && G.flags.mashArrived ? Math.round(mashH().bond / 3) : 0; }
// 召喚の後の一文（afterSummon から）
function mashAfterSummonLine() {
  if (mashIsServant()) return '<p>光が収まった時、マシュは自分の手を見つめていた。籠手の重さを確かめるように、ゆっくりと指を握る。「……おかえりなさい、ギャラハッドさん。――いいえ、これは、わたしの力です」</p>';
  if (mashHuman()) return `<p>召喚陣の外で、マシュが息を呑んで見守っていた。光の中に立つ${SV()}を見て、マシュは、小さく頭を下げた。「先輩を、よろしくお願いします。……わたしの、大切な先輩なんです」</p>`;
  return '';
}

// ---------------- 結末 ----------------
// 英霊のマシュ：受肉の代わりに「マシュと、日常へ帰る」
function mashGrailChoice() {
  if (!mashIsServant()) return null;
  return { label: 'マシュと、日常へ帰る', hint: '聖杯には願わない。英霊の力は座へ還り、マシュは人として隣に', cls: 'primary', fn: () => ending('mashHome') };
}
function mashEndingTexts() {
  if (!mashIsServant()) return {};
  const k = G.servant.special;
  const relLine = { lover: '「先輩。……これからは、恋人として、隣を歩いてもいいですか」', partner: '「先輩。これからも、相棒でいさせてください。盾がなくても、背中は預かります」',
    oath: '「先輩。令呪がなくても、わたしは先輩のサーヴァントです。……これからも、ずっと」', family: '「先輩。……帰りましょう、わたしたちの家に」' }[k] || '「先輩。……これからも、先輩の後輩でいさせてください」';
  return { mashHome: () => ({ title: '終幕：盾の還る朝', text: ['<p>「聖杯には、何も願わない。――マシュと、帰ろう」</p>',
    '<p>黄金の杯が、静かに光を失っていく。その光に溶けるように、マシュの盾が、ふっと消えた。宿っていた英霊の力が、座へ還っていく。</p>',
    mq('「……ありがとうございました。もう一度、先輩の盾にしてくださって」'),
    '<p>マシュは、自分の手をしばらく見つめて、それから、あなたの手を握った。英霊の手ではない。少し頑丈なだけの、普通の女の子の手だった。</p>', mq(relLine),
    `<p>冬が終わり、深見市に春が来た。桜並木の下を、マシュと並んで歩く。大学の先輩と後輩として――${k ? `そして、「${RELATIONS[k].name}」として。` : 'これからも、ずっと。'}</p>`,
    G.flags.grailTruth ? '<p class="note">聖杯の呪いは今も山の下に眠っている。いつか、二人で向き合う日が来るだろう。</p>' : ''] }) };
}
// 結末の文を、マシュに合わせて整える（ending.js の ending から）
function mashEndAdjust(kind, E) {
  if (!isFuji()) return;
  const sv = G.servant ? servantOf(G) : null;
  if (mashIsServant() && kind !== 'mashHome') {
    // マシュは消えない：英霊が消える・去る一文と、別れの言葉を外し、英霊の力が座へ還る一文に替える
    const fw = `<p class="quote">${farewellLine(sv)}</p>`;
    E.text = E.text.filter(t => t && t !== fw && !(t.includes(sv.short) && /消え|光の粒|朝日の中|座へ|還って|去って/.test(t)) && !/消えた姿|消えゆく|いつかまた、どこかの空|光の中で、?[^。]*振り返/.test(t));
    if (['saturated', 'sealed', 'kamiTaken', 'kamiErased', 'skSleep'].includes(kind)) return;   // 世界ごと呑まれる・封印される結末
    if (kind === 'dead') { E.text.push('<p>契約が途切れた瞬間、マシュの盾が、ふっと消えた。英霊の力は座へ還り、残されたマシュは、人の身のまま、あなたの手を握りしめて、声を上げて泣いた。</p>'); return; }
    if (kind === 'lost') { E.text.push('<p>砕けたのは、盾だった。英霊の力は座へ還り、マシュは、ただの女の子に戻って膝をついた。――命は、助かった。</p>', mq('「……先輩。わたし、最後まで盾にはなれませんでした。でも、ちゃんと、ここにいます」')); return; }
    E.text.push('<p>――光が収まった時、マシュの手から、盾が消えていた。宿っていた英霊の力は、もう一度、座へ還ったのだ。けれど、マシュは消えなかった。</p>',
      mq('「……先輩。わたし、ここにいます。これからも、ずっと」'));
    return;
  }
  if (mashHuman() && !['dead', 'saturated', 'sealed', 'kamiTaken', 'kamiErased', 'skSleep'].includes(kind)) {
    if (typeof mashAfterTalkEligible === 'function' && mashAfterTalkEligible(kind)) return;   // 夜明けの坂道の会話で描く（data_mash_love.js）
    E.text.push(G.flags.mashPromise ? '<p>夜明けの道の先で、マシュが待っていた。約束どおりに。「先輩……！ おかえりなさい」――指切りした小指を、マシュは、照れくさそうに掲げてみせた。</p>'
      : '<p>夜明けの道の先で、マシュが待っていた。泣き腫らした目で、それでも、真っ直ぐに笑って。「先輩……！ おかえりなさい」</p>');
  }
}
// 英霊のマシュには、別れの「最後の会話」は無い（マシュは消えないので）
function mashNoFarewell() { return mashIsServant(); }

// ---------------- エピローグ ----------------
EPI_TITLES.mash_life = 'マシュと生きる';
// 英霊のマシュ：マシュと生きる人生（受肉の代わり）
const mashRel = () => G.servant && G.servant.special;
EPI.mash_life = [
  { y: 1, title: '盾のない春',
    text: () => `聖杯戦争から、初めての春が来た。英霊の力を返したマシュは、また「少し頑丈なだけの普通の女の子」に戻った。<br>朝、大学へ向かう坂道で、マシュが振り返る。「先輩、遅刻しますよ！」――${{ lover: '繋いだ手は、春の陽気より、少しだけ温かかった。', partner: '並んで歩く歩幅は、戦場にいた頃と同じだった。', oath: 'マシュは今でも、時々あなたを「マスター」と呼びかけて、慌てて言い直す。', family: '「行ってきます」と「いってらっしゃい」が、二人の日課になった。' }[mashRel()] || '後輩の背中は、あの冬よりも少しだけ、頼もしく見えた。'}`,
    choices: [
      { label: '一緒に、新しい講義を取る', hint: '幸福・絆↑', run: () => epiGain({ joy: 2, bond: 1 }, 'マシュと同じ講義を取った') || '同じ講義の最前列に、二人で並んで座った。マシュのノートは、教授よりも丁寧だった。' },
      { label: 'あの冬の記録を、二人で書き残す', hint: '遺したもの↑', run: () => epiGain({ legacy: 2, bond: 1 }, '深見の冬の記録を二人で書き残した') || '「深見の冬」と題したノートを、二人で一冊書き上げた。最後のページには、マシュの字で「先輩と、帰ってきた」とあった。' },
    ] },
  { y: 6, title: 'カルデアからの客',
    text: () => '六年が過ぎた。ある日、玄関のチャイムが鳴った。ドアの前には、見覚えのある――いや、少しだけ背の伸びた天才が立っていた。<br>「やあやあ、二人とも元気そうで何より！ 天才ダ・ヴィンチちゃん、遊びに来たよ！」',
    choices: [
      { label: '三人で、深見の街を案内する', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'カルデアの旧友に深見を案内した') || '城跡公園、御影川、天降神社。マシュは、まるで自分の故郷のように、街の綺麗なものを一つずつ紹介した。「ここは、先輩と夕焼けを見た場所です」' },
      { label: 'カルデアの近況を、夜通し聞く', hint: '絆↑↑', run: () => epiGain({ bond: 3 }, 'カルデアの近況を聞いた') || '懐かしい名前が、次々に出てきた。笑って、少し泣いて、また笑った。マシュは、最後まで眠らなかった。' },
    ] },
  { y: 30, title: '変わらない朝',
    text: () => `三十年が過ぎた。髪に白いものが混じったマシュが、今朝も台所に立っている。<br>「先輩。……もう「先輩」と呼ぶ年でもありませんね。でも、やっぱり、先輩は先輩です」`,
    choices: [
      { label: '「マシュも、ずっとマシュだね」', hint: '絆↑↑', run: () => epiGain({ bond: 3 }, '変わらない朝を迎え続けた') || 'マシュは、あの冬と同じ顔で笑った。眼鏡の奥の瞳は、少しも変わっていなかった。' },
      { label: '二人で、まだ見ていない景色を探しに行く', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'マシュと旅を続けた') || '「世界の綺麗なもの」のノートは、二十冊目になった。最新のページには、昨日の夕焼けが描かれている。' },
    ] },
  { y: 60, title: '最期の日', final: true,
    text: () => `${epiAgeLabel()}。あなたは、最期の時を迎えようとしていた。<br>一番近くで手を握っているのは、あの冬――いや、もっと前の、長い旅の始まりから、ずっと隣にいたマシュだった。<p class="quote">「先輩。……わたし、先輩の後輩で、本当に幸せでした」</p>`,
    choices: [
      { label: '「マシュがいてくれて、よかった」', hint: '最後の言葉', run: () => epiGain({ bond: 3 }, '「マシュがいてくれて、よかった」と告げた') || 'マシュは、あなたの手を両手で包んで、何度も頷いた。「はい……はい。わたしも、です」' },
      { label: '「世界の綺麗なもの、見つかった？」', hint: '最後の言葉', run: () => epiGain({ joy: 3 }, '最後に、世界の綺麗なものを尋ねた') || '「はい。たくさん。……でも、一番綺麗だったのは、ずっと隣にいた、先輩の横顔です」' },
    ] },
];
// 人のマシュ（別の英霊を喚んだ時）：エピローグに、マシュの章
const EPI_MASH_H = { y: 1.5, title: '後輩の春',
  text: () => `聖杯戦争から、一年と少し。マシュは、すっかり大学の有名人になっていた。図書館の主、学食の常連、そして――「先輩の後輩」。<br>${mashH().bond >= 60 ? '「先輩、今日の帰り、少し寄り道しませんか。……あの冬に約束した場所、まだ行っていませんよね」' : '「先輩。今度、深見の夕焼けを見に行きませんか。あの冬、ゆっくり見られなかったので」'}`,
  choices: [
    { label: 'マシュと、夕焼けを見に行く', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'マシュと深見の夕焼けを見た') || '城跡公園の高台から、街が茜色に染まっていくのを、二人で黙って見ていた。マシュは、ノートに「世界の綺麗なもの」を一つ書き足した。' },
    { label: 'マシュの卒業論文を手伝う', hint: '遺したもの↑・絆↑', run: () => epiGain({ legacy: 2, bond: 1 }, 'マシュの論文を手伝った') || '題目は「深見市の霊脈と民間伝承」。……少しだけ、本当のことが混ざっている。指導教員は、首をかしげながら満点をつけた。' },
  ] };
// 山の守り人の人生（天降の祟り）は、そのままにして、マシュの章を差し込む
const EPI_MASH_KEEPER = { y: 2, title: '山の麓の後輩',
  text: () => '山の守り人になって二年。祠へ続く石段の下に、今日もマシュが来ていた。英霊の力を返した、少し頑丈なだけの普通の女の子。大学の帰りに、決まってこの石段を上ってくる。<br><p class="quote">「先輩。山の上は寒いので、差し入れです。……わたしは、先輩がどこにいても、先輩の後輩ですから」</p>',
  choices: [
    { label: '二人で、山からの夕焼けを見る', hint: '幸福↑↑', run: () => epiGain({ joy: 3 }, 'マシュと山の夕焼けを見た') || '祠の前に並んで座った。眼下の街が、茜色に染まっていく。マシュは、ノートに「世界の綺麗なもの」を一つ書き足した。' },
    { label: '守り人の務めを、マシュに話す', hint: '絆↑↑', run: () => epiGain({ bond: 3 }, 'マシュに守り人の務めを話した') || 'マシュは、最後まで黙って聞いていた。「……分かりました。では、わたしは、麓の街を守ります。盾がなくても、できることはありますから」' },
  ] };
function mashEpiTrack(track) { return mashIsServant() && track && track !== 'kami_keeper' ? 'mash_life' : track; }
function mashEpiInsert(insert, track) { if (mashHuman()) insert(EPI_MASH_H); else if (mashIsServant() && track === 'kami_keeper') insert(EPI_MASH_KEEPER); }
