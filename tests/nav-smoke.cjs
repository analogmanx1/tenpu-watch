// 「ひとつもどる」「パネル一覧」が、トップ以外の全ページに付くか・トップがカテゴリのパネルだけかの検査: node tests/nav-smoke.cjs
const { readFileSync, readdirSync } = require('node:fs');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const docs = path.resolve(__dirname, '..', 'docs');
const files = readdirSync(docs, { recursive: true }).map(f => f.replace(/\\/g, '/')).filter(f => f.endsWith('.html') && !f.includes('_template'));
const PANEL = 'toolbox/index.html';   // 薬の機能パネルの一覧(build_site.py の TOOLBOX_HOME)
const resolve = (f, href) => path.posix.join(path.posix.dirname(f), href);
test('トップ以外の全ページにもどるボタン', () => {
  const nav = readFileSync(path.join(docs, 'assets/nav.js'), 'utf8');
  assert.ok(nav.includes('id=\\"goback\\"'));
  for (const f of files) {
    const h = readFileSync(path.join(docs, f), 'utf8');
    if (f === 'index.html') { assert.ok(!h.includes('id="goback"'), f); continue; }
    if (h.includes('id="site-nav"')) { assert.match(h, /assets\/nav\.js/, f); continue; }   // 手作りページは nav.js がヘッダーを差し込む
    const m = h.match(/id="goback" href="([^"]+)"/); assert.ok(m, f);
    assert.ok(files.includes(resolve(f, m[1])), `${f} → ${m[1]}`);
  }
});
test('「パネル一覧」ボタンは薬剤師ツールボックスのトップへ(そのページ自身には出さない)', () => {
  const nav = readFileSync(path.join(docs, 'assets/nav.js'), 'utf8');
  assert.ok(nav.includes('id=\\"gopanel\\" href=\\"__REL__' + PANEL + '\\"'));   // 手作りページ(tools/)のぶん
  for (const f of files) {
    const h = readFileSync(path.join(docs, f), 'utf8');
    if (h.includes('id="site-nav"')) continue;
    const m = h.match(/id="gopanel" href="([^"]+)"/);
    if (f === 'index.html' || f === PANEL) { assert.ok(!m, f); continue; }
    assert.ok(m, f);
    assert.equal(resolve(f, m[1]), PANEL, f);
  }
  // パネル一覧のページから「ひとつもどる」(直接開いたとき)は、ファーマビットのトップへ
  const tb = readFileSync(path.join(docs, PANEL), 'utf8');
  assert.equal(resolve(PANEL, tb.match(/id="goback" href="([^"]+)"/)[1]), 'index.html');
});
test('トップはカテゴリのパネルだけ・薬の機能パネルは薬剤師ツールボックスのトップに', () => {
  const tiles = h => [...h.matchAll(/<a class="tile"[^>]* href="([^"]+)"/g)].map(m => m[1]);
  const top = tiles(readFileSync(path.join(docs, 'index.html'), 'utf8'));
  assert.ok(top.includes(PANEL), 'トップに薬剤師ツールボックスのパネル');
  assert.ok(!top.includes('watch/index.html'), 'トップに薬の機能パネルを直に並べない');
  for (const t of top) assert.ok(files.includes(t), `トップのパネルの行き先: ${t}`);
  const box = tiles(readFileSync(path.join(docs, PANEL), 'utf8')).map(t => resolve(PANEL, t));
  for (const want of ['watch/index.html', 'tenpu/index.html', 'heiyo/index.html', 'sonota/index.html']) assert.ok(box.includes(want), want);
  assert.ok(box.length >= 15, `薬の機能パネルの枚数: ${box.length}`);
});
