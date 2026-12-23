# -*- coding: utf-8 -*-
"""お役立ちツールボックスの「1枚の表」(絵+名前+一言のカードを並べた画像)を作る。
   python scripts/make_sheet.py camera     → docs/oyakudachi/img/camera.jpg

・文字はこの道具が書く(AIに書かせない=誤字が出ない・あとから無料で直せる)。中身は site/sheets/<名前>.json
・絵は、cols×行数 に並んだ1枚の画像(site/sheets/<pics>)を、コマの間の白い境目で切って使う(AIの絵はコマの大きさが
  段ごとに少しちがうので、等分では切らない)。画像が無ければ「絵はこれから」の仮の枠で作る
・大きさ・色は下の定数の1か所で変える(初回=100%)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "site" / "sheets"
OUT = ROOT / "docs" / "oyakudachi" / "img"

W = 2000            # 表の横幅(px)
PAD = 48            # 外側の余白
GAP = 28            # カードのすき間
HEAD = 380          # 見出しの帯の高さ
PIC_RATIO = 1.8     # 絵の横÷縦
TEXT_H = 176        # カードの文字の部分の高さ
SIZE = {"title": 118, "kicker": 40, "sub": 36, "no": 30, "name": 40, "desc": 27, "en": 29, "foot": 28}
BG, CARD, LINE = (255, 249, 238), (255, 255, 255), (226, 214, 196)
INK, SUBINK, BLUE = (74, 50, 40), (110, 88, 76), (42, 98, 184)
HEAD_BG, HEAD_LINE = (206, 230, 246), (125, 170, 214)
BOLD, REG = "BIZ-UDGothicB.ttc", "BIZ-UDGothicR.ttc"   # Windowsに入っている書体(BIZ UDPゴシック)
EN = "seguisb.ttf"  # 英語だけ別の書体(BIZ UDPゴシックの英字は p・g の足が短く、切れて見えるため)


def face_font(face: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(face, size, index=1 if face.startswith("BIZ") else 0)   # BIZの1番=文字ごとに幅がちがう版


def font(key: str, face: str = BOLD) -> ImageFont.FreeTypeFont:
    return face_font(face, SIZE[key])


def fit(d: ImageDraw.ImageDraw, text: str, key: str, face: str, width: int) -> ImageFont.FreeTypeFont:
    """枠からはみ出すときだけ、入る大きさまで文字を小さくする"""
    size = SIZE[key]
    while size > 12:
        f = face_font(face, size)
        if d.textlength(text, font=f) <= width:
            break
        size -= 1
    return f


def spans(grid: Image.Image, n: int, axis: int) -> list[tuple[int, int]]:
    """コマの範囲(始まり, 終わり)を n 個返す。axis 0=横に並ぶ列 / 1=縦に並ぶ段。
    等分した位置の近く(コマの1割)で、ほぼ真っ白な線を探して境目にする。見つからない所は等分の位置で切る"""
    size = grid.size[axis]
    white = grid.convert("L").point(lambda v: 255 if v > 225 else 0)
    line = list(white.resize((size, 1) if axis == 0 else (1, size), Image.BOX).tobytes())
    step, edges = size / n, []
    for i in range(n + 1):
        lo, hi = max(0, round(i * step - step * .1)), min(size, round(i * step + step * .1))
        hit = [p for p in range(lo, hi) if line[p] > 235]
        if not hit:
            print(f"!! 境目が見つからないので等分で切ります(axis={axis} {i}本目)")
        edges.append((hit[0], hit[-1] + 1) if hit else (round(i * step),) * 2)
    return [(edges[i][1], edges[i + 1][0]) for i in range(n)]


def edge_row(p: Image.Image, y: int) -> Image.Image:
    """余白を足すときに引きのばす1行。キャラの輪郭(まわりより暗い線)は、左右の背景の色でうめておく(黒いすじを防ぐ)"""
    row = [p.getpixel((x, y)) for x in range(p.width)]
    lum = [sum(c) / 3 for c in row]
    limit = sorted(lum)[len(lum) // 2] - 45
    bad = {x + d for x, v in enumerate(lum) if v < limit for d in range(-6, 7)}
    good = [x for x in range(p.width) if x not in bad]
    out = Image.new("RGB", (p.width, 1))
    for x in range(p.width):
        if x in bad and good:
            a = max((g for g in good if g < x), default=good[0])
            b = min((g for g in good if g > x), default=good[-1])
            t = (x - a) / (b - a) if b != a else 0
            row[x] = tuple(round(row[a][i] * (1 - t) + row[b][i] * t) for i in range(3))
        out.putpixel((x, 0), row[x])
    return out


def cut(grid: Image.Image, xs: tuple[int, int], ys: tuple[int, int], w: int, h: int, m: int,
        grow: tuple[int, int] = (0, 0)) -> Image.Image:
    """1コマを切り出して w×h に。縦横の比がちがうぶんは、まん中を残して端を削る(絵をのばさない)。
    grow=(上, 下): 頭や足が枠ギリギリのコマに、上下の端の色を引きのばして余白を足す量(元の画像のpx)"""
    if any(grow):
        p = grid.crop((xs[0] + m, ys[0] + 2, xs[1] - m, ys[1] - 2))
        big = Image.new("RGB", (p.width, p.height + sum(grow)))
        big.paste(edge_row(p, 0).resize((p.width, grow[0] + 1)), (0, 0))
        big.paste(edge_row(p, p.height - 1).resize((p.width, grow[1] + 1)), (0, big.height - grow[1] - 1))
        big.paste(p, (0, grow[0]))
        return cut(big, (0, big.width), (0, big.height), w, h, 0)
    x0, x1, y0, y1 = xs[0] + m, xs[1] - m, ys[0] + m, ys[1] - m
    cw, ch = x1 - x0, y1 - y0
    if cw * h > ch * w:
        d = (cw - ch * w / h) / 2
        x0, x1 = round(x0 + d), round(x1 - d)
    else:
        d = (ch - cw * h / w) / 2
        y0, y1 = round(y0 + d), round(y1 - d)
    return grid.crop((x0, y0, x1, y1)).resize((w, h), Image.LANCZOS)


def main(name: str) -> None:
    cfg = json.loads((SRC / f"{name}.json").read_text(encoding="utf-8"))
    cells, cols = cfg["cells"], cfg["cols"]
    rows = -(-len(cells) // cols)
    cw = (W - PAD * 2 - GAP * (cols - 1)) // cols
    ph = round(cw / PIC_RATIO)
    ch = ph + TEXT_H
    H = HEAD + PAD + rows * ch + (rows - 1) * GAP + 96
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)

    d.rectangle((0, 0, W, HEAD), fill=HEAD_BG)
    d.rectangle((0, HEAD - 8, W, HEAD), fill=HEAD_LINE)
    d.text((PAD + 20, 62), cfg["kicker"], font=font("kicker"), fill=BLUE)
    d.text((PAD + 14, 122), cfg["title"], font=font("title"), fill=INK)
    d.text((PAD + 20, 282), cfg["sub"], font=font("sub", REG), fill=INK)
    chara = SRC / (cfg.get("character") or "-")
    if chara.exists():
        c = Image.open(chara).convert("RGBA")
        h = HEAD - 26
        c = c.resize((round(c.width * h / c.height), h), Image.LANCZOS)
        im.paste(c, (W - PAD - 40 - c.width, HEAD - 8 - h), c)

    pics = SRC / cfg["pics"]
    grid = Image.open(pics).convert("RGB") if pics.exists() else None
    inset = cfg.get("inset", 4)   # 境目のにじみを避けて、内側へ削る量(元の画像のpx)
    xs, ys = (spans(grid, cols, 0), spans(grid, rows, 1)) if grid else ([], [])
    if grid:
        print("列:", xs, "段:", ys)
    for i, (nm, desc, en) in enumerate(cells):
        r, k = divmod(i, cols)
        x, y = PAD + k * (cw + GAP), HEAD + PAD + r * (ch + GAP)
        mask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), 24, fill=255)
        card = Image.new("RGB", (cw, ch), CARD)
        cd = ImageDraw.Draw(card)
        if grid:
            card.paste(cut(grid, xs[k], ys[r], cw, ph, inset, tuple(cfg.get("grow", {}).get(str(i + 1), (0, 0)))), (0, 0))
        else:
            cd.rectangle((0, 0, cw, ph), fill=(232, 238, 244))
            cd.text((cw / 2, ph / 2), "絵はこれから", font=font("desc", REG), fill=(150, 162, 176), anchor="mm")
        tx, tw = 22, cw - 40
        no = f"{i + 1:02d}"
        cd.text((tx, ph + 28), no, font=font("no"), fill=BLUE)
        nx = tx + int(cd.textlength(no, font=font("no"))) + 12
        cd.text((nx, ph + 18), nm, font=fit(cd, nm, "name", BOLD, cw - nx - 14), fill=INK)
        cd.text((tx, ph + 76), desc, font=fit(cd, desc, "desc", REG, tw), fill=INK)
        cd.text((tx, ph + 114), en, font=fit(cd, en, "en", EN, tw), fill=BLUE)
        im.paste(card, (x, y), mask)
        d.rounded_rectangle((x, y, x + cw - 1, y + ch - 1), 24, outline=LINE, width=3)
    d.text((W / 2, H - 48), cfg.get("footer") or "", font=font("foot", REG), fill=SUBINK, anchor="mm")

    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{name}.jpg"
    im.save(dest, quality=90, optimize=True)
    print("wrote", dest, im.size, f"{dest.stat().st_size // 1024}KB", "" if grid else "(絵は仮の枠)")


if __name__ == "__main__":
    main(sys.argv[1])
