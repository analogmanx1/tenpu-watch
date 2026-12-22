// 検索の共通部品(build_site.py の NORM_JS)の検査: node tests/search-smoke.cjs
const { readFileSync } = require('node:fs');
const { spawnSync } = require('node:child_process');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const py = code => {
  const r = spawnSync('python', ['-c', 'import sys,json; sys.stdout.reconfigure(encoding="utf-8",newline=""); sys.path.insert(0,"src"); import build_site as b; ' + code], { cwd: root, encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr); return r.stdout;
};
const NORM = py('sys.stdout.write(b.NORM_JS)');
const { norm, words, findWords } = new Function(NORM + ';return {norm,words,findWords}')();
const hit = (q, ...names) => { const h = names.map(norm), ok = w => h.some(x => w.every(k => x.includes(k))), w = findWords(q, ok); return w.length > 0 && ok(w); };

test('どの検索ページも同じ部品を使う', () => {
  for (const p of ['tenpu', 'if', 'shikibetsu', 'fukusayo', 'yakuri', 'heiyo', 'touseki', 'kyokyu', 'shujutsu', 'zouei', 'juutoku', 'watch/search.html'])
    assert.ok(readFileSync(path.join(root, 'docs', p.endsWith('.html') ? p : p + '/index.html'), 'utf8').includes(NORM), p);
});
test('表記のゆれ', () => {
  for (const [q, n] of [['りんぼっく', 'リンヴォック錠15mg'], ['リンヴ', 'リンヴォック錠15mg'], ['インベガ', 'インヴェガ錠3mg'], ['5-FU', '5−FU注250mg'], ['５ＦＵ', '5−FU注250mg'],
    ['SM配合散', 'S・M配合散'], ['カロナール500', 'カロナール錠500'], ['アムロジピン10mg', 'アムロジピンOD錠10mg「サワイ」'], ['アムロジピン　サワイ', 'アムロジピンOD錠10mg「サワイ」']])
    assert.ok(hit(q, n), `${q} → ${n}`);
  assert.ok(!hit('カロナール500', 'カロナール錠200'));
  assert.deepEqual(words('・ -'), []);
});
test('PythonとJSのそろえ方が同じ', () => {
  const s = ['スティーヴンス・ジョンソン', 'ヴァ ヴ ゔぃ', 'Ｌ－Ab’c−1', 'かろなーる®'];
  assert.deepEqual(JSON.parse(py(`print(json.dumps([b.norm_text(x) for x in ${JSON.stringify(s)}]))`)), s.map(norm));
});
test('名前の種類がちがう製品は、何種類あっても全部見出しに出す', () => {
  const { splitSame } = new Function(py('sys.stdout.write(b.SAME_JS)') + ';return {splitSame}')();
  const forms = ['DS3%', 'DS小児用1.5%', 'Lカプセル45mg', 'シロップ小児用0.3%', '徐放OD錠45mg', '徐放カプセル45mg', '内用液0.3%', '錠15mg'];
  const list = [...forms.map(f => ({ n: `アンブロキソール塩酸塩${f}「A」` })), { n: 'アンブロキソール塩酸塩錠15mg「B」' }];
  const { tops, rest } = splitSame(list);
  assert.equal(tops.length, forms.length);
  assert.deepEqual(rest.map(e => e.n), ['アンブロキソール塩酸塩錠15mg「B」']);
});
