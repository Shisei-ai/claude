// =============================================================
//  data_last.js … 「最後の会話」の、英霊ごとの台詞
//
//  最後の会話（data_dialog.js の lastTalk）の台詞を、英霊ごとに書き下ろしたもの。
//  1騎につき15の台詞を、次の順で並べる（data_last_クラス.js）
//    open    … 切り出し（体が光にほどけ始めた時）
//    ask     … 「この冬で、一番覚えていることは」という問いかけ
//    thanks  … 「ありがとう。君がいてくれて、よかった」への答え
//    stay    … 「……行かないで」への答え
//    promise … 「君が守ったものを、今度は自分が守っていく」「君に恥じない生き方をする」への答え（善・秩序）
//    again   … 「さよならは言わない。また、どこかで会おう」への答え（混沌）
//    order   … 「……勝手にいなくなるな。命令だ」への答え（悪）
//    lover / partner / oath / family … 関係ごとの最後の言葉への答え（子どもの英霊の lover は空）
//    summon  … 思い出「最初に会った、召喚の夜のこと」
//    daily   … 思い出「街を、一緒に歩いた日のこと」
//    moon    … 思い出「あの月の夜のこと」（関係を結んだ夜）
//    eve     … 思い出「決戦前夜の、屋根の上のこと」
//  英霊ごとの台詞が無い時は、話し方ごとの共通の台詞（LAST）を使う。言葉を話さないバーサーカーは、共通の地の文。
// =============================================================
const LAST_KEYS = ['open', 'ask', 'thanks', 'stay', 'promise', 'again', 'order', 'lover', 'partner', 'oath', 'family', 'summon', 'daily', 'moon', 'eve'];
const LAST_SV = {};
function lastOwn(key, sv) {
  sv = sv || (G && G.servant ? servantOf(G) : null);
  const a = sv && LAST_SV[sv.id]; if (!a) return null;
  const t = a[LAST_KEYS.indexOf(key)]; if (!t) return null;
  return svSay(fmt(t));   // 英霊ごとの台詞は口癖まで書いてあるので、口癖（TICS）は足さない
}
// 英霊ごとの台詞があればそれを、無ければ話し方ごとの共通の台詞を
function lv(key, common) { return lastOwn(key) || vl(common); }
