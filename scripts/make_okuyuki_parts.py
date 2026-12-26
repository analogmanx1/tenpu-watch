"""ネームレスの絵(site/sheets/nameless.png)を、奥行きの表で使う部品に分ける。Pillow だけで動く(無料)。
使い方: python scripts/make_okuyuki_parts.py site/sheets/nameless.png docs/oyakudachi/img [確認用に全部並べた絵.png]
出てきた数字(部品の 左,上,幅,高さ)が変わったら、site/sheets/okuyuki.html の P も書きかえる。
切る線は下の数字(元の絵のピクセル)。隠れている所(おでこ・首・後ろ髪)は、近い色で塗り足している。"""
import json, sys
from pathlib import Path
from PIL import Image, ImageChops as C, ImageDraw, ImageFilter as F

SRC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
im = Image.open(SRC).convert("RGBA"); W, H = im.size
A = im.getchannel("A"); RGB = im.convert("RGB"); LUM = RGB.convert("L")
SKIN, LINE, HAIR, HAIRD, NECK = (253, 216, 174), (82, 46, 36), (158, 108, 80), (112, 74, 62), (224, 160, 138)

def poly(*ps, blur=.8):
    """なめらかな多角形のマスク(3倍で描いて縮める)"""
    m = Image.new("L", (W * 3, H * 3)); d = ImageDraw.Draw(m)
    for p in ps: d.polygon([(x * 3, y * 3) for x, y in p], fill=255)
    m = m.resize((W, H), Image.LANCZOS)
    return m.filter(F.GaussianBlur(blur)) if blur else m
