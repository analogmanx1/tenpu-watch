// ラインボイルメーカーの検査: node --test tests/lineboil-smoke.cjs
// ゆれの計算(docs/tools/lineboil.js)と、書き出したファイルの中身・置き場所(お役立ちツールボックス)を確かめる
const { readFileSync } = require('node:fs');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const zlib = require('node:zlib');
const docs = path.resolve(__dirname, '..', 'docs');
const LB = require(path.join(docs, 'tools/lineboil.js'));
const W = 160, H = 120;
// 見本の絵: 黄色い地に黒い輪。alpha=true なら外側は透明
function pic(alpha) {
  const a = new Uint8ClampedArray(W * H * 4);
  for (let y = 0, p = 0; y < H; y++) for (let x = 0; x < W; x++, p += 4) {
    const d = Math.hypot(x - 80, y - 60), ring = Math.abs(d - 40) < 2.5, c = ring ? [20, 20, 30, 255] : d > 40 && alpha ? [0, 0, 0, 0] : [250, 210, 80, 255];
    a.set(c, p);
  }
  return a;
}
const O = { mode: 'outline', amp: 8, cell: 60, rough: 1, breath: 1, jitter: 0, focus: 1, shift: 8, pick: .25, tint: .2, ink: [40, 36, 34], bg: null, seed: 7 };
const at = (f, x, y) => [...f.subarray((y * W + x) * 4, (y * W + x) * 4 + 4)];
const diff = (a, b) => { let n = 0; for (let i = 0; i < a.length; i += 4) if (a[i] !== b[i] || a[i + 3] !== b[i + 3]) n++; return n; };

