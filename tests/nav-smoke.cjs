// 「ひとつもどる」「パネル一覧」が、トップ以外の全ページに付くか・トップがカテゴリのパネルだけかの検査: node tests/nav-smoke.cjs
const { readFileSync, readdirSync } = require('node:fs');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const docs = path.resolve(__dirname, '..', 'docs');
const files = readdirSync(docs, { recursive: true }).map(f => f.replace(/\\/g, '/')).filter(f => f.endsWith('.html') && !f.includes('_template'));
const PANEL = 'toolbox/index.html';   // 薬の機能パネルの一覧(build_site.py の TOOLBOX_HOME)
const OYAKU = 'oyakudachi/index.html';   // お役立ちツールボックス(薬以外の表)のトップ(build_site.py の OYAKU_HOME)
const panelOf = f => f.startsWith('oyakudachi/') ? OYAKU : PANEL;   // そのページのカテゴリのトップ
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
test('「パネル一覧」ボタンは、そのページのカテゴリのトップへ(そのページ自身には出さない)', () => {
  const nav = readFileSync(path.join(docs, 'assets/nav.js'), 'utf8');
  assert.ok(nav.includes('id=\\"gopanel\\" href=\\"__REL__' + PANEL + '\\"'));   // 手作りページ(tools/)のぶん
  for (const f of files) {
    const h = readFileSync(path.join(docs, f), 'utf8');
    if (h.includes('id="site-nav"')) continue;
    const m = h.match(/id="gopanel" href="([^"]+)"/);
    if (f === 'index.html' || f === panelOf(f)) { assert.ok(!m, f); continue; }
    assert.ok(m, f);
    assert.equal(resolve(f, m[1]), panelOf(f), f);
  }
  // パネル一覧のページから「ひとつもどる」(直接開いたとき)は、ファーマビットのトップへ
  for (const p of [PANEL, OYAKU]) {
    const tb = readFileSync(path.join(docs, p), 'utf8');
    assert.equal(resolve(p, tb.match(/id="goback" href="([^"]+)"/)[1]), 'index.html', p);
  }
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
test('お役立ちツールボックス: 表のパネル・画像がそろっている/薬の免責文が混ざらない', () => {
  const top = readFileSync(path.join(docs, 'index.html'), 'utf8');
  assert.ok(top.includes('href="' + OYAKU + '"'), 'トップにお役立ちツールボックスのパネル');
  const items = JSON.parse(readFileSync(path.resolve(docs, '..', 'site', 'oyakudachi.json'), 'utf8')).items;
  const box = readFileSync(path.join(docs, OYAKU), 'utf8');
  for (const it of items) {
    assert.ok(box.includes(`href="../oyakudachi/${it.key}.html"`), it.key);
    const h = readFileSync(path.join(docs, 'oyakudachi', it.key + '.html'), 'utf8');
    if (it.key === 'motion') assert.equal((h.match(/class="mo-c"/g) || []).length, 16, it.html);
    if (it.html) {   // 動く表(画像ではなくHTML): site/sheets/ の中身がそのままページに入っているか(表が増えても書き足さなくてよい)
      const lf = s => s.replace(/\r\n/g, '\n');
      assert.ok(lf(h).includes(lf(readFileSync(path.resolve(docs, '..', 'site/sheets', it.html), 'utf8')).trim()), it.html);
    } else {
      assert.ok(h.includes(`src="img/${it.image}"`), it.key);
      assert.ok(readFileSync(path.join(docs, 'oyakudachi/img', it.image)).length > 1000, it.image);
    }
  }
  for (const f of files.filter(f => f.startsWith('oyakudachi/'))) {
    const foot = readFileSync(path.join(docs, f), 'utf8').split('<footer')[1];
    assert.ok(foot.includes('ご自身の判断と責任') && !foot.includes('添付文書'), f);
  }
});
