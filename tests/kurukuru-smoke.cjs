// くるくるドット絵メーカーの検査: node --test tests/kurukuru-smoke.cjs
// 4枚の切り分け・立体づくり・動画の「1周」探し・GIFの倍率・置き場所(お役立ちツールボックス)を確かめる
const { readFileSync } = require('node:fs');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const docs = path.resolve(__dirname, '..', 'docs');
const KK = require(path.join(docs, 'tools/kurukuru.js')), LB = require(path.join(docs, 'tools/lineboil.js'));

/* ---------- 検査用の絵: はば10・長さ20・高さ12の箱の車。面ごとに色がちがう。横の絵は左(前)に黄色い目印 ---------- */
const box = (w, h, fn) => { const d = new Uint8ClampedArray(w * h * 4); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const c = fn(x, y); if (c) d.set([...c, 255], (y * w + x) * 4); } return { w, h, d }; };
const RED = [220, 60, 60], GRN = [60, 170, 90], BLU = [60, 90, 210], PUR = [150, 80, 190], YEL = [250, 210, 60], WHT = [248, 246, 240];
const cut = (x, y, w) => y < 2 && (x < 1 || x >= w - 1);   // 上のかどを1マス落とす(四角だけの絵にしない)
const CAR = { top: box(10, 20, (x, y) => (y > 16 ? YEL : RED)), side: box(20, 12, (x, y) => cut(x, y, 20) ? null : x < 3 ? YEL : x > 8 && x < 12 && y < 3 ? WHT : GRN), front: box(10, 12, (x, y) => cut(x, y, 10) ? null : BLU), back: box(10, 12, (x, y) => cut(x, y, 10) ? null : PUR) };
const LIST = [CAR.top, CAR.side, CAR.front, CAR.back];
// 4枚を1枚のシートに並べる。k=何倍に拡大するか・cols=横に何枚・bg=背景の色(無ければ透明)・bottom=下ぞろえ
function sheet(list, { k = 1, cols = 4, bg = null, gap = 12, bottom = false } = {}) {
  const cw = Math.max(...list.map(v => v.w)) * k + gap, ch = Math.max(...list.map(v => v.h)) * k + gap, w = cw * cols, h = ch * Math.ceil(list.length / cols), d = new Uint8ClampedArray(w * h * 4);
  if (bg) for (let i = 0; i < d.length; i += 4) d.set([...bg, 255], i);
  list.forEach((v, i) => { const ox = i % cols * cw + gap / 2, oy = Math.floor(i / cols) * ch + (bottom ? ch - gap / 2 - v.h * k : gap / 2); for (let y = 0; y < v.h * k; y++) for (let x = 0; x < v.w * k; x++) { const s = (Math.floor(y / k) * v.w + Math.floor(x / k)) * 4; if (v.d[s + 3]) d.set(v.d.subarray(s, s + 4), ((oy + y) * w + ox + x) * 4); } });
  return { w, h, d };
}
const split = s => KK.splitSheet(KK.removeBg(s.d, s.w, s.h), s.w, s.h), size = v => v.map(q => q.w + 'x' + q.h).join(' ');
const solid = ([top, side, front, back], o) => KK.build({ top, side, front, back }, o);

test('4枚の切り分け: 並べ方・そろえ方・背景・拡大がちがっても、同じ順番で、同じ立体になる', () => {
  const want = solid(LIST); assert.deepEqual([want.W, want.L, want.H], [10, 20, 12]);
  for (const o of [{}, { bottom: true }, { cols: 2 }, { cols: 1 }, { gap: 2 }, { k: 10 }, { k: 6, bg: [255, 255, 255] }, { k: 6, cols: 2, bg: [255, 0, 255], bottom: true }]) {
    const v = split(sheet(LIST, o)); assert.equal(v.length, 4, JSON.stringify(o)); assert.equal(size(v), size(LIST.map(q => ({ w: q.w * (o.k || 1), h: q.h * (o.k || 1) }))), JSON.stringify(o));
    assert.deepEqual(solid(v).c, want.c, '元と同じ立体 ' + JSON.stringify(o));
  }
  assert.equal(split(sheet(LIST.slice(0, 1))).length, 1); assert.equal(split(sheet(LIST.slice(0, 3))).length, 3);
});
test('立体: 前から見ると前の絵・後ろから見ると後ろの絵の色・絵に穴があっても黒いすじが出ない', () => {
  const V = solid(LIST), hue = t => { const f = KK.render(V, t, { pitch: 20, outline: false, shadow: false }); let b = 0, p = 0; for (let i = 0; i < f.d.length; i += 4) { const [r, g, u, a] = f.d.subarray(i, i + 4); if (a && u > g + 40 && u > r + 40) b++; if (a && r > g + 30 && u > r + 10) p++; } return [b, p]; };
  const f = hue(0), k = hue(180); assert.ok(f[0] > 40 && f[1] < f[0] / 4, '前 ' + f); assert.ok(k[1] > 40 && k[0] < k[1] / 4, '後ろ ' + k);
  const hole = box(10, 12, (x, y) => cut(x, y, 10) || (x > 3 && x < 6 && y > 3 && y < 8) ? null : BLU), H = solid([CAR.top, CAR.side, hole, CAR.back]);
  for (let i = 0; i < H.c.length; i += 4) if (H.c[i + 3]) assert.ok(H.c[i] + H.c[i + 1] + H.c[i + 2] > 60, '黒い点');
});
test('上からの絵が横向き(前が左)なら、前が下になるように回す。正しい向きなら何もしない', () => {
  assert.equal(KK.fixTop(CAR.top, CAR.side, CAR.front), null);
  const r = KK.fixTop(KK.turn90(CAR.top), CAR.side, CAR.front); assert.deepEqual([r.w, r.h], [10, 20]); assert.deepEqual(r.d, CAR.top.d);
});
test('背景: 背景に近い白は消さない・囲まれた背景は消す', () => {
  const s = box(80, 80, (x, y) => { const r = Math.hypot(x - 40, y - 40); return r < 8 ? [235, 238, 245] : r < 28 ? BLU : [235, 238, 245]; }), c = KK.cutFrame(s), a = (x, y) => c.d[(y * 80 + x) * 4 + 3];
  assert.deepEqual([a(2, 2), a(40, 40), a(40, 20)], [0, 0, 255]);
  const w = box(60, 60, (x, y) => x > 15 && x < 45 && y > 15 && y < 45 ? [235, 232, 220] : [255, 255, 255]), d = KK.removeBg(w.d, 60, 60); assert.equal(d[(30 * 60 + 30) * 4 + 3], 255); assert.equal(d[3], 0);
});

