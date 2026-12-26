// 伸びる台本の構成12選(動く表)の検査: node tests/daihon-smoke.cjs
const { readFileSync, existsSync } = require('node:fs');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = f => readFileSync(path.join(root, f), 'utf8');
const src = read('site/sheets/daihon.html');
const cards = src.split('<div class="dh-c"').slice(1);
test('12枚・番号順・どれも3場面で、短い字・絵・セリフがそろっている', () => {
  assert.equal(cards.length, 12);
  cards.forEach((c, i) => {
    assert.equal(c.match(/<i>(\d\d)<\/i>/)[1], String(i + 1).padStart(2, '0'));
    const li = [...c.matchAll(/<li ([^>]*)><b>([^<]+)<\/b>([^<]+)<\/li>/g)];
    assert.equal(li.length, 3, `${i + 1}枚目`);
    for (const [, at, , line] of li) {
      const t = at.match(/data-t="([^"]+)"/)[1], p = at.match(/data-p="([^"]+)"/)[1];
      assert.ok(line.trim());
      assert.ok(t.split('|').length <= 2 && t.split('|').every(x => x.length <= 6), `スマホの字が長すぎる: ${t}`);   // 7字以上は画面の横からはみ出す
      assert.ok(existsSync(path.join(root, `docs/oyakudachi/img/daihon_${p}.jpg`)), p);
    }
  });
});
test('クラス名が、サイト共通のCSSとぶつからない(つまずき帳 #30)', () => {
  const css = read('docs/assets/style.css');
  const names = new Set([...src.matchAll(/class="([^"]+)"/g)].flatMap(m => m[1].split(/\s+/)));
  for (const n of names) if (!['sheetbar', 'btn'].includes(n)) assert.ok(n.startsWith('dh') && !css.includes('.' + n), n);
});
test('ページ・お役立ちのタイル・ドット絵・参考リンクがある', () => {
  const h = read('docs/oyakudachi/daihon.html');
  assert.ok(h.includes('id="dhPlay"') && h.includes('x.com/keito_fukugyo/status/2136459956660695450'));
  const top = read('docs/oyakudachi/index.html');
  assert.ok(top.includes('daihon.html') && top.includes('oyaku_daihon.png'));
  assert.ok(existsSync(path.join(root, 'docs/assets/tiles/oyaku_daihon.png')));
});
