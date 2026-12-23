# -*- coding: utf-8 -*-
"""お役立ちツールボックスの「1枚の表」(絵+名前+一言のカードを並べた画像)を作る。
   python scripts/make_sheet.py camera     → docs/oyakudachi/img/camera.jpg

・文字はこの道具が書く(AIに書かせない=誤字が出ない・あとから無料で直せる)。中身は site/sheets/<名前>.json
・絵は、すき間なしで cols×行数 に並んだ1枚の画像(site/sheets/<pics>)を等分に切って使う。無ければ「絵はこれから」の仮の枠で作る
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
SIZE = {"title": 118, "kicker": 40, "sub": 36, "no": 30, "name": 40, "desc": 27, "en": 25, "foot": 28}
BG, CARD, LINE = (255, 249, 238), (255, 255, 255), (226, 214, 196)
INK, SUBINK, BLUE = (74, 50, 40), (110, 88, 76), (42, 98, 184)
HEAD_BG, HEAD_LINE = (206, 230, 246), (125, 170, 214)
BOLD, REG = "BIZ-UDGothicB.ttc", "BIZ-UDGothicR.ttc"   # Windowsに入っている書体。1 = 文字ごとに幅がちがう版(BIZ UDPゴシック)


def font(key: str, face: str = BOLD) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(face, SIZE[key], index=1)


def fit(d: ImageDraw.ImageDraw, text: str, key: str, face: str, width: int) -> ImageFont.FreeTypeFont:
    """枠からはみ出すときだけ、入る大きさまで文字を小さくする"""
    size = SIZE[key]
    while size > 12:
        f = ImageFont.truetype(face, size, index=1)
        if d.textlength(text, font=f) <= width:
            break
        size -= 1
    return f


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
    for i, (nm, desc, en) in enumerate(cells):
        r, k = divmod(i, cols)
        x, y = PAD + k * (cw + GAP), HEAD + PAD + r * (ch + GAP)
        mask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), 24, fill=255)
        card = Image.new("RGB", (cw, ch), CARD)
        cd = ImageDraw.Draw(card)
        if grid:
            gw, gh = grid.width / cols, grid.height / rows
            m = cfg.get("inset", 0)   # 切り口に隣の絵が入るときに、内側へ削る量(元の画像のpx)
            p = grid.crop((round(k * gw) + m, round(r * gh) + m, round((k + 1) * gw) - m, round((r + 1) * gh) - m))
            card.paste(p.resize((cw, ph), Image.LANCZOS), (0, 0))
        else:
            cd.rectangle((0, 0, cw, ph), fill=(232, 238, 244))
            cd.text((cw / 2, ph / 2), "絵はこれから", font=font("desc", REG), fill=(150, 162, 176), anchor="mm")
        tx, tw = 22, cw - 40
        no = f"{i + 1:02d}"
        cd.text((tx, ph + 28), no, font=font("no"), fill=BLUE)
        nx = tx + int(cd.textlength(no, font=font("no"))) + 12
        cd.text((nx, ph + 18), nm, font=fit(cd, nm, "name", BOLD, cw - nx - 14), fill=INK)
        cd.text((tx, ph + 76), desc, font=fit(cd, desc, "desc", REG, tw), fill=INK)
        cd.text((tx, ph + 124), en, font=fit(cd, en, "en", BOLD, tw), fill=BLUE)
        im.paste(card, (x, y), mask)
        d.rounded_rectangle((x, y, x + cw - 1, y + ch - 1), 24, outline=LINE, width=3)
    d.text((W / 2, H - 48), cfg.get("footer") or "", font=font("foot", REG), fill=SUBINK, anchor="mm")

    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{name}.jpg"
    im.save(dest, quality=90, optimize=True)
    print("wrote", dest, im.size, f"{dest.stat().st_size // 1024}KB", "" if grid else "(絵は仮の枠)")


if __name__ == "__main__":
    main(sys.argv[1])