def smooth(ps, n=8):
    """点をなめらかな曲線でつなぐ(カクカク防止)"""
    o = []; L = len(ps)
    for i in range(L):
        p0, p1, p2, p3 = ps[i - 1], ps[i], ps[(i + 1) % L], ps[(i + 2) % L]
        for k in range(n):
            t = k / n
            o.append(tuple(.5 * (2 * p1[j] + (p2[j] - p0[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in (0, 1)))
    return o
def stroke(pts, w, blur=.8):
    m = Image.new("L", (W * 3, H * 3)); d = ImageDraw.Draw(m)
    d.line([(x * 3, y * 3) for x, y in pts], fill=255, width=int(w * 3), joint="curve")
    for x, y in (pts[0], pts[-1]): d.ellipse([(x - w / 2) * 3, (y - w / 2) * 3, (x + w / 2) * 3, (y + w / 2) * 3], fill=255)
    return m.resize((W, H), Image.LANCZOS).filter(F.GaussianBlur(blur))
def grow(m, n): return m.filter(F.MaxFilter(n * 2 + 1))
def shrink(m, n): return m.filter(F.MinFilter(n * 2 + 1))
def NOT(m): return C.invert(m)
def flat(c): return Image.new("RGB", (W, H), c)
def layer(rgb, a): r = rgb.convert("RGBA"); r.putalpha(a); return r
def over(*ls):
    b = Image.new("RGBA", (W, H))
    for l in ls: b.alpha_composite(l)
    return b

# ---- 帽子(下のふちの線まで帽子に入れる)
cap = poly([(90, -5), (600, -5), (600, 172), (557, 176), (540, 173), (500, 160), (430, 145), (370, 141.5), (300, 149), (245, 166),
            (205, 187), (186, 202), (172, 214), (160, 217), (150, 206), (139, 181), (90, 178)])
CAP = layer(RGB, C.multiply(A, cap))

# ---- 前髪(頭の横の髪もここ)
HP = [(164, 216), (145, 238), (128, 264), (115, 295), (107, 325), (104, 355), (105, 385), (110, 410), (117, 435), (124, 453), (129, 453),
      (138, 445), (150, 437), (165, 433), (182, 434), (192, 444), (197, 465), (201, 481), (206, 479), (204, 455), (202, 430), (204, 415),
      (228, 399), (245, 381), (262, 362), (280, 336), (292, 318), (300, 300), (308, 281), (318, 262), (327, 244),
      (333, 270), (337, 300), (342, 330), (347, 360), (350, 385), (356, 394), (362, 396), (372, 393), (385, 385), (393, 377), (394, 389), (399, 394),
      (408, 393), (422, 386), (436, 372), (448, 352), (455, 335), (459, 315), (463, 290), (467, 262),
      (475, 275), (487, 292), (500, 312), (512, 332), (525, 355), (537, 375), (546, 395), (549, 408), (555, 418), (561, 411), (559, 430), (562, 446),
      (575, 440), (590, 437), (605, 441), (613, 446), (640, 446), (670, 440), (670, 160), (590, 160), (557, 172), (500, 150), (370, 130), (245, 156), (172, 205)]
hp = poly(HP)
band = C.subtract(grow(hp, 4), shrink(hp, 4))                       # 切る線の近くだけ、線の色(暗い)か肌(明るい)かで決め直す
dark = LUM.point(lambda v: max(0, min(255, int((178 - v) * 255 / 34))))
nohit = poly([(284, 294), (335, 294), (335, 326), (284, 326)], [(454, 296), (508, 296), (520, 335), (454, 335)], [(120, 428), (194, 428), (194, 460), (120, 460)], [(556, 432), (625, 432), (625, 455), (556, 455)], [(94, 200), (150, 200), (122, 300), (122, 470), (94, 470)], [(218, 402), (240, 384), (246, 396), (226, 412)], [(194, 440), (212, 440), (212, 490), (194, 490)], blur=0)
snapped = Image.composite(dark, hp, C.multiply(band, NOT(nohit)).point(lambda v: 255 if v > 8 else 0))
hairm = C.lighter(shrink(hp, 4), snapped)
hrgb = RGB.copy()                                                   # 髪にかかった左のまゆを消す(すぐ上の髪を写す)
patch = Image.new("RGB", (W, H)); patch.paste(RGB, (0, 38))
hrgb.paste(patch, (0, 0), C.multiply(poly([(244, 336), (252, 316), (282, 298), (300, 294), (291, 312), (277, 322), (262, 332), (248, 342)], blur=2.5), hp))
under = poly([(172, 215), (205, 188), (245, 167), (300, 150), (370, 142), (430, 146), (500, 161), (557, 177), (540, 140), (430, 105), (370, 100), (300, 108), (225, 135), (180, 175)])
HAIRL = over(layer(flat(HAIR), under), layer(hrgb, C.multiply(C.multiply(A, hairm), NOT(shrink(cap, 1)))))

# ---- 顔(耳も)。おでこは塗り足し、目・まゆ・口は消して別の部品へ
FP = [(138, 445), (127, 457), (119, 475), (117, 495), (119, 515), (127, 533), (139, 548), (155, 560), (175, 569), (200, 572), (213, 571), (222, 579), (236, 590),
      (260, 604), (290, 615), (320, 621), (350, 624.5), (380, 625.5), (410, 624.5), (440, 620), (470, 613), (500, 605), (525, 593), (545, 577), (557, 561),
      (575, 558), (592, 550), (607, 535), (617, 515), (622, 490), (621, 470), (614, 452), (605, 441), (590, 435), (570, 437), (560, 400), (540, 300), (480, 215), (370, 190), (260, 215), (205, 300), (192, 400), (190, 440), (165, 432), (150, 436)]
fp = poly(FP)
fore = poly(smooth([(200, 500), (192, 400), (208, 300), (268, 222), (370, 194), (474, 218), (538, 300), (556, 400), (552, 470), (370, 520)]))
hide = C.multiply(grow(C.lighter(hairm, cap), 5), NOT(poly([(120, 436), (194, 434), (190, 470), (120, 470)], [(557, 434), (625, 434), (625, 470), (557, 470)], blur=0)))
hide = C.lighter(hide, poly([(186, 400), (212, 400), (212, 488), (198, 490)], blur=1))   # もみあげの線
eL, eR = [(267, 398), (329, 496)], [(443, 398), (503, 495)]
def ell(box, g=0):
    m = Image.new("L", (W * 3, H * 3)); (x0, y0), (x1, y1) = box
    ImageDraw.Draw(m).ellipse([(x0 - g) * 3, (y0 - g) * 3, (x1 + g) * 3, (y1 + g) * 3], fill=255); return m.resize((W, H), Image.LANCZOS)
eyes = C.lighter(ell(eL), ell(eR))
feat = C.lighter(poly([(222, 458), (222, 400), (262, 358), (300, 356), (336, 372), (336, 392), (300, 390), (262, 408), (246, 458)],
                      [(445, 392), (445, 372), (480, 356), (512, 360), (548, 400), (552, 458), (526, 458), (510, 402), (480, 388)],
                      [(336, 530), (434, 530), (434, 574), (336, 574)], [(296, 298), (334, 298), (334, 320), (290, 322)], [(460, 298), (504, 300), (512, 326), (460, 318)], blur=1), C.lighter(ell(eL, 7), ell(eR, 7)))
wipe = C.lighter(hide, feat).filter(F.GaussianBlur(2))
frgb = RGB.copy(); frgb.paste(flat(SKIN), (0, 0), wipe)
FACE = over(layer(flat(SKIN), fore), 
            layer(frgb, C.multiply(C.multiply(A, fp), NOT(C.multiply(hide, NOT(fore))))))

# ---- 目・まゆ・口(肌の色を抜いて、線だけにする)
lines = poly([(224, 456), (226, 425), (236, 400), (254, 376), (276, 362), (304, 361), (332, 374), (330, 390), (300, 388), (262, 404), (246, 456)],
             [(446, 386), (447, 374), (480, 360), (508, 364), (534, 384), (548, 416), (548, 456), (528, 456), (510, 402), (480, 386)], [(336, 530), (434, 530), (434, 574), (336, 574)], blur=1)
key = LUM.point(lambda v: max(0, min(255, int((206 - v) * 255 / 110))))
ea = C.lighter(C.multiply(key, lines), eyes)
px, pa, pr = Image.new("RGB", (W, H)), ea.load(), RGB.load(); po = px.load()
for y in range(H):
    for x in range(W):
        a = pa[x, y] / 255
        if a > .02: po[x, y] = tuple(max(0, min(255, int((pr[x, y][k] - (1 - a) * SKIN[k]) / a))) for k in range(3))
BROW = (98, 58, 44)
EYE = over(layer(flat(BROW), stroke([(255, 331), (272, 318), (290, 310), (306, 307), (321, 311)], 11)), layer(flat(BROW), stroke([(466, 308), (480, 308), (496, 313), (513, 325)], 11)), layer(px, ea))

# ---- 体(首は塗り足し)
chin = C.lighter(fp, C.multiply(grow(fp, 5), poly([(0, 540), (296, 540), (296, 640), (0, 640)], [(458, 540), (W, 540), (W, 640), (458, 640)], blur=0)))
bodym = C.multiply(A, C.multiply(NOT(chin), poly([(150, 600), (560, 600), (620, 832), (620, 840), (130, 840)])))
neck, necki = poly([(318, 560), (436, 560), (436, 634), (318, 634)]), poly([(331, 560), (423, 560), (410, 632), (380, 644), (350, 632)])
BODY = over(layer(flat(LINE), neck), layer(flat(NECK), necki), layer(RGB, bodym))
BODY = Image.composite(BODY, Image.new("RGBA", (W, H)), poly([(0, 560), (W, 560), (W, 840), (0, 840)], blur=0))

# ---- ポニーテールと、頭のうしろ
tailm = C.multiply(A, C.multiply(NOT(C.lighter(C.lighter(hp, fp), cap)), poly([(-5, 170), (165, 170), (180, 600), (-5, 600)], blur=0)))
TAIL = over(layer(flat(HAIRD), poly(smooth([(100, 210), (150, 200), (190, 240), (205, 400), (190, 540), (150, 560), (124, 530), (108, 440), (96, 330)]))), layer(RGB, tailm))
bk = [(182, 216), (152, 250), (130, 300), (122, 355), (126, 420), (145, 470), (180, 520), (550, 520), (594, 440), (622, 370), (616, 300), (586, 230), (540, 185), (430, 145), (300, 145)]; bk = smooth(bk)
tex = RGB.crop((345, 150, 445, 260)); hairtex = Image.new("RGB", (W, H))                 # 後ろ髪は、前髪の筆の跡を写して少し暗くする
for i in range(0, W, 100):
    for j in range(0, H, 110):
        q = tex.transpose(Image.FLIP_LEFT_RIGHT) if (i // 100) % 2 else tex
        hairtex.paste(q.transpose(Image.FLIP_TOP_BOTTOM) if (j // 110) % 2 else q, (i, j))
hairtex = C.multiply(hairtex, flat((196, 184, 190)))
BACK = over(layer(flat(LINE), poly(bk, blur=1)), layer(hairtex, shrink(poly(bk), 8).filter(F.GaussianBlur(1))))

def main_only(l, xy):
    """xy につながっている所だけ残す(離れた小さなゴミを捨てる)"""
    b = l.getchannel("A").point(lambda v: 255 if v > 40 else 0); ImageDraw.floodfill(b, xy, 128)
    l.putalpha(C.multiply(l.getchannel("A"), grow(b.point(lambda v: 255 if v == 128 else 0), 2))); return l
main_only(HAIRL, (370, 250)); main_only(BODY, (330, 760)); main_only(TAIL, (60, 300)); main_only(FACE, (380, 520))
PARTS = [("tail", TAIL), ("back", BACK), ("body", BODY), ("face", FACE), ("eye", EYE), ("hair", HAIRL), ("cap", CAP)]   # 奥 → 手前
OUT.mkdir(parents=True, exist_ok=True); meta = {}
for n, l in PARTS:
    l.putalpha(l.getchannel("A").point(lambda v: 0 if v < 6 else v)); b = l.getbbox()
    l.crop(b).save(OUT / f"okuyuki_{n}.webp", quality=88, alpha_quality=95, method=6)
    meta[n] = [b[0], b[1], b[2] - b[0], b[3] - b[1]]
print(json.dumps(meta), {n: (OUT / f"okuyuki_{n}.webp").stat().st_size for n, _ in PARTS})
if len(sys.argv) < 4: sys.exit()
g = Image.new("RGBA", (W * 4, H * 2), (120, 200, 140, 255))
for k, (n, l) in enumerate(PARTS + [("stack", over(*[l for _, l in PARTS]))]): g.alpha_composite(l, ((k % 4) * W, (k // 4) * H))
g.save(sys.argv[3])
