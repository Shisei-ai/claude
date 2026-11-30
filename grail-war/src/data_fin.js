// =============================================================
//  data_fin.js … 決戦前夜・聖杯降臨・夜明けの石段の、英霊ごとの台詞の仕組み
//
//  台詞は data_fin_saber.js 〜 data_fin_extra.js の8ファイル。1騎につき21の台詞を、次の順に並べる
//   決戦前夜（EVE）  ：e_open 屋根の上の最初の言葉 / e_fear「怖くないって言ったら、嘘になる」/ e_law「最後まで、筋は通す」
//                      e_chaos「明日のことは、明日考える」/ e_mid「……月、きれいだね」/ e_good「誰も泣かずに済むように」/ e_evil「全部手に入れる」
//   聖杯降臨（GRAIL）：g_open 杯を見た言葉 / g_ask 願いを問う / g_wish 決めていた願い / g_doubt 迷っている
//                      g_you「君は、どうしたい？」（{rel} は関係の名前）/ g_yours 英霊の願いを叶えたい / g_curse 杯は呪われている
//   夜明けの石段（TOG）：t_open 受肉した最初の言葉 / t_home「おかえり」/ t_want「まず、何がしたい？」
//                      t_lover / t_partner / t_oath / t_family 関係ごとの返事
//  空文字の台詞（子どもの英霊の恋人など）や、台詞の無い英霊（言葉を話さないバーサーカー）は、口調ごとの共通の台詞になる
// =============================================================
const FIN_KEYS = ['e_open', 'e_fear', 'e_law', 'e_chaos', 'e_mid', 'e_good', 'e_evil',
  'g_open', 'g_ask', 'g_wish', 'g_doubt', 'g_you', 'g_yours', 'g_curse',
  't_open', 't_home', 't_want', 't_lover', 't_partner', 't_oath', 't_family'];
const FIN_SV = {};
function finOwn(key, rel) {
  const sv = G && G.servant ? servantOf(G) : null; const a = sv && FIN_SV[sv.id]; if (!a) return null;
  let t = a[FIN_KEYS.indexOf(key)]; if (!t) return null;
  if (rel !== undefined) t = t.replaceAll('{rel}', rel);
  return svSay(fmt(t));   // 英霊ごとの台詞は口癖まで書いてあるので、口癖（TICS）は足さない
}
// 英霊の台詞があればそれを、無ければ口調ごとの共通の台詞を
function fv(key, common, rel) { return finOwn(key, rel) || vl(common); }
