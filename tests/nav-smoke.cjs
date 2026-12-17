// 「ひとつもどる」「トップ(パネル一覧)」が、トップ以外の全ページに付くかの検査: node tests/nav-smoke.cjs
const { readFileSync, readdirSync } = require('node:fs');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const docs = path.resolve(__dirname, '..', 'docs');
const files = readdirSync(docs, { recursive: true }).map(f => f.replace(/\\/g, '/')).filter(f => f.endsWith('.html') && !f.includes('_template'));
test('トップ以外の全ページにもどるボタン', () => {
  const nav = readFileSync(path.join(docs, 'assets/nav.js'), 'utf8');
  assert.ok(nav.includes('id=\\"goback\\"'));
  for (const f of files) {
    const h = readFileSync(path.join(docs, f), 'utf8');
    if (f === 'index.html') { assert.ok(!h.includes('id="goback"'), f); continue; }
    if (h.includes('id="site-nav"')) { assert.match(h, /assets\/nav\.js/, f); continue; }   // 手作りページは nav.js がヘッダーを差し込む
    const m = h.match(/id="goback" href="([^"]+)"/); assert.ok(m, f);
    assert.ok(files.includes(path.posix.join(path.posix.dirname(f), m[1])), `${f} → ${m[1]}`);
  }
});
