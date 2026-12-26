// 絵に奥行きを付ける言葉9選の検査: node --test tests/okuyuki-smoke.cjs
const { readFileSync } = require('node:fs'), { test } = require('node:test'), assert = require('node:assert/strict'), path = require('node:path');
const docs = path.resolve(__dirname, '..', 'docs'), html = readFileSync(path.join(docs, 'oyakudachi/okuyuki.html'), 'utf8');
const P = JSON.parse(html.match(/var P=(\{.*?\});/)[1]);
test('部品の絵が7枚あり、大きさがページの数字と合っている', () => {
  assert.equal(Object.keys(P).length, 7);
  for (const [n, b] of Object.entries(P)) {
    const f = readFileSync(path.join(docs, `oyakudachi/img/okuyuki_${n}.webp`)); assert.equal(f.toString('latin1', 12, 16), 'VP8X', n);   // 透明つきのwebp
    assert.deepEqual([f.readUIntLE(24, 3) + 1, f.readUIntLE(27, 3) + 1], b.slice(2), n);
  }
});
test('「overflow:hidden+角丸」を組み合わせていない(止めてスクロールすると絵が欠けるため)', () => {
  const css = html.match(/<style>\s*\.ok\{[\s\S]*?<\/style>/)[0].replace(/\/\*[\s\S]*?\*\//g, '');
  for (const m of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) assert.ok(!(/overflow:hidden/.test(m[2]) && /border-radius/.test(m[2])), m[1]);
});
test('9つの言葉が、カードとコピーする文の両方に入っている', () => {
  const ask = html.slice(html.indexOf('var ASK='), html.indexOf("].join('\\n')"));
  for (const w of ['板ポリ', 'エミッション', 'アルファブレンド', 'Zオフセット', 'ペアレント', 'ターンテーブル', '焦点距離', 'ベジェ補間', 'ビュー変換']) { assert.ok(html.includes(`{n:'${w}'`), w); assert.ok(ask.includes(w), 'コピーの文 ' + w); }
});
test('置き場所: お役立ちツールボックスのパネルに出て、参考の投稿へのリンクがある', () => {
  assert.ok(readFileSync(path.join(docs, 'oyakudachi/index.html'), 'utf8').includes('okuyuki.html')); assert.ok(html.includes('UT_Codex/status/2136266067181965592'));
});