/* ---------- 動画: もようのついた筒が回る、検査用のコマ ---------- */
const drum = (n, turns, dir) => Array.from({ length: n }, (_, i) => box(72, 72, (x, y) => { const u = (x - 36) / 20; if (Math.abs(u) >= 1 || y < 10 || y > 62) return [235, 238, 245]; const a = Math.asin(u) - dir * Math.PI * 2 * turns * i / n, q = ((a / (Math.PI * 2)) % 1 + 1) % 1; return [40 + 200 * q, 60 + 150 * Math.abs(Math.sin(a * 1.5 + y / 9)), 230 - 180 * q]; }));
test('動画: 1周の長さと回る向きが分かる・1周だけの動画や、動かない動画も見分ける', () => {
  for (const dir of [1, -1]) { const T = drum(96, 2, dir), q = KK.findLoop(T); assert.ok(Math.abs(q.loop - 48) < .6, '1周 ' + q.loop); assert.equal(KK.spinDir(T), dir); }
  assert.ok(Math.abs(KK.findLoop(drum(80, 1.5, 1)).loop - 53.33) < .7);
  assert.equal(KK.findLoop(drum(48, 1, 1)).loop, 0); assert.ok(KK.findLoop(drum(30, 0, 1)).moving < .4);
});
test('動画のコマのドット絵: 大きさがそろう・色は全コマあわせて32色まで・半透明が無い', () => {
  const P = KK.pixelate(drum(8, 1, 1).map(KK.cutFrame), 36), col = new Set(); assert.equal(P.length, 8);
  for (const f of P) { assert.deepEqual([f.w, f.h], [36, 36]); for (let i = 0; i < f.d.length; i += 4) { assert.ok(f.d[i + 3] === 0 || f.d[i + 3] === 255); if (f.d[i + 3]) col.add(f.d.subarray(i, i + 3).join()); } }
  assert.ok(col.size > 8 && col.size <= 32, col.size + '色');
});

