/* くるくるドット絵メーカーの計算(画面なし)。
   上・横・前・後ろの4枚のドット絵 → 4枚が全部重なる所だけ残して立体にする → うすい輪切りにして、下から積んで描く。
   考え方と削り出しの手順は danielwh2/ply2d (MIT License, Copyright (c) 2026 Daniel White) の sprite-stacking をもとに、JavaScript で書き直したもの。
   ライセンス文(全文)は同じ場所の kurukuru_LICENSE_ply2d.txt。もとは https://github.com/danielwh2/ply2d */
(function (root) {
  'use strict';
  const luma = (d, i) => (d[i] + d[i + 1] + d[i + 2]) / 3;

  /* ---------- 1枚のシートから4枚を切り出す ---------- */
  // 背景を透明にする。もともと透明ならそのまま、ベタ塗りの背景なら外側からつながった同じ色だけを消す
  function removeBg(src, w, h, few = .05) {   // few = 透明がこの割合より多ければ「もともと透明の絵」とみなす(1枚だけの絵は 0)
    const d = new Uint8ClampedArray(src), n = w * h; let clear = 0;
    for (let i = 0; i < n; i++) if (d[i * 4 + 3] < 128) clear++;
    if (clear > n * few) { for (let i = 0; i < n; i++) d[i * 4 + 3] = d[i * 4 + 3] >= 128 ? 255 : 0; return d; }
    const corner = [0, w - 1, (h - 1) * w, n - 1], bg = [0, 1, 2].map(k => { const v = corner.map(c => d[c * 4 + k]).sort((a, b) => a - b); return (v[1] + v[2]) / 2; });
    const diff = i => Math.max(Math.abs(d[i * 4] - bg[0]), Math.abs(d[i * 4 + 1] - bg[1]), Math.abs(d[i * 4 + 2] - bg[2]));
    // どこまでを背景の色とみなすか: 画像のふちのざらつきから決める。きれいな絵ではせまくして、背景に近い白などを消さない
    const rim = []; for (let x = 0; x < w; x++) rim.push(diff(x), diff((h - 1) * w + x)); for (let y = 0; y < h; y++) rim.push(diff(y * w), diff(y * w + w - 1));
    const tol = Math.min(28, 12 + rim.sort((a, b) => a - b)[Math.floor(rim.length * .8)] * 1.5), near = i => diff(i) <= tol;
    const seen = new Uint8Array(n), st = [], push = i => { if (!seen[i] && near(i)) { seen[i] = 1; st.push(i); } };
    for (let x = 0; x < w; x++) { push(x); push((h - 1) * w + x); }
    for (let y = 0; y < h; y++) { push(y * w); push(y * w + w - 1); }
    while (st.length) { const i = st.pop(), x = i % w; if (x) push(i - 1); if (x < w - 1) push(i + 1); if (i >= w) push(i - w); if (i < n - w) push(i + w); }
    for (let i = 0; i < n; i++) d[i * 4 + 3] = seen[i] ? 0 : 255;
    return d;
  }
  const crop = (d, w, x0, y0, x1, y1) => { const W = x1 - x0, H = y1 - y0, o = new Uint8ClampedArray(W * H * 4); for (let y = 0; y < H; y++) o.set(d.subarray(((y0 + y) * w + x0) * 4, ((y0 + y) * w + x1) * 4), y * W * 4); return { w: W, h: H, d: o }; };
  // まわりの透明を切り落とす
  function trim(v) {
    let x0 = v.w, y0 = v.h, x1 = 0, y1 = 0;
    for (let y = 0; y < v.h; y++) for (let x = 0; x < v.w; x++) if (v.d[(y * v.w + x) * 4 + 3] > 127) { x0 = Math.min(x0, x); x1 = Math.max(x1, x + 1); y0 = Math.min(y0, y); y1 = Math.max(y1, y + 1); }
    return x1 > x0 ? crop(v.d, v.w, x0, y0, x1, y1) : null;
  }
  // 絵のかたまりを探して、読む順(上の段から・左から)に4枚返す: [上, 横, 前, 後ろ]
  function findViews(d, w, h, grow = 2) {
    const ds = Math.max(1, Math.floor(Math.min(w, h) / 240)), W = Math.ceil(w / ds), H = Math.ceil(h / ds);
    let g = new Uint8Array(W * H);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] > 127) g[Math.floor(y / ds) * W + Math.floor(x / ds)] = 1;
    for (let k = 0; k < grow; k++) { const o = g.slice(); for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (g[y * W + x]) { if (x) o[y * W + x - 1] = 1; if (x < W - 1) o[y * W + x + 1] = 1; if (y) o[(y - 1) * W + x] = 1; if (y < H - 1) o[(y + 1) * W + x] = 1; } g = o; }
    const seen = new Uint8Array(W * H); let boxes = [];
    for (let s = 0; s < W * H; s++) {
      if (!g[s] || seen[s]) continue;
      let x0 = W, y0 = H, x1 = 0, y1 = 0; const st = [s]; seen[s] = 1;
      while (st.length) {
        const i = st.pop(), x = i % W, y = (i - x) / W; x0 = Math.min(x0, x); x1 = Math.max(x1, x + 1); y0 = Math.min(y0, y); y1 = Math.max(y1, y + 1);
        const go = j => { if (g[j] && !seen[j]) { seen[j] = 1; st.push(j); } };
        if (x) go(i - 1); if (x < W - 1) go(i + 1); if (y) go(i - W); if (y < H - 1) go(i + W);
      }
      boxes.push([x0 * ds, y0 * ds, Math.min(w, x1 * ds), Math.min(h, y1 * ds)]);
    }
    const area = b => (b[2] - b[0]) * (b[3] - b[1]), big = Math.max(0, ...boxes.map(area));
    boxes = boxes.filter(b => area(b) >= big * .14);   // 文字やゴミは外す
    const rows = [];   // たての重なりが半分以上なら同じ段(背の高さがちがう絵が混ざっても、並び順を読みまちがえない)
    boxes.sort((a, b) => a[1] + a[3] - b[1] - b[3]);
    for (const b of boxes) { const r = rows.find(q => q.some(c => Math.min(b[3], c[3]) - Math.max(b[1], c[1]) >= Math.min(b[3] - b[1], c[3] - c[1]) / 2)); r ? r.push(b) : rows.push([b]); }
    return rows.flatMap(r => r.sort((a, b) => a[0] - b[0])).map(b => trim(crop(d, w, ...b)));
  }

  // シートを4枚に分ける。かたまりで4つにならないときは、すき間がせまい場合 → 同じ大きさのマス目(横1列・2×2・縦1列)の順に試す
  function splitSheet(d, w, h) {
    const v = findViews(d, w, h); if (v.length === 4) return v;
    const near = findViews(d, w, h, 1); if (near.length === 4) return near;
    const on = (x, y) => d[(y * w + x) * 4 + 3] > 127;
    for (const [c, r] of [[4, 1], [2, 2], [1, 4]]) {
      const X = Array.from({ length: c + 1 }, (_, i) => Math.round(w * i / c)), Y = Array.from({ length: r + 1 }, (_, i) => Math.round(h * i / r)); let cut = w < c || h < r;
      for (const x of X.slice(1, -1)) for (let y = 0; y < h && !cut; y++) cut = on(x - 1, y) && on(x, y);
      for (const y of Y.slice(1, -1)) for (let x = 0; x < w && !cut; x++) cut = on(x, y - 1) && on(x, y);
      if (cut) continue;
      const g = []; for (let j = 0; j < r; j++) for (let i = 0; i < c; i++) g.push(trim(crop(d, w, X[i], Y[j], X[i + 1], Y[j + 1])));
      if (g.every(Boolean)) return g;
    }
    return v;
  }

  /* ---------- 4枚をそろえる ---------- */
  // 拡大されたドット絵(1ドットが10×10など)を元の大きさに戻すための、1ドットの大きさ。きれいに拡大された絵でなければ 1
  const gcd = (a, b) => { while (b) [a, b] = [b, a % b]; return a; };
  function dotSize(v) {
    const p = new Uint32Array(v.d.buffer, v.d.byteOffset, v.w * v.h), at = i => v.d[i * 4 + 3] > 127 ? p[i] : 0; let k = gcd(v.w, v.h);
    for (let y = 0; y < v.h && k > 1; y++) for (let x = 0; x < v.w; x++) { const i = y * v.w + x; if (x % k && at(i) !== at(i - 1)) k = gcd(k, x); if (y % k && at(i) !== at(i - v.w)) k = gcd(k, y); }
    return k;
  }
  // 大きさを合わせる。小さくするときは、マスの中でいちばん多い色を選ぶ(AIの絵のにじみ・JPEGのざらつきを拾わない)
  function fit(v, w, h) {
    if (v.w === w && v.h === h) return v;
    const o = new Uint8ClampedArray(w * h * 4), vote = v.w >= w * 2 && v.h >= h * 2;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const t = (y * w + x) * 4;
      if (!vote) { const s = (Math.min(v.h - 1, Math.floor((y + .5) * v.h / h)) * v.w + Math.min(v.w - 1, Math.floor((x + .5) * v.w / w))) * 4; for (let k = 0; k < 4; k++) o[t + k] = v.d[s + k]; continue; }
      const x0 = Math.floor(x * v.w / w), x1 = Math.floor((x + 1) * v.w / w), y0 = Math.floor(y * v.h / h), y1 = Math.floor((y + 1) * v.h / h), m = new Map(); let solid = 0, best = null;
      for (let q = y0; q < y1; q++) for (let p = x0; p < x1; p++) {
        const s = (q * v.w + p) * 4; if (v.d[s + 3] < 128) continue; solid++;
        const key = (v.d[s] >> 5) << 6 | (v.d[s + 1] >> 5) << 3 | v.d[s + 2] >> 5, e = m.get(key) || [0, 0, 0, 0]; e[0]++; for (let k = 0; k < 3; k++) e[k + 1] += v.d[s + k]; m.set(key, e); if (!best || e[0] > best[0]) best = e;
      }
      if (solid * 2 >= (x1 - x0) * (y1 - y0)) { for (let k = 0; k < 3; k++) o[t + k] = best[k + 1] / best[0]; o[t + 3] = 255; }
    }
    return { w, h, d: o };
  }
  const flipX = v => { const o = new Uint8ClampedArray(v.d.length); for (let y = 0; y < v.h; y++) for (let x = 0; x < v.w; x++) o.set(v.d.subarray((y * v.w + x) * 4, (y * v.w + x) * 4 + 4), (y * v.w + v.w - 1 - x) * 4); return { w: v.w, h: v.h, d: o }; };
  // 右へ90度回す
  const turn90 = v => { const o = new Uint8ClampedArray(v.d.length), w = v.h, h = v.w; for (let y = 0; y < v.h; y++) for (let x = 0; x < v.w; x++) o.set(v.d.subarray((y * v.w + x) * 4, (y * v.w + x) * 4 + 4), (x * w + v.h - 1 - y) * 4); return { w, h, d: o }; };
  // 上からの絵が横向き(前が左)に描かれていたら、前が下になるように回す。横・前の絵のはばと比べて決める
  function fixTop(top, side, front) {
    const want = Math.log(front.w / front.h * side.h / side.w), r = Math.log(top.w / top.h);
    return Math.abs(r - want) > Math.abs(-r - want) + .4 ? turn90(turn90(turn90(top))) : null;
  }
  // いちばん外側の黒いふち線を、内側の色に置きかえる(回すと線がにじむため)。タイヤのような元から黒い所は残す
  function stripOutline(v, dark = 70, jump = 20) {
    const { w, h, d } = v, on = (x, y) => x >= 0 && y >= 0 && x < w && y < h && d[(y * w + x) * 4 + 3] > 127, line = new Uint8Array(w * h), o = new Uint8ClampedArray(d);
    const N = [[0, 1], [0, -1], [1, 0], [-1, 0], [1, 1], [-1, 1], [1, -1], [-1, -1]];
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (on(x, y) && luma(d, (y * w + x) * 4) < dark && N.some(([a, b]) => !on(x + a, y + b))) line[y * w + x] = 1;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (!line[y * w + x]) continue;
      const i = (y * w + x) * 4, me = luma(d, i); let best = -1, bd = -1, inside = false;
      for (const [a, b] of N) { if (!on(x + a, y + b) || line[(y + b) * w + x + a]) continue; const j = ((y + b) * w + x + a) * 4, df = luma(d, j) - me; if (df < jump) inside = true; if (df > bd) { bd = df; best = j; } }
      if (best >= 0 && !inside && bd >= jump) for (let k = 0; k < 3; k++) o[i + k] = d[best + k];
    }
    return { w, h, d: o };
  }

  /* ---------- 立体を削り出す ---------- */
  // 横・前・後ろの色をぬる厚み。低い角度から見ると画面の1ドットが奥行き3マスぶんになり、うすいと中の色が見えてしまう(本家は2)
  const SKIN = 4;
  const AUTO = 36, MAXD = 96;   // 大きい絵のときの高さ(ドット) / 重くならないための、1辺の上限
  // views = {top, side, front, back}。向きの決まり: 上から=前が下 / 横から=前が左
  // 返すもの: W(はば)×L(長さ)×H(高さ)の箱。c = 色(RGBA)、z=0 が地面
  function build(views, o = {}) {
    const { slices = 0, shade = .2, round = false } = o, all = [views.top, views.side, views.front, views.back];
    let dot = all.map(dotSize).reduce(gcd); if (views.side.h / dot < 8) dot = 1;   // 小さくなりすぎるとき(ただの四角など)は戻さない
    if (dot > 1) { const [top, side, front, back] = all.map(v => fit(v, v.w / dot, v.h / dot)); views = { top, side, front, back }; }
    const S = views.side, T = views.top, F = views.front;
    let H = slices || (S.h > 64 ? AUTO : S.h), L, W;
    if (H === S.h && Math.abs(T.h / S.w - 1) < .25) { L = T.h; W = T.w; H = Math.max(2, Math.round(S.h * L / S.w)); }
    else { L = H * S.w / S.h; W = H * F.w / F.h; }   // 4枚の大きさがばらばらな絵は、高さが同じはずの横と前からはばを決める
    const over = Math.max(1, L / MAXD, W / MAXD, H / MAXD); L = Math.max(4, Math.round(L / over)); W = Math.max(4, Math.round(W / over)); H = Math.max(2, Math.round(H / over));
    const top = stripOutline(fit(T, W, L)), side = stripOutline(fit(flipX(S), L, H)), front = stripOutline(fit(views.front, W, H)), back = stripOutline(fit(flipX(views.back), W, H));
    const a = (v, x, y) => v.d[(y * v.w + x) * 4 + 3] > 127, A = W * L, occ = new Uint8Array(A * H);
    for (let z = 0; z < H; z++) {
      const r = H - 1 - z, al = [], ac = [];
      for (let y = 0; y < L; y++) if (a(side, y, r)) al.push(y);
      for (let x = 0; x < W; x++) if (a(front, x, r) || a(back, x, r)) ac.push(x);
      if (!al.length || !ac.length) continue;
      const y0 = al[0], y1 = al[al.length - 1], x0 = ac[0], x1 = ac[ac.length - 1];
      const rd = round && al.length === y1 - y0 + 1 && ac.length === x1 - x0 + 1, ry = (y1 - y0) / 2 + .5, rx = (x1 - x0) / 2 + .5, cy = (y0 + y1) / 2, cx = (x0 + x1) / 2;
      for (const y of al) for (const x of ac) if (a(top, x, y) && !(rd && ((y - cy) / ry) ** 2 + ((x - cx) / rx) ** 2 >= 1)) occ[z * A + y * W + x] = 1;
    }
    // 色をぬる: 上に何も無い所=上の絵 / ふち=横・前・後ろの絵 / 中=1つ上の段の色
    const c = new Uint8ClampedArray(A * H * 4), cov = new Uint8Array(A), D = [0, 1, 2, 3].map(() => new Int16Array(A));
    // その段で、いちばん近い「絵がある所」の色を使う(絵に穴があっても黒くならない)
    const edge = (v, r, i) => { for (let q = 0; q < v.w; q++) for (const x of [i + q, i - q]) if (x >= 0 && x < v.w && a(v, x, r)) return (r * v.w + x) * 4; return -1; };
    for (let z = H - 1; z >= 0; z--) {
      const r = H - 1 - z, b = z * A, above = cov.slice(), on = i => occ[b + i];
      for (let i = 0; i < A; i++) if (on(i)) cov[i] = 1;
      for (let y = 0; y < L; y++) { let k = 0; for (let x = 0; x < W; x++) { k = on(y * W + x) ? k + 1 : 0; D[0][y * W + x] = k; } k = 0; for (let x = W - 1; x >= 0; x--) { k = on(y * W + x) ? k + 1 : 0; D[1][y * W + x] = k; } }
      for (let x = 0; x < W; x++) { let k = 0; for (let y = 0; y < L; y++) { k = on(y * W + x) ? k + 1 : 0; D[2][y * W + x] = k; } k = 0; for (let y = L - 1; y >= 0; y--) { k = on(y * W + x) ? k + 1 : 0; D[3][y * W + x] = k; } }
      const eS = Array.from({ length: L }, (_, y) => edge(side, r, y)), eF = Array.from({ length: W }, (_, x) => edge(front, r, x)), eB = Array.from({ length: W }, (_, x) => edge(back, r, x));
      for (let y = 0; y < L; y++) for (let x = 0; x < W; x++) {
        const i = y * W + x; if (!on(i)) continue;
        let face = 0; for (let k = 1; k < 4; k++) if (D[k][i] < D[face][i]) face = k;
        const depth = D[face][i]; let near = false;
        if (!above[i] && depth <= 2) for (let p = Math.max(0, y - 2); p <= Math.min(L - 1, y + 2) && !near; p++) for (let q = Math.max(0, x - 2); q <= Math.min(W - 1, x + 2); q++) if (above[p * W + q]) { near = true; break; }
        let v = top, s = i * 4;
        if (above[i] || near) {
          if (depth > SKIN && z + 1 < H && occ[b + A + i]) { v = null; s = (b + A + i) * 4; }
          else { const e = face < 2 ? [side, eS[y]] : face === 2 ? [back, eB[x]] : [front, eF[x]]; if (e[1] >= 0) { v = e[0]; s = e[1]; } }
        }
        const src = v ? v.d : c, k = (above[i] || near) && depth <= SKIN ? 1 - shade * (1 - z / Math.max(H - 1, 1)) - shade * .4 : 1, t = (b + i) * 4;
        for (let q = 0; q < 3; q++) c[t + q] = src[s + q] * k;
        c[t + 3] = 255;
      }
    }
    return volume(W, L, H, c);
  }
  // 段ごとの「絵がある範囲」を先に調べておく(描くのを速くするため)
  function volume(W, L, H, c) {
    const A = W * L, rows = [];
    for (let z = 0; z < H; z++) { let x0 = W, x1 = -1, y0 = L, y1 = -1; for (let i = 0; i < A; i++) if (c[(z * A + i) * 4 + 3]) { const x = i % W, y = (i - x) / W; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); } rows.push(x1 < 0 ? null : [x0, x1, y0, y1]); }
    return { W, L, H, c, rows };
  }

  /* ---------- 積んで描く ---------- */
  // 見下ろす角度 pitch(度): 90=真上。本家のおすすめ(たての縮み .75・1段=1ドット)が PITCH0
  const PITCH0 = Math.asin(.75) * 180 / Math.PI;
  function camera(V, pitch) {
    const p = pitch * Math.PI / 180, squash = Math.sin(p), lift = Math.cos(p) / Math.sqrt(1 - .75 ** 2), dia = Math.ceil(Math.hypot(V.W, V.L)) + 2;
    const up = Math.ceil(V.H * lift), half = Math.ceil(dia * squash / 2), pad = 3;
    return { squash, lift, w: dia + pad * 2 + 2, h: up + half * 2 + pad * 2 + 2, cx: (dia + pad * 2 + 1) / 2, base: pad + up + half };
  }
  function render(V, turn, o = {}) {
    const cam = o.cam || camera(V, o.pitch || PITCH0), { w, h, cx, base, squash, lift } = cam, out = new Uint8ClampedArray(w * h * 4), px = new Uint32Array(out.buffer), src = new Uint32Array(V.c.buffer);
    const t = turn * Math.PI / 180, ca = Math.cos(t), sa = Math.sin(t), { W, L, H } = V, A = W * L, mx = (W - 1) / 2, my = (L - 1) / 2;
    const plane = (z, oy, ox, put) => {   // 1段ぶんを回してたてに縮めて置く。画面の点から元の点を逆にたどるので、すき間があかない
      const R = V.rows[z]; if (!R) return;
      let ax = 1e9, bx = -1e9, ay = 1e9, by = -1e9;
      for (const X of [R[0] - mx - .5, R[1] - mx + .5]) for (const Y of [R[2] - my - .5, R[3] - my + .5]) { const u = X * ca - Y * sa, v = (X * sa + Y * ca) * squash; ax = Math.min(ax, u); bx = Math.max(bx, u); ay = Math.min(ay, v); by = Math.max(by, v); }
      const x0 = Math.max(0, Math.floor(cx + ox + ax)), x1 = Math.min(w - 1, Math.ceil(cx + ox + bx)), y0 = Math.max(0, Math.floor(oy + ay)), y1 = Math.min(h - 1, Math.ceil(oy + by));
      for (let y = y0; y <= y1; y++) { const v = (y - oy) / squash; for (let x = x0; x <= x1; x++) { const u = x - cx - ox, sx = Math.round(u * ca + v * sa + mx), sy = Math.round(-u * sa + v * ca + my); if (sx < 0 || sy < 0 || sx >= W || sy >= L) continue; const q = src[z * A + sy * W + sx]; if (q) put(y * w + x, q); } }
    };
    for (let z = 0; z < H; z++) {   // 1段が1ドットより厚く見える角度では、同じ段をくり返して、たての割れ目を防ぐ
      const a = Math.round(z * lift), b = Math.max(a, Math.round((z + 1) * lift) - 1);
      for (let k = a; k <= b; k++) plane(z, base - k, 0, (i, q) => { px[i] = q; });
    }
    if (o.outline !== false) {
      const ink = 0xFF241C18, body = px.slice();
      for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = y * w + x; if (!body[i] && (body[i - 1] || body[i + 1] || body[i - w] || body[i + w])) px[i] = ink; }
    }
    if (o.shadow !== false) {   // 影は地面にうつした形を、少しずらして体の下にしく
      const sh = 0x48000000; for (let z = 0; z < H; z++) plane(z, base + 2, 2, i => { if (!px[i]) px[i] = sh; });
    }
    return { w, h, d: out };
  }

  /* ---------- くるっと回る動画 → ドット絵のコマ(立体は作らない) ---------- */
  // 小さくしたコマの列(同じ大きさ・RGBA)から「1周 = 何コマか」を探す。見つからなければ loop: 0。moving = 動いている量
  function findLoop(T) {
    const n = T.length, m = T[0].d.length, last = n - Math.max(3, Math.ceil(n * .08)), D = [0];
    const df = (a, b) => { let s = 0; for (let i = 0; i < m; i += 4) s += Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]); return s / m; };
    for (let p = 1; p <= last; p++) { const step = Math.max(1, Math.floor((n - p) / 24)); let s = 0, c = 0; for (let i = 0; i + p < n; i += step) { s += df(T[i].d, T[i + p].d); c++; } D.push(s / c); }
    const mid = D.slice(1).sort((a, b) => a - b)[Math.floor((D.length - 1) / 2)] || 0, seam = df(T[0].d, T[n - 1].d); let q = 1;
    while (q < D.length && D[q] < mid * .7) q++;   // 始めのほうは「となりのコマだから似ている」だけなので飛ばす
    const low = Math.min(...D.slice(q)); let loop = 0;
    if (low < mid * .4) for (let p = q; p < D.length; p++) if (D[p] <= low * 1.3 + mid * .03) {
      while (p + 1 < D.length && D[p + 1] < D[p]) p++;
      const a = D[p - 1] - D[p], b = (p + 1 < D.length ? D[p + 1] : D[p - 1]) - D[p]; loop = p + (Math.max(a, b) > 0 ? (a - b) / (2 * Math.max(a, b)) : 0); break;
    }
    return { loop, moving: mid, seam: mid ? seam / mid : 0 };
  }
  // 手前の面が、画面の左右どちらへ動くか。右 = 1 / 左 = -1
  function spinDir(T) {
    const { w, h } = T[0], c = T[0].d; let x0 = w, x1 = 0;
    for (const t of T) for (let i = 0; i < w * h; i++) if (Math.abs(t.d[i * 4] - c[0]) + Math.abs(t.d[i * 4 + 1] - c[1]) + Math.abs(t.d[i * 4 + 2] - c[2]) > 60) { x0 = Math.min(x0, i % w); x1 = Math.max(x1, i % w); }
    const mx = (x0 + x1) / 2, r = Math.max(3, (x1 - x0) * .2), S = 5, sad = new Float64Array(S * 2 + 1);
    for (let k = 0; k + 1 < T.length; k++) for (let y = 0; y < h; y++) for (let x = Math.max(S, Math.floor(mx - r)); x <= Math.min(w - 1 - S, Math.ceil(mx + r)); x++) for (let s = -S; s <= S; s++) { const a = (y * w + x) * 4, b = a + s * 4; for (let q = 0; q < 3; q++) sad[s + S] += Math.abs(T[k].d[a + q] - T[k + 1].d[b + q]); }
    let best = 0; for (let i = 1; i < sad.length; i++) if (sad[i] < sad[best]) best = i;
    return best !== S ? Math.sign(best - S) : sad[S + 1] <= sad[S - 1] ? 1 : -1;
  }
  // 1コマの背景を消す。腕と体のあいだのような、囲まれた背景も(小さすぎなければ)消す。白目などを消さないように、囲まれた所は色の幅をせまくする
  function cutFrame(f) {
    const { w, h } = f, n = w * h, d = removeBg(f.d, w, h), bg = [0, 1, 2].map(k => { const v = [0, w - 1, n - w, n - 1].map(c => f.d[c * 4 + k]).sort((a, b) => a - b); return (v[1] + v[2]) / 2; });
    const hole = i => d[i * 4 + 3] && Math.max(Math.abs(d[i * 4] - bg[0]), Math.abs(d[i * 4 + 1] - bg[1]), Math.abs(d[i * 4 + 2] - bg[2])) <= 8, seen = new Uint8Array(n);
    for (let s = 0; s < n; s++) {
      if (seen[s] || !hole(s)) continue; const st = [s], all = []; seen[s] = 1;
      while (st.length) { const i = st.pop(), x = i % w; all.push(i); const go = j => { if (!seen[j] && hole(j)) { seen[j] = 1; st.push(j); } }; if (x) go(i - 1); if (x < w - 1) go(i + 1); if (i >= w) go(i - w); if (i < n - w) go(i + w); }
      if (all.length >= n * .0002) for (const i of all) d[i * 4 + 3] = 0;
    }
    return { w, h, d };
  }
  // 全部のコマに共通の色を選ぶ(コマごとに選ぶと、回したときに色がちらつく)。面積の小さい目や枝の色も残るように、はなれた色から先に取る
  function palette(frames, count) {
    const m = new Map(); for (const f of frames) for (let i = 0; i < f.d.length; i += 4) if (f.d[i + 3]) { const k = (f.d[i] >> 3) << 10 | (f.d[i + 1] >> 3) << 5 | f.d[i + 2] >> 3, e = m.get(k) || [0, 0, 0, 0]; e[0]++; for (let q = 0; q < 3; q++) e[q + 1] += f.d[i + q]; m.set(k, e); }
    const B = [...m.values()].map(e => ({ n: e[0], c: [e[1] / e[0], e[2] / e[0], e[3] / e[0]], d: 1e9 })), d2 = (a, b) => (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2; if (!B.length) return [];
    let P = [B.reduce((a, b) => b.n > a.n ? b : a).c];
    while (P.length < Math.min(count, B.length)) { let top = null, v = -1; for (const b of B) { b.d = Math.min(b.d, d2(b.c, P[P.length - 1])); const g = b.d * Math.sqrt(b.n); if (g > v) { v = g; top = b; } } if (v <= 0) break; P.push(top.c); }
    for (let k = 0; k < 5; k++) { const s = P.map(() => [0, 0, 0, 0]); for (const b of B) { let j = 0, v = 1e9; P.forEach((p, i) => { const q = d2(b.c, p); if (q < v) { v = q; j = i; } }); s[j][0] += b.n; for (let q = 0; q < 3; q++) s[j][q + 1] += b.c[q] * b.n; } P = P.map((p, i) => s[i][0] ? [s[i][1] / s[i][0], s[i][2] / s[i][0], s[i][3] / s[i][0]] : p); }
    return P.map(p => p.map(Math.round));
  }
  // 背景を消したコマ(全部同じ大きさ)を、高さ dots のドット絵にする
  function pixelate(frames, dots, colors = 32) {
    const W = frames[0].w, H = frames[0].h, h = Math.max(1, Math.min(dots, H)), w = Math.max(1, Math.round(W * h / H));
    const out = frames.map(f => {
      const o = new Uint8ClampedArray(w * h * 4);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const x0 = Math.floor(x * W / w), x1 = Math.max(x0 + 1, Math.floor((x + 1) * W / w)), y0 = Math.floor(y * H / h), y1 = Math.max(y0 + 1, Math.floor((y + 1) * H / h)); let n = 0, r = 0, g = 0, b = 0;
        for (let q = y0; q < y1; q++) for (let p = x0; p < x1; p++) { const i = (q * W + p) * 4; if (f.d[i + 3]) { n++; r += f.d[i]; g += f.d[i + 1]; b += f.d[i + 2]; } }
        if (n * 2 >= (x1 - x0) * (y1 - y0)) { const t = (y * w + x) * 4; o[t] = r / n; o[t + 1] = g / n; o[t + 2] = b / n; o[t + 3] = 255; }
      }
      return { w, h, d: o };
    });
    const P = palette(out, colors), memo = new Map();
    for (const f of out) for (let i = 0; i < f.d.length; i += 4) if (f.d[i + 3]) { const k = f.d[i] << 16 | f.d[i + 1] << 8 | f.d[i + 2]; let c = memo.get(k); if (!c) { let v = 1e9; for (const p of P) { const q = (p[0] - f.d[i]) ** 2 + (p[1] - f.d[i + 1]) ** 2 + (p[2] - f.d[i + 2]) ** 2; if (q < v) { v = q; c = p; } } memo.set(k, c); } f.d[i] = c[0]; f.d[i + 1] = c[1]; f.d[i + 2] = c[2]; }
    return out;
  }
  // ドット絵のコマに、ふち線と足もとの影をつける(まわりに PAD ぶんの余白を足す)
  const PAD = 5;
  function dress(f, o = {}) {
    const w = f.w + PAD * 2, h = f.h + PAD * 2, d = new Uint8ClampedArray(w * h * 4), px = new Uint32Array(d.buffer), src = new Uint32Array(f.d.buffer, f.d.byteOffset, f.w * f.h);
    for (let y = 0; y < f.h; y++) px.set(src.subarray(y * f.w, (y + 1) * f.w), (y + PAD) * w + PAD);
    if (o.outline !== false) { const body = px.slice(); for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = y * w + x; if (!body[i] && (body[i - 1] || body[i + 1] || body[i - w] || body[i + w])) px[i] = 0xFF241C18; } }
    if (o.shadow !== false) { const a = f.w * .4, b = Math.min(a * .3, PAD * 2), cx = (w - 1) / 2, cy = h - 2 - b; for (let y = Math.max(0, Math.floor(cy - b)); y < h; y++) for (let x = 0; x < w; x++) if (!px[y * w + x] && ((x - cx) / a) ** 2 + ((y - cy) / b) ** 2 <= 1) px[y * w + x] = 0x48000000; }
    return { w, h, d };
  }

  /* ---------- 保存 ---------- */
  // 1周の長さ(秒)から、GIFの枚数を決める。動画のコマは1周72枚なので、割り切れる枚数だけを使う(速さのムラを出さない)
  const gifPlan = sec => { const n = [72, 36, 24].find(k => k / sec <= 25) || 24; return { n, fps: n / sec }; };
  // 保存用の1枚。bg=[r,g,b] なら、その色をしいた正方形(まわりに少し余白)。bg=null なら背景は透明で、影は市松模様(GIFは半透明が使えないため)
  function compose(f, bg) {
    const s = bg ? Math.ceil(Math.max(f.w, f.h) * 1.1 / 2) * 2 : 0, w = s || f.w, h = s || f.h, ox = Math.floor((w - f.w) / 2), oy = Math.floor((h - f.h) / 2), d = new Uint8ClampedArray(w * h * 4);
    if (bg) for (let i = 0; i < d.length; i += 4) { d[i] = bg[0]; d[i + 1] = bg[1]; d[i + 2] = bg[2]; d[i + 3] = 255; }
    for (let y = 0; y < f.h; y++) for (let x = 0; x < f.w; x++) {
      const a = (y * f.w + x) * 4, b = ((y + oy) * w + x + ox) * 4, k = f.d[a + 3] / 255; if (!k) continue;
      if (k === 1) for (let q = 0; q < 4; q++) d[b + q] = f.d[a + q];
      else if (bg) for (let q = 0; q < 3; q++) d[b + q] = f.d[a + q] * k + bg[q] * (1 - k);
      else if ((x + y) % 2) { d[b] = 0x18; d[b + 1] = 0x1C; d[b + 2] = 0x24; d[b + 3] = 255; }
    }
    return { w, h, d };
  }

  // 立体を1段ずつの絵に分ける。下の段から順番・どれも同じ大きさ・上から見た向き(前が下)
  const slices = V => Array.from({ length: V.H }, (_, z) => ({ w: V.W, h: V.L, d: V.c.slice(z * V.W * V.L * 4, (z + 1) * V.W * V.L * 4) }));
  // 同じ大きさのコマを、左上から右へ、すき間なしで1枚に並べる。cols を書かなければ、いちばん正方形に近くなる列の数にする
  function tile(list, cols) {
    const { w, h } = list[0], n = list.length, side = c => Math.max(c * w, Math.ceil(n / c) * h);
    if (!cols) { cols = 1; for (let c = 2; c <= n; c++) if (side(c) < side(cols)) cols = c; }
    const rows = Math.ceil(n / cols), W = cols * w, d = new Uint8ClampedArray(W * rows * h * 4);
    list.forEach((f, i) => { const x = i % cols * w, y = Math.floor(i / cols) * h; for (let r = 0; r < h; r++) d.set(f.d.subarray(r * w * 4, (r + 1) * w * 4), ((y + r) * W + x) * 4); });
    return { w: W, h: rows * h, d, cols, rows };
  }

  const KK = { slices, tile, gifPlan, compose, findLoop, spinDir, cutFrame, palette, pixelate, dress, PAD, removeBg, findViews, splitSheet, dotSize, trim, fit, flipX, turn90, fixTop, build, volume, camera, render, PITCH0, crop };
  if (typeof module !== 'undefined' && module.exports) module.exports = KK; else root.KuruKuru = KK;
})(this);