test('線だけがゆれる・塗りつぶした所は動かない・同じ番号なら同じ絵になる', () => {
  const src = pic(false), P = LB.prepare(src, W, H), a = LB.render(P, O, 0, null), b = LB.render(P, O, 1, null);
  assert.ok(diff(a, b) > 60, 'コマごとに線がちがう');
  assert.deepEqual(at(a, 80, 60), at(src, 80, 60)); assert.deepEqual(at(b, 4, 4), at(src, 4, 4));
  assert.equal(diff(a, LB.render(P, O, 0, null)), 0);
  assert.ok(diff(a, LB.render(P, { ...O, seed: 8 }, 0, null)) > 60, '引き直すと変わる');
});
test('ぬって止めた所は、どのゆれ方でも元の絵のまま(線画は毎コマ同じ)', () => {
  const src = pic(false), P = LB.prepare(src, W, H), all = new Float32Array(W * H).fill(1);
  for (const mode of ['outline', 'whole']) assert.equal(diff(LB.render(P, { ...O, mode, jitter: 3 }, 1, all), src), 0, mode);
  const s = LB.render(P, { ...O, mode: 'shift' }, 1, all); let m = 0; for (let i = 0; i < s.length; i++) m = Math.max(m, Math.abs(s[i] - src[i])); assert.ok(m <= 40, '色ズレ: 分けて重ね直しても元の絵に近い ' + m);
});
test('透明な絵は透明のまま・背景を選ぶと全部うまる', () => {
  const P = LB.prepare(pic(true), W, H);
  for (const mode of ['outline', 'whole', 'shift', 'sketch']) {
    assert.equal(at(LB.render(P, { ...O, mode }, 0, null), 2, 2)[3], 0, mode);
    const f = LB.render(P, { ...O, mode, bg: [255, 255, 255] }, 0, null); assert.deepEqual(at(f, 2, 2), [255, 255, 255, 255], mode); for (let i = 3; i < f.length; i += 4) if (f[i] !== 255) assert.fail(mode);
  }
});
// GIFを読み戻す(検査用の小さい読み取り器)
function readGif(b) {
  const bits = (b[10] & 7) + 1, pal = b.subarray(13, 13 + 3 * (1 << bits)); let p = 13 + 3 * (1 << bits), gce = null; const w = b[6] | b[7] << 8, h = b[8] | b[9] << 8, out = []; let cv = new Uint8Array(w * h * 4);
  while (b[p] !== 0x3B) {
    if (b[p] === 0x21) { if (b[p + 1] === 0xF9) gce = { disp: b[p + 3] >> 2 & 7, cs: b[p + 4] | b[p + 5] << 8, t: b[p + 6] }; p += 2; while (b[p]) p += b[p] + 1; p++; continue; }
    assert.equal(b[p], 0x2C); p += 10; const min = b[p++], data = []; while (b[p]) { data.push(...b.subarray(p + 1, p + 1 + b[p])); p += b[p] + 1; } p++;
    const CLR = 1 << min, idx = []; let size = min + 1, dict, prev = null, acc = 0, nb = 0, q = 0; const reset = () => { dict = Array.from({ length: CLR + 2 }, (_, i) => [i]); size = min + 1; prev = null; };
    for (;;) { while (nb < size) { acc |= data[q++] << nb; nb += 8; } const c = acc & (1 << size) - 1; acc >>>= size; nb -= size; if (c === CLR) { reset(); continue; } if (c === CLR + 1) break;
      const e = c < dict.length ? dict[c] : [...prev, prev[0]]; for (const v of e) idx.push(v); if (prev && dict.length < 4096) dict.push([...prev, e[0]]); prev = e; if (dict.length === 1 << size && size < 12) size++; }
    assert.equal(idx.length, w * h); if (gce.disp === 2) cv = new Uint8Array(w * h * 4);
    idx.forEach((v, i) => { if (v !== gce.t) cv.set([pal[v * 3], pal[v * 3 + 1], pal[v * 3 + 2], 255], i * 4); }); out.push({ px: cv.slice(), cs: gce.cs });
  }
  return out;
}
test('GIF: 読み戻すと同じ絵・透明も残る・コマの時間の合計が合う', () => {
  for (const alpha of [false, true]) {
    const P = LB.prepare(pic(alpha), W, H), fr = [0, 1, 2].map(i => LB.render(P, O, i, null)), g = readGif(LB.gif(fr, W, H, 8));
    assert.equal(g.length, 3); assert.equal(g.reduce((s, f) => s + f.cs, 0), 38);
    g.forEach((f, k) => { let m = 0; for (let i = 0; i < f.px.length; i += 4) { assert.equal(f.px[i + 3] > 0, fr[k][i + 3] >= 128); if (f.px[i + 3]) for (let c = 0; c < 3; c++) m = Math.max(m, Math.abs(f.px[i + c] - fr[k][i + c])); } assert.ok(m <= 12, 'いちばん大きい色の差 ' + m); });
  }
});
test('動くPNG・ZIP・動画の箱・動画の長さ', () => {
  const chunk = (t, d) => { const b = Buffer.alloc(12 + d.length); b.writeUInt32BE(d.length); b.write(t, 4); d.copy(b, 8); b.writeUInt32BE(zlib.crc32(b.subarray(4, 8 + d.length)), 8 + d.length); return b; };
  const png = v => { const h = Buffer.from([0, 0, 0, 2, 0, 0, 0, 1, 8, 6, 0, 0, 0]); return new Uint8Array(Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', h), chunk('IDAT', zlib.deflateSync(Buffer.from([0, v, 0, 0, 255, 0, v, 0, 255]))), chunk('IEND', Buffer.alloc(0))])); };
  const a = Buffer.from(LB.apng([png(10), png(20), png(30)], 2, 1, 8)), seen = [];
  for (let p = 8; p < a.length;) { const n = a.readUInt32BE(p), t = a.toString('latin1', p + 4, p + 8); assert.equal(a.readUInt32BE(p + 8 + n), zlib.crc32(a.subarray(p + 4, p + 8 + n)), t); seen.push(t); if (t === 'fdAT') assert.equal(zlib.inflateSync(a.subarray(p + 12, p + 8 + n)).length, 9); p += 12 + n; }
  assert.deepEqual(seen, ['IHDR', 'acTL', 'fcTL', 'IDAT', 'fcTL', 'fdAT', 'fcTL', 'fdAT', 'IEND']);
  const z = Buffer.from(LB.zip([{ name: 'a.png', data: png(1) }, { name: 'b.png', data: png(2) }])); assert.equal(z.readUInt32LE(z.length - 22), 0x06054B50); assert.equal(z.readUInt16LE(z.length - 12), 2); assert.equal(z.readUInt32LE(z.readUInt32LE(z.length - 6)), 0x02014B50);
  const m = Buffer.from(LB.mp4([{ data: new Uint8Array([1, 2, 3]), key: true }, { data: new Uint8Array([4]), key: false }], new Uint8Array([1, 100, 0, 31]), 64, 48, 24, [1, 1, 1, false]));
  const top = []; for (let p = 0; p < m.length; p += m.readUInt32BE(p)) top.push(m.toString('latin1', p + 4, p + 8)); assert.deepEqual(top, ['ftyp', 'moov', 'mdat']);
  const o = m.readUInt32BE(m.indexOf('stco') + 12); assert.deepEqual([...m.subarray(o, o + 4)], [1, 2, 3, 4], '絵のデータの場所が合っている');
  for (const fps of [4, 6, 8, 10, 12, 15, 24]) for (const n of [2, 3, 5, 8]) { const v = LB.videoPlan(n, fps, 5); assert.ok(v.fps >= 24 && v.fps <= 30 && v.fps % fps === 0); assert.equal(v.frames % (n * v.rep), 0); assert.ok(Math.abs(v.frames / v.fps - 5) <= n / fps); assert.equal(v.at(v.frames), 0); }
});
test('置き場所: お役立ちツールボックスに出て、薬剤師ツールボックスには混ざらない・絵を外へ送る処理が無い', () => {
  const read = f => readFileSync(path.join(docs, f), 'utf8'), tile = h => [...h.matchAll(/<a class="tile"[^>]* href="([^"]+)"/g)].map(m => m[1]);
  assert.ok(tile(read('oyakudachi/index.html')).includes('../tools/lineboil.html'));
  for (const f of ['toolbox/index.html', 'sonota/index.html']) assert.ok(!tile(read(f)).includes('../tools/lineboil.html'), f);
  const nav = read('assets/nav.js'); assert.ok(nav.includes('content=oyaku') && nav.includes("gp.href=rel+'oyakudachi/index.html'"));
  const src = read('tools/lineboil.html') + read('tools/lineboil.js'); assert.ok(!/\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket/.test(src));
});
