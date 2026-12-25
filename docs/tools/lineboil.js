/* ラインボイルメーカーの心臓部(2026-12-23)。画面(lineboil.html)からも、検査(tests/test_lineboil.cjs)からも使う。
   外部ライブラリなし・画像はどこにも送らない。
   しくみ: 1枚の絵から「線がある所」を見つけて、コマごとにちがう波で少しだけずらした絵を何枚か作る → くり返すと線がプルプルゆれて見える
   大きさの数字(ゆれ幅など)は「絵の長い辺が800のとき」の点の数。絵の大きさが変わっても見た目が同じになるよう中で直す */
(function (root) {
  'use strict';
  const BASE = 800;
  const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
  const smooth = (a, b, v) => { const t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

  /* ---------- 乱数と波 ---------- */
  function rng(seed) {   // mulberry32
    let a = seed >>> 0;
    return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const seedOf = (seed, cel, ch) => (Math.imul(seed + 1, 73856093) ^ Math.imul(cel + 1, 19349663) ^ Math.imul(ch + 1, 83492791)) >>> 0;
  // なめらかな波(-1〜1)。cell=波の大きさ(点)
  function noise(w, h, cell, rand) {
    cell = Math.max(2, cell);
    const gw = Math.ceil(w / cell) + 2, gh = Math.ceil(h / cell) + 2, g = new Float32Array(gw * gh);
    for (let i = 0; i < g.length; i++) g[i] = rand() * 2 - 1;
    const ix = new Int32Array(w), fx = new Float32Array(w), row = new Float32Array(gw), out = new Float32Array(w * h);
    for (let x = 0; x < w; x++) { const u = x / cell, i = Math.floor(u), f = u - i; ix[x] = i; fx[x] = f * f * (3 - 2 * f); }
    for (let y = 0, o = 0; y < h; y++) {
      const v = y / cell, j = Math.floor(v), f = v - j, fy = f * f * (3 - 2 * f), a = j * gw, b = a + gw;
      for (let i = 0; i < gw; i++) row[i] = g[a + i] + (g[b + i] - g[a + i]) * fy;
      for (let x = 0; x < w; x++, o++) { const p = row[ix[x]]; out[o] = p + (row[ix[x] + 1] - p) * fx[x]; }
    }
    return out;
  }

  /* ---------- ぼかし・ひろげる ---------- */
  function blur(src, w, h, r) {   // 四角いぼかし。端は端の色をのばす
    r = Math.max(1, Math.round(r));
    const tmp = new Float32Array(w * h), out = new Float32Array(w * h), k = 1 / (2 * r + 1);
    for (let y = 0; y < h; y++) {
      const o = y * w; let s = 0;
      for (let i = -r; i <= r; i++) s += src[o + clamp(i, 0, w - 1)];
      for (let x = 0; x < w; x++) { tmp[o + x] = s * k; s += src[o + Math.min(w - 1, x + r + 1)] - src[o + Math.max(0, x - r)]; }
    }
    const col = new Float64Array(w);
    for (let i = -r; i <= r; i++) { const o = clamp(i, 0, h - 1) * w; for (let x = 0; x < w; x++) col[x] += tmp[o + x]; }
    for (let y = 0; y < h; y++) {
      const o = y * w, a = Math.min(h - 1, y + r + 1) * w, b = Math.max(0, y - r) * w;
      for (let x = 0; x < w; x++) { out[o + x] = col[x] * k; col[x] += tmp[a + x] - tmp[b + x]; }
    }
    return out;
  }
  function dilate(src, w, h, r) {
    r = Math.max(1, Math.round(r));
    const tmp = new Float32Array(w * h), out = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0, o = y * w; x < w; x++) { let m = 0; for (let i = Math.max(0, x - r), e = Math.min(w - 1, x + r); i <= e; i++) if (src[o + i] > m) m = src[o + i]; tmp[o + x] = m; }
    for (let y = 0; y < h; y++) { const o = y * w; for (let i = Math.max(0, y - r), e = Math.min(h - 1, y + r); i <= e; i++) for (let x = 0, p = i * w; x < w; x++) if (tmp[p + x] > out[o + x]) out[o + x] = tmp[p + x]; }
    return out;
  }
  // 明るさの「一番明るい点/一番暗い点」の場所をたどる(線を消して、塗りだけの絵を作るのに使う)。
  // たて・よこ・ななめ2本の順に見て、丸に近い八角形で調べる(四角で調べると、太い線のふちがカクカクする)
  function extreme(val, idx, w, h, r, sign) {
    const pass = (from, len, sx, sy) => {
      const to = new Int32Array(w * h), st = sy * w + sx;
      for (let y = 0, o = 0; y < h; y++) for (let x = 0; x < w; x++, o++) {
        let best = from[o], bv = val[best] * sign;
        for (let i = -len; i <= len; i++) {
          const X = x + i * sx, Y = y + i * sy; if (X < 0 || Y < 0 || X >= w || Y >= h) continue;
          const c = from[o + i * st], v = val[c] * sign; if (v > bv) { bv = v; best = c; }
        }
        to[o] = best;
      }
      return to;
    };
    const a = Math.max(1, Math.round(r * 0.414)), b = Math.max(1, Math.round((r - a) / 2));
    return pass(pass(pass(pass(idx, a, 1, 0), a, 0, 1), b, 1, 1), b, 1, -1);
  }

  /* ---------- 絵の下ごしらえ(絵を入れたとき1回だけ) ---------- */
  function prepare(rgba, w, h) {
    const n = w * h, s = Math.max(w, h) / BASE, px = new Uint8ClampedArray(n * 4), lum = new Float32Array(n);
    let alpha = false;
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const a = rgba[p + 3];
      if (a < 255) alpha = true;
      const k = a / 255; px[p] = rgba[p] * k; px[p + 1] = rgba[p + 1] * k; px[p + 2] = rgba[p + 2] * k; px[p + 3] = a;
      lum[i] = (0.299 * px[p] + 0.587 * px[p + 1] + 0.114 * px[p + 2]) / 255 + (1 - k);   // 透明な所は「白い紙」とみなす
    }
    // 色の変わり目(=線・輪郭)の強さ → 少しひろげてぼかす
    const e = new Float32Array(n);
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
      const l = (x ? i - 1 : i) * 4, r = (x < w - 1 ? i + 1 : i) * 4, u = (y ? i - w : i) * 4, d = (y < h - 1 ? i + w : i) * 4;
      let m = 0;
      for (let c = 0; c < 4; c++) { const g = Math.abs(px[r + c] - px[l + c]) + Math.abs(px[d + c] - px[u + c]); if (g > m) m = g; }
      e[i] = smooth(0.10, 0.34, m / 255);
    }
    const edge = blur(blur(dilate(e, w, h, 3 * s + 1), w, h, 3 * s), w, h, 3 * s);
    for (let i = 0; i < n; i++) edge[i] = Math.min(1, edge[i] * 1.5);
    // 明るさの坂の向き(線を太く・細くするのに使う)
    const lb = blur(lum, w, h, Math.max(1, s)), gx = new Float32Array(n), gy = new Float32Array(n);
    for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
      const a = lb[x < w - 1 ? i + 1 : i] - lb[x ? i - 1 : i], b = lb[y < h - 1 ? i + w : i] - lb[y ? i - w : i], m = Math.hypot(a, b) + 0.04;
      gx[i] = a / m; gy[i] = b / m;
    }
    return { w, h, s, n, px, lum, edge, gx, gy, alpha, _split: null, _sketch: null };
  }

  // 「線」と「塗り」に分ける。塗り=細い線を、まわりの明るい色で埋めた絵
  function split(P) {
    if (P._split) return P._split;
    const { w, h, n, px, lum, s } = P, r = Math.max(3, Math.round(7.5 * s)), id = new Int32Array(n);
    for (let i = 0; i < n; i++) id[i] = i;
    const at = extreme(lum, extreme(lum, id, w, h, r, 1), w, h, r, -1);
    const fill = new Uint8ClampedArray(n * 4), line = new Uint8ClampedArray(n * 4), cov = new Float32Array(n);
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const q = at[i] * 4, lf = lum[at[i]], c = clamp((lf - lum[i]) / Math.max(0.12, lf) * 1.25 - 0.03, 0, 1);
      cov[i] = c;
      for (let k = 0; k < 4; k++) { fill[p + k] = px[q + k]; line[p + k] = px[p + k] - px[q + k] * (1 - c); }
    }
    return (P._split = { fill, line, cov });
  }
  // 線画にするための「線らしさ」(0〜1)。写真でも拾えるように、まわりとの明るさの差も見る
  function sketch(P) {
    if (P._sketch) return P._sketch;
    const { w, h, n, lum, s } = P, cov = split(P).cov, a = blur(lum, w, h, Math.max(1, 0.8 * s)), b = blur(blur(lum, w, h, 4 * s), w, h, 4 * s), out = new Float32Array(n);
    for (let i = 0; i < n; i++) out[i] = clamp(Math.max(cov[i], (b[i] - a[i]) / (b[i] + 0.12) * 2.2, 1 - smooth(0.22, 0.34, (a[i] + b[i]) / 2)), 0, 1);   // 最後の1つ=ひとみなどの黒いベタ塗りは、中まで塗る
    return (P._sketch = out);
  }

  /* ---------- 1コマ描く ---------- */
  // 設定(o): mode=outline(線だけ)/whole(ぜんぶ)/shift(色ズレ)/sketch(えんぴつ) ・ amp=ゆれの大きさ ・ cell=波の大きさ ・ rough=ざらつき ・ breath=線の太さのゆらぎ
  //   jitter=画面のガタつき ・ focus=線への集中(0〜1) ・ shift=色ズレの幅 ・ ink=[r,g,b] ・ pick=線の拾い具合 ・ tint=元の色を残す量(0〜1)
  //   bg=null(透明のまま)か[r,g,b] ・ seed=ゆれの番号
  function render(P, o, cel, mask) {
    const { w, h, n, s, px, edge, gx, gy } = P, out = new Uint8ClampedArray(n * 4);
    const N = (cell, ch) => noise(w, h, cell * s, rng(seedOf(o.seed, cel, ch)));
    const nx = N(o.cell, 1), ny = N(o.cell, 2), rx = o.rough ? N(5, 3) : null, ry = o.rough ? N(5, 4) : null, bt = o.breath ? N(22, 5) : null;
    const A = o.amp * 1.35 * s, R = o.rough * s, B = o.breath * 1.5 * s, F = o.mode === 'outline' ? clamp(o.focus, 0, 1) : 0;
    const j = rng(seedOf(o.seed, cel, 9)), J = o.jitter * s, tx = (j() * 2 - 1) * J, ty = (j() * 2 - 1) * J, rot = (j() * 2 - 1) * J / Math.max(w, h) * 0.8;
    const W1 = w - 1, H1 = h - 1, cx = w / 2, cy = h / 2;
    let X = 0, Y = 0;   // 今の点が、元の絵のどこから色をもらうか
    const place = (i, x, y) => {
      const keep = mask ? 1 - mask[i] : 1, wt = keep * (1 - F * (1 - edge[i]));
      let dx = nx[i] * A, dy = ny[i] * A;
      if (rx) { dx += rx[i] * R; dy += ry[i] * R; }
      if (bt) { const t = bt[i] * B; dx -= gx[i] * t; dy -= gy[i] * t; }
      X = x + dx * wt + (tx - (y - cy) * rot) * keep; Y = y + dy * wt + (ty + (x - cx) * rot) * keep;
      X = X < 0 ? 0 : X > W1 ? W1 : X; Y = Y < 0 ? 0 : Y > H1 ? H1 : Y;   // 端はのばす(ふちに白い点を出さない)
    };
    const buf = new Float32Array(4);
    const pick4 = (src) => {
      const x0 = X | 0, y0 = Y | 0, fx = X - x0, fy = Y - y0, a = (y0 * w + x0) * 4, b = x0 < W1 ? a + 4 : a, c = y0 < H1 ? a + w * 4 : a, d = c + (b - a);
      const wa = (1 - fx) * (1 - fy), wb = fx * (1 - fy), wc = (1 - fx) * fy, wd = fx * fy;
      for (let k = 0; k < 4; k++) buf[k] = src[a + k] * wa + src[b + k] * wb + src[c + k] * wc + src[d + k] * wd;
    };
    const pick1 = (src) => {
      const x0 = X | 0, y0 = Y | 0, fx = X - x0, fy = Y - y0, a = y0 * w + x0, b = x0 < W1 ? a + 1 : a, c = y0 < H1 ? a + w : a;
      return (src[a] * (1 - fx) + src[b] * fx) * (1 - fy) + (src[c] * (1 - fx) + src[c + (b - a)] * fx) * fy;
    };
    const bg = o.bg, put = (p, r, g, b, a) => {   // r,g,b は「色×不透明さ」
      if (bg) { const k = 1 - a / 255; out[p] = r + bg[0] * k; out[p + 1] = g + bg[1] * k; out[p + 2] = b + bg[2] * k; out[p + 3] = 255; }
      else if (a >= 254.5) { out[p] = r; out[p + 1] = g; out[p + 2] = b; out[p + 3] = 255; }
      else if (a > 0.5) { const k = 255 / a; out[p] = r * k; out[p + 1] = g * k; out[p + 2] = b * k; out[p + 3] = a; }
    };

    if (o.mode === 'shift' || o.mode === 'sketch') {
      const S = split(P), D = (o.mode === 'shift' ? o.shift : 0) * s, fx = N(o.cell * 1.6, 6), fy = N(o.cell * 1.6, 7), q = rng(seedOf(o.seed, cel, 8));
      const ox = D * (0.8 + (q() - 0.5) * 0.7), oy = D * (0.55 + (q() - 0.5) * 0.7), FA = A * 0.7;
      const K = o.mode === 'sketch' ? sketch(P) : null, ink = o.ink || [40, 36, 34], lo = o.pick * 0.55, hi = o.pick * 1.5 + 0.04, pr = K ? N(34, 10) : null;
      for (let y = 0, i = 0, p = 0; y < h; y++) for (let x = 0; x < w; x++, i++, p += 4) {
        const keep = mask ? 1 - mask[i] : 1;
        place(i, x, y);
        if (K) {
          const L = smooth(lo, hi, pick1(K)) * (0.86 + 0.14 * pr[i]);
          let r = 0, g = 0, b = 0, a = 0;
          if (o.tint) { X = clamp(x - fx[i] * FA * keep, 0, W1); Y = clamp(y - fy[i] * FA * keep, 0, H1); pick4(S.fill); r = buf[0] * o.tint; g = buf[1] * o.tint; b = buf[2] * o.tint; a = buf[3] * o.tint; }
          const k = 1 - L; put(p, ink[0] * L + r * k, ink[1] * L + g * k, ink[2] * L + b * k, 255 * L + a * k);
        } else {
          pick4(S.line); const r = buf[0], g = buf[1], b = buf[2], a = buf[3], k = 1 - pick1(S.cov);
          X = clamp(x - (fx[i] * FA + ox) * keep, 0, W1); Y = clamp(y - (fy[i] * FA + oy) * keep, 0, H1); pick4(S.fill);
          put(p, r + buf[0] * k, g + buf[1] * k, b + buf[2] * k, Math.min(255, a + buf[3] * k));
        }
      }
      return out;
    }
    for (let y = 0, i = 0, p = 0; y < h; y++) for (let x = 0; x < w; x++, i++, p += 4) {
      place(i, x, y); pick4(px); put(p, buf[0], buf[1], buf[2], buf[3]);
    }
    return out;
  }

  /* ---------- GIF ---------- */
  // 全コマ共通の色の表(最大 max 色)を作る。中央値で箱を割る → 近い色へ寄せ直す
  function palette(frames, max) {
    const cnt = new Float64Array(32768), sr = new Float64Array(32768), sg = new Float64Array(32768), sb = new Float64Array(32768);
    for (const f of frames) for (let p = 0; p < f.length; p += 4) { if (f[p + 3] < 128) continue; const k = (f[p] >> 3) << 10 | (f[p + 1] >> 3) << 5 | f[p + 2] >> 3; cnt[k]++; sr[k] += f[p]; sg[k] += f[p + 1]; sb[k] += f[p + 2]; }
    const bins = [];
    for (let k = 0; k < 32768; k++) if (cnt[k]) bins.push([sr[k] / cnt[k], sg[k] / cnt[k], sb[k] / cnt[k], Math.pow(cnt[k], 0.7)]);   // 0.7乗=面積の小さい色(目のハイライトなど)も残す
    if (!bins.length) return [[0, 0, 0]];
    const box = (b) => {
      let wsum = 0; const m = [0, 0, 0], v = [0, 0, 0];
      for (const c of b) { wsum += c[3]; for (let k = 0; k < 3; k++) m[k] += c[k] * c[3]; }
      for (let k = 0; k < 3; k++) m[k] /= wsum;
      for (const c of b) for (let k = 0; k < 3; k++) v[k] += (c[k] - m[k]) ** 2 * c[3];
      const ax = v[0] > v[1] ? (v[0] > v[2] ? 0 : 2) : (v[1] > v[2] ? 1 : 2);
      return { b, m, ax, score: b.length > 1 ? v[ax] : -1 };
    };
    const boxes = [box(bins)];
    while (boxes.length < max) {
      let bi = 0; for (let i = 1; i < boxes.length; i++) if (boxes[i].score > boxes[bi].score) bi = i;
      const t = boxes[bi]; if (t.score <= 0) break;
      const lo = [], hi = []; for (const c of t.b) (c[t.ax] <= t.m[t.ax] ? lo : hi).push(c);
      if (!lo.length || !hi.length) { t.score = -1; continue; }
      boxes[bi] = box(lo); boxes.push(box(hi));
    }
    let pal = boxes.map(b => b.m);
    for (let it = 0; it < 3; it++) {
      const acc = pal.map(() => [0, 0, 0, 0]);
      for (const c of bins) { const a = acc[nearest(pal, c[0], c[1], c[2])]; a[0] += c[0] * c[3]; a[1] += c[1] * c[3]; a[2] += c[2] * c[3]; a[3] += c[3]; }
      pal = pal.map((p, i) => acc[i][3] ? [acc[i][0] / acc[i][3], acc[i][1] / acc[i][3], acc[i][2] / acc[i][3]] : p);
    }
    return pal.map(p => p.map(Math.round));
  }
  function nearest(pal, r, g, b) {
    let best = 0, bd = 1e9;
    for (let i = 0; i < pal.length; i++) { const p = pal[i], x = p[0] - r, y = p[1] - g, z = p[2] - b, d = x * x * 0.9 + y * y * 1.6 + z * z * 0.6; if (d < bd) { bd = d; best = i; } }
    return best;
  }
  function Bytes() { let a = new Uint8Array(1 << 16), n = 0; const need = k => { if (n + k > a.length) { const b = new Uint8Array(Math.max(a.length * 2, n + k)); b.set(a); a = b; } };
    return { u8(v) { need(1); a[n++] = v; }, le16(v) { this.u8(v & 255); this.u8(v >> 8 & 255); }, str(t) { for (let i = 0; i < t.length; i++) this.u8(t.charCodeAt(i)); }, put(b) { need(b.length); a.set(b, n); n += b.length; }, done() { return a.slice(0, n); } }; }
  function lzw(idx, bits, B) {
    const CLR = 1 << bits, END = CLR + 1, block = new Uint8Array(255); let bn = 0, cur = 0, nb = 0, size = bits + 1, next = END + 1, map = new Map();
    const emit = c => { cur |= c << nb; nb += size; while (nb >= 8) { block[bn++] = cur & 255; if (bn === 255) { B.u8(255); B.put(block); bn = 0; } cur >>>= 8; nb -= 8; } };
    B.u8(bits); emit(CLR); let pre = idx[0];
    for (let i = 1; i < idx.length; i++) {
      const c = idx[i], key = pre << 8 | c, hit = map.get(key);
      if (hit !== undefined) { pre = hit; continue; }
      emit(pre);
      if (next < 4096) { map.set(key, next); if (next === 1 << size) size++; next++; } else { emit(CLR); map = new Map(); size = bits + 1; next = END + 1; }
      pre = c;
    }
    emit(pre); emit(END); if (nb > 0) { block[bn++] = cur & 255; }
    if (bn) { B.u8(bn); B.put(block.subarray(0, bn)); } B.u8(0);
  }
  // コマの時間(1/100秒)。8fps=12.5 のような半端は、12・13・… と散らして全体の長さを合わせる
  const delays = (n, fps) => Array.from({ length: n }, (_, i) => Math.max(2, Math.round((i + 1) * 100 / fps) - Math.round(i * 100 / fps)));
  // scale = 書くときに何倍に広げるか(ドット絵用。小さいコマのまま渡せる)
  function gif(frames, w, h, fps, scale = 1) {
    const grow = id => { if (scale === 1) return id; const W = w * scale, o = new Uint8Array(W * h * scale); for (let y = 0; y < h; y++) { const at = y * scale * W; for (let x = 0; x < w; x++) o.fill(id[y * w + x], at + x * scale, at + (x + 1) * scale); for (let k = 1; k < scale; k++) o.copyWithin(at + k * W, at, at + W); } return o; };
    const n = w * h; let trans = false;
    for (const f of frames) { for (let p = 3; p < f.length; p += 4) if (f[p] < 128) { trans = true; break; } if (trans) break; }
    const pal = palette(frames, 255), T = pal.length;   // 最後の1つは「透明」用。不透明の絵でも「前のコマと同じ点」を省くのに使う(軽くなる)
    let bits = 2; while ((1 << bits) < T + 1) bits++;
    const lut = new Int16Array(262144).fill(-1), B = Bytes(), dl = delays(frames.length, fps);
    B.str('GIF89a'); B.le16(w * scale); B.le16(h * scale); B.u8(0xF0 | (bits - 1)); B.u8(0); B.u8(0);
    for (let i = 0; i < 1 << bits; i++) { const c = pal[i] || [0, 0, 0]; B.u8(c[0]); B.u8(c[1]); B.u8(c[2]); }
    B.u8(0x21); B.u8(0xFF); B.u8(11); B.str('NETSCAPE2.0'); B.u8(3); B.u8(1); B.le16(0); B.u8(0);
    let prev = null;
    frames.forEach((f, fi) => {
      const id = new Uint8Array(n);
      for (let i = 0, p = 0; i < n; i++, p += 4) {
        if (f[p + 3] < 128) { id[i] = T; continue; }
        const k = (f[p] >> 2) << 12 | (f[p + 1] >> 2) << 6 | f[p + 2] >> 2;
        let c = lut[k]; if (c < 0) c = lut[k] = nearest(pal, (f[p] & 252) + 2, (f[p + 1] & 252) + 2, (f[p + 2] & 252) + 2);
        id[i] = c;
      }
      let send = id;
      if (!trans && prev) { send = new Uint8Array(n); for (let i = 0; i < n; i++) send[i] = id[i] === prev[i] ? T : id[i]; }
      prev = id;
      B.u8(0x21); B.u8(0xF9); B.u8(4); B.u8((trans ? 2 : 1) << 2 | 1); B.le16(dl[fi]); B.u8(T); B.u8(0);
      B.u8(0x2C); B.le16(0); B.le16(0); B.le16(w * scale); B.le16(h * scale); B.u8(0);
      lzw(grow(send), bits, B);
    });
    B.u8(0x3B);
    return B.done();
  }

  /* ---------- PNG のなかま ---------- */
  const CRC = (() => { const t = new Uint32Array(256); for (let i = 0; i < 256; i++) { let c = i; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[i] = c >>> 0; } return t; })();
  const crc32 = (...parts) => { let c = 0xFFFFFFFF; for (const b of parts) for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  const be32 = v => new Uint8Array([v >>> 24, v >>> 16 & 255, v >>> 8 & 255, v & 255]);
  const ascii = t => Uint8Array.from(t, c => c.charCodeAt(0));
  const join = (parts) => { let n = 0; for (const p of parts) n += p.length; const o = new Uint8Array(n); n = 0; for (const p of parts) { o.set(p, n); n += p.length; } return o; };
  const chunk = (type, data) => { const t = ascii(type); return join([be32(data.length), t, data, be32(crc32(t, data))]); };
  function pngChunks(u8) {
    const out = [], v = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    for (let p = 8; p < u8.length;) { const len = v.getUint32(p); out.push({ type: String.fromCharCode(...u8.subarray(p + 4, p + 8)), data: u8.subarray(p + 8, p + 8 + len) }); p += 12 + len; }
    return out;
  }
  // ブラウザが作ったPNGを何枚かつないで、動くPNG(APNG)にする
  function apng(pngs, w, h, fps) {
    const all = pngs.map(pngChunks), head = all[0].find(c => c.type === 'IHDR').data, out = [new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', head)];
    out.push(chunk('acTL', join([be32(pngs.length), be32(0)])));
    let seq = 0;
    all.forEach((cs, i) => {
      if (String(cs.find(c => c.type === 'IHDR').data) !== String(head)) throw new Error('コマごとにPNGの形式がちがいます');
      out.push(chunk('fcTL', join([be32(seq++), be32(w), be32(h), be32(0), be32(0), new Uint8Array([0, 1, fps >> 8, fps & 255, 0, 0])])));   // 1コマ=1/fps秒・前の絵は残さず入れ替える
      for (const c of cs) if (c.type === 'IDAT') out.push(i ? chunk('fdAT', join([be32(seq++), c.data])) : chunk('IDAT', c.data));
    });
    out.push(chunk('IEND', new Uint8Array(0)));
    return join(out);
  }
  function zip(files) {   // 圧縮なしのZIP(中身のPNGはもう縮んでいるため)。files: [{name, data}] 名前は半角だけ
    const le = (v, n) => Uint8Array.from({ length: n }, (_, i) => v / 2 ** (8 * i) & 255), body = [], dir = []; let pos = 0;
    for (const f of files) {
      const nm = ascii(f.name), meta = join([le(20, 2), le(0, 2), le(0, 2), le(0, 2), le(0x5C21, 2), le(crc32(f.data), 4), le(f.data.length, 4), le(f.data.length, 4), le(nm.length, 2), le(0, 2)]);
      body.push(le(0x04034B50, 4), meta, nm, f.data);
      dir.push(join([le(0x02014B50, 4), le(20, 2), meta, le(0, 2), le(0, 2), le(0, 2), le(0, 4), le(pos, 4), nm]));
      pos += 30 + nm.length + f.data.length;
    }
    const d = join(dir);
    return join([...body, d, le(0x06054B50, 4), le(0, 4), le(files.length, 2), le(files.length, 2), le(d.length, 4), le(pos, 4), le(0, 2)]);
  }

  /* ---------- MP4 ---------- */
  // ブラウザの動画づくりの部品(WebCodecs)から出てきたH.264のコマを、MP4の箱に入れる
  // samples: [{data, key}] ・ avcC: デコード用の情報 ・ fps: 1秒のコマ数(どのコマも同じ長さ)
  function mp4(samples, avcC, w, h, fps, color) {
    const u16 = v => new Uint8Array([v >> 8 & 255, v & 255]), z = n => new Uint8Array(n), TS = fps * 512, DUR = samples.length * 512;
    const box = (t, ...p) => { const d = join(p); return join([be32(d.length + 8), ascii(t), d]); }, full = (t, f, ...p) => box(t, be32(f), ...p);
    const mat = join([be32(0x10000), z(12), be32(0x10000), z(12), be32(0x40000000)]);
    const colr = box('colr', ascii('nclx'), u16(color[0]), u16(color[1]), u16(color[2]), new Uint8Array([color[3] ? 128 : 0]));
    const avc1 = box('avc1', z(6), u16(1), z(16), u16(w), u16(h), be32(0x480000), be32(0x480000), z(4), u16(1), z(32), u16(24), u16(0xFFFF), box('avcC', avcC), colr);
    const keys = samples.map((s, i) => s.key ? i + 1 : 0).filter(Boolean);
    const moov = off => box('moov',
      full('mvhd', 0, z(8), be32(TS), be32(DUR), be32(0x10000), u16(0x100), z(10), mat, z(24), be32(2)),
      box('trak', full('tkhd', 3, z(8), be32(1), z(4), be32(DUR), z(8), z(8), mat, u16(w), z(2), u16(h), z(2)),
        box('mdia', full('mdhd', 0, z(8), be32(TS), be32(DUR), u16(0x55C4), z(2)), full('hdlr', 0, z(4), ascii('vide'), z(12), ascii('VideoHandler\0')),
          box('minf', full('vmhd', 1, z(8)), box('dinf', full('dref', 0, be32(1), full('url ', 1))),
            box('stbl', full('stsd', 0, be32(1), avc1), full('stts', 0, be32(1), be32(samples.length), be32(512)), full('stss', 0, be32(keys.length), ...keys.map(be32)),
              full('stsc', 0, be32(1), be32(1), be32(samples.length), be32(1)), full('stsz', 0, be32(0), be32(samples.length), ...samples.map(s => be32(s.data.length))), full('stco', 0, be32(1), be32(off)))))));
    const ftyp = box('ftyp', ascii('isom'), be32(512), ascii('isomiso2avc1mp41')), off = ftyp.length + moov(0).length + 8, data = join(samples.map(s => s.data));
    return join([ftyp, moov(off), be32(data.length + 8), ascii('mdat'), data]);
  }
  // 動画のコマ数の決め方: ゆれのコマ割りをくずさない(8fpsのゆれ→24fpsの動画=1コマを3回ずつ)、つなぎ目もきれいになる長さにする
  function videoPlan(cels, fps, sec) {
    let rep = 1; while (fps * rep < 24) rep++;
    const loops = Math.max(1, Math.round(sec * fps / cels));
    return { rep, fps: fps * rep, frames: loops * cels * rep, at: i => Math.floor(i / rep) % cels };
  }

  const LB = { prepare, render, split, sketch, gif, apng, zip, mp4, videoPlan, delays, blur };
  if (typeof module !== 'undefined' && module.exports) module.exports = LB; else root.LineBoil = LB;
})(this);
