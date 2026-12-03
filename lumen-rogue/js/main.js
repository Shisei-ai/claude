// ============================================================
// main.js — 起動
// ============================================================
(function boot() {
  G.meta = loadMeta();
  bindUI();
  // 初めて遊ぶ人には、まず物語（プロローグ）を見せる。その後に遊び方へ進む
  if (!G.meta.seenPrologue) {
    G.meta.seenPrologue = true;
    saveMeta();
    UI.screen = 'prologue';
  }
  render();
})();