test('保存: 背景つきは全部うまった正方形・透明はGIFで半透明を残さない・GIFは整数倍に広がる', () => {
  const f = KK.dress(KK.pixelate(drum(1, 1, 1).map(KK.cutFrame), 36)[0]), a = KK.compose(f, [255, 255, 255]), b = KK.compose(f, null);
  assert.equal(a.w, a.h); for (let i = 3; i < a.d.length; i += 4) assert.equal(a.d[i], 255); for (let i = 3; i < b.d.length; i += 4) assert.ok(b.d[i] === 0 || b.d[i] === 255);
  const one = LB.gif([a.d], a.w, a.h, 10), big = LB.gif([a.d], a.w, a.h, 10, 5), u16 = (g, p) => g[p] | g[p + 1] << 8; assert.deepEqual([u16(one, 6), u16(one, 8)], [a.w, a.h]); assert.deepEqual([u16(big, 6), u16(big, 8)], [a.w * 5, a.h * 5]);
  const read = g => { // 1コマ目だけ読み戻す
    const bits = (g[10] & 7) + 1; let p = 13 + 3 * (1 << bits); while (g[p] !== 0x2C) { p += 2; while (g[p]) p += g[p] + 1; p++; } p += 10; const min = g[p++], D = []; while (g[p]) { D.push(...g.subarray(p + 1, p + 1 + g[p])); p += g[p] + 1; }
    const C = 1 << min, o = []; let s = min + 1, dic, prev, acc = 0, nb = 0, q = 0; for (;;) { while (nb < s) { acc |= D[q++] << nb; nb += 8; } const c = acc & (1 << s) - 1; acc >>>= s; nb -= s; if (c === C) { dic = Array.from({ length: C + 2 }, (_, i) => [i]); s = min + 1; prev = null; continue; } if (c === C + 1) return o; const e = c < dic.length ? dic[c] : [...prev, prev[0]]; for (const v of e) o.push(v); if (prev && dic.length < 4096) dic.push([...prev, e[0]]); prev = e; if (dic.length === 1 << s && s < 12) s++; } };
  const A = read(one), B = read(big), W = a.w; assert.equal(B.length, A.length * 25); for (let i = 0; i < B.length; i++) { const x = i % (W * 5), y = (i - x) / (W * 5); if (B[i] !== A[Math.floor(y / 5) * W + Math.floor(x / 5)]) assert.fail('広げた絵がちがう ' + x + ',' + y); }
});
test('ゲームづくり用: 輪切りは下の段から順で、並べた1枚から元の立体に戻せる・16方向は手前が画面の右へ回っていく', () => {
  const V = solid(LIST), S = KK.slices(V), T = KK.tile(S); assert.equal(S.length, 12); assert.deepEqual([T.w, T.h], [T.cols * 10, T.rows * 20]); assert.ok(T.cols * T.rows >= 12 && Math.max(T.w, T.h) <= 60, T.w + 'x' + T.h);
  for (let z = 0; z < V.H; z++) for (let y = 0; y < V.L; y++) for (let x = 0; x < V.W; x++) { const a = ((Math.floor(z / T.cols) * V.L + y) * T.w + z % T.cols * V.W + x) * 4, b = ((z * V.L + y) * V.W + x) * 4; for (let k = 0; k < 4; k++) assert.equal(T.d[a + k], V.c[b + k], [x, y, z].join()); }
  const F = Array.from({ length: 16 }, (_, i) => KK.render(V, -i * 22.5, { pitch: 40, outline: false, shadow: false })), G = KK.tile(F, 4); assert.ok(F.every(f => f.w === F[0].w && f.h === F[0].h)); assert.deepEqual([G.w, G.h, G.rows], [F[0].w * 4, F[0].h * 4, 4]);
  const nose = f => { let s = 0, n = 0; for (let i = 0; i < f.d.length; i += 4) if (f.d[i + 3] && f.d[i] > 150 && f.d[i + 1] > 120 && f.d[i + 2] < 90) { s += i / 4 % f.w; n++; } return n ? s / n - (f.w - 1) / 2 : 0; };   // 前にある黄色い目印の、左右の位置
  assert.ok(Math.abs(nose(F[0])) < 1.5, '正面 ' + nose(F[0])); assert.ok(nose(F[4]) > 3, '右 ' + nose(F[4])); assert.ok(nose(F[12]) < -3, '左 ' + nose(F[12]));
});
test('1周の長さ: どの秒数でも、GIFも動画も1周ちょうどで終わる(つなぎ目で飛ばない)', () => {
  for (const s of [2, 3, 4, 6, 8]) {
    const g = KK.gifPlan(s), sum = LB.delays(g.n, g.fps).reduce((a, b) => a + b, 0); assert.equal(72 % g.n, 0); assert.equal(sum, s * 100, s + '秒のGIF');
    const v = LB.videoPlan(72, 72 / s, 8); assert.ok(Number.isInteger(v.fps) && v.fps >= 24, 'fps ' + v.fps); assert.equal(v.frames % (72 * v.rep), 0); assert.equal(v.frames / v.fps % s, 0);
  }
});
test('置き場所・約束: お役立ちツールボックスに出る・薬のほうに混ざらない・絵を外へ送らない・キーを聞かない・もとの作者名とライセンス文がある', () => {
  const read = f => readFileSync(path.join(docs, f), 'utf8'), tile = h => [...h.matchAll(/<a class="tile"[^>]* href="([^"]+)"/g)].map(m => m[1]), me = '../tools/kurukuru.html';
  assert.ok(tile(read('oyakudachi/index.html')).includes(me)); for (const f of ['toolbox/index.html', 'sonota/index.html']) assert.ok(!tile(read(f)).includes(me), f); assert.ok(read('assets/nav.js').includes('tools/kurukuru.html'));
  const html = read('tools/kurukuru.html'), src = html + read('tools/kurukuru.js'); assert.ok(!/\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket/.test(src)); assert.ok(!/falKey|fal\.run|Authorization/.test(src), 'AIのキーを入れる所を、だれでも見られるページに置かない');
  for (const f of [...html.matchAll(/(?:src="|src: '|href=")([\w.]+\.(?:js|png|txt))/g)].map(m => m[1])) assert.ok(readFileSync(path.join(docs, 'tools', f)).length, f);
  assert.match(html, /Daniel White/); const lic = read('tools/kurukuru_LICENSE_ply2d.txt'); assert.match(lic, /MIT License/); assert.match(lic, /Copyright \(c\) 2026 Daniel White/); assert.match(lic, /WITHOUT WARRANTY OF ANY KIND/);
});
