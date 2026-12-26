"""ネームレスの三面図(正面・右向き・後ろを1枚に並べた 1536×1024 の絵)を、カメラの動きの表で使う部品に分けて1枚にまとめる。
Pillow だけで動く(無料)。
使い方: python scripts/make_ugoki_parts.py <三面図.png> docs/oyakudachi/img/ugoki_parts.webp [確認用に緑の上へ並べた絵.png]
出てきた数字(部品の場所)が変わったら、site/sheets/ugoki.html の P も書きかえる。
切る線は下の数字(三面図のピクセル)。腕は、そで口で切って丸い「ひじ」を足してあるので、どの角度に回しても切れ目が出ない。"""
import json, sys
from PIL import Image, ImageChops as C, ImageDraw, ImageFilter as F

im = Image.open(sys.argv[1]).convert("RGB"); W, H = im.size
LINE, SKIN = (82, 48, 40), (253, 222, 188)

# 1) 白い背景を抜く: 四すみからつながる白だけ(服の白は線で囲まれているので残る)。ふちの2ドットは「線の濃さ」を透明度にする
f = im.copy(); ImageDraw.floodfill(f, (0, 0), (255, 0, 255), thresh=60)
bg = C.difference(f, Image.new("RGB", (W, H), (255, 0, 255))).convert("L").point(lambda v: 255 if v == 0 else 0)
ring = C.subtract(bg.filter(F.MaxFilter(5)), bg)
soft = im.convert("L").point(lambda v: max(0, min(255, int((250 - v) * 255 / 165))))
alpha = Image.composite(soft, C.invert(bg), ring)
rgb = Image.composite(Image.new("RGB", (W, H), LINE), im, ring)

def mask(*polys):
    m = Image.new("L", (W * 2, H * 2)); d = ImageDraw.Draw(m)
    for p in polys: d.polygon([(x * 2, y * 2) for x, y in p], fill=255)
    return m.resize((W, H), Image.LANCZOS)
def cut(m): r = rgb.convert("RGBA"); r.putalpha(C.multiply(alpha, m)); return r
def rect(a, b, c, d): return [(a, b), (c, b), (c, d), (a, d)]
def shift(p, dx): return [(x + dx, y) for x, y in p]
def flip(p, cx): return [(2 * cx - x, y) for x, y in p]

parts, info = {}, {}
def add(name, img, cx, foot):
    b = img.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox(); parts[name] = img.crop(b)
    info[name] = [b[0] - cx, b[1] - foot]          # 立ち位置(足の下のまん中)から見た、部品の左上
def arm(poly, px, py, name, cx, foot):
    a = cut(mask(poly)); base = Image.new("RGBA", (W * 2, H * 2)); d = ImageDraw.Draw(base)
    for r, c in ((25.5, LINE), (20, SKIN)): d.ellipse([(px - r) * 2, (py - r) * 2, (px + r) * 2, (py + r) * 2], fill=c + (255,))
    base = base.resize((W, H), Image.LANCZOS); base.alpha_composite(a)
    k = Image.new("RGBA", (W * 2, H * 2)); ImageDraw.Draw(k).ellipse([(px - 20) * 2, (py - 20) * 2, (px + 20) * 2, (py + 20) * 2], fill=SKIN + (255,))
    base.alpha_composite(k.resize((W, H), Image.LANCZOS)); add(name, base, cx, foot)

ARM = [(55, 556), (158, 558), (178, 574), (200, 586), (210, 591), (206, 602), (166, 660), (156, 722), (55, 722)]   # 正面の左の腕(そで口から先)
SLEEVE = [(148, 545), (178, 515), (224, 515), (221, 560), (216, 594), (200, 591), (178, 579), (155, 564)]             # そで(体の前へ腕を出すとき、上から重ねる)
for v, cx, dl, dr in (("f", 297, 0, 0), ("b", 1241, 948, 945)):
    foot, m = 981, cx
    left, right = shift(ARM, dl), shift(flip(ARM, 294), dr)
    hem = [(cx + x, 726 - 9 * (x / 110) ** 2) for x in range(-120, 121, 10)]                                       # 上着のすそ
    body = mask([(cx - 200, 0), (cx + 200, 0), (cx + 200, 716)] + hem[::-1] + [(cx - 200, 716)])
    add(v + "body", cut(C.subtract(body, mask(left, right))), cx, foot)
    for n, x0, x1 in (("legL", cx - 140, cx), ("legR", cx, cx + 140)):
        g = cut(mask(rect(x0, 731, x1, 1000))); g.alpha_composite(g.crop((x0, 731, x1, 766)), (x0, 696)); add(v + n, g, cx, foot)   # 上着の下にかくれる分を上へ足す
    arm(left, 185 + dl, 571, v + "armL", cx, foot); arm(right, 403 + dr, 571, v + "armR", cx, foot)
for n, s, a in (("fslvL", SLEEVE, ARM), ("fslvR", flip(SLEEVE, 294), flip(ARM, 294))): add(n, cut(C.subtract(mask(s), mask(a))), 297, 981)
add("side", cut(mask(rect(540, 0, 990, H))), 800, 981)

# 2) 1枚にまとめる(左から: 正面・後ろ・横・腕とそで)
cols = [["fbody"], ["bbody"], ["side"], ["farmL", "farmR", "barmL", "barmR", "fslvL", "fslvR"]]
legs = {0: ["flegL", "flegR"], 1: ["blegL", "blegR"]}
sheet, x = Image.new("RGBA", (1400, 1010)), 0
def put(n, px, py): sheet.paste(parts[n], (px, py)); info[n] = [px, py, *parts[n].size, *info[n]]
for i, col in enumerate(cols):
    y = 0; w = max(parts[n].width for n in col)
    for n in col: put(n, x, y); y += parts[n].height + 4
    lx = x
    for n in legs.get(i, []): put(n, lx, y); lx += parts[n].width + 4
    x = max(x + w, lx) + 4
b = sheet.getbbox(); sheet = sheet.crop((0, 0, b[2] + 1, b[3] + 1)); sheet.save(sys.argv[2], quality=88, method=6)
if len(sys.argv) > 3: g = Image.new("RGBA", sheet.size, (120, 200, 140, 255)); g.alpha_composite(sheet); g.convert("RGB").save(sys.argv[3])
print(sheet.size); print("var P=" + json.dumps(info, separators=(",", ":")) + ";")
