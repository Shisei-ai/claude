// ============================================================
// main.js — 起動
// ============================================================
(function boot() {
  G.meta = loadMeta();
  bindUI();
  // 初めて遊ぶ人には遊び方を見せる
  if (!G.meta.seenHowto) {
    G.meta.seenHowto = true;
    saveMeta();
    UI.screen = 'howto';
  }
  render();
})();
