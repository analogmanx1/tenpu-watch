// 伸びるテロップの動き12選の検査: node --test tests/telop-smoke.cjs
const { readFileSync } = require('node:fs'), { test } = require('node:test'), assert = require('node:assert/strict'), path = require('node:path');
const docs = path.resolve(__dirname, '..', 'docs'), html = readFileSync(path.join(docs, 'oyakudachi/telop.html'), 'utf8');
const src = html.slice(html.indexOf('var SLOW='), html.indexOf('var playing='));   // 動きの計算だけを取り出す(画面は使わない)
const D = new Function(src + ';return D')();
const el = () => ({ style: {}, className: '', textContent: '' });
test('参考と同じ12個が、同じ並びでそろっている', () => {
  assert.deepEqual(D.map(d => d.n), ['弾む', '1文字ずつ', '数字が増える', 'マーカー', '揺れる', 'ドンと縮む', '下から出る', '色で追う', '線で消す', 'めくる', '入れ替え', '光が走る']);
  for (const d of D) { for (const k of ['e', 'u', 's', 'p', 'h']) assert.ok(d[k], d.n + ' ' + k); assert.ok(d.u.length <= 4 && d.s.length <= 4, d.n + ': 札は4文字まで(スマホではみ出す)'); assert.match(d.p, /<b>.+<\/b>/, d.n); }
});
test('1周のどの時刻でも、動きの計算がこわれない(NaN・エラーなし)', () => {
  for (const d of D) {
    const memo = {}, q = s => memo[s] || (memo[s] = [...Array(8)].map(el)), o = { rd: el() };
    for (let t = 0; t < d.len; t += 0.02) { d.f(t, q, o); assert.ok(!/NaN|undefined|Infinity/.test(JSON.stringify([memo, o])), `${d.n} t=${t.toFixed(2)}`); }
  }
});
test('立体(perspective)を使っていない(角丸+overflow:hidden のスマホ枠と組み合わせると、止めてスクロールしたとき絵が欠ける)', () => {
  assert.ok(!/perspective|preserve-3d|translateZ|rotate[XY]\(|translate3d/.test(html.slice(html.indexOf('.tl{'), html.indexOf('window.tlSheet'))));
});
test('置き場所: お役立ちツールボックスのパネルに出て、参考の投稿へのリンクがある', () => {
  assert.ok(readFileSync(path.join(docs, 'oyakudachi/index.html'), 'utf8').includes('telop.html')); assert.ok(html.includes('keito_fukugyo/status/2135730885421101561'));
});
