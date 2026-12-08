// Run from the repository root: node tests/heiyo-smoke.cjs
// Fictional products only; do not request any production or PMDA data.
const { readFileSync } = require('node:fs');
const { spawnSync } = require('node:child_process');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { runInNewContext } = require('node:vm');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const built = spawnSync('python', ['-c',
  // Windows: the default stdout is cp932 + CRLF, which cannot carry the emoji and never equals the LF file.
  'import sys; sys.stdout.reconfigure(encoding="utf-8", newline=""); sys.path.insert(0, "src"); import build_site as b; print(b.render_heiyo_page(None, None))'],
  { cwd: root, encoding: 'utf8' });
assert.equal(built.status, 0, built.stderr);
const scriptOf = html => html.match(/<script>([\s\S]*?)<\/script>/)[1];
const script = scriptOf(readFileSync(path.join(root, 'docs/heiyo/index.html'), 'utf8'));
assert.equal(script, scriptOf(built.stdout), 'checked-in HTML must match the generator');
const A = { n: '架空薬A', g: '架空成分A', u: '001_A', k: [0], h: '' };
const B = { n: '架空薬B', g: '架空成分B', u: '002_B', k: [1], h: '' };
const hash = '01ab';
const row = (label, groups) => [label, '', '', groups];
const noMatch = row('架空成分C', [[[2]]]);
const positive = row('架空成分B', [[[1]]]);
const groupOnly = row('架空作用群', []);
const mixed = row('架空作用群（架空成分C等）', [[[2]]]);
const mixedNado = row('架空成分Cなどの架空作用群', [[[2]]]);
const mixedPositive = row('架空作用群（架空成分B等）', [[[1]]]);
function node() {
  const children = [], parts = {};
  return { children, dataset: {}, value: '', innerHTML: '', textContent: '',
    appendChild(el) { children.push(el); }, addEventListener() {},
    contains() { return false; },
    querySelector(key) {
      return parts[key] ??= { value: '', classList: { add() {}, remove() {} } };
    },
    querySelectorAll() { return children; },
  };
}
async function check(a, b, body, expected, reason) {
  const dom = Object.fromEntries(['hqs', 'cnt', 'res', 'hqadd'].map(id => [id, node()]));
  const fetch = async url => {
    if (url === 'index.json') return { ok: true, json: async () => ({ items: [a, b], cores: ['架空成分A', '架空成分B', '架空成分C'] }) };
    assert.equal(url, 'b/01.json');
    if (body instanceof Error) throw body;
    if (body === 503) return { ok: false, json: async () => ({ [hash]: { r: [positive] } }) };
    return { ok: true, json: async () => body == null ? {} : ({ [hash]: body }) };
  };
  await runInNewContext(script, {
    document: { getElementById: id => dom[id], createElement: node, addEventListener() {} },
    localStorage: { getItem: () => JSON.stringify([[a.u, a.n], [b.u, b.n]]) },
    fetch,
  });
  await new Promise(resolve => setImmediate(resolve));
  const [yes, pending, no] = expected;
  assert.match(dom.cnt.innerHTML, new RegExp(`併用禁忌の記載あり ${yes}組`));
  assert.match(dom.cnt.innerHTML, new RegExp(`未確認・要目視 ${pending}組`));
  assert.ok(dom.cnt.innerHTML.includes(`自動照合では一致なし（10.1のみ） ${no}組`));
  assert.ok(dom.res.innerHTML.includes(reason));
  assert.ok(dom.res.innerHTML.includes('https://www.pmda.go.jp/'));
}
test('both labels known; no 10.1 rows', () => check(A, B, null, [0, 0, 1], '取得済みのデータでは'));
test('both labels known; named row does not match', () => check({ ...A, h: hash }, B, { r: [noMatch] }, [0, 0, 1], '自動照合では一致なし'));
test('one label not collected', () => check({ ...A, h: null }, B, null, [0, 1, 0], '添付文書が未取得'));
test('missing index field is not treated as a known empty label', () => check({ ...A, h: undefined }, B, null, [0, 1, 0], '添付文書が未取得'));
test('fetch rejects', () => check({ ...A, h: hash }, B, new Error('fixture'), [0, 1, 0], '併用禁忌データを読み込めない'));
test('HTTP error cannot be used as a valid response', () => check({ ...A, h: hash }, B, 503, [0, 1, 0], '併用禁忌データを読み込めない'));
test('bucket has no record for the selected label', () => check({ ...A, h: hash }, B, null, [0, 1, 0], '併用禁忌データを読み込めない'));
test('bucket has an unexpected record shape', () => check({ ...A, h: hash }, B, {}, [0, 1, 0], '併用禁忌データを読み込めない'));
test('an unmatched class row requires manual review', () => check({ ...A, h: hash }, B, { r: [groupOnly, noMatch] }, [0, 1, 0], '自動照合できない行・本文あり'));
test('free text requires manual review', () => check({ ...A, h: hash }, B, { r: [], x: '架空の表外記載' }, [0, 1, 0], '自動照合できない行・本文あり'));
test('missing ingredient keys prevent ruling out a match', () => check({ ...A, h: hash }, { ...B, k: [] }, { r: [noMatch] }, [0, 1, 0], '照合に使う成分を特定できない'));
test('confirmed result wins over uncertainty in the other direction', () => check({ ...A, h: hash }, { ...B, h: null }, { r: [positive] }, [1, 0, 0], '別途確認が必要な箇所'));
test('confirmed result wins over an unresolved class row', () => check({ ...A, h: hash }, B, { r: [positive, groupOnly] }, [1, 0, 0], '別途確認が必要な箇所'));
const etc = '「等」「など」で相手の薬が省略された行あり';
test('a named row ending in 等 cannot rule out other drugs of the class', () => check({ ...A, h: hash }, B, { r: [mixed] }, [0, 1, 0], etc));
test('a named row with など cannot rule out other drugs of the class', () => check({ ...A, h: hash }, B, { r: [mixedNado, noMatch] }, [0, 1, 0], etc));
test('an open-ended row is also caught from the second drug', () => check(A, { ...B, h: hash }, { r: [mixed] }, [0, 1, 0], etc));
test('confirmed result wins when the matching row itself is open-ended', () => check({ ...A, h: hash }, B, { r: [mixedPositive] }, [1, 0, 0], '別途確認が必要な箇所'));
