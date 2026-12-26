// 伸びるカメラの動き12選の検査: node --test tests/ugoki-smoke.cjs
const { readFileSync } = require('node:fs'), { test } = require('node:test'), assert = require('node:assert/strict'), path = require('node:path'), vm = require('node:vm');
const docs = path.resolve(__dirname, '..', 'docs'), html = readFileSync(path.join(docs, 'oyakudachi/ugoki.html'), 'utf8');
const P = JSON.parse(html.match(/var P=(\{.*?\});/)[1]);
const NAMES = ['一気に寄る', '引いて見せる', '横に流す', '下から上へ', '周りを回る', '後ろから追う', '真上から', '手元に寄る', '陰から出る', '素早く振る', '目線で歩く', '固定する'];
// 画面のない所でページのプログラムを動かす。canvas に渡る数字に「数でないもの」が混ざったら落ちる
function run() {
  let calls = 0;
  const ctx = new Proxy({}, {
    get: (o, k) => k in o ? o[k] : k === 'createLinearGradient' ? () => ({ addColorStop() {} }) : (...a) => { calls++; for (const v of a) if (typeof v === 'number') assert.ok(Number.isFinite(v), `${String(k)}(${a.join(',')})`); },
    set: (o, k, v) => { if (typeof v === 'number') assert.ok(Number.isFinite(v), String(k)); o[k] = v; return true; } });
  const el = () => ({ width: 180, height: 276, clientWidth: 180, clientHeight: 276, classList: { toggle() {} }, addEventListener() {}, setAttribute() {}, getContext: () => ctx });
  const cells = NAMES.map(() => ({ ...el(), q: { canvas: el(), '.ug-e': el() }, querySelector(s) { return this.q[s]; } }));
  const grid = { ...el(), querySelectorAll: () => cells }, win = { devicePixelRatio: 1 };
  const box = { window: win, document: { getElementById: id => id === 'ugGrid' ? grid : el(), createElement: el }, matchMedia: () => ({ matches: false }), Image: function () { this.naturalWidth = 1266; }, requestAnimationFrame() {}, addEventListener() {}, performance: { now: () => 0 }, Math, String, setTimeout };
  const src = [...html.replace(/<!--[\s\S]*?-->/g, '').matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).find(s => s.includes('ugGrid'));
  vm.runInNewContext(src, box);
  return { win, grid, calls: () => calls };
}
test('12個の名前が、参考と同じ順番で並んでいる', () => {
  const { grid } = run(), got = [...grid.innerHTML.matchAll(/<i>(\d\d)<\/i>([^<]+)/g)];
  assert.deepEqual(got.map(m => m[2]), NAMES); assert.deepEqual(got.map(m => +m[1]), NAMES.map((_, i) => i + 1));
});
test('12コマとも、1周ぜんぶ描ける・カメラの進みぐあいは0〜1・なぞっても描ける', () => {
  const { win, calls } = run(); assert.equal(win.ugCells.length, 12);
  win.ugCells.forEach((o, i) => {
    for (let t = 0; t < o.d.len; t += .1) { const p = o.d.p(t); assert.ok(p >= 0 && p <= 1, `${NAMES[i]} ${t} → ${p}`); o.my = null; o.t = t; const n = calls(); win.ugDraw(o); assert.ok(calls() - n > 20, NAMES[i]); }
    for (const p of [0, .25, .5, .75, 1]) { o.my = p; win.ugDraw(o); }
    assert.ok(o.d.still < o.d.len, NAMES[i]);
  });
});
test('キャラの部品の場所が、絵の中に収まっている', () => {
  const f = readFileSync(path.join(docs, 'oyakudachi/img/ugoki_parts.webp')); assert.equal(f.toString('latin1', 12, 16), 'VP8X');   // 透明つきのwebp
  const w = f.readUIntLE(24, 3) + 1, h = f.readUIntLE(27, 3) + 1; assert.equal(Object.keys(P).length, 13);
  for (const [n, b] of Object.entries(P)) assert.ok(b[0] >= 0 && b[1] >= 0 && b[0] + b[2] <= w && b[1] + b[3] <= h, n);
});
test('置き場所: お役立ちツールボックスのパネルに出て、参考の投稿へのリンクがある', () => {
  assert.ok(readFileSync(path.join(docs, 'oyakudachi/index.html'), 'utf8').includes('ugoki.html')); assert.ok(html.includes('keito_fukugyo/status/2135975301360623826'));
});
