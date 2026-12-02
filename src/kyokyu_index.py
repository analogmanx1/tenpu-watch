# -*- coding: utf-8 -*-
"""
「供給状況検索」ページ(docs/kyokyu/)の元データ data/kyokyu_index.json を作る。2026-12-02 追加。

情報源: 厚生労働省「医療用医薬品供給状況」のページに置かれているExcel(全品目の一覧・約1.6万品目)
  - 薬機法 第18条の4 に基づく製造販売業者からの届出(限定出荷・供給停止など)を、厚労省がまとめて公開しているもの
  - ほぼ営業日ごとに新しい日付のファイルに差し替わる(ファイル名に日付が入る)
  - 厚労省サイトは「公共データ利用規約(PDL1.0)」= 出典(+加工した旨)を書けば利用可

DSJP(drugshortage.jp・一般社団法人asTas)について:
  アナログマンさんが最初に挙げたサイト。利用規約 第7条(10)で「クローリング・スクレイピング等による自動的な情報の抽出」を
  禁止しているため、DSJPからは一切データを取らない。ページには「DSJPで検索 ↗」のリンク(検索結果ページを開くだけ)を付ける

方針(薬価リストと同じ):
  - 毎日ページを1回だけ見て、ExcelのURL(=日付)が変わったときだけ取り直す(厚労省へは1日1回+更新時に1ファイル約1.5MB)
  - 読み取りに失敗したら古い一覧を残す(部分的な一覧で上書きしない)

使い方:  python src/kyokyu_index.py           (更新を確認。変わっていなければ何もしない)
         python src/kyokyu_index.py --force   (変わっていなくても取り直す)
         python src/run.py --build-only --kyokyu-index   (更新の確認 + サイト生成。Actionsと同じ)
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import unicodedata
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pmda_watch  # noqa: E402  (HTTP取得)
import yakka_index  # noqa: E402  (Excelを標準ライブラリだけで読む・ページの文字コード判定を流用)

JST = timezone(timedelta(hours=9))
OUT_NAME = "kyokyu_index.json"
DATA_VERSION = 1            # 記録の形式。変えると次回は必ず取り直す
REFETCH_DAYS = 7            # URLが同じでも、この日数たったら念のため取り直す(差し替え対策)
SLEEP = 1.0                 # 厚労省サイトへの待ち(秒)
MIN_ROWS = 8000             # これより少なければ読み取り失敗とみなして古い一覧を残す(2026-12-02 時点 16,433品目)

PAGE_URL = "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/iryou/kouhatu-iyaku/04_00003.html"
SYSTEM_URL = "https://iyakuhin-kyokyu.mhlw.go.jp/public/supply-status-list"   # 厚労省「医薬品安定供給・流通確認システム」の一覧
MHLW_POLICY_URL = "https://www.mhlw.go.jp/chosakuken/"                         # 厚労省の利用規約(PDL1.0)
DSJP_URL = "https://drugshortage.jp/"
DSJP_SEARCH = "https://drugshortage.jp/list-all.php?keyword="                  # DSJPの検索結果ページ(ログイン不要)。リンクだけ

# 列は見出しの言葉で探す(丸数字の番号や並びが変わっても読めるように)。値は「見出しに含まれる言葉」
COLS = {
    "kubun": "薬剤区分",
    "yakko": "薬効分類",
    "seibun": "成分名",
    "kikaku": "規格単位",
    "yj": "YJコード",
    "name": "品名",
    "maker": "製造販売業者名",
    "seihin": "製品区分",
    "kiso": "基礎的",
    "kakuho": "供給確保医薬品",
    "ship": "「出荷対応」の状況",
    "ship_date": "⑫の情報を更新した日",
    "reason": "限定出荷/供給停止の理由",
    "outlook": "解除見込み／供給停止の解消見込み",     # ⑮(あり・なし・未定)。⑯も同じ言葉を含むので、短い方(先に見つかる方)
    "outlook_when": "販売中止品の在庫消尽時期",         # ⑯(自由記述の時期)
    "qty": "「出荷量」の現在の状況",
    "improve": "改善(増加)見込み時期",
    "improve_amt": "改善(増加)見込み量",
    "other_date": "⑫以外の情報を更新した日",
    "new": "今回掲載時の更新有無",
}
# 値の種類が少ない列は、名前の表(meta.t)に入れて番号で持つ(ファイルを軽くするため)
TABLE_COLS = ("kubun", "yakko", "maker", "seihin", "ship", "reason", "outlook", "qty", "improve")

_PREFIX = re.compile(r"^\s*(?:[0-9０-９]+\s*[:：.．]|[①-⑳]|[ア-オ]\s*[.．]|[a-eａ-ｅ]\s*[.．])\s*")
_QTY = re.compile(r"^\s*(Aプラス|[A-D])\s*[.．]\s*")


def log(msg: str) -> None:
    print(f"[{datetime.now(JST).strftime('%H:%M:%S')}] {msg}", flush=True)


def _nfkc(s) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(s or ""))).strip()


def _head(s) -> str:
    """見出しの比較用: NFKC+空白・改行を除く"""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(s or "")))


def _label(s) -> str:
    """「1：内用薬」「①通常出荷」「７．－」「エ. －」「e．３か月超」→ 頭の番号を外した名前。「－」は空にする
    (NFKCにかけると ① が 1 になって区切りが消えるので、番号はNFKCの前に外す)"""
    t = _nfkc(_PREFIX.sub("", str(s or "")))
    return "" if t in ("-", "－", "ー", "") else t


def _date(v) -> str:
    """Excelの日付(通し番号 45674 など)・文字の日付 → 'YYYY-MM-DD'。読めなければ元の文字"""
    t = _nfkc(v)
    if not t:
        return ""
    if re.fullmatch(r"\d{4,5}(\.0+)?", t):
        return (datetime(1899, 12, 30) + timedelta(days=int(float(t)))).strftime("%Y-%m-%d")
    m = re.match(r"(\d{4})[/年.-](\d{1,2})[/月.-](\d{1,2})", t)
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else t


def find_excel() -> tuple[str, str]:
    """厚労省のページを開いて (ExcelのURL, 「令和8年12月2日現在」の表記) を返す"""
    page = yakka_index._get_text(PAGE_URL)
    for m in re.finditer(r'<a[^>]+href="([^"]+?\.xlsx)"[^>]*>(.*?)</a>', page, re.S | re.I):
        text = _nfkc(re.sub(r"<[^>]+>", "", html.unescape(m.group(2))))
        if "供給状況" in text or "kyoukyu" in m.group(1):
            as_of = re.search(r"[（(]([^（()）]*現在)[)）]", text)
            return urllib.parse.urljoin(PAGE_URL, html.unescape(m.group(1))), (as_of.group(1) if as_of else "")
    raise RuntimeError(f"供給状況のExcelへのリンクが見つかりません(ページの形が変わった?): {PAGE_URL}")


def parse_excel(data: bytes) -> tuple[list[list], dict[str, list[str]]]:
    """Excel → (items, 名前の表)。items の1行 = ITEM_COLS の順の配列"""
    rows = yakka_index.xlsx_rows(data)
    # 見出しの丸数字(⑥品名)は NFKC で「6品名」になるので、頭の数字を外して比べる
    hi = next((i for i, r in enumerate(rows[:20]) if any("YJコード" in _head(c) for c in r)
               and any(re.sub(r"^\d+", "", _head(c)).startswith("品名") for c in r)), None)
    if hi is None:
        raise RuntimeError("見出し行(YJコード・品名)が見つかりません(Excelの形が変わった?)")
    heads = [_head(c) for c in rows[hi]]
    col: dict[str, int] = {}
    for k, word in COLS.items():
        w = _head(word)
        cands = [i for i, h in enumerate(heads) if w in h and i not in col.values()]
        if k == "name":   # 「品名」は他の見出し(「当該品目」など)にも含まれるので、頭が「⑥品名」のものを優先
            cands = [i for i in cands if re.sub(r"^\d+", "", heads[i]).startswith("品名")] or cands
        if k == "outlook":   # ⑮と⑯はどちらも「解除見込み／…解消見込み」を含む。⑮は「在庫消尽」を含まない方
            cands = [i for i in cands if "在庫消尽" not in heads[i]] or cands
        if cands:
            col[k] = cands[0]
    for k in ("yj", "name", "ship"):
        if k not in col:
            raise RuntimeError(f"「{COLS[k]}」の列が見つかりません(見出し: {heads})")

    def cell(r: list, k: str):
        i = col.get(k)
        return r[i] if i is not None and i < len(r) else None

    tables: dict[str, list[str]] = {k: [] for k in TABLE_COLS}
    index: dict[str, dict[str, int]] = {k: {} for k in TABLE_COLS}

    def tid(k: str, name: str) -> int:
        if name not in index[k]:
            index[k][name] = len(tables[k])
            tables[k].append(name)
        return index[k][name]

    items: list[list] = []
    for r in rows[hi + 1:]:
        yj = _nfkc(cell(r, "yj")).upper()
        name = _nfkc(cell(r, "name"))
        if not yj or not name:
            continue
        qty_raw = _nfkc(cell(r, "qty"))
        qm = _QTY.match(qty_raw)
        qty = (qm.group(1).replace("Aプラス", "A+") + " " + qty_raw[qm.end():]).strip() if qm else qty_raw
        when = _nfkc(cell(r, "outlook_when"))
        amt = _nfkc(cell(r, "improve_amt"))
        items.append([
            tid("kubun", _label(cell(r, "kubun"))),
            tid("yakko", _nfkc(cell(r, "yakko"))),
            _nfkc(cell(r, "seibun")),
            _nfkc(cell(r, "kikaku")),
            yj,
            name,
            tid("maker", _nfkc(cell(r, "maker"))),
            tid("seihin", _label(cell(r, "seihin"))),
            1 if _label(cell(r, "kiso")) == "対象" else 0,   # 「対象外」もあるので完全一致で
            _nfkc(cell(r, "kakuho")),
            tid("ship", _label(cell(r, "ship"))),
            _date(cell(r, "ship_date")),
            tid("reason", _label(cell(r, "reason"))),
            tid("outlook", _label(cell(r, "outlook"))),
            when,
            tid("qty", qty),
            tid("improve", _label(cell(r, "improve"))),
            (amt + "%") if re.fullmatch(r"\d+(\.\d+)?", amt) else amt,
            _date(cell(r, "other_date")),
            1 if _nfkc(cell(r, "new")).lower() == "new" else 0,
        ])
    return items, tables


ITEM_COLS = ["薬剤区分(表)", "薬効分類(表)", "成分名", "規格単位", "YJコード", "品名", "製造販売業者(表)", "製品区分(表)",
             "基礎的医薬品なら1", "供給確保医薬品(A/B/C)", "出荷対応(表)", "出荷対応の更新日", "限定出荷/供給停止の理由(表)",
             "解除・解消見込み(表)", "見込みの時期・在庫消尽時期", "出荷量(表)", "出荷量の改善見込み時期(表)", "改善見込み量",
             "出荷対応以外の更新日", "今回の掲載で更新ありなら1"]


def load(root: Path) -> dict | None:
    return yakka_index.load(root, OUT_NAME)


def refresh(root: Path, force: bool = False) -> dict:
    """厚労省のページを見て、Excelが変わっていれば取り直して data/kyokyu_index.json を書く。meta を返す。
    読み取りに失敗したら例外(古い一覧はそのまま残る)"""
    root = Path(root)
    out = root / "data" / OUT_NAME
    old = load(root) or {}
    om = old.get("meta") or {}
    url, as_of = find_excel()
    try:
        age = datetime.now(JST).replace(tzinfo=None) - datetime.strptime(om.get("fetched_at") or "", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        age = timedelta(days=999)
    if (old.get("items") and om.get("v") == DATA_VERSION and om.get("url") == url
            and not force and age < REFETCH_DAYS * timedelta(days=1)):
        log(f"供給状況: 変更なし({om.get('as_of')}・{om.get('count', 0):,}品目)")
        return om
    time.sleep(SLEEP)
    items, tables = parse_excel(pmda_watch.http_get(url))
    n_old = len(old.get("items") or [])
    if len(items) < MIN_ROWS or (n_old and len(items) < n_old * 0.8):
        raise RuntimeError(f"品目数が少なすぎます({len(items):,}件。前回{n_old:,}件)。読み取り失敗とみなして古い一覧を残します")
    ship_i = {name: i for i, name in enumerate(tables["ship"])}
    meta = {
        "v": DATA_VERSION,
        "fetched_at": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"),
        "page": PAGE_URL,
        "url": url,
        "as_of": as_of,
        "count": len(items),
        "ship_counts": {name: sum(1 for it in items if it[10] == i) for name, i in ship_i.items()},
        "new": sum(it[19] for it in items),
        "cols": ITEM_COLS,
        "t": tables,
    }
    yakka_index._write(out, {"meta": meta, "items": items})
    log(f"data/{OUT_NAME}: {len(items):,}品目({as_of}・前回{n_old:,}品目・今回の更新{meta['new']}品目)")
    return meta


def summary(idx: dict | None) -> str:
    """ページの注記用: 「令和8年12月2日現在・16,433品目」"""
    m = (idx or {}).get("meta") or {}
    if not m:
        return ""
    return "・".join(x for x in (m.get("as_of") or "", f"{m.get('count', 0):,}品目") if x)


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parent.parent, force="--force" in sys.argv[1:])
