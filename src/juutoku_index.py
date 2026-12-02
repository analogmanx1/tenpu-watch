# -*- coding: utf-8 -*-
"""
「重篤副作用疾患別対応マニュアル」の一覧を集めて data/juutoku_index.json に保存する。
「重篤副作用マニュアル」ページ(docs/juutoku/)の元データ。2026-12-02 追加。

情報源(アナログマンさんの指定: PMDA と 厚生労働省):
  - PMDA「重篤副作用疾患別対応マニュアル(医療関係者向け)」の表 … 区分・作成/改定年月・副作用名(PDF)・症状
  - PMDA「同(患者・一般の方向け)」の表 … 患者向けPDFのURL(副作用名で突き合わせる)
  - 厚生労働省の総合ページ … 臓器別ページ(旧版・分冊PDFが置いてある)へのリンク

方針:
  - PDF本体は保存しない(リンク集だけ)。PMDAサイトポリシーは「公共データ利用規約(PDL1.0)」で出典の記載で利用可・
    リンクは自由だが、「巡回ダウンロード禁止・ダウンロードは必要最小限に」とあるため。読むのは上の3ページだけ
  - 1日1回まで(PC側タスクは1日3回動くので、今日もう取れていれば読まない。--force で読み直す)
  - 医療関係者向けの表が取れなかったら古い一覧を残す(部分的な一覧で上書きしない)。患者向け・厚労省は取れなくても続行

使い方:  python src/juutoku_index.py           (data/juutoku_index.json を更新。今日取得済みなら何もしない)
         python src/juutoku_index.py --force   (今日取得済みでも読み直す)
         python src/run.py --build-only --juutoku-index   (読み直し + サイト生成)
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

JST = timezone(timedelta(hours=9))
UA = "pmda-tenpu-watch/1.0 (personal use; polite crawler)"
SLEEP = 1.0   # サーバーにやさしく(秒)

PMDA = "https://www.pmda.go.jp"
HC_URL = PMDA + "/safety/info-services/drugs/adr-info/manuals-for-hc-pro/0001.html"       # 医療関係者向け
PUB_URL = PMDA + "/safety/info-services/drugs/adr-info/manuals-for-public/0001.html"      # 患者・一般の方向け
MHLW_URL = "https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/iyakuhin/topics/tp061122-1.html"   # 厚労省の総合ページ
PMDA_POLICY_URL = PMDA + "/0048.html"   # サイトポリシー(PDL1.0)

# 厚労省の臓器別ページ(総合ページから読めなかったときの予備。2026-12-02 時点の総合ページの並び)
MHLW_ORGAN_FALLBACK = {
    "皮膚": "a", "肝臓": "i", "腎臓": "e", "血液": "f", "呼吸器": "b", "消化器": "g", "心臓・循環器": "k",
    "神経・筋骨格系": "c", "卵巣": "r", "精神": "j", "代謝・内分泌": "d", "過敏症": "h", "口腔": "l", "骨": "m",
    "泌尿器": "n", "感覚器（眼）": "o", "感覚器（耳）": "p", "感覚器（口）": "s", "がん": "q",
}
MHLW_ORGAN_URL = "https://www.mhlw.go.jp/topics/2006/11/tp1122-1{key}.html"


def log(msg: str) -> None:
    print(f"[{datetime.now(JST).strftime('%H:%M:%S')}] {msg}", flush=True)


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    m = re.search(rb'charset=["\']?([\w-]+)', raw[:4000], re.I)
    enc = m.group(1).decode("ascii", "ignore") if m else "utf-8"
    try:
        return raw.decode(enc)
    except (LookupError, UnicodeDecodeError):
        return raw.decode("utf-8", errors="replace")


def text_of(fragment: str) -> str:
    """HTMLの断片 → 1行の文字(タグを外し、空白を詰める)"""
    s = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s).strip()
    return s


def org_key(name: str) -> str:
    """区分名の書き方をそろえる(突き合わせ用)。厚労省は「癌」、PMDAは「がん」"""
    s = re.sub(r"\s+", "", name).replace("(", "（").replace(")", "）")
    return "がん" if s in ("癌", "がん") else s


SIZE_RE = re.compile(r"\s*\[[\d.,]+\s*[KMG]?B\]\s*$", re.I)


def split_link(a_inner: str) -> tuple[str, str]:
    """リンクの文字 '重症高血圧[427.17KB]' → ('重症高血圧', '427.17KB')"""
    t = text_of(a_inner).replace("\n", "")
    m = re.search(r"\[([\d.,]+\s*[KMG]?B)\]\s*$", t, re.I)
    return SIZE_RE.sub("", t).strip(), (m.group(1).replace(" ", "") if m else "")


def name_key(name: str) -> str:
    """副作用名の突き合わせ用(医療者向けと患者向けで書き方が少し違っても合うように)"""
    import unicodedata
    s = unicodedata.normalize("NFKC", name)
    return re.sub(r"[\s・、,()（）「」]", "", s)


def parse_dates(cell: str) -> tuple[str, list[str]]:
    """'2009年5月<br />（2019年9月改定）<br />（2026年2月改定）' → ('2009年5月', ['2019年9月改定', '2026年2月改定'])"""
    t = text_of(cell)
    revs = [r.strip() for r in re.findall(r"[（(]([^）)]*)[）)]", t)]
    made = re.sub(r"[（(][^）)]*[）)]", "", t).replace("\n", " ").strip()
    return made, revs


def ym_sort(s: str) -> int:
    """'2026年2月' → 202602(並べ替え用。読めなければ0)"""
    m = re.search(r"(\d{4})年\s*(\d{1,2})月", s or "")
    return int(m.group(1)) * 100 + int(m.group(2)) if m else 0


def parse_pmda(page: str) -> list[dict]:
    """PMDAのマニュアル一覧ページ → 区分ごとの表を読む。
    表は <table class="normal-table" id="partNN"><caption>…区分名…</caption> で、行は [年月, 副作用名(リンク), 症状]。
    副作用名の欄の1つ目のリンクが本体のPDF、2つ目以降は参考資料・紹介ポスター、<li> は病型・別名"""
    out = []
    for m in re.finditer(r'<table[^>]*id="(part\d+)"[^>]*>(.*?)</table>', page, re.S):
        part, body = m.group(1), m.group(2)
        cm = re.search(r"<caption>(.*?)</caption>", body, re.S)
        cat = text_of(cm.group(1)).replace("\n", "") if cm else part
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
            tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
            if len(tds) != 3:
                continue
            links = re.findall(r'<a\s+[^>]*href="([^"]+)"[^>]*>(.*?)</a>', tds[1], re.S)
            if not links:
                continue
            href, inner = links[0]
            name, size = split_link(inner)
            extra = []
            for h2, in2 in links[1:]:
                lab, sz = split_link(in2)
                extra.append({"t": lab, "u": abs_url(h2), "z": sz})
            subs = [text_of(x).replace("\n", "") for x in re.findall(r"<li[^>]*>(.*?)</li>", tds[1], re.S)]
            made, revs = parse_dates(tds[0])
            out.append({
                "part": part, "cat": cat, "n": name, "u": abs_url(href), "z": size,
                "made": made, "rev": revs, "x": extra, "sub": [s for s in subs if s],
                "sym": text_of(tds[2]),
            })
    return out


def abs_url(href: str) -> str:
    href = html.unescape(href.strip())
    if href.startswith("http"):
        return href
    return PMDA + href if href.startswith("/") else PMDA + "/" + href


def parse_irae(page: str) -> dict | None:
    """医療関係者向けページの冒頭にある「免疫チェックポイント阻害薬による免疫関連有害事象対策マニュアル」のリンク"""
    for href, inner in re.findall(r'<a\s+[^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', page, re.S):
        name, size = split_link(inner)
        if "免疫チェックポイント" in name:
            return {"n": name, "u": abs_url(href), "z": size}
    return None


def parse_mhlw(page: str) -> dict[str, dict]:
    """厚労省の総合ページの「重篤副作用疾患別対応マニュアル一覧(臓器別)」→ {区分名: {u: 臓器別ページURL, t: '令和５年４月改定'}}"""
    out = {}
    for href, inner in re.findall(r'<a\s+[^>]*href="([^"]*tp1122-1[a-z]+\.html)"[^>]*>(.*?)</a>', page, re.S):
        t = text_of(inner).replace("\n", "")
        m = re.match(r"(.+?)[（(]([^（）()]*(?:改定|追加|作成)[^（）()]*)[）)]\s*$", t)
        name, note = (m.group(1), m.group(2)) if m else (t, "")
        u = href if href.startswith("http") else "https://www.mhlw.go.jp" + (href if href.startswith("/") else "/" + href)
        out[org_key(name)] = {"u": u, "t": note}
    return out


def match_pub(items: list[dict], pub_items: list[dict]) -> dict[int, dict]:
    """医療関係者向けの行(番号) → 患者向けの行。副作用名の書き方が少し違うことがある
    (例: 薬剤関連顎骨壊死・顎骨骨髄炎 ↔ 薬剤に関連する顎骨壊死・顎骨骨髄炎)ので、
    ①名前が同じもの → ②同じ区分の残りから、名前のいちばん似ているもの(似ている度合い0.5以上)の順に合わせる"""
    from difflib import SequenceMatcher
    out: dict[int, dict] = {}
    used: set[int] = set()
    by_key: dict[str, int] = {}
    for j, p in enumerate(pub_items):
        by_key.setdefault(name_key(p["n"]), j)
    for i, it in enumerate(items):
        j = by_key.get(name_key(it["n"]))
        if j is not None and j not in used:
            out[i] = pub_items[j]
            used.add(j)
    def keys(n: str) -> tuple[str, str]:   # (そのまま, カッコの中を除いたもの)
        return name_key(n), name_key(re.sub(r"[（(][^）)]*[）)]", "", n))

    pairs = []   # 似ている順に並べて、似ている組から先に決める(先着順にすると取り違える)
    for i, it in enumerate(items):
        if i in out:
            continue
        a = keys(it["n"])
        for j, p in enumerate(pub_items):
            if j in used or org_key(p["cat"]) != org_key(it["cat"]):
                continue
            b = keys(p["n"])
            r = max(SequenceMatcher(None, x, y).ratio() for x in a for y in b)
            if r >= 0.5:
                pairs.append((r, i, j))
    for r, i, j in sorted(pairs, key=lambda t: -t[0]):
        if i in out or j in used:
            continue
        out[i] = pub_items[j]
        used.add(j)
    return out


def refresh(root: Path, force: bool = False) -> dict:
    """PMDAの2ページ+厚労省の総合ページを読んで data/juutoku_index.json を書く。meta を返す。
    今日(JST)もう取得済みなら読まずに古い meta を返す(force=True で読み直す)"""
    out = root / "data" / "juutoku_index.json"
    today = datetime.now(JST).strftime("%Y-%m-%d")
    if out.exists() and not force:
        try:
            old = json.loads(out.read_text(encoding="utf-8"))
            if str((old.get("meta") or {}).get("fetched_at") or "")[:10] == today:
                log("重篤副作用マニュアル: 今日は取得済み(スキップ)")
                return dict(old.get("meta") or {}, skipped=True)
        except Exception:  # noqa: BLE001
            pass

    warnings: list[str] = []
    hc_page = fetch(HC_URL)            # 失敗はそのまま例外(古い一覧を残す)
    items = parse_pmda(hc_page)
    if len(items) < 30:
        raise RuntimeError(f"医療関係者向けの表が {len(items)}件しか読めません(ページの作りが変わった?): {HC_URL}")
    irae = parse_irae(hc_page)
    time.sleep(SLEEP)

    pub_items: list[dict] = []
    try:
        pub_items = parse_pmda(fetch(PUB_URL))
    except Exception as e:  # noqa: BLE001
        warnings.append(f"患者向けページ取得失敗: {e}")
    time.sleep(SLEEP)
    pub_of = match_pub(items, pub_items)

    mhlw: dict[str, dict] = {}
    try:
        mhlw = parse_mhlw(fetch(MHLW_URL))
        if not mhlw:
            warnings.append("厚労省の臓器別リンクが読めませんでした(予備の対応表を使用)")
    except Exception as e:  # noqa: BLE001
        warnings.append(f"厚労省ページ取得失敗: {e}")

    # 区分(表の並び順のまま)
    cats: list[dict] = []
    seen = {}
    for it in items:
        if it["part"] not in seen:
            k = org_key(it["cat"])
            mh = mhlw.get(k) or ({"u": MHLW_ORGAN_URL.format(key=MHLW_ORGAN_FALLBACK[k]), "t": ""} if k in MHLW_ORGAN_FALLBACK else None)
            seen[it["part"]] = len(cats)
            cats.append({"id": it["part"], "n": it["cat"], "mhlw": (mh or {}).get("u", ""), "mhlw_t": (mh or {}).get("t", ""),
                         "anchor": f"{HC_URL}#{it['part']}"})
    no_pub = []
    rows = []
    for i, it in enumerate(items):
        p = pub_of.get(i)
        if not p:
            no_pub.append(it["n"])
        last = max([ym_sort(it["made"])] + [ym_sort(r) for r in it["rev"]])
        rows.append({
            "c": seen[it["part"]], "n": it["n"], "u": it["u"], "z": it["z"],
            "pu": p["u"] if p else "", "pz": p["z"] if p else "",
            "pn": p["n"] if p and name_key(p["n"]) != name_key(it["n"]) else "",   # 患者向けで名前が違うときだけ
            "made": it["made"], "rev": it["rev"], "last": last,
            "sub": it["sub"], "x": it["x"], "sym": it["sym"],
        })
    if no_pub and pub_items:
        warnings.append(f"患者向けPDFが見つからない: {'、'.join(no_pub)}")

    meta = {
        "fetched_at": datetime.now(JST).strftime("%Y-%m-%d %H:%M"),
        "count": len(rows), "cats": len(cats), "with_pub": sum(1 for r in rows if r["pu"]),
        "sources": {"hc": HC_URL, "pub": PUB_URL, "mhlw": MHLW_URL, "policy": PMDA_POLICY_URL},
        "irae": irae, "warnings": warnings,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": meta, "cats": cats, "items": rows}, ensure_ascii=False, indent=1) + "\n",
                   encoding="utf-8", newline="\n")
    log(f"重篤副作用マニュアル: {len(rows)}件・{len(cats)}区分(患者向けあり {meta['with_pub']}件)" + (f" 注意: {warnings}" if warnings else ""))
    return meta


if __name__ == "__main__":
    sys.exit(0 if refresh(Path(__file__).resolve().parent.parent, force="--force" in sys.argv) else 1)
