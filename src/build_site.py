# -*- coding: utf-8 -*-
"""
data/days/*.json から静的サイト(docs/)を生成する。
  docs/index.html                  … トップ(入口)。site/home.json の項目をカードで並べる
  docs/toolbox/index.html          … 薬剤師ツールボックス(最新の更新まとめ + ツール一覧)
  docs/watch/index.html            … 添付文書ウォッチ: 最新日
  docs/watch/days/YYYY-MM-DD.html  … 日付ごとのページ(バックナンバー)
  docs/watch/archive.html          … バックナンバー一覧
  docs/watch/search.html + search.json … 薬名・企業名・一般名で検索
  docs/if/index.html + index.json   … インタビューフォーム検索(元データは data/if_index.json。src/if_index.py が毎日0:15に更新)
  docs/tenpu/index.html + index.json … 添付文書検索(元データは data/tenpu_index.json。同上・毎日0:15に更新)
                                       規格ごとの薬価は data/yakka_index.json(厚労省の薬価リスト)× data/yj_index.json(規格の対応表)を src/yakka_index.py で突き合わせて付ける
  docs/shikibetsu/index.html + index.json … 識別コード検索(元データは data/shikibetsu_index.json。src/shikibetsu_index.py が自宅PCで差分更新)
  docs/fukusayo/index.html + index.json + b/*.json + rev.json(副作用から探す=逆引き用) … 副作用検索(元データは data/fukusayo_index.json。src/fukusayo_index.py が自宅PCでXMLの写しから差分更新)
  docs/yakuri/index.html + index.json + b/*.json … 薬理作用検索(元データは data/yakuri_index.json。src/yakuri_index.py が同じく差分更新)。IFは本文を載せずPDFへのリンクだけ
  docs/touseki/index.html + index.json … 透析投薬ガイドライン検索(元データは data/touseki_index.json。src/touseki_index.py が白鷺病院の索引から作る)
  docs/shujutsu/index.html + index.json … 術前休薬・禁忌チェック(元データは data/chuui_index.json。src/chuui_index.py が自宅PCで差分更新)
  docs/zouei/index.html + index.json … 造影剤チェック(同上。chuui_index.py の THEMES にテーマを足すと同じ型のページを増やせる)
  docs/juutoku/index.html … 重篤副作用マニュアル(元データは data/juutoku_index.json。src/juutoku_index.py がPMDA・厚労省のページから作る)
  docs/kyokyu/index.html + index.json … 供給状況検索(元データは data/kyokyu_index.json。src/kyokyu_index.py が厚労省の供給状況Excelから作る)。DSJPはリンクだけ
  docs/heiyo/index.html + index.json + b/*.json … 併用禁忌チェック(元データは data/heiyo_index.json。src/heiyo_index.py が自宅PCでXMLの写しから差分更新)
  docs/assets/style.css            … 共通デザイン
  docs/tools/*.html                … 手作りのツール(計算機など)。ここは生成対象外、読むだけ
  ※ watch/ if/ toolbox/ assets/ index.html 以外は書き換えない
"""
from __future__ import annotations

import difflib
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import if_index  # noqa: E402  (PMDA検索フォームの項目一覧を「PMDAで最新を検索」ボタンに流用)
import touseki_index  # noqa: E402  (白鷺病院サイトのURL・索引ページの一覧を検索ページで使う)
import chuui_index  # noqa: E402  (「◯◯のとき注意する薬」の文の仕分け・一般名ごとのまとめ)
import yakka_index  # noqa: E402  (添付文書検索の「規格ごとの薬価」の突き合わせ)
import fukusayo_index  # noqa: E402  (副作用検索の「頻度の帯ごと」のまとめ)
import yakuri_index  # noqa: E402  (薬理作用検索の「18. 薬効薬理」+IFのPDFの突き合わせ)
import juutoku_index  # noqa: E402  (重篤副作用疾患別対応マニュアルのURL(PMDA・厚労省))
import kyokyu_index  # noqa: E402  (医療用医薬品供給状況(厚労省)のURL・DSJPの検索URL)
import heiyo_index  # noqa: E402  (併用禁忌チェックの成分の突き合わせ)

JST = timezone(timedelta(hours=9))
WEEK_URL = "https://www.info.pmda.go.jp/downfiles/ph/1week.html"
TENPULIST_URL = "https://www.info.pmda.go.jp/psearch/tenpulist.jsp"  # 添付文書更新の元データサイト(PMDA)
HOME_TITLE = "ホーム"                 # トップ(入口)ページの名前。site/home.json の title で上書き可
SITE_TITLE = "薬剤師ツールボックス"  # 薬剤師ツールボックス(添付文書ウォッチ+ツール)の名前
# 2026-12-18 指示: ファーマビットに薬以外のコンテンツも置くので、トップ(index.html)は「カテゴリのパネル」だけにして、
# 薬の機能パネルは薬剤師ツールボックスのトップ(下の TOOLBOX_HOME)に出す。カテゴリは site/home.json の sections に足す
TOOLBOX_HOME = "toolbox/index.html"   # 薬剤師ツールボックスのトップ(薬の機能パネルの一覧)。docs/ ルートから
PANEL_LABEL = "パネル一覧"            # 各ページの上のボタンの名前(押すと、そのカテゴリの機能パネルの一覧=TOOLBOX_HOME へ)
# 全ページのフッターに出す「自己責任・免責」の文言(2026-12-09 指示)。生成ページは layout()、手作りツール(tools/)は nav.js が足す。直すのはここ1か所
DISCLAIMER = ("⚠ ご利用にあたって: ファーマビット(このサイト)の情報・計算結果は参考です。正確さ・最新さは保証できません。"
              "必ず添付文書などの一次情報で確かめ、ご自身の判断と責任でお使いください。"
              "このサイトを使ったことで生じた損害・不利益について、運営者は一切の責任を負いません。")
# 薬以外のページ(お役立ちツールボックス)用の免責。「添付文書で確かめ」は薬の話なので外した
DISCLAIMER_GENERAL = ("⚠ ご利用にあたって: ファーマビット(このサイト)の情報は参考です。正確さ・最新さは保証できません。"
                      "ご自身の判断と責任でお使いください。"
                      "このサイトを使ったことで生じた損害・不利益について、運営者は一切の責任を負いません。")
# お役立ちツールボックス(2026-12-23 追加。薬以外の「1枚の表」をたくさん置いていくカテゴリ)。中身は site/oyakudachi.json の items に足す
OYAKU_HOME = "oyakudachi/index.html"   # お役立ちツールボックスのトップ(表のパネルの一覧)。docs/ ルートから
SHEETS_DIR = Path(__file__).resolve().parent.parent / "site" / "sheets"   # 表のもと(動く表のHTMLなど)
OYAKU = {"title": "お役立ちツールボックス", "emoji": "🧰", "lead": "", "items": []}   # build() が site/oyakudachi.json で上書きする
SITE_URL = "https://analogmanx1.github.io/tenpu-watch/"   # 公開URL(RSSの中のリンクは絶対URLが要るので使う)
FEED_DAYS = 30   # RSS(watch/feed.xml)に載せる日数。直近◯日分(中身が空の日は数えない)
WATCH_TITLE = "添付文書更新情報"   # 2026-11-26 「添付文書ウォッチ」から改名(フォルダ名・タスク名などの中の名前は旧名のまま)
IF_TITLE = "インタビューフォーム検索"
TENPU_TITLE = "添付文書検索"
SHIKI_TITLE = "識別コード検索"
FUKU_TITLE = "副作用検索"   # 添付文書の「11. 副作用」を頻度(%)の高い順に並べて見せる
YAKURI_TITLE = "薬理作用検索"   # 添付文書の「18. 薬効薬理」(作用機序など)を見せる+IFのPDFへのリンク
YAKURI_OPEN_CHARS = 1500   # 薬理作用検索: 本文がこの文字数までなら全部開いて見せる。長いと「作用機序」以外の項目を畳む
TOUSEKI_TITLE = "透析投薬ガイドライン検索"   # 白鷺病院「透析患者に対する投薬ガイドライン」のPDFを薬剤名で探す(元データは白鷺病院サイト)
SHUJUTSU_TITLE = "術前休薬・禁忌チェック"   # 添付文書の禁忌・重要な基本的注意などから「手術時の禁忌・休薬」の記載を集めた一覧
ZOUEI_TITLE = "造影剤チェック(休薬・併用注意)"   # 同じく「造影剤を使うときの休薬・併用注意」の記載を集めた一覧
JUUTOKU_TITLE = "重篤副作用マニュアル"   # 2026-12-02 追加。メニュー・タイルの名前(ページの見出しは正式名 JUUTOKU_FULL)
JUUTOKU_FULL = "重篤副作用疾患別対応マニュアル"   # PMDA・厚労省の正式名
KYOKYU_TITLE = "供給状況検索"   # 2026-12-02 追加。厚労省「医療用医薬品供給状況」を薬の名前で探す+DSJPへのリンク
HEIYO_TITLE = "併用禁忌チェック"   # 2026-12-06 追加。選んだ薬の組み合わせに、添付文書の「10.1 併用禁忌」の記載があるかを出す
SONOTA_TITLE = "その他"   # 2026-12-16 追加。たまに使う表などをしまっておくページ(中身は docs/tools/ の、tool-group が sonota のHTML)
KYOKYU_MAX = 300   # 供給状況検索: 一度に表示する件数の上限(多いときは「もう少し絞って」と出す)
MOBILE_MAX = 800   # この幅(px)以下を「スマホ表示」にする(CSSの @media と nav.js の両方に入る。1か所で変えられる)
DOUSEI_MIN = 3       # 添付文書検索・IF検索: 先発名をこの文字数以上打ったら「一般名が同じ薬」(後発品など)も下に出す
DOUSEI_MAX = 8       # 同上: 当てはまる成分がこの数より多い言葉(「ツムラ」など)では出さない
YAKKA_OPEN_MAX = 3   # 添付文書検索の薬価: 規格がこの数までなら最初から表示、多いと「薬価(◯規格)を表示 ▾」で畳む
IF_PDF_BASE ="https://www.info.pmda.go.jp/go/interview/"                 # if_index.py の IF_BASE と同じ
IF_DETAIL_BASE = "https://www.pmda.go.jp/PmdaSearch/iyakuDetail/GeneralList/"
TENPU_PDF_BASE = "https://www.pmda.go.jp/PmdaSearch/iyakuDetail/ResultDataSetPDF/"   # 添付文書PDF(コード=企業コード_packins番号)
PACK_HTML_BASE = "https://www.info.pmda.go.jp/go/pack/"                   # 添付文書HTML版(packins番号のみ。先頭の企業コードを除く)
PMDA_SEARCH_URL = "https://www.pmda.go.jp/PmdaSearch/iyakuSearch"

# トップページに並べる項目の既定値(site/home.json があればそちらを使う)
DEFAULT_HOME = {
    "title": HOME_TITLE,
    "lead": "ここから各機能へ。",
    "sections": [
        {"emoji": "💊", "title": SITE_TITLE, "href": TOOLBOX_HOME},
    ],
}


def load_home(root: Path) -> dict:
    """site/home.json(トップページの項目一覧)を読む。無ければ既定値"""
    f = root / "site" / "home.json"
    cfg = dict(DEFAULT_HOME)
    if f.exists():
        try:
            cfg.update(json.loads(f.read_text(encoding="utf-8")))
        except Exception as e:  # noqa: BLE001
            print(f"!! site/home.json を読めませんでした({e})。既定値で生成します")
    return cfg


def load_oyaku(root: Path) -> dict:
    """site/oyakudachi.json(お役立ちツールボックスの表の一覧)を読む。無ければ空"""
    f = root / "site" / "oyakudachi.json"
    cfg = dict(OYAKU)
    if f.exists():
        try:
            cfg.update(json.loads(f.read_text(encoding="utf-8")))
        except Exception as e:  # noqa: BLE001
            print(f"!! site/oyakudachi.json を読めませんでした({e})。表なしで生成します")
    return cfg


# 重要とみなす項目(見出しにこれらを含む改訂はマークする)
IMPORTANT_KEYS = ["警告", "禁忌", "効能", "用法", "重要な基本的注意", "特定の背景",
                  "相互作用", "副作用", "過量投与", "適用上の注意", "組成"]

WEEKDAYS = "月火水木金土日"


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def fmt_date(d: str) -> str:
    y, m, dd = d.split("-")
    wd = WEEKDAYS[datetime(int(y), int(m), int(dd)).weekday()]
    return f"{y}年{int(m)}月{int(dd)}日({wd})"


def fmt_date_short(d: str) -> str:
    """「最近の日付」の一覧用の短い形(12/9(水))。2026-12-09 指示: スマホで一覧が長くならないように"""
    y, m, dd = d.split("-")
    wd = WEEKDAYS[datetime(int(y), int(m), int(dd)).weekday()]
    return f"{int(m)}/{int(dd)}({wd})"


def nl2br(s: str) -> str:
    return esc(s).replace("\n", "<br>")


def char_diff(a: str, b: str) -> tuple[str, str]:
    """文字単位の差分を <del>/<ins> 付きHTMLで(before側, after側)"""
    if len(a) + len(b) > 6000:
        return nl2br(a), nl2br(b)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ba, bb = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            ba.append(nl2br(a[i1:i2]))
            bb.append(nl2br(b[j1:j2]))
        elif op == "delete":
            ba.append(f"<del>{nl2br(a[i1:i2])}</del>")
        elif op == "insert":
            bb.append(f"<ins>{nl2br(b[j1:j2])}</ins>")
        else:
            ba.append(f"<del>{nl2br(a[i1:i2])}</del>")
            bb.append(f"<ins>{nl2br(b[j1:j2])}</ins>")
    return "".join(ba), "".join(bb)


def is_important(path) -> bool:
    top = path[0] if path else ""
    return any(k in top for k in IMPORTANT_KEYS)


def entry_important(u: dict) -> bool:
    """1件(添付文書1つ)に「安全性・用法など重要項目の改訂」が含まれるか(改訂マーク+差分の両方を見る)"""
    imp = any(is_important(r.get("path") or []) for r in (u.get("revised") or []))
    if (u.get("diff") or {}).get("changes"):
        imp = imp or any(is_important((c.get("path") or "").split(" > ")) for c in u["diff"]["changes"])
    return imp


def _rfc822(stamp: str) -> str:
    """'2026-12-05 06:30:45'(JST)→ RSSの日付書式 'Sat, 05 Dec 2026 06:30:45 +0900'"""
    try:
        t = datetime.strptime(stamp[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        t = datetime.strptime(stamp[:10], "%Y-%m-%d")
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    mons = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{days[t.weekday()]}, {t.day:02d} {mons[t.month - 1]} {t.year} {t:%H:%M:%S} +0900"


def render_feed(days: list[dict]) -> str:
    """添付文書更新情報のRSS(1日=1件。2026-12-06 アナログマンさんの選択「A」)。
    日付は「データの時刻」から作る(中身が同じなら出力も同じ→無駄なコミットが出ない)。
    PMDAが夜に行を足して同じ日の中身が増えても、guid(その日のページのURL)が同じなので1件のまま書き換わる"""
    watch_url = SITE_URL + "watch/"
    items = []
    for d in days:
        ups = d.get("updates") or []
        dels = d.get("deletes") or []
        if not ups and not dels:
            continue   # 中身が空の日は載せない
        if len(items) >= FEED_DAYS:
            break
        imps = [entry_important(u) for u in ups]
        n_upd = sum(1 for u in ups if u.get("reason") == "更新")
        n_new = sum(1 for u in ups if u.get("reason") == "新規")
        n_imp = sum(imps)
        counts = []   # 0件の項目は書かない(「更新0・新規0」は見づらいため)
        if n_upd:
            counts.append(f"更新{n_upd}")
        if n_new:
            counts.append(f"新規{n_new}")
        if len(ups) - n_upd - n_new:
            counts.append(f"その他{len(ups) - n_upd - n_new}")
        if dels:
            counts.append(f"削除{len(dels)}")
        if n_imp:
            counts.append(f"⚠重要{n_imp}")
        md = d["date"].split("-")
        title = f"{int(md[1])}/{int(md[2])} の添付文書更新({'・'.join(counts)})"
        link = f"{watch_url}days/{d['date']}.html"
        # 本文(HTML)。⚠重要項目つきを先頭に、あとは掲載順
        body = [f"<p>{esc(fmt_date(d['date']))} の更新: {esc('・'.join(counts))}</p>"]
        if ups:
            body.append("<ul>")
            for i in sorted(range(len(ups)), key=lambda i: (not imps[i], i)):
                u = ups[i]
                t = " / ".join((u.get("meta") or {}).get("brands") or []) or u.get("brand", "")
                body.append(f"<li>{'⚠ ' if imps[i] else ''}{esc(t)}({esc(u.get('reason', ''))})"
                            + (f" — {esc(u.get('company'))}" if u.get("company") else "") + "</li>")
            body.append("</ul>")
        if dels:
            body.append("<p>削除: " + "、".join(esc(x.get("brand") or "") for x in dels) + "</p>")
        body.append(f'<p><a href="{esc(link)}">この日の改訂箇所・差分を見る</a></p>')
        stamp = d.get("created_at") or d["date"]
        items.append(f"""  <item>
    <title>{esc(title)}</title>
    <link>{esc(link)}</link>
    <guid isPermaLink="true">{esc(link)}</guid>
    <pubDate>{_rfc822(stamp)}</pubDate>
    <description>{esc("".join(body))}</description>
  </item>""")
    stamps = [d.get("updated_at") or d.get("created_at") or "" for d in days]
    last = max(stamps) if any(stamps) else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{esc(WATCH_TITLE)}({esc(HOME_TITLE)})</title>
  <link>{esc(watch_url)}index.html</link>
  <atom:link href="{esc(watch_url)}feed.xml" rel="self" type="application/rss+xml"/>
  <description>PMDAに掲載された医療用医薬品の添付文書の更新を、1日ごとにまとめてお知らせします(個人運営の非公式サイト。出典: PMDA)。</description>
  <language>ja</language>
""" + (f"  <lastBuildDate>{_rfc822(last)}</lastBuildDate>\n" if last else "") + "\n".join(items) + """
</channel>
</rss>
"""


def path_html(path) -> str:
    if not path:
        return '<span class="path">(見出しなし)</span>'
    return '<span class="path">' + " › ".join(esc(p) for p in path) + "</span>"


# ---------------------------------------------------------------- ページ共通
def scan_tools(docs: Path) -> list[dict]:
    """docs/tools/*.html を見て [{file, title, desc}] を返す(先頭が _ のファイルは除外)"""
    out = []
    tdir = docs / "tools"
    if not tdir.exists():
        return out
    for f in sorted(tdir.glob("*.html")):
        if f.name.startswith("_"):
            continue
        txt = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"<title>(.*?)</title>", txt, flags=re.S | re.I)
        title = html.unescape(m.group(1)).split("|")[0].strip() if m else f.stem
        m2 = re.search(r'<meta\s+name="description"\s+content="(.*?)"', txt, flags=re.S | re.I)
        desc = html.unescape(m2.group(1)).strip() if m2 else ""
        m3 = re.search(r'<meta\s+name="tile-emoji"\s+content="(.*?)"', txt, flags=re.S | re.I)   # 機能タイルのアイコン
        # 並び順(2026-11-26 ビソノ換算表で追加): <meta name="tool-order" content="900"> のように書くと、
        # 数字の小さい順に並ぶ(書かなければ100=ファイル名順)。使用頻度の低いツールは大きい数字で下へ
        m4 = re.search(r'<meta\s+name="tool-order"\s+content="(\d+)"', txt, flags=re.S | re.I)
        # しまう場所(2026-12-16 追加): <meta name="tool-group" content="sonota"> と書くと、メニューとトップのタイルには
        # 出さず、「その他」のページ(docs/sonota/)の中に並べる。書かなければ今までどおりメニューとタイルに出る。
        # content="oyaku" なら、お役立ちツールボックス(薬以外)のタイルとメニューに並べる(2026-12-23 追加)
        m5 = re.search(r'<meta\s+name="tool-group"\s+content="(.*?)"', txt, flags=re.S | re.I)
        out.append({"file": f.name, "title": title, "desc": desc,
                    "emoji": html.unescape(m3.group(1)).strip() if m3 else "",
                    "order": int(m4.group(1)) if m4 else 100,
                    "group": m5.group(1).strip() if m5 else ""})
    out.sort(key=lambda t: (t["order"], t["file"]))
    return out


def main_tools(tools: list[dict]) -> list[dict]:
    """薬剤師ツールボックスのメニューとタイルに直接出すツール(「その他」と「お役立ち」に入れたものを除く)"""
    return [t for t in tools if t.get("group") not in ("sonota", "oyaku")]


def oyaku_tools(tools: list[dict]) -> list[dict]:
    """お役立ちツールボックスに入れるツール(2026-12-23 追加。<meta name="tool-group" content="oyaku"> と書いたHTML)"""
    return [t for t in tools if t.get("group") == "oyaku"]


def menu_name(title: str) -> str:
    """ヘッダーのメニューの名前。スマホでは「ツールボックス」を隠して短くする(2つ並べても1段に入るように)"""
    head, sep, tail = title.partition("ツールボックス")
    return f'{esc(head)}<span class="mlong">{sep}{esc(tail)}</span>' if head and sep else esc(title)


def top_nav(rel: str, tools: list[dict], up: str = TOOLBOX_HOME, panel: bool = True, home: str = TOOLBOX_HOME) -> str:
    """rel: docs/ ルートへの相対パス。全ページ共通のヘッダー。
    「💊 薬剤師ツールボックス ▾」をクリックすると中の機能がプルダウンで出る(機能が増えても横に伸びない)。
    メニューの外をクリックすると閉じる(assets/nav.js)。
    トップ以外のページには「← ひとつもどる」「パネル一覧」の段も付ける(2026-12-17 依頼。ヘッダーごと上に残るので、下まで見ていても押せる)。
    2026-12-18: トップがカテゴリのパネルだけになったので、「パネル一覧」の行き先は薬剤師ツールボックスのトップ(TOOLBOX_HOME)。
    ファーマビットのトップへは左上の「🏠 ファーマビット」から行く。
    up: 前のページが無いとき(ブックマークや検索から直接来たとき)に「ひとつもどる」で行く先(docs/ ルートから)
    panel: False にすると「パネル一覧」ボタンを出さない(パネル一覧のページ自身で使う)
    home: 「パネル一覧」ボタンの行き先=そのページのカテゴリのトップ(薬=TOOLBOX_HOME/お役立ち=OYAKU_HOME)"""
    tool_links = "".join(f'<a class="sub" href="{rel}tools/{t["file"]}">{esc(t["title"])}</a>' for t in main_tools(tools)) \
        or '<span class="sub small">(準備中)</span>'
    toolbox_menu = f"""<details class="menu"><summary>💊 {menu_name(SITE_TITLE)} ▾</summary><div class="dd">
      <a class="head" href="{rel}{TOOLBOX_HOME}">💊 {SITE_TITLE} トップ</a>
      <a class="head" href="{rel}watch/index.html">📄 {WATCH_TITLE}</a>
      <a class="sub" href="{rel}watch/archive.html">バックナンバー</a>
      <a class="sub" href="{rel}watch/search.html">検索</a>
      <a class="head" href="{rel}tenpu/index.html">📕 {TENPU_TITLE}</a>
      <a class="head" href="{rel}if/index.html">📘 {IF_TITLE}</a>
      <a class="head" href="{rel}shikibetsu/index.html">🔎 {SHIKI_TITLE}</a>
      <a class="head" href="{rel}fukusayo/index.html">📊 {FUKU_TITLE}</a>
      <a class="head" href="{rel}yakuri/index.html">🧬 {YAKURI_TITLE}</a>
      <a class="head" href="{rel}touseki/index.html">🩸 {TOUSEKI_TITLE}</a>
      <a class="head" href="{rel}shujutsu/index.html">🏥 {SHUJUTSU_TITLE}</a>
      <a class="head" href="{rel}zouei/index.html">💉 {ZOUEI_TITLE}</a>
      <span class="head">🧮 ツール</span>
      {tool_links}
      <a class="head" href="{rel}juutoku/index.html">🚨 {JUUTOKU_TITLE}</a>
      <a class="head" href="{rel}kyokyu/index.html">📦 {KYOKYU_TITLE}</a>
      <a class="head" href="{rel}heiyo/index.html">🚫 {HEIYO_TITLE}</a>
      <a class="head" href="{rel}sonota/index.html">🗂️ {SONOTA_TITLE}</a>
    </div></details>"""
    # カテゴリごとにプルダウンを1個ずつ(2026-08-25 の決まり)。2つ目=お役立ちツールボックス
    oyaku_links = "".join(f'<a class="sub" href="{rel}oyakudachi/{esc(it["key"])}.html">{esc(it.get("emoji") or "📋")} {esc(it["title"])}</a>'
                          for it in OYAKU["items"])
    oyaku_links += "".join(f'<a class="sub" href="{rel}tools/{t["file"]}">{esc(t["emoji"] or "🔧")} {esc(t["title"])}</a>' for t in oyaku_tools(tools))
    oyaku_links = oyaku_links or '<span class="sub small">(準備中)</span>'
    oyaku_menu = f"""<details class="menu"><summary>{esc(OYAKU["emoji"])} {menu_name(OYAKU["title"])} ▾</summary><div class="dd">
      <a class="head" href="{rel}{OYAKU_HOME}">{esc(OYAKU["emoji"])} {esc(OYAKU["title"])} トップ</a>
      {oyaku_links}
    </div></details>"""
    panel_btn = f"""
    <a class="bk" id="gopanel" href="{rel}{home}"><svg viewBox="0 0 14 14" width="14" height="14" aria-hidden="true"><path fill="currentColor" d="M0 0h6v6H0zM8 0h6v6H8zM0 8h6v6H0zM8 8h6v6H8z"/></svg> {PANEL_LABEL}</a>""" if panel else ""
    backbar = f"""
  <div class="backbar">
    <a class="bk" id="goback" href="{rel}{up}"><span aria-hidden="true">←</span> ひとつもどる</a>{panel_btn}
  </div>""" if rel else ""
    return f"""<header class="top">
  <a class="brand" href="{rel}index.html">🏠 {HOME_TITLE}</a>
  <nav class="topnav">
    {toolbox_menu}
    {oyaku_menu}
  </nav>{backbar}
</header>"""


TILE_ICON_DIR = Path(__file__).resolve().parent.parent / "docs" / "assets" / "tiles"   # 機能タイルのドット絵(scripts/make_tile_icons.py が作る)
TILE_HUE_START = 205   # 機能タイルの1枚目(添付文書更新情報)の色相(0=赤 60=黄 120=緑 205=水色 270=紫)。2枚目以降は均等にずれる
THEME_COLOR = "#2a62b8"   # スマホのアドレスバー等の色(style.css の --acc と同じ)。アイコンの青も scripts/make_icons.py で同じ色


def head_extra(rel: str) -> str:
    """ホーム画面に追加したときのアイコン・名前(manifest)とタブ用アイコン。全生成ページの <head> に入れる。
    手作りページ(tools/)には nav.js が同じものを差し込む(アイコン画像は scripts/make_icons.py で作って docs/assets/ に置く)"""
    return (f'<link rel="icon" href="{rel}assets/icon-32.png" type="image/png">\n'
            f'<link rel="apple-touch-icon" href="{rel}assets/apple-touch-icon.png">\n'
            f'<link rel="manifest" href="{rel}manifest.webmanifest">\n'
            f'<link rel="alternate" type="application/rss+xml" title="{esc(WATCH_TITLE)}(RSS)" href="{rel}watch/feed.xml">\n'
            f'<meta name="theme-color" content="{THEME_COLOR}">\n'
            f'<meta name="apple-mobile-web-app-title" content="{esc(HOME_TITLE)}">')


def layout(title: str, body: str, rel: str, nav_days: list[str], current: str | None,
           built_at: str, tools: list[dict], side: bool = True, up: str = TOOLBOX_HOME, panel: bool = True,
           home: str = TOOLBOX_HOME) -> str:
    """rel: このページから docs/ ルートへの相対パス('' / '../' / '../../')
    home: このページのカテゴリのトップ。薬以外(OYAKU_HOME)のときは、免責の文も薬以外用にして、PMDAの出典の行は出さない"""
    med = home == TOOLBOX_HOME
    source = (f"添付文書更新情報の出典: PMDA「過去1週間以内に更新された添付文書情報」および各添付文書XML。データ最終更新: {esc(built_at)}"
              if med else "")
    nav = "".join(
        f'<li><a href="{rel}watch/days/{d}.html"{" class=\"cur\"" if d == current else ""} title="{fmt_date(d)}">{fmt_date_short(d)}</a></li>'
        for d in nav_days[:14]
    )
    aside = f"""<aside class="side">
  <h4>最近の日付</h4>
  <ul class="daylist">{nav}</ul>
  <p class="small"><a href="{rel}watch/archive.html">すべて見る →</a> ｜ <a href="{WEEK_URL}" target="_blank" rel="noopener">PMDA元ページ ↗</a></p>
</aside>""" if side else ""
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{esc(title)}</title>
<link rel="stylesheet" href="{rel}assets/style.css">
{head_extra(rel)}
</head>
<body>
{top_nav(rel, tools, up, panel, home)}
<div class="wrap">
{aside}
<main class="main">
{body}
<footer class="foot">
  <p class="disc">{esc(DISCLAIMER if med else DISCLAIMER_GENERAL)}</p>
  <p>個人運営の非公式サイトです。{source}</p>
</footer>
</main>
</div>
<script src="{rel}assets/nav.js"></script>
</body>
</html>
"""


# ---------------------------------------------------------------- 1件の表示
def render_entry(e: dict) -> tuple[str, bool]:
    """(html, important_flag)"""
    meta = e.get("meta") or {}
    brands = meta.get("brands") or []
    title = " / ".join(brands) if brands else e.get("brand", "")
    reason = e.get("reason", "")
    badge_cls = {"更新": "upd", "新規": "new"}.get(reason, "oth")
    revised = e.get("revised") or []
    diff = e.get("diff")
    imp = any(is_important(r.get("path") or []) for r in revised)
    if diff and diff.get("changes"):
        imp = imp or any(is_important((c.get("path") or "").split(" > ")) for c in diff["changes"])

    rev = meta.get("revision") or {}
    cur, prev = rev.get("current") or {}, rev.get("previous") or {}
    rev_txt = ""
    if cur.get("ym") or cur.get("ver"):
        rev_txt = f"{esc(cur.get('ym') or '')} {esc(cur.get('ver') or '')}".strip()
        if prev.get("ym") or prev.get("ver"):
            rev_txt += f"(前回 {esc(prev.get('ym') or '')} {esc(prev.get('ver') or '')})"

    links = []
    if e.get("pack_url"):
        links.append(f'<a href="{esc(e["pack_url"])}" target="_blank" rel="noopener">PMDAページ</a>')
    if e.get("pdf_url"):
        links.append(f'<a href="{esc(e["pdf_url"])}" target="_blank" rel="noopener">PDF</a>')

    metas = []
    if e.get("company"):
        metas.append(f'<span>🏢 {esc(e["company"])}</span>')
    if meta.get("generic_name"):
        metas.append(f'<span>一般名: {esc(meta["generic_name"])}</span>')
    if meta.get("therapeutic_class"):
        metas.append(f'<span>{esc(meta["therapeutic_class"])}</span>')
    if rev_txt:
        metas.append(f'<span>改訂: {rev_txt}</span>')
    if links:
        metas.append(" ".join(links))

    parts = [f'<article class="entry{" imp" if imp else ""}" id="{esc(e.get("packins_no") or "")}">']
    parts.append(f'<h3><span class="badge {badge_cls}">{esc(reason)}</span> {esc(title)}'
                 + (' <span class="impmark" title="安全性・用法など重要項目の改訂を含む">⚠ 重要項目</span>' if imp else "")
                 + "</h3>")
    parts.append('<div class="meta">' + " ｜ ".join(metas) + "</div>")

    if e.get("error"):
        parts.append(f'<p class="err">⚠ 取得エラー: {esc(e["error"])}(翌朝に自動で再試行します。急ぐ場合はPMDAページを直接ご確認ください)</p>')
    if e.get("note"):
        parts.append(f'<p class="small">ℹ {esc(e["note"])}</p>')

    # 今回改訂箇所
    parts.append("<details open><summary>今回改訂箇所(添付文書内の「＊＊」印)"
                 f" — {len(revised)}件</summary>")
    if revised:
        parts.append('<ul class="rev">')
        for r in revised:
            p = r.get("path") or []
            cls = " imp" if is_important(p) else ""
            parts.append(f'<li class="{cls.strip()}">{path_html(p)}<div class="txt">{nl2br(r.get("text") or "")}</div></li>')
        parts.append("</ul>")
    else:
        if reason == "新規":
            parts.append('<p class="small">新規掲載のため改訂マークはありません。</p>')
        elif (cur.get("ver") or "") == "第1版":
            parts.append('<p class="small">第1版(新しく作成された添付文書)のため改訂マークはありません。</p>')
        else:
            parts.append('<p class="small">改訂マーク(＊＊)は付いていません(版を変えない再掲載・軽微な修正などの可能性)。'
                         "下の差分を参考にしてください。</p>")
    parts.append("</details>")

    # 差分
    if diff is None:
        parts.append('<details><summary>前回取得分との差分 — 初回取得のためなし'
                     "(次にこの添付文書が更新されたときから表示されます)</summary></details>")
    else:
        ch = diff.get("changes") or []
        when = diff.get("prev_seen_date") or diff.get("prev_fetched_at") or ""
        if not ch:
            parts.append(f'<details><summary>前回取得分({esc(when)} / {esc(diff.get("prev_packins_no") or "")})との差分 — 本文に変更なし</summary></details>')
        else:
            parts.append(f'<details open><summary>前回取得分({esc(when)} / {esc(diff.get("prev_packins_no") or "")})との差分 — {len(ch)}箇所</summary>')
            parts.append('<ul class="diff">')
            for c in ch:
                p = (c.get("path") or "").split(" > ") if c.get("path") else []
                cls = "imp" if is_important(p) else ""
                kind = c.get("kind")
                label = {"changed": "変更", "added": "追加", "removed": "削除"}.get(kind, kind)
                parts.append(f'<li class="{cls}"><span class="kind {kind}">{label}</span> {path_html(p)}')
                if kind == "changed":
                    a, b = char_diff(c.get("before") or "", c.get("after") or "")
                    parts.append(f'<div class="before"><span class="lbl">前</span>{a}</div>'
                                 f'<div class="after"><span class="lbl">後</span>{b}</div>')
                elif kind == "added":
                    parts.append(f'<div class="after"><ins>{nl2br(c.get("after") or "")}</ins></div>')
                else:
                    parts.append(f'<div class="before"><del>{nl2br(c.get("before") or "")}</del></div>')
                parts.append("</li>")
            parts.append("</ul></details>")
    parts.append("</article>")
    return "\n".join(parts), imp


def render_day(day: dict) -> str:
    ups = day.get("updates") or []
    dels = day.get("deletes") or []
    n_upd = sum(1 for u in ups if u.get("reason") == "更新")
    n_new = sum(1 for u in ups if u.get("reason") == "新規")
    n_oth = len(ups) - n_upd - n_new
    rendered = [render_entry(u) for u in ups]
    n_imp = sum(1 for _, i in rendered if i)

    out = [f"<h1>{fmt_date(day['date'])} の更新</h1>"]
    out.append('<div class="stats">'
               f'<span class="badge upd">更新 {n_upd}</span> <span class="badge new">新規 {n_new}</span> '
               + (f'<span class="badge oth">その他 {n_oth}</span> ' if n_oth else "")
               + f'<span class="badge del">削除 {len(dels)}</span> '
               + (f'<span class="badge imp">⚠ 重要項目あり {n_imp}</span>' if n_imp else "")
               + "</div>")
    if ups:
        # 目次(重要を先に)。どの薬が更新されたかを毎回見るので、最初から開いておく(タップで閉じる。2026-12-02 指示)
        out.append('<details class="toc" open><summary>この日の一覧(クリックでジャンプ)</summary><ol>')
        order = sorted(range(len(ups)), key=lambda i: (not rendered[i][1], i))
        for i in order:
            u = ups[i]
            meta = u.get("meta") or {}
            t = " / ".join(meta.get("brands") or []) or u.get("brand", "")
            out.append(f'<li><a href="#{esc(u.get("packins_no") or "")}">{esc(t)}</a>'
                       f' <span class="small">{esc(u.get("reason", ""))}{" ⚠" if rendered[i][1] else ""}</span></li>')
        out.append("</ol></details>")
        for i in order:
            out.append(rendered[i][0])
    else:
        out.append("<p>この日は掲載分がありませんでした。</p>")
    if dels:
        out.append("<h2>削除分</h2><table class=\"del\"><tr><th>販売名</th><th>企業名</th><th>理由</th></tr>")
        for d in dels:
            out.append(f"<tr><td>{esc(d.get('brand'))}</td><td>{esc(d.get('company'))}</td><td>{esc(d.get('reason'))}</td></tr>")
        out.append("</table>")
    return "\n".join(out)


# 添付文書更新情報のトップに置く「RSSで受け取る」の箱。ふだんは1行だけ、開くとURL+コピーボタン
RSS_BOX = """<details class="rss"><summary>📡 RSSで受け取る</summary>
<p>RSSリーダー(Feedly・Inoreader など)にこのURLを登録すると、更新があった日に1日1件で届きます。</p>
<div class="rssrow"><input type="text" readonly value="__FEED__" onclick="this.select()">
<button type="button" onclick="var i=this.previousElementSibling;i.select();navigator.clipboard&&navigator.clipboard.writeText(i.value);this.textContent='コピーしました'">コピー</button></div>
</details>
"""


# ---------------------------------------------------------------- 生成
CSS = """
:root{--bg:#fff;--fg:#222;--mut:#666;--line:#e3e3e3;--card:#fafafa;--acc:#2a62b8;--imp:#b8321a;--ins:#e6ffed;--del:#ffeef0;--insfg:#116329;--delfg:#82071e;
  --tap:44px;--thumbm:56px}   /* スマホ用の調整値: --tap=メニュー1項目の高さ(指サイズ) --thumbm=外形図の高さ */
@media (prefers-color-scheme:dark){:root{--bg:#15171a;--fg:#e6e6e6;--mut:#a0a0a0;--line:#333;--card:#1e2125;--acc:#7fb0ff;--imp:#ff8a70;--ins:#12301b;--del:#3a1418;--insfg:#9be3ad;--delfg:#ffb3bb}}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,"Segoe UI","Hiragino Sans","Yu Gothic UI",Meiryo,sans-serif;background:var(--bg);color:var(--fg);line-height:1.6;overflow-wrap:anywhere;-webkit-text-size-adjust:100%}
a{color:var(--acc)}img{max-width:100%}
input[type=search]{-webkit-appearance:none;appearance:none}
details.help{margin:.3rem 0 .6rem}details.help>summary{font-size:.9rem;color:var(--mut);font-weight:600;cursor:pointer;list-style:none}details.help>summary::-webkit-details-marker{display:none}
details.help>summary::after{content:" ▾"}details.help[open]>summary::after{content:" ▴"}details.help>p{margin:.2rem 0}
@media (min-width:__MOBILE1__px){details.help[open]>summary{display:none}}   /* PCでは説明文を最初から開いて見出しは出さない(nav.jsが open にする) */
.top{display:flex;flex-wrap:wrap;gap:.5rem 1rem;align-items:center;padding:.6rem 1rem;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--bg);z-index:5}
.brand{font-weight:700;text-decoration:none;color:var(--fg);font-size:1.1rem}
.topnav a{margin-right:.9rem;text-decoration:none}
.backbar{flex:0 0 100%;display:flex;gap:.5rem}html{scroll-padding-top:6.5rem}   /* もどる・トップの段。scroll-padding は、ページ内リンクの行き先がヘッダーに隠れないように */
.bk{display:inline-flex;align-items:center;gap:.35rem;min-height:2.2rem;padding:.2rem .8rem;border:1px solid var(--line);border-radius:.5rem;background:var(--card);color:var(--acc);font-size:.92rem;font-weight:600;text-decoration:none;white-space:nowrap}.bk:hover{border-color:var(--acc)}
.wrap{display:flex;gap:1.5rem;max-width:1200px;margin:0 auto;padding:1rem}
.side{flex:0 0 200px}.side h4{margin:.2rem 0 .4rem}.daylist{list-style:none;padding:0;margin:0}.daylist li{margin:.15rem 0}.daylist a.cur{font-weight:700}
.main{flex:1;min-width:0}
h1{font-size:1.5rem;margin:.2rem 0 .6rem}h2{font-size:1.2rem;margin-top:2rem}h3{font-size:1.05rem;margin:0 0 .3rem}
.badge{display:inline-block;padding:.05rem .5rem;border-radius:.6rem;font-size:.8rem;color:#fff;background:#888;vertical-align:middle}
.badge.upd{background:#2a62b8}.badge.new{background:#1f8f4e}.badge.del{background:#777}.badge.oth{background:#a06a00}.badge.imp{background:var(--imp)}
.stats{margin:.3rem 0 1rem}
ul.uplist{list-style:none;padding:0;margin:.4rem 0}ul.uplist li{margin:.35rem 0;padding-left:.2rem;line-height:1.5}
ul.uplist .badge{margin-right:.35rem}
details.more>summary{font-size:.9rem;color:var(--mut);font-weight:600;margin:.4rem 0}
.entry{border:1px solid var(--line);border-radius:.6rem;padding:.8rem 1rem;margin:1rem 0;background:var(--card)}
.entry.imp{border-left:5px solid var(--imp)}
.impmark{color:var(--imp);font-size:.85rem;font-weight:600}
.meta{font-size:.85rem;color:var(--mut);margin-bottom:.5rem}
details{margin:.4rem 0}summary{cursor:pointer;font-weight:600}
ul.rev,ul.diff{padding-left:1.1rem}ul.rev li,ul.diff li{margin:.5rem 0;padding:.4rem .6rem;border-left:3px solid var(--line);background:var(--bg);border-radius:.3rem}
ul.rev li.imp,ul.diff li.imp{border-left-color:var(--imp)}
.path{font-weight:600;font-size:.9rem}.txt{white-space:normal;margin-top:.2rem;font-size:.95rem}
.kind{font-size:.75rem;color:#fff;background:#888;padding:0 .4rem;border-radius:.4rem;margin-right:.3rem}.kind.changed{background:#a06a00}.kind.added{background:#1f8f4e}.kind.removed{background:#b8321a}
.before,.after{margin:.25rem 0;padding:.3rem .5rem;border-radius:.3rem;font-size:.93rem}.before{background:var(--del)}.after{background:var(--ins)}
.lbl{display:inline-block;font-size:.75rem;color:var(--mut);margin-right:.4rem}
ins{background:var(--ins);color:var(--insfg);text-decoration:none;font-weight:600}del{background:var(--del);color:var(--delfg)}
.err{color:var(--imp)}.small{font-size:.85rem;color:var(--mut)}
table.del,table.arch{border-collapse:collapse;width:100%;font-size:.92rem}table.del td,table.del th,table.arch td,table.arch th{border:1px solid var(--line);padding:.3rem .5rem;text-align:left}
.toc ol{margin:.3rem 0;padding-left:1.4rem}
details.rss{margin:.2rem 0 .8rem}details.rss>summary{cursor:pointer;color:var(--acc);font-weight:600;font-size:.9rem}details.rss>p{margin:.3rem 0;font-size:.85rem;color:var(--mut)}
.rssrow{display:flex;gap:.4rem;max-width:600px}.rssrow input{flex:1;min-width:0;font-size:.85rem;padding:.35rem .5rem;border:1px solid var(--line);border-radius:.4rem;background:var(--bg);color:var(--fg)}
.rssrow button{font-size:.85rem;padding:.35rem .8rem;border:1px solid var(--acc);border-radius:.4rem;background:var(--acc);color:var(--bg);font-weight:600;cursor:pointer;white-space:nowrap}
.foot{margin-top:3rem;font-size:.8rem;color:var(--mut);border-top:1px solid var(--line);padding-top:.6rem}
.foot .disc{color:var(--fg);font-weight:600}   /* 免責の文言(DISCLAIMER)は少しだけ目立たせる */
#q{width:100%;max-width:500px;font-size:1rem;padding:.4rem .6rem;border:1px solid var(--line);border-radius:.4rem;background:var(--bg);color:var(--fg)}
.hit{padding:.4rem 0;border-bottom:1px solid var(--line)}
.ifbar{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;margin:.4rem 0}.ifbar #q{flex:1 1 280px;max-width:560px}.ifbar form{margin:0}
.btn{font-size:.9rem;padding:.45rem .8rem;border:1px solid var(--acc);border-radius:.4rem;background:var(--bg);color:var(--acc);cursor:pointer;white-space:nowrap}.btn:hover{background:var(--card)}
.ifa{font-weight:600;font-size:1.02rem;text-decoration:none}.ifa:hover{text-decoration:underline}.ifmulti{margin-top:.15rem}
.codes{font-size:.95rem}.codes b{background:var(--ins);color:var(--insfg);padding:0 .15rem;border-radius:.2rem}
.thumbs{display:flex;flex-wrap:wrap;gap:.3rem;margin:.25rem 0 .2rem;align-items:flex-start}
.thumb{display:inline-block;background:#fff;border:1px solid var(--line);border-radius:.3rem;padding:2px;line-height:0;cursor:zoom-in}.thumb:hover{border-color:var(--acc)}
.thumb.ic{border:2px solid var(--imp)}
.thumb img{height:48px;width:auto;max-width:140px;object-fit:contain;display:block;image-rendering:auto}
.thumb.big{cursor:zoom-out;max-width:100%}.thumb.big img{height:160px;max-width:min(480px,100%)}
.histhead{margin:.9rem 0 .1rem;font-weight:600;font-size:.95rem}
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.3rem 0}
.chip{display:inline-flex;align-items:center;gap:.35rem;border:1px solid var(--line);border-radius:1rem;padding:.15rem .7rem;background:var(--card);cursor:pointer;font-size:.9rem}
.chip:hover{border-color:var(--acc)}.chip a{text-decoration:none}
.chip .x{color:var(--mut);cursor:pointer}.chip .x:hover{color:var(--imp)}
.menu{display:inline-block;position:relative;margin-right:.9rem}.menu summary{font-weight:400;color:var(--acc);list-style:none}.menu summary::-webkit-details-marker{display:none}
.menu .dd{position:absolute;top:1.6rem;left:0;background:var(--bg);border:1px solid var(--line);border-radius:.4rem;padding:.5rem .9rem;min-width:15rem;box-shadow:0 4px 14px rgba(0,0,0,.12);z-index:9;white-space:nowrap}.menu .dd a{display:block;margin:.2rem 0}
.menu .dd .head{display:block;margin:.45rem 0 .1rem;font-weight:600}.menu .dd span.head{color:var(--mut)}.menu .dd .sub{display:block;margin:.15rem 0 .15rem 1.2rem}.menu summary:hover{text-decoration:underline}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:.8rem;margin:.6rem 0 1.2rem}
.card{display:block;border:1px solid var(--line);border-radius:.6rem;padding:.8rem 1rem;background:var(--card);text-decoration:none;color:var(--fg)}.card:hover{border-color:var(--acc)}.card b{color:var(--acc)}.card .small{display:block;margin-top:.2rem}.card.big{padding:1.2rem 1.2rem;font-size:1.05rem}.card.big b{font-size:1.2rem}
/* ---- ツールボックスの項目枠(1項目=1枠。render_toolbox の _box)。枠線の色は --boxline の1か所で変える ---- */
:root{--boxline:#d3d9e2}
@media (prefers-color-scheme:dark){:root{--boxline:#3a4048}}
.box{border:1px solid var(--boxline);border-radius:.7rem;padding:.1rem 1.1rem .9rem;margin:1rem 0;background:var(--card)}
.box>h2{margin:.7rem 0 .4rem}.box>:last-child{margin-bottom:0}.box .card{background:var(--bg)}
/* ---- 機能タイル(ホーム・ツールボックスのトップ。feature_tiles)。タイルの大きさは --tile(PC) / --tilem(スマホ) の1か所で変える ---- */
:root{--tile:124px;--tilem:96px;--tile-s:85%;--tile-l:90%;--tile-ls:72%;--tile-sd:32%;--tile-ld:24%;--tile-lsd:38%}   /* 色: s=鮮やかさ l=明るさ ls=枠線の明るさ(dが付くほうは暗い画面用) */
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(var(--tile),1fr));gap:.75rem;margin:.8rem 0 1.4rem}
.tile{display:flex;flex-direction:column;align-items:center;gap:.35rem;padding:1rem .35rem .8rem;border:1px solid var(--boxline);border-radius:1rem;background:var(--card);color:var(--fg);text-decoration:none;text-align:center;line-height:1.3}
.tile:hover{border-color:var(--acc);text-decoration:none}.tile:active{transform:scale(.97)}
.tile .ico{font-size:calc(var(--tile) * .36);line-height:1.1}
.tile .pix{display:block;width:calc(16px * var(--pix));height:calc(16px * var(--pix));image-rendering:pixelated;image-rendering:crisp-edges}   /* ドット絵(16×16)を --pix 倍に。整数にするとマス目がにじまない */
:root{--pix:3}
.tile .nm{font-size:.86rem;font-weight:600;word-break:auto-phrase}
.tile .tb{display:inline-block;font-size:.7rem;font-weight:600;line-height:1.5;padding:0 .5rem;border-radius:1rem;background:var(--acc);color:#fff}
.tile .tb.imp{background:var(--imp)}
@media (prefers-color-scheme:dark){.tile .tb{color:#111}}
.tile[style*="--h"]{background:hsl(var(--h) var(--tile-s) var(--tile-l));border-color:hsl(var(--h) var(--tile-s) var(--tile-ls));color:#222}
.tile[style*="--h"]:hover{border-color:var(--acc)}
@media (prefers-color-scheme:dark){.tile[style*="--h"]{background:hsl(var(--h) var(--tile-sd) var(--tile-ld));border-color:hsl(var(--h) var(--tile-sd) var(--tile-lsd));color:var(--fg)}}
/* お役立ちツールボックスの「1枚の表」。PCでの最大の幅は --sheet の1か所 */
:root{--sheet:1000px}.sheet{display:block;max-width:var(--sheet);cursor:zoom-in}.sheet img{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:.6rem}
.sheetbar{display:flex;flex-wrap:wrap;gap:.5rem;margin:.5rem 0 .8rem}.sheetbar .btn{text-decoration:none}
h2.tileh{margin:1rem 0 .2rem;font-size:1.1rem}
.calc{max-width:640px}.calc label{display:block;margin:.6rem 0 .2rem;font-weight:600}.calc input,.calc select{font-size:1rem;padding:.35rem .5rem;border:1px solid var(--line);border-radius:.4rem;background:var(--bg);color:var(--fg);width:100%;max-width:320px}
.calc .result{margin-top:1rem;padding:.8rem 1rem;border-radius:.5rem;background:var(--card);border:1px solid var(--line);font-size:1.05rem}.calc .result b{font-size:1.3rem}
/* ---- 術前休薬・禁忌チェック: 区分の色は --k0(禁忌) --k1(手術時の対応あり) --k2(その他)、該当文のマーカーは --hl ---- */
:root{--k0:#b8321a;--k1:#a06a00;--k2:#777;--hl:#fff3b0}
@media (prefers-color-scheme:dark){:root{--k0:#ff8a70;--k1:#e0a83a;--k2:#999;--hl:#4d4413}}
.tiers{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:.5rem 0}
.tierbtn{font-size:.9rem;padding:.3rem .8rem;border:1px solid var(--line);border-radius:1rem;background:var(--bg);color:var(--mut);cursor:pointer}
.tierbtn.on{color:#fff;border-color:transparent}.tierbtn.on.k0{background:#b8321a}.tierbtn.on.k1{background:#a06a00}.tierbtn.on.k2{background:#777}.tierbtn.on.k3{background:#2a62b8}
.tiers select{font-size:.9rem;padding:.3rem .4rem;border:1px solid var(--line);border-radius:.4rem;background:var(--bg);color:var(--fg);margin-left:auto}
.badge.k0{background:#b8321a}.badge.k1{background:#a06a00}.badge.k2{background:#777}.badge.k3{background:#2a62b8}
/* ---- 供給状況検索(kyokyu)。出荷対応の色: s1=通常出荷(緑) s2=限定出荷(橙) s5=供給停止(赤) ---- */
.badge.s1{background:#1f8f4e}.badge.s2{background:#c46a00}.badge.s5{background:#b8321a}
.tierbtn.on.kk{background:var(--acc)}.tierbtn.on.s2{background:#c46a00}
.kyo .why{margin-top:.15rem}
.sjname{font-size:1.05rem}
.sjh{margin:.35rem 0 .35rem .1rem;padding:.1rem 0 .1rem .6rem;border-left:4px solid var(--k2);font-size:.95rem}
.sjh.k0{border-left-color:var(--k0)}.sjh.k1{border-left-color:var(--k1)}.sjh.k3{border-left-color:var(--acc)}
.sjh mark{background:var(--hl);color:inherit;padding:0 .1rem;border-radius:.2rem}
.sjb{color:var(--mut)}
.sjbr a{display:inline-block;margin:.1rem .8rem .1rem 0;font-size:.9rem}
/* ---- 副作用検索: 帯の色は高い順に --f3(5%以上) --f2(1%以上) --f1(1%未満) --f0(頻度不明) ---- */
:root{--f3:#b8321a;--f2:#c46a12;--f1:#2a62b8;--f0:#888}
@media (prefers-color-scheme:dark){:root{--f3:#ff8a70;--f2:#f0a650;--f1:#7fb0ff;--f0:#999}}
.fkopen{font-weight:600;font-size:1.02rem;text-decoration:none;cursor:pointer}.fkopen:hover{text-decoration:underline}
.fkbody{margin:.4rem 0 .2rem}.fksrc{display:block;margin:.1rem 0}.yrlinks .fksrc a{display:inline;padding:0}
.fkband{margin:.45rem 0;padding:.1rem 0 .1rem .7rem;border-left:4px solid var(--f0)}
.fkband>.fkf{font-weight:700;color:var(--f0);font-size:1rem}.fkband>summary.fkf{list-style:none}.fkband>summary.fkf::-webkit-details-marker{display:none}
.fkband>summary.fkf::after{content:" ▾";font-weight:400}.fkband[open]>summary.fkf::after{content:" ▴"}
.fkband.l3{border-left-color:var(--f3)}.fkband.l3>.fkf{color:var(--f3)}.fkband.l2{border-left-color:var(--f2)}.fkband.l2>.fkf{color:var(--f2)}
.fkband.l1{border-left-color:var(--f1)}.fkband.l1>.fkf{color:var(--f1)}
.fkband ul{list-style:none;padding:0;margin:.15rem 0}.fkband li{margin:.2rem 0;font-size:.95rem}
.fkcat{display:inline-block;font-size:.78rem;color:var(--mut);border:1px solid var(--line);border-radius:.6rem;padding:0 .45rem;margin-right:.35rem;vertical-align:.08rem}
.fkser{display:inline-block;font-size:.78rem;color:#fff;background:var(--imp);border-radius:.6rem;padding:0 .45rem;margin-right:.35rem;vertical-align:.08rem}
.fklb{font-size:.8rem;color:var(--mut)}
/* 副作用検索の切り替え(薬から/副作用から)と、逆引きの結果 */
.fkmode{display:flex;gap:0;margin:.3rem 0 .5rem;border:1px solid var(--acc);border-radius:.5rem;overflow:hidden;width:max-content;max-width:100%}
.fkmode button{font:inherit;font-size:.95rem;padding:.45rem 1rem;border:0;background:var(--bg);color:var(--acc);cursor:pointer}
.fkmode button+button{border-left:1px solid var(--acc)}.fkmode button.on{background:var(--acc);color:var(--bg);font-weight:700}
.ifbar[hidden],.ckin[hidden]{display:none}
.ckin{display:grid;gap:.3rem;margin:.2rem 0 .5rem;max-width:560px}.ckin label{font-size:.9rem;font-weight:700;margin-top:.2rem}
.ckin textarea,.ckin input{font:inherit;font-size:1rem;width:100%;box-sizing:border-box;padding:.45rem .6rem;border:1px solid var(--line);border-radius:.4rem;background:var(--bg);color:var(--fg);resize:vertical}
.ckdrug{margin:.6rem 0 .9rem;padding:.45rem .8rem .2rem;border:1px solid var(--line);border-radius:.5rem}.ckh{font-weight:700;font-size:1.05rem;margin-bottom:.15rem}
.ckg{margin:.4rem 0 .5rem;padding-left:.7rem;border-left:4px solid var(--line)}.ckg.yes{border-left-color:var(--imp)}.ckg.part{border-left-color:var(--f2)}
.ckv{font-weight:700}.ckv.yes{color:var(--imp)}.ckv.part{color:var(--f2)}.ckv.no{color:var(--mut)}.ckg .small mark{background:var(--hl);color:inherit;padding:0 .1rem;border-radius:.2rem}
.cklab{font-size:.9rem;font-weight:700;margin-top:.2rem}#cqs{display:grid;gap:.35rem}
.ckrow{display:flex;gap:.35rem;align-items:center;position:relative}.ckrow .cqi{flex:1 1 auto;min-width:0}
.cksug{position:absolute;top:100%;left:0;right:2.6rem;z-index:20;margin:.15rem 0 0;padding:.2rem 0;list-style:none;background:var(--bg);border:1px solid var(--acc);border-radius:.4rem;box-shadow:0 4px 14px rgba(0,0,0,.25);max-height:min(60vh,22rem);overflow-y:auto}
.cksug[hidden]{display:none}.cksug li{display:flex;align-items:center;gap:.5rem;padding:.5rem .7rem;min-height:var(--tap,2.2rem);box-sizing:border-box;cursor:pointer}
.cksug li.on,.cksug li:hover{background:var(--card)}.cksug .sn{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}
.cksug .sk{flex:0 0 auto;font-size:.75rem;color:var(--mut);border:1px solid var(--line);border-radius:.6rem;padding:0 .45rem}.cksug .sc{flex:0 0 auto;font-size:.8rem;color:var(--mut)}
.ckdel{font:inherit;flex:0 0 auto;width:2.2rem;height:2.2rem;border:1px solid var(--line);border-radius:.4rem;background:var(--bg);color:var(--mut);cursor:pointer}
.ckadd{font:inherit;font-size:.92rem;justify-self:start;padding:.35rem .9rem;border:1px dashed var(--acc);border-radius:.4rem;background:var(--bg);color:var(--acc);cursor:pointer}
.ckp{display:block;padding:.25rem 0}.sjbr .ckp a{display:inline;padding:0;margin:0}
.aeopts[hidden]{display:none}.aeopts{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem;align-items:center;margin:.2rem 0 .4rem;font-size:.92rem}.aeopts select{font:inherit;padding:.15rem .3rem}
.fkbadge{display:inline-block;font-size:.78rem;font-weight:700;color:#fff;background:var(--f0);border-radius:.6rem;padding:0 .5rem;margin-right:.35rem;vertical-align:.08rem}
.fkbadge.l3{background:var(--f3)}.fkbadge.l2{background:var(--f2)}.fkbadge.l1{background:var(--f1)}
.fkdesc{margin:.35rem 0 .6rem;padding-left:.7rem;border-left:3px solid var(--line)}.fkdh{font-weight:700;font-size:.92rem;color:var(--mut)}
ul.fkrows{list-style:none;padding:0;margin:.15rem 0}ul.fkrows li{margin:.2rem 0;font-size:.95rem}
.fkopen~.small mark,ul.fkrows mark{background:var(--hl);color:inherit;padding:0 .1rem;border-radius:.2rem}
/* ---- 薬理作用検索: 見出しの深さ .yr1(18.1 など)〜.yr3、作用機序の枠の色は --acc ---- */
.yrsec{margin:.5rem 0;padding:.1rem 0 .1rem .7rem;border-left:4px solid var(--line)}.yrsec.moa{border-left-color:var(--acc)}
.yrsec>.yr1{font-weight:700;font-size:1rem;margin:.1rem 0 .2rem}.yrsec.moa>.yr1{color:var(--acc)}
.yrsec>summary.yr1{list-style:none}.yrsec>summary.yr1::-webkit-details-marker{display:none}
.yrsec>summary.yr1::after{content:" ▾";font-weight:400;color:var(--mut)}.yrsec[open]>summary.yr1::after{content:" ▴"}
.yr2{font-weight:600;font-size:.95rem;margin:.45rem 0 .1rem}.yr3{font-weight:600;font-size:.9rem;margin:.35rem 0 .1rem .6rem;color:var(--mut)}
.yrsec p{margin:.2rem 0;font-size:.95rem}.yrsec ul{margin:.2rem 0;padding-left:1.2rem;font-size:.95rem}
.yrsec .yrn,.yrsec .yrg{font-size:.85rem;color:var(--mut)}
table.yrt{border-collapse:collapse;margin:.3rem 0;font-size:.88rem;display:block;overflow-x:auto;max-width:100%}
table.yrt td{border:1px solid var(--line);padding:.2rem .45rem;vertical-align:top}table.yrt caption{text-align:left;font-weight:600;font-size:.88rem;padding:.1rem 0}
.yrlinks{margin:.6rem 0 .1rem;font-size:.9rem}.yrlinks a{display:inline-block;margin-right:.9rem}
/* ---- 併用禁忌チェック(heiyo)。入力欄の候補・確定した欄・当たった組み合わせ ---- */
.hyin{max-width:640px}.hybox{position:relative;flex:1 1 auto;min-width:0}.hybox .cqi{width:100%}
.hybox .cqi.fixed{border-color:var(--acc);background:var(--card);font-weight:700}
.hysel{color:var(--acc);margin:.1rem 0 0 .2rem}
.hysug{position:absolute;z-index:20;left:0;right:0;top:2.5rem;max-height:20rem;overflow:auto;background:var(--bg);border:1px solid var(--line);border-radius:.4rem;box-shadow:0 4px 14px rgba(0,0,0,.18)}
.hyopt{display:block;width:100%;text-align:left;font:inherit;padding:.4rem .6rem;border:0;border-bottom:1px solid var(--line);background:var(--bg);color:var(--fg);cursor:pointer}
.hyopt .small{display:block;color:var(--mut)}.hyopt:hover,.hyopt.act{background:var(--card);outline:2px solid var(--acc);outline-offset:-2px}
.hymore{padding:.4rem .6rem;color:var(--mut)}.hyrow{align-items:flex-start}
.hyng{color:var(--imp)}
.hyhit{margin:.7rem 0 1rem;padding:.5rem .8rem .2rem;border:2px solid var(--imp);border-radius:.5rem}
.hyh{font-size:1.08rem;margin-bottom:.3rem;color:var(--imp)}.hyh b{color:var(--fg)}
.hysrc{margin:.45rem 0 .2rem;font-weight:600}
.hyr{margin:.3rem 0 .5rem;padding:.35rem .6rem;border-left:4px solid var(--line);background:var(--card);border-radius:.2rem;display:grid;gap:.2rem}
.hyhit .hyr{border-left-color:var(--imp)}
.hyr mark{background:var(--hl);color:inherit;padding:0 .1rem;border-radius:.2rem}
.hylb{display:inline-block;font-size:.78rem;font-weight:700;color:var(--mut);margin-right:.5rem}
.hyn{font-weight:600}.hy2{font-size:1.05rem;margin-top:1.3rem}.hyfree>summary{font-weight:700}
/* ---- 添付文書検索・IF検索: 先発名で探したときの「一般名が同じ薬」の見出し ---- */
h2.dousei{margin:22px 0 4px;padding:8px 12px;font-size:1.05rem;border:0;border-left:5px solid var(--acc);background:color-mix(in srgb,var(--acc) 10%,transparent)}
h2.dousei span{display:block;font-size:.88rem;font-weight:normal}
/* ---- 添付文書検索の薬価(規格が YAKKA_OPEN_MAX 個までは表、多いと畳む) ---- */
.yk{margin-top:.25rem;font-size:.92rem}
table.yk{border-collapse:collapse;margin:.1rem 0 0 .4rem}table.yk td{padding:.05rem 1rem .05rem 0;vertical-align:top}
details.yk>summary{font-weight:600;color:var(--mut);list-style:none}details.yk>summary::-webkit-details-marker{display:none}
details.yk>summary::after{content:" ▾"}details.yk[open]>summary::after{content:" ▴"}details.yk>table.yk{margin-top:.2rem}
/* ---- スマホ表示(幅 __MOBILE__px 以下。build_site.py の MOBILE_MAX)。上の基本ルールを上書きするので必ず最後に置く ---- */
@media (max-width:__MOBILE__px){
.wrap{flex-direction:column;padding:.7rem .8rem;gap:.8rem}
.main{order:2}.side{flex:none;order:1;border-bottom:1px solid var(--line);padding-bottom:.6rem}   /* 「最近の日付」は本文の上へ(2026-12-09 指示。更新が多い日にスクロールしなくて済むように) */
.daylist{display:flex;flex-wrap:wrap;gap:.3rem .9rem}.daylist li a{display:inline-block;padding:.25rem 0}
h1{font-size:1.35rem}h2{font-size:1.15rem;margin-top:1.5rem}
.top{padding:.5rem .8rem;gap:.4rem .8rem}.bk{min-height:2.5rem}
.mlong{display:none}.topnav .menu{margin-right:.7rem}   /* メニューの名前は「薬剤師」「お役立ち」だけに縮める(2つで1段に入れる) */
.menu{position:static}   /* メニューは画面幅いっぱいに開く(ヘッダー基準)・1項目=指サイズ(--tap) */
.menu .dd{position:absolute;top:100%;left:.5rem;right:.5rem;min-width:0;white-space:normal;max-height:calc(100vh - 7.5rem);overflow:auto;padding:.3rem .5rem .5rem}
.menu .dd a,.menu .dd span.head{display:flex;align-items:center;min-height:var(--tap);margin:0;padding:.1rem .4rem;border-bottom:1px solid var(--line)}
.menu .dd .sub{margin-left:1.2rem;min-height:calc(var(--tap) - 6px)}.menu .dd a:last-child{border-bottom:0}
.ifbar #q{flex:1 1 100%;max-width:none;padding:.55rem .7rem}.btn{padding:.6rem .9rem}
.hit{padding:.6rem 0}.hit .small{line-height:1.55}.ifa{font-size:1.05rem;line-height:1.45}
.chip{padding:.35rem .8rem}.thumb img{height:var(--thumbm)}
ul.uplist li{padding:.2rem 0}.entry{padding:.65rem .75rem}
table.arch td,table.arch th,table.del td,table.del th{padding:.35rem .4rem}
.cards{grid-template-columns:1fr}
.box{padding:.1rem .8rem .8rem;margin:.8rem 0}
.tiles{grid-template-columns:repeat(auto-fill,minmax(var(--tilem),1fr));gap:.55rem}.tile{padding:.8rem .25rem .65rem}.tile .ico{font-size:calc(var(--tilem) * .38)}.tile .nm{font-size:.76rem}
.tierbtn{min-height:calc(var(--tap) - 8px);padding:.35rem .9rem}.tiers select{margin-left:0;min-height:calc(var(--tap) - 8px)}
.sjbr a{display:block;padding:.35rem 0;margin:0}
.fkopen{display:inline-block;padding:.2rem 0;line-height:1.45}.fkband{padding-left:.55rem}.fkband>summary.fkf{padding:.3rem 0}
.fkmode{width:100%}.fkmode button{flex:1 1 33%;min-height:var(--tap);font-size:.85rem;padding:.4rem .3rem}.fkmode .mlong{display:none}.ckin textarea,.ckin input{padding:.55rem .7rem}.aeopts label{min-height:var(--tap);display:flex;align-items:center;gap:.3rem}
.yrsec{padding-left:.55rem}.yrsec>summary.yr1{padding:.3rem 0}.yrlinks a{display:block;padding:.35rem 0;margin:0}
table.yk{margin-left:0}table.yk td{padding:.15rem .6rem .15rem 0}details.yk>summary{padding:.3rem 0}
.hyopt{padding:.6rem .7rem}.hysug{top:2.9rem;max-height:60vh}.hyhit{padding:.45rem .6rem .2rem}.hyr{padding:.35rem .5rem}
}
"""

# 検索履歴の共通部品(IF検索・添付文書検索の両ページで使う)。docs/assets/hist.js として書き出す。
# 履歴はブラウザ内(localStorage)にだけ保存し、どこにも送信しない。ページごとに別のキーで持つ。
HIST_JS = r"""// 自動生成: build_site.py — 検索履歴(このブラウザ内のlocalStorageにだけ保存。どこにも送信しない)
(function(){
window.searchHistory=function(opts){
  var QK=opts.key+':qh', OK=opts.key+':oh', QMAX=10, OMAX=15;
  var box=opts.box;
  function load(k){try{var v=JSON.parse(localStorage.getItem(k));return Array.isArray(v)?v:[];}catch(e){return[];}}
  function save(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
  function esc(s){return (s||'').replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function cut(s,n){return s.length>n?s.slice(0,n)+'…':s;}
  function addQuery(w){ if(!w)return; var a=load(QK).filter(function(x){return x!==w;}); a.unshift(w); save(QK,a.slice(0,QMAX)); }
  function addOpen(label,url){ if(!url)return; var a=load(OK).filter(function(x){return x.u!==url;}); a.unshift({t:label||url,u:url}); save(OK,a.slice(0,OMAX)); }
  function render(){
    var qs=load(QK), os=load(OK);
    if(!qs.length&&!os.length){ box.innerHTML=''; return; }
    var h='';
    if(qs.length){ h+='<div class="histhead">🕘 最近の検索</div><div class="chips">'+qs.map(function(w){
      return '<span class="chip" data-q="'+esc(w)+'" title="クリックで再検索">'+esc(w)+'<span class="x" title="この履歴を消す" data-xq="'+esc(w)+'">✕</span></span>';
    }).join('')+'</div>'; }
    if(os.length){ h+='<div class="histhead">📂 最近開いたPDF</div><div class="chips">'+os.map(function(o){
      return '<span class="chip"><a href="'+esc(o.u)+'" target="_blank" rel="noopener" title="'+esc(o.t)+'">'+esc(cut(o.t,28))+'</a><span class="x" title="この履歴を消す" data-xo="'+esc(o.u)+'">✕</span></span>';
    }).join('')+'</div>'; }
    h+='<p class="small"><a href="javascript:void(0)" id="histclear">履歴を全部消す</a> ｜ 履歴はこのブラウザ内にだけ保存されます(PC・ブラウザごとに別)</p>';
    box.innerHTML=h;
  }
  box.addEventListener('click',function(ev){
    var t=ev.target;
    if(t.id==='histclear'){ save(QK,[]); save(OK,[]); render(); return; }
    if(t.dataset&&t.dataset.xq){ save(QK,load(QK).filter(function(x){return x!==t.dataset.xq;})); render(); return; }
    if(t.dataset&&t.dataset.xo){ save(OK,load(OK).filter(function(x){return x.u!==t.dataset.xo;})); render(); return; }
    var chip=t.closest('.chip');
    if(chip&&chip.dataset.q&&!t.closest('a')){ opts.rerun(chip.dataset.q); }
  });
  return {addQuery:addQuery, addOpen:addOpen,
          show:function(){ box.style.display=''; render(); },
          hide:function(){ box.style.display='none'; }};
};
})();
"""

# ---------------------------------------------------------------- 検索の言葉のそろえ方(全部の検索ページで共通)
# ページごとに別々に書くと直し漏れが出るので、ここの1か所だけにする(2026-12-16: 「リンボック」「カロナール500」「SM配合散」などが0件だった)
NORM_JS = r"""  // 言葉をそろえる: 全角→半角(NFKC)・小文字・ひらがな→カタカナ・ヴァ行→バ行。空白、ハイフンのなかま、「・」、アポストロフィは無いものとして比べる
  const norm=s=>(s||'').toString().normalize('NFKC').toLowerCase().replace(/[ぁ-ゖ]/g,c=>String.fromCharCode(c.charCodeAt(0)+0x60))
    .replace(/ヴ([ァィェォ]?)/g,(m,c)=>({'ァ':'バ','ィ':'ビ','ェ':'ベ','ォ':'ボ'}[c]||'ブ')).replace(/[\s\-‐-―−・'‘’′®™]/g,'');
  // 入力 → 言葉の並び。打っている途中の「リンヴ」は「リン」で探す(次の小さい字で バビベボ のどれになるか決まるため)
  const toWords=a=>a.map(w=>norm(w.replace(/(.)[ヴゔ]$/,'$1'))).filter(Boolean);
  const words=s=>toWords((s||'').normalize('NFKC').trim().split(/\s+/));
  // 「カロナール500」「アムロジピン10mg」のように続けて打つと、製品名(カロナール錠500)とは続きが合わない。数字の前後で区切り直した言葉を返す
  const cutNum=s=>(s||'').normalize('NFKC').trim().split(/\s+/).flatMap(w=>w.match(/\d[\d.,]*(?:[a-zμµ%]+)?|[^\d]+/gi)||[]);
  // ok(言葉の並び)=1件でも当たるか。そのままで1件も当たらないときだけ、区切り直して探す
  const findWords=(s,ok)=>{ const w=words(s); if(!w.length||ok(w)) return w; const z=toWords(cutNum(s)); return z.length>w.length&&ok(z)?z:w; };
"""


def norm_text(s: str) -> str:
    """NORM_JS の norm と同じ(重篤副作用マニュアルは検索用の文字を先にHTMLへ書いておくため、Python側にも要る)"""
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)
    s = re.sub("ヴ([ァィェォ]?)", lambda m: {"ァ": "バ", "ィ": "ビ", "ェ": "ベ", "ォ": "ボ"}.get(m[1], "ブ"), s)
    return re.sub("[\\s\\-‐-―−・'‘’′®™]", "", s)


SEARCH_JS = """
<h1>検索</h1>
<p class="small">販売名・一般名・企業名・改訂された項目名で絞り込めます(記録済みの全日付が対象)。</p>
<input id="q" type="search" placeholder="例: アリピプラゾール / 禁忌 / MSD" autofocus>
<p class="small" id="cnt"></p>
<div id="res"></div>
<script>
(async function(){
  const data = await (await fetch('search.json')).json();
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt');
__NORM__  data.forEach(e=>{ e._h=[e.t,e.g,e.c,e.p].map(norm).join(' '); });
  function run(){
    const kw=findWords(q.value,w=>data.some(e=>w.every(k=>e._h.includes(k))));
    let hits=kw.length?data.filter(e=>kw.every(k=>e._h.includes(k))):data;
    const total=hits.length; hits=hits.slice(0,300);
    cnt.textContent=(kw.length?'':'全')+`${total.toLocaleString()}件`+(total>300?'(新しい順に先頭300件を表示)':'');
    res.innerHTML=hits.map(e=>`<div class="hit"><a href="days/${esc(e.d)}.html#${esc(e.k)}">${esc(e.d)}</a> <span class="badge ${e.r==='更新'?'upd':e.r==='新規'?'new':'oth'}">${esc(e.r)}</span> <b>${esc(e.t)}</b>${e.i?' <span class="impmark">⚠</span>':''}<br><span class="small">${esc(e.g)} ｜ ${esc(e.c)}${e.p?' ｜ 改訂: '+esc(e.p):''}</span></div>`).join('');
  }
  function esc(s){return (s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
  q.addEventListener('input',run);
  if(location.hash){q.value=decodeURIComponent(location.hash.slice(1));}
  run();
})();
</script>
""".replace("__NORM__", NORM_JS)


# ---------------------------------------------------------------- インタビューフォーム検索・添付文書検索
def load_if_index(root: Path, fname: str = "if_index.json") -> dict | None:
    """data/if_index.json / data/tenpu_index.json(src/if_index.py が作る)を読む。無ければ None"""
    f = root / "data" / fname
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"!! data/{fname} を読めませんでした({e})")
        return None


def if_summary(idx: dict | None, flag: str = "--if-index") -> str:
    if not idx:
        return f"一覧データ未作成(python src/run.py {flag} で作成)"
    m = idx.get("meta") or {}
    return f"一覧データ: {str(m.get('fetched_at') or '')[:10]} 時点・{m.get('count', len(idx.get('items') or [])):,}件"


# 「一般名が同じ薬」の共通部品(添付文書検索・IF検索の両ページの <script> に差し込む。items と esc を使うので、その後ろに置く)
DOUSEI_JS = """  // 先発名で探したとき(名前の頭が一致・一般名には無い言葉・「会社名」の付かない製品)に、一般名が同じ薬を成分ごとに集める。
  // 2つ目以降の言葉(OD・25mg など)は、集めた薬にも同じように効かせる。同じ剤形の仲間(e.d が同じ)を先に並べる
  const DMIN=__DMIN__, DMAX=__DMAX__;
  items.forEach(e=>{ e._k=e._g.replace(/水和物/g,''); });   // _k=成分の見分け用(「ダサチニブ」と「ダサチニブ水和物」を同じ成分とみなす)
  function dousei(hits,kw){
    const k0=kw[0]; if(k0.length<DMIN) return [];
    const src=hits.filter(e=>e._n.startsWith(k0)&&!e._g.includes(k0)&&!e.n.includes('「'));
    const gs=[...new Set(src.map(e=>e._k))]; if(!gs.length||gs.length>DMAX) return [];
    const seen=new Set(hits), ds=new Set(src.map(e=>e.d));
    return gs.map(g=>{
      const li=items.filter(e=>e._k===g&&!seen.has(e)&&kw.slice(1).every(k=>e._h.includes(k)));
      li.sort((a,b)=>(ds.has(b.d)-ds.has(a.d))||a.n.localeCompare(b.n,'ja'));
      return {g:src.find(e=>e._k===g).g, li};
    }).filter(x=>x.li.length);
  }
  const douseiCnt=same=>{ const n=same.reduce((a,x)=>a+x.li.length,0); return n?` + 一般名が同じ薬 ${n.toLocaleString()}件`:''; };
  const douseiHtml=(same,card)=>same.map(x=>`<h2 class="dousei">一般名が同じ薬<span>${esc(x.g)} ｜ ${x.li.length}件</span></h2>`+x.li.map(card).join('')).join('');
""".replace("__DMIN__", str(DOUSEI_MIN)).replace("__DMAX__", str(DOUSEI_MAX))


def render_if_page(idx: dict | None) -> str:
    """薬剤名を打つ → 候補が即出る → クリックでIF(PDF)。保険で「PMDAで最新を検索」フォーム(別タブ)も付ける"""
    hidden = "".join(
        f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">'
        for k, v in if_index.search_fields() if k != "nameWord")
    note = if_summary(idx)
    return f"""
<h1>📘 {IF_TITLE}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: エビリファイ / アリピプラゾール / 大塚" autofocus autocomplete="off">
  <form id="pmdaForm" method="post" action="{PMDA_SEARCH_URL}" target="_blank">
    {hidden}
    <input type="hidden" name="nameWord" id="pmdaName">
    <button type="submit" class="btn" title="入力した薬剤名で、PMDAの検索(IFだけにチェック済み)を別タブで開きます">PMDAで最新を検索 ↗</button>
  </form>
</div>
<details class="help" open><summary>使い方</summary><p class="small">薬剤名(一般名・販売名)や企業名を入れると候補が出ます。<b>候補をクリックするとインタビューフォーム(PDF)が新しいタブで開きます</b>。
スペース区切りで絞り込み(例: <code>アリピプラゾール 明治</code>)。ひらがな/全角半角の違いは気にしなくてOK。
先発名で探すと、その下に<b>一般名が同じ薬</b>(後発品など)も並びます。</p></details>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。一覧は毎日0:15にPMDAの検索結果から作り直しています。改版直後などでPDFが開かないときは「PMDA詳細」か上のボタンから最新を確認してください。</p>
<script src="../assets/hist.js"></script>
<script>
(async function(){{
  const IFB={json.dumps(IF_PDF_BASE)}, DB={json.dumps(IF_DETAIL_BASE)};
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt');
  const form=document.getElementById('pmdaForm'), pn=document.getElementById('pmdaName');
  form.addEventListener('submit',e=>{{ if(!q.value.trim()){{e.preventDefault();q.focus();return;}} pn.value=q.value.trim(); }});
  const hist=window.searchHistory?window.searchHistory({{key:'tenpu-watch:if',box:document.getElementById('hist'),rerun:w=>{{q.value=w;run();}}}}):null;
  res.addEventListener('click',ev=>{{ const a=ev.target.closest('a'); if(a&&hist&&a.dataset.hl){{ hist.addOpen(a.dataset.hl,a.href); const w=q.value.normalize('NFKC').trim(); if(w)hist.addQuery(w); }} }});
  let data;
  try{{ data=await (await fetch('index.json')).json(); }}catch(e){{ cnt.textContent='一覧データを読み込めませんでした'; return; }}
  const items=data.items||[], cats=(data.meta||{{}}).categories||{{}};
{NORM_JS}  items.forEach(e=>{{ e._g=norm(e.g); e._n=norm(e.n); e._c=norm(e.c); e._h=e._g+' '+e._n+' '+e._c; }});
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  const pdf=u=>u.startsWith('http')?u:IFB+u+'.pdf';
{DOUSEI_JS}  function run(){{
    const kw=findWords(q.value,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    if(!kw.length){{ cnt.textContent=`全${{items.length.toLocaleString()}}件。薬剤名を入力してください`; res.innerHTML=''; if(hist)hist.show(); return; }}
    if(hist)hist.hide();
    const k0=kw[0];
    let hits=items.filter(e=>kw.every(k=>e._h.includes(k)));
    hits.forEach(e=>{{ e._s=(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._g.includes(k0)||e._n.includes(k0))?1:2; }});
    hits.sort((a,b)=>a._s-b._s||a.g.localeCompare(b.g,'ja')||a.n.localeCompare(b.n,'ja'));
    const same=dousei(hits,kw);
    const total=hits.length; hits=hits.slice(0,200);
    cnt.textContent=`${{total.toLocaleString()}}件`+douseiCnt(same)+(total>200?'(先頭200件を表示。もう少し絞ってください)':'');
    const card=e=>{{
      const f=e.f||[]; const first=f[0]||{{}};
      const multi=f.length>1?'<div class="small ifmulti">IFが複数あります: '+f.map(x=>`<a href="${{esc(pdf(x.u))}}" data-hl="${{esc(e.n+' '+(x.t||'IF'))}}" target="_blank" rel="noopener">📘 ${{esc(x.t||'IF')}}</a>`).join(' ／ ')+'</div>':'';
      const cat=cats[e.e]?` ｜ ${{esc(cats[e.e])}}`:'';
      const detail=e.d?` <a class="small" href="${{esc(DB+e.d)}}" target="_blank" rel="noopener">PMDA詳細 ↗</a>`:'';
      return `<div class="hit"><a class="ifa" href="${{esc(pdf(first.u||''))}}" data-hl="${{esc(e.n)}}" target="_blank" rel="noopener">📘 ${{esc(e.n)}}</a><br><span class="small">${{esc(e.g)}} ｜ ${{esc(e.c)}}${{cat}}</span>${{detail}}${{multi}}</div>`;
    }};
    res.innerHTML=hits.map(card).join('')+douseiHtml(same,card);
  }}
  q.addEventListener('input',run);
  if(location.hash){{ q.value=decodeURIComponent(location.hash.slice(1)); }}
  run();
}})();
</script>
"""


def render_tenpu_page(idx: dict | None, yakka: dict | None = None, ystats: dict | None = None) -> str:
    """添付文書検索(動きはIF検索と同じ)。薬剤名を打つ → 候補が即出る → クリックで添付文書PDF。
    HTML版・PMDA詳細・「PMDAで最新を検索」フォーム(いずれも別タブ)も付ける。
    候補の下に規格ごとの薬価(index.json の各項目の "p"。yakka_index.attach() が付ける)を出す"""
    hidden = "".join(
        f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">'
        for k, v in if_index.search_fields(doc="tenpu") if k != "nameWord")
    note = if_summary(idx, "--tenpu-index")
    ym = (yakka or {}).get("meta") or {}
    if ym and (ystats or {}).get("products"):
        ynote = (f'<p class="small" id="yknote">💴 薬価は厚生労働省<a href="{esc(ym.get("page") or "")}" target="_blank" rel="noopener">「薬価基準収載品目リスト」↗</a>'
                 f'({esc(yakka_index.summary(yakka))})から、1錠・1gなど<b>規格単位あたりの価格</b>を載せています。毎日0:15に更新を確認。'
                 "「掲載なし」は薬価基準に載っていない薬(保険適用外・販売中止・収載前など)です。</p>")
    else:
        ynote = '<p class="small" id="yknote">💴 薬価データ未作成(python src/run.py --build-only --yakka-index で作成)</p>'
    return f"""
<h1>📕 {TENPU_TITLE}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: エビリファイ / アリピプラゾール / 大塚" autofocus autocomplete="off">
  <form id="pmdaForm" method="post" action="{PMDA_SEARCH_URL}" target="_blank">
    {hidden}
    <input type="hidden" name="nameWord" id="pmdaName">
    <button type="submit" class="btn" title="入力した薬剤名で、PMDAの検索(添付文書だけにチェック済み)を別タブで開きます">PMDAで最新を検索 ↗</button>
  </form>
</div>
<details class="help" open><summary>使い方</summary><p class="small">薬剤名(一般名・販売名)や企業名を入れると候補が出ます。<b>候補をクリックすると添付文書(PDF)が新しいタブで開きます</b>。
スペース区切りで絞り込み(例: <code>アリピプラゾール 大塚</code>)。ひらがな/全角半角の違いは気にしなくてOK。候補の下に<b>規格ごとの薬価</b>も出ます。
先発名で探すと、その下に<b>一般名が同じ薬</b>(後発品など)も並びます。</p></details>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。一覧は毎日0:15にPMDAの検索結果から作り直しています。改版直後などでPDFが開かないときは「HTML版」「PMDA詳細」か上のボタンから最新を確認してください。</p>
{ynote}
<script src="../assets/hist.js"></script>
<script>
(async function(){{
  const PDFB={json.dumps(TENPU_PDF_BASE)}, PACKB={json.dumps(PACK_HTML_BASE)}, DB={json.dumps(IF_DETAIL_BASE)}, YOPEN={YAKKA_OPEN_MAX};
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt');
  const form=document.getElementById('pmdaForm'), pn=document.getElementById('pmdaName');
  form.addEventListener('submit',e=>{{ if(!q.value.trim()){{e.preventDefault();q.focus();return;}} pn.value=q.value.trim(); }});
  const hist=window.searchHistory?window.searchHistory({{key:'tenpu-watch:tenpu',box:document.getElementById('hist'),rerun:w=>{{q.value=w;run();}}}}):null;
  res.addEventListener('click',ev=>{{ const a=ev.target.closest('a'); if(a&&hist&&a.dataset.hl){{ hist.addOpen(a.dataset.hl,a.href); const w=q.value.normalize('NFKC').trim(); if(w)hist.addQuery(w); }} }});
  let data;
  try{{ data=await (await fetch('index.json')).json(); }}catch(e){{ cnt.textContent='一覧データを読み込めませんでした'; return; }}
  const items=data.items||[], cats=(data.meta||{{}}).categories||{{}};
{NORM_JS}  items.forEach(e=>{{ e._g=norm(e.g); e._n=norm(e.n); e._c=norm(e.c); e._h=e._g+' '+e._n+' '+e._c; }});
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  const pdf=u=>PDFB+u;
  const packHtml=u=>PACKB+u.substring(u.indexOf('_')+1)+'/';   // 先頭の企業コードを外すと添付文書HTML版のURLになる
  // 規格ごとの薬価。e.p=[[販売名, 規格, 薬価, 経過措置の期限], …](薬価が無い製品は [販売名] だけ)。規格がYOPEN個を超えたら畳む
  const yen=v=>Number(v).toLocaleString('ja-JP',{{minimumFractionDigits:2,maximumFractionDigits:2}})+'円';
  const ykOne=r=>r.length>1?`<b>${{yen(r[2])}}</b> <span class="small">(${{esc(r[1])}})${{r[3]?' 経過措置 '+esc(r[3]):''}}</span>`:'<span class="small">薬価基準に掲載なし</span>';
  function yakka(e){{
    const p=e.p||[]; if(!p.length) return '';
    if(p.length===1) return `<div class="yk">💴 薬価 ${{ykOne(p[0])}}</div>`;
    const tb='<table class="yk">'+p.map(r=>`<tr><td>${{esc(r[0])}}</td><td>${{ykOne(r)}}</td></tr>`).join('')+'</table>';
    return p.length<=YOPEN?`<div class="yk">💴 薬価</div>${{tb}}`:`<details class="yk"><summary>💴 薬価(${{p.length}}規格)を表示</summary>${{tb}}</details>`;
  }}
{DOUSEI_JS}  function run(){{
    const kw=findWords(q.value,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    if(!kw.length){{ cnt.textContent=`全${{items.length.toLocaleString()}}件。薬剤名を入力してください`; res.innerHTML=''; if(hist)hist.show(); return; }}
    if(hist)hist.hide();
    const k0=kw[0];
    let hits=items.filter(e=>kw.every(k=>e._h.includes(k)));
    hits.forEach(e=>{{ e._s=(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._g.includes(k0)||e._n.includes(k0))?1:2; }});
    hits.sort((a,b)=>a._s-b._s||a.g.localeCompare(b.g,'ja')||a.n.localeCompare(b.n,'ja'));
    const same=dousei(hits,kw);
    const total=hits.length; hits=hits.slice(0,200);
    cnt.textContent=`${{total.toLocaleString()}}件`+douseiCnt(same)+(total>200?'(先頭200件を表示。もう少し絞ってください)':'');
    const card=e=>{{
      const f=e.f||[]; const first=f[0]||{{}};
      const date=first.t?` <span class="small">(${{esc(first.t)}} 更新)</span>`:'';
      const htmlLink=first.u?` <a class="small" href="${{esc(packHtml(first.u))}}" target="_blank" rel="noopener">HTML版 ↗</a>`:'';
      const multi=f.length>1?'<div class="small ifmulti">PDFが複数あります: '+f.map(x=>{{const lb=x.t?`PDF(${{x.t}})`:(x.u.endsWith('E')?'英語版PDF':'PDF');return `<a href="${{esc(pdf(x.u))}}" data-hl="${{esc(e.n+' '+lb)}}" target="_blank" rel="noopener">📕 ${{esc(lb)}}</a>`;}}).join(' ／ ')+'</div>':'';
      const cat=cats[e.e]?` ｜ ${{esc(cats[e.e])}}`:'';
      const detail=e.d?` <a class="small" href="${{esc(DB+e.d)}}" target="_blank" rel="noopener">PMDA詳細 ↗</a>`:'';
      return `<div class="hit"><a class="ifa" href="${{esc(pdf(first.u||''))}}" data-hl="${{esc(e.n)}}" target="_blank" rel="noopener">📕 ${{esc(e.n)}}</a>${{date}}<br><span class="small">${{esc(e.g)}} ｜ ${{esc(e.c)}}${{cat}}</span>${{htmlLink}}${{detail}}${{multi}}${{yakka(e)}}</div>`;
    }};
    res.innerHTML=hits.map(card).join('')+douseiHtml(same,card);
  }}
  q.addEventListener('input',run);
  if(location.hash){{ q.value=decodeURIComponent(location.hash.slice(1)); }}
  run();
}})();
</script>
"""


# ---------------------------------------------------------------- 識別コード検索
_CODE_NOISE = {"表", "裏", "側面", "上面", "下面", "本体", "PTP", "キャップ", "ボディ"}


def _dedupe_codes(codes: list[dict]) -> list[dict]:
    """コード一覧の掃除。
    - 「表」「裏」など表の位置ラベルだけのセルはコードではないので落とす
    - 同じ(コード, 製品)が専用タグと自由記述の両方から取れて重複することがあるので1つにまとめる(欄名なしを優先)
    - 欄名(l)の中の改行由来の空白を詰める(「本体 表示」→「本体表示」)"""
    best: dict = {}
    order: list = []
    for k in codes:
        if (k.get("c") or "") in _CODE_NOISE:
            continue
        if k.get("l"):
            k = dict(k, l=re.sub(r"\s", "", k["l"]))
        key = (k.get("c"), k.get("b"))
        if key not in best:
            best[key] = k
            order.append(key)
        elif best[key].get("l") and not k.get("l"):
            best[key] = k
    return [best[k] for k in order]


def shikibetsu_items(tenpu_idx: dict | None, shiki: dict | None) -> list[dict]:
    """添付文書一覧(名前・企業・リンク)と識別コード一覧(コード)を突き合わせて、検索ページ用の行を作る"""
    docs_map = (shiki or {}).get("docs") or {}
    rows: list[dict] = []
    seen: dict = {}
    for it in (tenpu_idx or {}).get("items") or []:
        for fx in it.get("f") or []:
            rec = docs_map.get(fx.get("u"))
            if not rec or not (rec.get("codes") or rec.get("ic")):
                continue
            codes = _dedupe_codes(rec.get("codes") or [])
            # 画像: 外形(表・裏)と、画像でしか載っていない識別コード(ic=1 の印つき)
            imgs = [dict(s) for s in rec.get("sh") or []]
            imgs += [{"g": [d["g"]], "ic": 1, **({"b": d["b"]} if d.get("b") else {})} for d in rec.get("ic") or []]
            if not codes and not any(m.get("ic") for m in imgs):
                continue
            # 同じ販売名・同じ会社の行が複数あるとき(旧版の文書が残っている等)は、更新日が新しいほうだけ残す。
            # 会社がちがう行は残す(2026-12-16: 名前だけで比べていて、久光の「モーラステープ」HP313T などが祐徳の行に消されていた。販売元ごとに刻印がちがう)
            key = (it.get("n"), it.get("c"))
            prev = seen.get(key)
            row = {"n": it.get("n"), "g": it.get("g"), "c": it.get("c"),
                   "d": it.get("d"), "e": it.get("e"), "u": fx["u"],
                   "t": fx.get("t") or "", "k": codes}
            if imgs:
                row["m"] = imgs
            if prev is None:
                seen[key] = row
                rows.append(row)
            elif row["t"] > prev["t"]:
                rows[rows.index(prev)] = row
                seen[key] = row
            break   # 1行(1販売名)につき代表の添付文書1つでよい
    rows.sort(key=lambda x: (x["g"] or "", x["n"] or ""))
    return rows


def shiki_summary(shiki: dict | None, n_rows: int = 0, n_img_rows: int = 0) -> str:
    if not shiki or not shiki.get("docs"):
        return "一覧データ未作成(自宅PCで python src/shikibetsu_index.py を実行すると作られます)"
    m = shiki.get("meta") or {}
    s = f"収録: 錠剤・カプセルなど {n_rows:,}件({str(m.get('updated_at') or '')[:10]} 時点"
    if n_img_rows:
        s += f"・うち外形図つき {n_img_rows:,}件"
    s += ")"
    if m.get("pending"):
        s += f"。新しい添付文書 {m['pending']:,}件を順次取得中"
    if m.get("migrating"):
        s += f"。外形図を順次追加中(残り{m['migrating']:,}文書)"
    return s


def render_shikibetsu_page(shiki: dict | None, n_rows: int, n_img_rows: int = 0) -> str:
    """錠剤・カプセルの刻印(識別コード)を打つ → 候補が即出る → クリックで添付文書PDF"""
    note = shiki_summary(shiki, n_rows, n_img_rows)
    return f"""
<h1>🔎 {SHIKI_TITLE}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: DK505 / アジルOD / タケキャブ OD10" autofocus autocomplete="off">
</div>
<details class="help" open><summary>使い方</summary><p class="small">錠剤・カプセルに印字されている記号(識別コード。例: <code>DK 505</code>)から薬を探せます。
スペース・ハイフン・全角半角・大文字小文字の違いは気にしなくてOK(<code>dk505</code> でもヒット)。
薬剤名や会社名を足して絞り込みもできます(例: <code>307 サワイ</code>)。候補には添付文書の<b>外形図(表・裏)</b>も出ます(図をクリックすると大きく表示)。
<b>薬剤名をクリックすると添付文書(PDF)が新しいタブで開きます</b>。</p></details>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。識別コードと外形図は各添付文書(電子添文)の「製剤の性状」欄から自動で抜き出したものです。
外形図は添付文書の図をそのまま表示しているので、実物の色・大きさとは違って見えることがあります。
識別コードが図でしか載っていない製品は「コードは画像のみ」と表示し(コードの図は赤枠)、薬剤名で検索できます。
刻印の書かれていない製品・欄の書き方が特殊な製品は出てこないことがあります。<b>最終確認は必ず添付文書本文と現物で行ってください。</b></p>
<script src="../assets/hist.js"></script>
<script>
(async function(){{
  const PDFB={json.dumps(TENPU_PDF_BASE)}, PACKB={json.dumps(PACK_HTML_BASE)}, DB={json.dumps(IF_DETAIL_BASE)};
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt');
  const hist=window.searchHistory?window.searchHistory({{key:'tenpu-watch:shiki',box:document.getElementById('hist'),rerun:w=>{{q.value=w;run();}}}}):null;
  res.addEventListener('click',ev=>{{
    const im=ev.target.closest('.thumb'); if(im){{ im.classList.toggle('big'); return; }}   // 図はクリックで大きく/元に戻す
    const a=ev.target.closest('a'); if(a&&hist&&a.dataset.hl){{ hist.addOpen(a.dataset.hl,a.href); const w=q.value.normalize('NFKC').trim(); if(w)hist.addQuery(w); }} }});
  let data;
  try{{ data=await (await fetch('index.json')).json(); }}catch(e){{ cnt.textContent='一覧データを読み込めませんでした'; return; }}
  const items=data.items||[], cats=(data.meta||{{}}).categories||{{}};
{NORM_JS}  // コード用: 大文字化 + スペース・ハイフン・長音・記号を除く(「DK 505」「dk-505」「ＤＫ５０５」「ACAｰ100」を同じに。両側同じ規則なので長音入りコードもヒットする)
  const normCode=s=>(s||'').normalize('NFKC').toUpperCase().replace(/[\\u3041-\\u3096]/g,c=>String.fromCharCode(c.charCodeAt(0)+0x60)).replace(/[\\s\\-‐‑‒–—―−ー・.．,，、。()（）\\[\\]［］「」:：;；'"~〜_]/g,'');
  items.forEach(e=>{{ e._k=(e.k||[]).map(x=>normCode(x.c)); e._g=norm(e.g); e._n=norm(e.n); e._h=e._g+' '+e._n+' '+norm(e.c); }});
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  const packHtml=u=>PACKB+u.substring(u.indexOf('_')+1)+'/';
  function run(){{
    let raw=q.value.normalize('NFKC').trim().split(/\\s+/).filter(Boolean);
    if(!raw.length){{ cnt.textContent=`識別コードつきの薬 ${{items.length.toLocaleString()}}件から探せます。刻印の記号を入力してください`; res.innerHTML=''; if(hist)hist.show(); return; }}
    if(hist)hist.hide();
    const find=r=>{{ const kws=r.map(w=>({{c:normCode(w),n:toWords([w])[0]||''}})); return [kws,items.filter(e=>kws.every(w=>(w.c&&e._k.some(k=>k.includes(w.c)))||(w.n&&e._h.includes(w.n))))]; }};
    let [kws,hits]=find(raw);
    if(!hits.length){{ const z=cutNum(q.value); if(z.length>raw.length){{ const r=find(z); if(r[1].length) [kws,hits]=r; }} }}   // 「アムロジピン10mg」など、続けて打って当たらないとき
    const c0=kws[0].c, n0=kws[0].n;
    // 並び順: 刻印が一致 → 刻印の頭 → 刻印の一部 → 名前の頭 → 名前の一部 → 会社名
    hits.forEach(e=>{{ e._s=c0&&e._k.some(k=>k===c0)?0:c0&&e._k.some(k=>k.startsWith(c0))?1:c0&&e._k.some(k=>k.includes(c0))?2:!n0?5:(e._n.startsWith(n0)||e._g.startsWith(n0))?3:(e._n.includes(n0)||e._g.includes(n0))?4:5; }});
    hits.sort((a,b)=>a._s-b._s||a.g.localeCompare(b.g,'ja')||a.n.localeCompare(b.n,'ja'));
    const total=hits.length; hits=hits.slice(0,200);
    cnt.textContent=`${{total.toLocaleString()}}件`+(total>200?'(先頭200件を表示。もう少し絞ってください)':'');
    res.innerHTML=hits.map(e=>{{
      const codes=(e.k||[]).length?(e.k||[]).map(x=>{{
        const t=(x.l?x.l+' ':'')+(x.b?'〔'+x.b+'〕 ':'')+x.c;
        return (c0&&normCode(x.c).includes(c0))?'<b>'+esc(t)+'</b>':esc(t);
      }}).join(' ／ '):'<span class="small">コードは画像のみ(下の赤枠の図を確認)</span>';
      // 外形図(表・裏)と識別コード画像(赤枠)。同じ添付文書の図をそのまま出す(クリックで大きく表示)
      const thumbs=(e.m||[]).map(m=>{{
        const lb=(m.ic?'識別コード(図)':'外形')+(m.b?' '+m.b:'');
        return (m.g||[]).map(g=>`<span class="thumb${{m.ic?' ic':''}}" title="${{esc(lb)}}(クリックで大きく)"><img src="img/${{esc(g)}}" alt="${{esc(lb)}}" loading="lazy"></span>`).join('');
      }}).join('');
      const date=e.t?` <span class="small">(${{esc(e.t)}} 更新)</span>`:'';
      const cat=cats[e.e]?` ｜ ${{esc(cats[e.e])}}`:'';
      const detail=e.d?` <a class="small" href="${{esc(DB+e.d)}}" target="_blank" rel="noopener">PMDA詳細 ↗</a>`:'';
      const htmlLink=` <a class="small" href="${{esc(packHtml(e.u))}}" target="_blank" rel="noopener">HTML版 ↗</a>`;
      return `<div class="hit"><a class="ifa" href="${{esc(PDFB+e.u)}}" data-hl="${{esc(e.n)}}" target="_blank" rel="noopener">💊 ${{esc(e.n)}}</a>${{date}}<br><span class="codes">刻印: ${{codes}}</span>${{thumbs?'<div class="thumbs">'+thumbs+'</div>':'<br>'}}<span class="small">${{esc(e.g)}} ｜ ${{esc(e.c)}}${{cat}}</span>${{htmlLink}}${{detail}}</div>`;
    }}).join('');
  }}
  q.addEventListener('input',run);
  if(location.hash){{ q.value=decodeURIComponent(location.hash.slice(1)); }}
  run();
}})();
</script>
"""


# ---------------------------------------------------------------- 記載が同じ製品のまとめ方(副作用検索・薬理作用検索で共通)
# 記載がまったく同じ製品は1つにまとめるが、名前の種類がちがうもの(顆粒とゼリー・錠とOD錠・先発と後発など)は畳まずに見出しとして全部出す。
# 畳むのは、会社や規格だけがちがう製品(2026-12-16: 「リーバクト」で顆粒が畳まれて見えなかった)
# 見出しの数に上限は付けない(2026-12-22: 6種類で切っていて「アンブロキソール」で錠が見出しに出なかった)
SAME_JS = r"""
  // 販売名から会社名・規格を落とした名前(例: アムロジピンOD錠2.5mg「サワイ」→ アムロジピンOD錠)
  // 1枚の添付文書に「錠／OD錠」のように複数の名前があるときは全部見る
  const kindsOf=n=>[...new Set((n||'').split('／').map(p=>{ const t=p.normalize('NFKC').replace('改訂指示反映確認中','').trim(); return t.replace(/「[^」]*」|\([^)]*\)/g,'').replace(/\d[\d.,]*\s*(mg|μg|µg|g|mL|%|番|万?単位|万?国際単位)/gi,'').replace(/\s+/g,'')||t; }))];
  // list → tops(種類ごとの代表。全部見出しに出す)/rest(畳む製品)
  function splitSame(list){
    const seen=new Set(), tops=[], rest=[];
    list.forEach(e=>{
      const ks=kindsOf(e.n).filter(k=>!seen.has(k));   // まだ出ていない名前
      ks.forEach(k=>seen.add(k));
      (ks.length?tops:rest).push(e);
    });
    return {tops,rest};
  }
  function headHtml(g,icon){
    const {tops}=g.sp, oneC=new Set(tops.map(e=>e.c)).size===1, oneG=new Set(tops.map(e=>e.g)).size===1;
    const sub=e=>[oneG?'':e.g,oneC?'':e.c].filter(Boolean).map(esc).join(' ｜ ');
    const foot=[oneG?tops[0].g:'',oneC?tops[0].c:''].filter(Boolean).map(esc).join(' ｜ ');
    return tops.map(e=>`<div class="fkt"><a class="fkopen" href="#">${icon} ${esc(e.n)}</a>${sub(e)?` <span class="small">${sub(e)}</span>`:''}</div>`).join('')+(foot?`<span class="small">${foot}</span>`:'');
  }
  const pdfLinks=es=>es.map(e=>`<span class="fksrc"><a href="${esc(PDFB+e.u)}" data-hl="${esc(e.n)}" target="_blank" rel="noopener">📕 ${esc(e.n)} の添付文書(PDF) ↗</a> ｜ <a href="${esc(packHtml(e.u))}" target="_blank" rel="noopener">HTML版 ↗</a></span>`).join('');
"""


# ---------------------------------------------------------------- 副作用検索
FUKU_FOLD = ["頻度不明", fukusayo_index.NO_FREQ]   # 最初は畳んでおく帯(数が多くなりがちなので。クリックで開く)


def fukusayo_summary(store: dict | None, n_items: int = 0) -> str:
    if not store:
        return "一覧データ未作成(自宅PCで python src/fukusayo_index.py を実行して作成)"
    m = store.get("meta") or {}
    s = (f"一覧データ: {str(m.get('updated_at') or '')[:10]} 時点・製品 {n_items:,}件"
         f"(副作用の記載の違い {m.get('bodies', 0):,}通り)")
    if m.get("pending"):
        s += f"。データ収集中: 添付文書 {m.get('docs', 0) - m.get('pending', 0):,}/{m.get('targets', 0):,}件を確認済み(残りは毎日の自動更新で順次)"
    return s


FUKU_JS = r"""
(async function(){
  const PDFB=__PDFB__, PACKB=__PACKB__, NB=__NB__, FOLD=__FOLD__, SER=__SER__;
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt');
  const hist=window.searchHistory?window.searchHistory({key:'tenpu-watch:fukusayo',box:document.getElementById('hist'),rerun:w=>{q.value=w;run();}}):null;
  let data;
  try{ data=await (await fetch('index.json')).json(); }catch(e){ cnt.textContent='一覧データを読み込めませんでした'; return; }
  const items=data.items||[];
__NORM__  items.forEach(e=>{ e._g=norm(e.g); e._n=norm(e.n); e._h=e._g+' '+e._n+' '+norm(e.c); });
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const packHtml=u=>PACKB+u.substring(u.indexOf('_')+1)+'/';   // 先頭の企業コードを外すと添付文書HTML版のURLになる
__SAME__
  // 中身(帯ごとの副作用)は b/00.json〜 に分けてあり、開いたときにそのファイルだけ読む
  const files={};
  function body(h){
    const k=String(parseInt(h.slice(0,2),16)%NB).padStart(2,'0');
    if(!files[k]) files[k]=fetch('b/'+k+'.json').then(r=>r.json());
    return files[k].then(d=>d[h]);
  }
  let groups=[];
  function bandHtml(b,fold){
    const rows=b.r.map(r=>{
      const tag=r[0]===SER?'<span class="fkser">⚠ 重大</span>':(r[0]?`<span class="fkcat">${esc(r[0])}</span>`:'');
      return `<li>${tag}${esc(r[1])}${r[2]?` <span class="fklb">${esc(r[2])}</span>`:''}</li>`;
    }).join('');
    return fold&&FOLD.includes(b.f)
      ? `<details class="fkband l${b.l}"><summary class="fkf">${esc(b.f)}(クリックで表示)</summary><ul>${rows}</ul></details>`
      : `<div class="fkband l${b.l}"><div class="fkf">${esc(b.f)}</div><ul>${rows}</ul></div>`;
  }
  async function open(div){
    const g=groups[+div.dataset.i], box=div.querySelector('.fkbody');
    if(box.dataset.done){ box.hidden=!box.hidden; return; }
    box.dataset.done='1'; box.hidden=false;
    const src=`<p class="small">出典: ${pdfLinks(g.sp.tops)}</p>`;
    if(!g.h){ box.innerHTML='<p>この添付文書には「副作用」の章がありません。</p>'+src; return; }
    box.innerHTML='<p class="small">読み込み中…</p>';
    let d;
    try{ d=await body(g.h); }catch(e){ box.innerHTML='<p class="err">読み込めませんでした。時間をおいて開き直してください。</p>'; delete box.dataset.done; return; }
    if(!d){ box.innerHTML='<p class="err">データが見つかりませんでした。</p>'+src; return; }
    const fold=(d.b||[]).some(b=>!FOLD.includes(b.f));   // 全部「頻度不明」の薬は畳まない(何も見えなくなるので)
    let h=(d.b||[]).map(b=>bandHtml(b,fold)).join('');
    if(!h) h='<p>副作用の項目が表の形で書かれていません(下の本文か添付文書を見てください)。</p>';
    if(d.x) h+=`<details class="more"><summary>表になっていない記載を表示</summary><p class="small">${esc(d.x).replace(/\n/g,'<br>')}</p></details>`;
    box.innerHTML=h+src;
  }
  res.addEventListener('click',ev=>{
    const a=ev.target.closest('a'), hs=mode==='ae'?hist2:mode==='drug'?hist:null;
    if(a&&a.classList.contains('fkopen')){ ev.preventDefault(); const w=q.value.normalize('NFKC').trim(); if(hs&&w)hs.addQuery(w); (mode==='ae'?aeOpen:open)(a.closest('.hit')); return; }
    if(a&&hs&&a.dataset.hl) hs.addOpen(a.dataset.hl,a.href);
  });

  // ---- 副作用から探す(逆引き)。rev.json は切り替えたときに初めて読む(約0.7MB) ----
  const MK='tenpu-watch:fukusayo:mode';
  const hist2=window.searchHistory?window.searchHistory({key:'tenpu-watch:fukusayo-ae',box:document.getElementById('hist2'),rerun:w=>{q.value=w;run();}}):null;
  const aeser=document.getElementById('aeser'), aemin=document.getElementById('aemin');
  let mode='drug', rev=null, revP=null, aeG=[], aeKw=[];
  // 添付文書は「Stevens-Johnson症候群」と英語で書くので、カタカナ(スティーブンス・ジョンソン)と略語(SJS)でも当たるようにする
  const aeNorm=t=>{ const n=norm(t); return /stevens/.test(n)?n+' '+norm('スティーブンス・ジョンソン症候群')+' sjs':n; };
  function loadRev(){
    if(!revP) revP=fetch('rev.json').then(r=>{ if(!r.ok) throw new Error(r.status); return r.json(); }).then(d=>{
      d._n=d.r.map(r=>aeNorm(r[2]));
      d.byH={}; items.forEach(e=>{ if(e.h&&d.h[e.h]) (d.byH[e.h]=d.byH[e.h]||[]).push(e); });
      rev=d; return d;
    }).catch(e=>{ revP=null; throw e; });
    return revP;
  }
  // 行の並べ順: 帯の高い順 → 同じ帯なら重大な副作用が先
  const cmpRow=(a,b)=>{ const ra=rev.r[a], rb=rev.r[b], fa=rev.f[ra[0]], fb=rev.f[rb[0]]; return fb[2]-fa[2]||fb[3]-fa[3]||rb[1]-ra[1]; };
  // 探した言葉に色を付ける(ひらがな/カタカナ・大文字/小文字の違いも拾う)
  const reEsc=x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  function charPat(c){
    if(/[ぁ-ゖ]/.test(c)) return `[${c}${String.fromCharCode(c.charCodeAt(0)+0x60)}]`;
    if(/[ァ-ヶ]/.test(c)) return `[${c}${String.fromCharCode(c.charCodeAt(0)-0x60)}]`;
    return reEsc(c);
  }
  const SKIP="[\\s\\-\u2010-\u2015\u2212・'\u2018\u2019]";
  function kwRe(){ try{ return new RegExp('('+aeKw.map(w=>[...w].filter(c=>norm(c)).map(charPat).join(SKIP+'*')).filter(Boolean).join('|')+')','gi'); }catch(e){ return null; } }
  // cut>0 のときは、探した言葉のまわりだけ短く見せる(一覧用。全文は開いたときに出す)
  function hl(text,cut){
    let t=(text||'').normalize('NFKC');
    const re=aeKw.length?kwRe():null;
    if(!re) return esc(t);
    if(cut&&t.length>cut){
      const m=t.search(re), a=Math.max(0,m-12), b=Math.min(t.length,a+cut);
      t=(a>0?'…':'')+t.slice(a,b)+(b<t.length?'…':'');
    }
    return t.split(re).map((s,i)=>i%2?`<mark>${esc(s)}</mark>`:esc(s)).join('');
  }
  const badge=fi=>{ const f=rev.f[fi]; return `<span class="fkbadge l${f[1]}">${esc(f[0])}</span>`; };
  function rowHtml(i){ const r=rev.r[i]; return `<li>${badge(r[0])}${r[1]?'<span class="fkser">⚠ 重大</span>':''}${hl(r[2])}</li>`; }
  async function aeRun(){
    const raw=q.value.normalize('NFKC').trim();
    const kw=raw.split(/\s+/).filter(Boolean);
    if(!kw.length){ cnt.textContent='副作用の名前を入力してください'; res.innerHTML=''; aeG=[]; if(hist2)hist2.show(); return; }
    if(hist2)hist2.hide();
    if(!rev){
      cnt.textContent='副作用の一覧を読み込み中…';
      try{ await loadRev(); }catch(e){ cnt.textContent='副作用の一覧を読み込めませんでした。時間をおいて開き直してください'; return; }
      if(mode!=='ae'||q.value.normalize('NFKC').trim()!==raw) return;   // 読み込み中に入力が変わったら、そちらの検索に任せる
    }
    aeKw=kw; const nk=toWords(kw);
    const serOnly=aeser.checked, minp=+aemin.value;
    const ok=new Uint8Array(rev.r.length);
    rev.r.forEach((r,i)=>{ if(serOnly&&!r[1])return; if(minp>0&&rev.f[r[0]][4]<minp)return; const t=rev._n[i]; if(nk.every(k=>t.includes(k))) ok[i]=1; });
    // 成分(一般名)ごとにまとめる。成分の中は「記載の違い」ごと
    const G=new Map();
    for(const h in rev.h){
      const prods=rev.byH[h]; if(!prods) continue;
      const ids=rev.h[h].filter(i=>ok[i]); if(!ids.length) continue;
      ids.sort(cmpRow);
      prods.forEach(e=>{
        const g=e.g||e.n;
        if(!G.has(g)) G.set(g,{g,ds:new Map(),n:0});
        const x=G.get(g); x.n++;
        if(!x.ds.has(h)) x.ds.set(h,{h,ids,list:[]});
        x.ds.get(h).list.push(e);
      });
    }
    aeG=[...G.values()];
    aeG.forEach(x=>{
      x.ds=[...x.ds.values()].sort((a,b)=>cmpRow(a.ids[0],b.ids[0])||b.list.length-a.list.length);
      x.best=x.ds[0].ids[0];
      x.ser=x.ds.some(d=>d.ids.some(i=>rev.r[i][1]))?1:0;
    });
    aeG.sort((a,b)=>cmpRow(a.best,b.best)||(b.ser-a.ser)||b.n-a.n||a.g.localeCompare(b.g,'ja'));
    const total=aeG.length, np=aeG.reduce((s,x)=>s+x.n,0);
    aeG=aeG.slice(0,200);
    cnt.textContent=total?`${total.toLocaleString()}成分(${np.toLocaleString()}製品)に記載あり。頻度の高い順`+(total>200?'(先頭200成分を表示。もう少し絞ってください)':'')+'。成分名をクリックすると、書いてある行と製品が出ます'
                         :'見つかりませんでした。言葉を短くするか、別の言い方(例: 肺炎/肺障害、肝障害/肝機能障害)も試してください';
    res.innerHTML=aeG.map((x,i)=>{
      const r=rev.r[x.best];
      return `<div class="hit" data-i="${i}"><a class="fkopen" href="#">💊 ${esc(x.g)}</a> ${badge(r[0])}${x.ser?'<span class="fkser">⚠ 重大</span>':''}`
        +`<br><span class="small">${hl(r[2],40)} ｜ 製品${x.n}件${x.ds.length>1?`・記載の違い${x.ds.length}通り`:''}</span><div class="fkbody" hidden></div></div>`;
    }).join('');
    if(aeG.length===1) aeOpen(res.querySelector('.hit'));
  }
  function aeOpen(div){
    const x=aeG[+div.dataset.i], box=div.querySelector('.fkbody');
    if(box.dataset.done){ box.hidden=!box.hidden; return; }
    box.dataset.done='1'; box.hidden=false;
    box.innerHTML=x.ds.map((d,j)=>{
      const sp=splitSame(d.list), n=sp.rest.length;
      const head=x.ds.length>1?`<div class="fkdh">記載${j+1}(製品${d.list.length}件)</div>`:'';
      const same=n?`<details class="more"><summary>ほかに同じ記載の製品 ${n}件</summary><div class="sjbr">${sp.rest.map(y=>`<a href="${esc(PDFB+y.u)}" data-hl="${esc(y.n)}" target="_blank" rel="noopener">${esc(y.n)} <span class="small">${esc(y.c)}</span> ↗</a>`).join('')}</div></details>`:'';
      return `<div class="fkdesc">${head}<ul class="fkrows">${d.ids.map(rowHtml).join('')}</ul>`
        +`<p class="small">出典: ${pdfLinks(sp.tops)}</p>${same}</div>`;
    }).join('');
  }
  // ---- 飲んでる薬で確かめる(薬×副作用)。薬は読点・改行で区切って何種類でも。rev.json を使う ----
  const cqs=document.getElementById('cqs'), ce=document.getElementById('ce'), CK='tenpu-watch:fukusayo:mine';
  const EX=['アムロジピン','メトホルミン','ロキソニン'];
  function addBox(v,focus){
    const row=document.createElement('div'); row.className='ckrow';
    row.innerHTML=`<input type="text" class="cqi" autocomplete="off" enterkeyhint="next" placeholder="例: ${EX[cqs.children.length%EX.length]}"><button type="button" class="ckdel" title="この欄を消す" aria-label="この欄を消す">✕</button>`;
    row.querySelector('input').value=v||'';
    cqs.appendChild(row);
    if(focus) row.querySelector('input').focus();
  }
  const drugVals=()=>[...cqs.querySelectorAll('.cqi')].map(i=>i.value.normalize('NFKC').trim()).filter(Boolean);
  // 入れた薬はこの端末だけに覚えておく(前の「、」区切りの形で覚えていても読める)
  let saved=[];
  try{ const v=localStorage.getItem(CK); if(v) saved=v.startsWith('[')?JSON.parse(v):v.split(/[、,，;；\n]+/); }catch(e){}
  saved=saved.map(s=>String(s).trim()).filter(Boolean);
  (saved.length?saved:['']).forEach(v=>addBox(v));
  document.getElementById('cqadd').addEventListener('click',()=>addBox('',true));
  // Enter で次の欄へ(最後の欄なら欄を1つ足す)。日本語の変換を決めるEnterでは動かない
  // ---- 薬の欄の候補。販売名は「錠・mg・「会社名」」などの前まで縮めて(例: アムロジピン)、成分名と一緒に出す ----
  const FORM=/(OD|口腔内崩壊)?(錠|カプセル|散|細粒|顆粒|注|内用|シロップ|テープ|軟膏|クリーム|ゲル|ローション|点眼|点鼻|点耳|坐剤|吸入|液|パップ|パッチ|ゼリー|エキス|キット|配合|徐放|点滴|輸液)|\d|「|\(/;
  const SUG_MAX=8;   // 一度に出す候補の数
  let SUG=null;
  function sugList(){
    if(SUG) return SUG;
    const m=new Map();
    const put=(t,k,i)=>{ t=(t||'').normalize('NFKC').trim(); if(t.length<2) return; const n=norm(t); let x=m.get(n); if(!x){ x={t,k:'',_n:n,s:new Set()}; m.set(n,x); } if(k) x.k=k; x.s.add(i); };
    items.forEach((e,i)=>{
      (e.n||'').split('／').forEach((x,xi)=>{   // 1枚の添付文書に複数の名前(例: クラリス錠／クラリスドライシロップ)があるときは全部
        const n=x.normalize('NFKC').trim(); if(xi&&/^[\d.,]*\s*(mg|μg|g|mL|%|単位)/i.test(n)) return;   // 「／0.5mL」のような規格だけの続きは除く
        const j=n.search(FORM), b=j>0?n.slice(0,j):n; put(b.length>=2?b:n,'',i);
      });
      put(e.g,'成分',i);
    });
    SUG=[...m.values()]; SUG.forEach(x=>{ x.n=x.s.size; delete x.s; });
    return SUG;
  }
  function sugFind(v){
    const w=words(v); if(!w.length) return [];
    const k0=w[0], out=[];
    for(const x of sugList()){ if(!w.every(k=>x._n.includes(k))) continue; x._s=x._n.startsWith(k0)?0:1; out.push(x); }
    out.sort((a,b)=>a._s-b._s||b.n-a.n||a.t.length-b.t.length);
    return out.slice(0,SUG_MAX);
  }
  let sugBox=null, sugIn=null, sugAt=-1, sugItems=[];
  function sugClose(){ if(sugBox) sugBox.remove(); sugBox=null; sugIn=null; sugAt=-1; sugItems=[]; }
  function sugShow(inp){
    const v=inp.value.normalize('NFKC').trim();
    const list=v?sugFind(v):[];
    if(!list.length||(list.length===1&&list[0]._n===norm(v))){ sugClose(); return; }   // 選んだ名前そのものしか無ければ出さない
    if(sugIn!==inp){ sugClose(); sugIn=inp; sugBox=document.createElement('ul'); sugBox.className='cksug'; sugBox.setAttribute('role','listbox'); inp.closest('.ckrow').appendChild(sugBox); }
    sugItems=list; sugAt=-1;
    sugBox.innerHTML=list.map((x,i)=>`<li role="option" data-i="${i}"><span class="sn">${esc(x.t)}</span>${x.k?`<span class="sk">${x.k}</span>`:''}<span class="sc">${x.n.toLocaleString()}製品</span></li>`).join('');
  }
  function sugPick(i){
    const x=sugItems[i], inp=sugIn; if(!x||!inp) return;
    inp.value=x.t; sugClose(); run();
  }
  cqs.addEventListener('input',ev=>{ if(ev.target.classList.contains('cqi')) sugShow(ev.target); });
  cqs.addEventListener('mousedown',ev=>{ if(ev.target.closest('.cksug')) ev.preventDefault(); });   // 候補を押しても欄から外れないように
  cqs.addEventListener('focusout',ev=>{ const t=ev.target; if(t===sugIn) setTimeout(()=>{ if(sugIn===t&&document.activeElement!==t) sugClose(); },150); });
  cqs.addEventListener('keydown',ev=>{
    if(sugBox&&ev.target===sugIn&&!ev.isComposing&&ev.keyCode!==229){
      if(ev.key==='ArrowDown'||ev.key==='ArrowUp'){
        ev.preventDefault(); const n=sugItems.length;
        sugAt=ev.key==='ArrowDown'?(sugAt+1)%n:(sugAt<=0?n-1:sugAt-1);
        [...sugBox.children].forEach((li,i)=>li.classList.toggle('on',i===sugAt));
        sugBox.children[sugAt].scrollIntoView({block:'nearest'}); return;
      }
      if(ev.key==='Escape'){ sugClose(); return; }
      if(ev.key==='Enter'&&sugAt>=0){ ev.preventDefault(); sugPick(sugAt); return; }
    }
    if(ev.key!=='Enter'||ev.isComposing||ev.keyCode===229||!ev.target.classList.contains('cqi')) return;
    ev.preventDefault(); sugClose();
    const r=ev.target.closest('.ckrow'), nx=r.nextElementSibling;
    if(nx) nx.querySelector('input').focus(); else if(ev.target.value.trim()) addBox('',true); else ce.focus();
  });
  cqs.addEventListener('click',ev=>{
    const li=ev.target.closest('.cksug li'); if(li){ sugPick(+li.dataset.i); return; }
    const b=ev.target.closest('.ckdel'); if(!b) return;
    sugClose();
    const r=b.closest('.ckrow');
    if(cqs.children.length>1) r.remove(); else r.querySelector('input').value='';
    run();
  });
  let ckSeq=0, ckRaw='';
  const nameScore=(e,k0)=>(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._g.includes(k0)||e._n.includes(k0))?1:2;
  // 表になっていない本文(x)がある薬だけ、中身ファイルを読んで本文からも探す
  async function xHit(h,nk){
    if(rev.x&&!rev._x.has(h)) return '';
    try{ const d=await body(h); const x=d&&d.x; return x&&nk.every(k=>aeNorm(x).includes(k))?x:''; }catch(e){ return ''; }
  }
  async function judge(x,nk){
    x.ds=[...x.ds.values()];
    for(const v of x.ds){
      v.ids=[]; v.x='';
      if(v.h){ v.ids=(rev.h[v.h]||[]).filter(i=>nk.every(k=>rev._n[i].includes(k))); if(!v.ids.length) v.x=await xHit(v.h,nk); }
      v.st=v.ids.length||v.x?'yes':'no';
    }
    x.ds.sort((a,b)=>(a.st==='yes'?0:1)-(b.st==='yes'?0:1)||b.list.length-a.list.length);
    x.yes=x.ds.filter(v=>v.st==='yes');
    x.st=!x.yes.length?'no':x.yes.length===x.ds.length?'yes':'part';
    x.n=x.ds.reduce((s,v)=>s+v.list.length,0);
  }
  async function chkDrug(d,nk){
    const w=findWords(d,w=>items.some(e=>w.every(k=>e._h.includes(k)))), k0=w[0];
    const G=new Map();
    items.forEach(e=>{
      if(!w.every(k=>e._h.includes(k))) return;
      const g=e.g||e.n, s=nameScore(e,k0);
      if(!G.has(g)) G.set(g,{g,s,ds:new Map()});
      const x=G.get(g); x.s=Math.min(x.s,s);
      if(!x.ds.has(e.h)) x.ds.set(e.h,{h:e.h,list:[]});
      x.ds.get(e.h).list.push(e);
    });
    const gs=[...G.values()].sort((a,b)=>a.s-b.s||a.g.localeCompare(b.g,'ja'));
    const best=gs.length?gs[0].s:0;
    // 名前がいちばんよく合う成分を主に出す。ほか(配合剤など)は畳む。多すぎるぶんは判定しない
    const main=gs.filter(x=>x.s===best).slice(0,8), rest=gs.filter(x=>!main.includes(x)), restJ=rest.slice(0,30);
    for(const x of main.concat(restJ)) await judge(x,nk);
    return {d,main,restJ,nRest:rest.length};
  }
  const CKV={yes:'<span class="ckv yes">✅ 記載あり</span>',part:'<span class="ckv part">🔶 一部の製品に記載あり</span>',no:'<span class="ckv no">➖ 記載なし</span>'};
  const pdfA=e=>`<a href="${esc(PDFB+e.u)}" target="_blank" rel="noopener">📕 ${esc(e.n)} ↗</a>`;
  function ckComp(x){
    const rep=(x.yes[0]||x.ds[0]).list[0];
    let h=`<div class="ckg ${x.st}">${CKV[x.st]} <b>${esc(x.g)}</b>`;
    if(x.st==='no'){
      h+=`<br><span class="small">添付文書の「副作用」の章に「${esc(ckRaw)}」の言葉はありません${x.ds.some(v=>!v.h)?'(副作用の章が無い製品を含む)':''}</span>`;
    }else{
      const ids=[...new Set(x.yes.flatMap(v=>v.ids))].sort(cmpRow);   // 記載の違いをまたいで同じ行は1回だけ
      if(ids.length) h+=`<ul class="fkrows">${ids.map(rowHtml).join('')}</ul>`;
      const xs=x.yes.find(v=>v.x);
      if(xs) h+=`<p class="small">表になっていない記載: ${hl(xs.x,70)}</p>`;
      if(x.st==='part') h+=`<details class="more"><summary>どの製品に書いてある?</summary><div class="sjbr">${x.ds.map(v=>`<span class="ckp">${v.st==='yes'?'<b class="ckv yes">✅ 記載あり</b>':'<b class="ckv no">➖ 記載なし</b>'} ${pdfA(v.list[0])}${v.list.length>1?` <span class="small">ほか${v.list.length-1}件</span>`:''}</span>`).join('')}</div></details>`;
    }
    h+=`<p class="small">出典: ${pdfA(rep)} ｜ 製品${x.n}件${x.ds.length>1?`・記載の違い${x.ds.length}通り`+(x.st==='part'?`(うち${x.yes.length}通りに記載)`:''):''}</p></div>`;
    return h;
  }
  async function chkRun(){
    const seq=++ckSeq;
    const chunks=drugVals();
    try{ localStorage.setItem(CK,JSON.stringify(chunks)); }catch(e){}
    const raw=ce.value.normalize('NFKC').trim(), kw=raw.split(/\s+/).filter(Boolean);
    if(!chunks.length||!kw.length){ cnt.textContent=!chunks.length?'飲んでいる薬の名前を入れてください(1つの欄に1つずつ。「＋ 薬を追加」で欄が増えます)':'調べたい副作用の名前を入れてください'; res.innerHTML=''; return; }
    if(!rev){
      cnt.textContent='副作用の一覧を読み込み中…';
      try{ await loadRev(); }catch(e){ cnt.textContent='副作用の一覧を読み込めませんでした。時間をおいて開き直してください'; return; }
      if(seq!==ckSeq) return;
    }
    if(rev.x&&!rev._x) rev._x=new Set(rev.x);
    // 「アムロジピン メトホルミン」のように空白で並べて何も当たらないときは、空白でも区切り直す
    const drugs=[], any=z=>items.some(e=>z.every(k=>e._h.includes(k)));
    chunks.forEach(c=>{
      const w=c.split(/\s+/).filter(Boolean);
      if(w.length>1&&!any(findWords(c,any))) drugs.push(...w); else drugs.push(c);
    });
    const nk=toWords(kw);
    cnt.textContent='確認中…';
    const out=[];
    for(const d of drugs){ out.push(await chkDrug(d,nk)); if(seq!==ckSeq) return; }
    aeKw=kw; ckRaw=raw;
    const tally={yes:0,part:0,no:0,miss:0};
    out.forEach(o=>{ if(!o.main.length){ tally.miss++; return; } const s=o.main.some(x=>x.st==='yes')?'yes':o.main.some(x=>x.st==='part')?'part':'no'; tally[s]++; });
    cnt.textContent=`${drugs.length}種類の薬で「${raw}」を確認しました: ✅記載あり ${tally.yes}・🔶一部の製品 ${tally.part}・➖記載なし ${tally.no}`+(tally.miss?`・見つからない薬 ${tally.miss}`:'');
    res.innerHTML=out.map(o=>{
      let h=`<div class="ckdrug"><div class="ckh">💊 ${esc(o.d)}</div>`;
      if(!o.main.length) return h+'<p class="err">この名前の薬が見つかりませんでした(名前を短くするか、一般名・販売名で試してください)</p></div>';
      h+=o.main.map(ckComp).join('');
      if(o.nRest) h+=`<details class="more"><summary>名前に「${esc(o.d)}」を含むほかの成分(配合剤など)${o.nRest}件: 記載あり ${o.restJ.filter(x=>x.st!=='no').length}件</summary>${o.restJ.map(ckComp).join('')}${o.nRest>o.restJ.length?`<p class="small">ほか${o.nRest-o.restJ.length}件は省略(名前をもう少し詳しく入れてください)</p>`:''}</details>`;
      return h+'</div>';
    }).join('');
  }
  let ckT=0;
  const ckLater=()=>{ clearTimeout(ckT); ckT=setTimeout(run,250); };
  cqs.addEventListener('input',ckLater); ce.addEventListener('input',ckLater);

  function setMode(m,keep){
    mode=m==='ae'||m==='chk'?m:'drug';
    try{ localStorage.setItem(MK,mode); }catch(e){}
    document.querySelectorAll('#fkmode button').forEach(b=>b.classList.toggle('on',b.dataset.m===mode));
    document.querySelectorAll('[data-for]').forEach(el=>{ el.hidden=!el.dataset.for.split(' ').includes(mode); });
    document.getElementById('hist').style.display=mode==='drug'?'':'none';
    document.getElementById('hist2').style.display=mode==='ae'?'':'none';
    q.placeholder=mode==='ae'?'例: 間質性肺炎 / 横紋筋融解症 / 低血糖':'例: アムロジピン / ノルバスク / メトホルミン';
    if(!keep){ if(mode==='chk') ([...cqs.querySelectorAll('.cqi')].find(i=>!i.value.trim())||ce).focus(); else { q.value=''; q.focus(); } }
    run();
  }
  document.getElementById('fkmode').addEventListener('click',ev=>{ const b=ev.target.closest('button'); if(b&&b.dataset.m!==mode) setMode(b.dataset.m); });
  aeser.addEventListener('change',run); aemin.addEventListener('change',run);

  function run(){
    if(mode==='ae') return aeRun();
    if(mode==='chk') return chkRun();
    const kw=findWords(q.value,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    if(!kw.length){ cnt.textContent=`全${items.length.toLocaleString()}製品。薬剤名を入力してください`; res.innerHTML=''; groups=[]; if(hist)hist.show(); return; }
    if(hist)hist.hide();
    const k0=kw[0];
    const hits=items.filter(e=>kw.every(k=>e._h.includes(k)));
    hits.forEach(e=>{ e._s=(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._g.includes(k0)||e._n.includes(k0))?1:2; });
    hits.sort((a,b)=>a._s-b._s||a.n.localeCompare(b.n,'ja'));
    // 副作用の記載がまったく同じ製品(後発品どうしなど)は1つにまとめる
    const m=new Map();
    hits.forEach(e=>{ const k=e.h||'-'+(e._g||e._n); if(!m.has(k)) m.set(k,{h:e.h,list:[]}); m.get(k).list.push(e); });   // 章が無い製品(h=空)は成分ごとに分ける
    groups=[...m.values()];
    groups.forEach(g=>{ g._s=Math.min(...g.list.map(e=>e._s)); g.g=g.list[0].g; });
    groups.sort((a,b)=>a._s-b._s||(a.h?0:1)-(b.h?0:1)||a.g.localeCompare(b.g,'ja')||b.list.length-a.list.length||a.list[0].n.localeCompare(b.list[0].n,'ja'));
    const total=groups.length, none=groups.filter(g=>!g.h).length; groups=groups.slice(0,100);
    cnt.textContent=`${hits.length.toLocaleString()}製品・記載の違い${(total-none).toLocaleString()}通り`+(none?`・「副作用」の章なし${none.toLocaleString()}成分`:'')+(total>100?'(先頭100個を表示。もう少し絞ってください)':'')+(total?'。薬の名前をクリックすると副作用が出ます':'');
    res.innerHTML=groups.map((g,i)=>{
      const sp=g.sp=splitSame(g.list), n=sp.rest.length;
      const same=n?`<details class="more"><summary>${g.h?'ほかに同じ記載の製品':'ほかに章が無い同じ成分の製品'} ${n}件</summary><div class="sjbr">${sp.rest.map(x=>`<a href="${esc(PDFB+x.u)}" data-hl="${esc(x.n)}" target="_blank" rel="noopener">${esc(x.n)} <span class="small">${esc(x.c)}</span> ↗</a>`).join('')}</div></details>`:'';
      return `<div class="hit" data-i="${i}">${headHtml(g,'📊')}${same}<div class="fkbody" hidden></div></div>`;
    }).join('');
    if(groups.length===1) open(res.querySelector('.hit'));   // 候補が1つなら最初から開く
  }
  q.addEventListener('input',run);
  // 最初のモード: URLの #ae=間質性肺炎 なら副作用から、#アムロジピン なら薬から。どちらも無ければ前回のモード
  let m0='drug';
  try{ m0=localStorage.getItem(MK)||'drug'; }catch(e){}
  if(location.hash){
    const hv=decodeURIComponent(location.hash.slice(1));
    if(hv.startsWith('ae=')){ m0='ae'; q.value=hv.slice(3); } else { m0='drug'; q.value=hv; }
  }
  setMode(m0,true);
})();
"""


def render_fukusayo_page(store: dict | None, n_items: int) -> str:
    """副作用検索。薬剤名を打つ → 候補(記載が同じ製品はまとめる) → クリックで副作用を頻度の高い順に表示。
    中身は docs/fukusayo/b/*.json に分けてあり、開いたときに読む(全部を最初に読むと重いため)"""
    note = fukusayo_summary(store, n_items)
    js = (FUKU_JS.replace("__NORM__", NORM_JS).replace("__SAME__", SAME_JS).replace("__PDFB__", json.dumps(TENPU_PDF_BASE)).replace("__PACKB__", json.dumps(PACK_HTML_BASE))
          .replace("__NB__", str(fukusayo_index.BUCKETS)).replace("__FOLD__", json.dumps(FUKU_FOLD, ensure_ascii=False))
          .replace("__SER__", json.dumps(fukusayo_index.SERIOUS, ensure_ascii=False)))
    return f"""
<h1>📊 {FUKU_TITLE}</h1>
<div class="fkmode" id="fkmode" role="tablist"><button type="button" data-m="drug" class="on">💊 薬から<span class="mlong">探す</span></button><button type="button" data-m="ae">🔍 副作用から<span class="mlong">探す</span></button><button type="button" data-m="chk">🎯 飲んでる薬で<span class="mlong">確かめる</span></button></div>
<div class="ckin" data-for="chk" hidden>
  <div class="cklab">💊 飲んでいる薬(1つの欄に1つずつ)</div>
  <div id="cqs"></div>
  <button type="button" id="cqadd" class="ckadd">＋ 薬を追加</button>
  <label for="ce">🔍 気になる副作用</label>
  <input id="ce" type="search" autocomplete="off" placeholder="例: 便秘 / 低血糖 / 間質性肺炎">
</div>
<div class="ifbar" data-for="drug ae">
  <input id="q" type="search" placeholder="例: アムロジピン / ノルバスク / メトホルミン" autofocus autocomplete="off">
  <a class="btn" href="{PMDA_SEARCH_URL}" target="_blank" rel="noopener" title="PMDAの医療用医薬品 情報検索を別タブで開きます">PMDAで添付文書を検索 ↗</a>
</div>
<div class="aeopts" data-for="ae" hidden>
  <label><input type="checkbox" id="aeser"> ⚠ 重大な副作用だけ</label>
  <label>頻度: <select id="aemin"><option value="0">すべて</option><option value="1">1%以上</option><option value="5">5%以上</option></select></label>
</div>
<details class="help" open><summary>使い方</summary><p class="small" data-for="drug">薬剤名(一般名・販売名)を入れて候補をクリックすると、添付文書の「副作用」に書いてある項目を<b>頻度(%)の高い順</b>に並べて出します。
<span class="fkser">⚠ 重大</span>=重大な副作用、灰色の枠=臓器などの区分(肝臓・消化器など)。「頻度不明」は数が多いので畳んであります(クリックで表示)。
<b>「内訳で最大◯%」</b>=重大な副作用の見出しに頻度が無く、説明文に内訳ごとの頻度だけが書いてある項目です(〔説明文: 〕の中は添付文書の文のまま。◯%は内訳でいちばん高い頻度で、その副作用全体の頻度ではありません)。
副作用の書き方がまったく同じ製品は1つにまとめます。顆粒とゼリーのように名前がちがうものは並べて出し、会社や規格だけがちがう製品は「ほかに同じ記載の製品 ◯件」に畳みます。ひらがな/全角半角の違いは気にしなくてOK。</p>
<p class="small" data-for="ae" hidden>副作用の名前(例: 間質性肺炎)を入れると、添付文書の「副作用」にその言葉が書いてある薬を<b>成分(一般名)ごと</b>に、<b>頻度の高い順</b>に並べます。
成分名をクリックすると、書いてある行(探した言葉に色)と製品が出ます。同じ成分でも会社によって書き方・頻度の帯が違うことがあり、そのときは「記載1・記載2…」と分けて出します。
<b>言葉の一致で探す</b>ので、「間質性肺炎」と「間質性肺疾患」は別の言葉として扱います。見つからないときは、言葉を短くしたり別の言い方も試してください。スペースで区切るとAND検索です。
<b>1行に複数の副作用がまとめて書いてあるとき、頻度はその行全体のもの</b>です(探した副作用だけの頻度とは限りません。並び順は目安にして、必ず添付文書で確認してください)。
<b>「内訳で最大◯%」</b>=重大な副作用の見出しに頻度が無く、説明文に内訳ごとの頻度だけが書いてある項目です(〔説明文: 〕の中は添付文書の文のまま。◯%は内訳でいちばん高い頻度で、その副作用全体の頻度ではありません)。</p>
<p class="small" data-for="chk" hidden>いま飲んでいる薬(一般名・販売名)と気になる副作用を入れると、薬ごとに添付文書の「副作用」の章にその言葉が<b>書いてあるか</b>を出します。
<span class="ckv yes">✅ 記載あり</span>=書いてある行を頻度の帯つきで表示、<span class="ckv part">🔶 一部の製品に記載あり</span>=同じ成分でも製品(錠剤とテープ剤・会社など)によって書いてあったり無かったり(「どの製品に書いてある?」で確認)、<span class="ckv no">➖ 記載なし</span>=その言葉が書いていない。
薬は1つの欄に1つずつ入れます。名前を途中まで打つと候補が出て、選ぶと欄に入ります。「＋ 薬を追加」で欄が増え(Enterでも次の欄へ)、✕でその欄を消せます(入れた薬はこの端末にだけ覚えておきます)。<b>言葉の一致で探す</b>ので、見つからないときは言葉を短くしたり別の言い方(例: 肝障害/肝機能障害)も試してください。
<b>「内訳で最大◯%」</b>=重大な副作用の見出しに頻度が無く、説明文に内訳ごとの頻度だけが書いてある項目です(〔説明文: 〕の中は添付文書の文のまま。◯%は内訳でいちばん高い頻度で、その副作用全体の頻度ではありません)。
<b>「記載なし」は「起きない」という意味ではありません。</b>見ているのは「副作用」の章だけです(飲み合わせ・ほかの章の注意は見ていません)。必ず添付文書で確認してください。</p></details>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="hist2" style="display:none"></div>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。元データは<a href="{TENPULIST_URL}" target="_blank" rel="noopener">PMDAの添付文書 ↗</a>の「11. 副作用」の章(自宅PCの自動更新が、改版された添付文書を毎日確認して差し替えます)。
<b>添付文書の副作用は、ほとんどが「5%以上」「1～5%未満」のような幅(帯)で書かれています。</b>項目ごとのピッタリの%は、書いてある添付文書のぶんだけ出ます。
同じ帯の中の並びは添付文書の表の順です(帯の中での多い・少ないは分かりません)。表の形になっていない古い書き方の添付文書は、本文をそのまま載せています。
<b>必ず最新の添付文書で確認してください。</b></p>
<script src="../assets/hist.js"></script>
<script>{js}</script>
"""


# ---------------------------------------------------------------- 薬理作用検索
def yakuri_summary(store: dict | None, n_items: int = 0, n_if: int = 0) -> str:
    if not store:
        return "一覧データ未作成(自宅PCで python src/yakuri_index.py を実行して作成)"
    m = store.get("meta") or {}
    s = (f"一覧データ: {str(m.get('updated_at') or '')[:10]} 時点・製品 {n_items:,}件(うちIFのPDFあり {n_if:,}件)"
         f"・薬効薬理の記載の違い {m.get('bodies', 0):,}通り")
    if m.get("pending"):
        s += f"。データ収集中: 添付文書 {m.get('docs', 0) - m.get('pending', 0):,}/{m.get('targets', 0):,}件を確認済み(残りは毎日の自動更新で順次)"
    return s


YAKURI_JS = r"""
(async function(){
  const PDFB=__PDFB__, PACKB=__PACKB__, IFB=__IFB__, NB=__NB__, OPEN=__OPEN__;
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt');
  const hist=window.searchHistory?window.searchHistory({key:'tenpu-watch:yakuri',box:document.getElementById('hist'),rerun:w=>{q.value=w;run();}}):null;
  let data;
  try{ data=await (await fetch('index.json')).json(); }catch(e){ cnt.textContent='一覧データを読み込めませんでした'; return; }
  const items=data.items||[];
__NORM__  items.forEach(e=>{ e._g=norm(e.g); e._n=norm(e.n); e._h=e._g+' '+e._n+' '+norm(e.c); });
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const packHtml=u=>PACKB+u.substring(u.indexOf('_')+1)+'/';   // 先頭の企業コードを外すと添付文書HTML版のURLになる
  const ifPdf=u=>u.startsWith('http')?u:IFB+u+'.pdf';
__SAME__
  // 中身(18. 薬効薬理の見出し・本文・表)は b/00.json〜 に分けてあり、開いたときにそのファイルだけ読む
  const files={};
  function body(h){
    const k=String(parseInt(h.slice(0,2),16)%NB).padStart(2,'0');
    if(!files[k]) files[k]=fetch('b/'+k+'.json').then(r=>r.json());
    return files[k].then(d=>d[h]);
  }
  // ブロック: ["h",深さ,見出し] ["p",文] ["l",箇条書き] ["t",題名,行,注] ["g",図の題名] ["n",注]
  function blockHtml(bs){
    let h='', ul=false;
    bs.forEach(b=>{
      if(b[0]!=='l'&&ul){ h+='</ul>'; ul=false; }
      if(b[0]==='h') h+=`<div class="yr${Math.min(b[1],3)}">${esc(b[2])}</div>`;
      else if(b[0]==='p') h+=`<p>${esc(b[1])}</p>`;
      else if(b[0]==='l'){ if(!ul){ h+='<ul>'; ul=true; } h+=`<li>${esc(b[1])}</li>`; }
      else if(b[0]==='t') h+=`<table class="yrt">${b[1]?`<caption>${esc(b[1])}</caption>`:''}${b[2].map(r=>'<tr>'+r.map(c=>`<td>${esc(c)}</td>`).join('')+'</tr>').join('')}</table>${b[3]?`<p class="yrn">${esc(b[3])}</p>`:''}`;
      else if(b[0]==='g') h+=`<p class="yrg">📈 図${b[1]?': '+esc(b[1]):''}(図は添付文書のPDFで見てください)</p>`;
      else if(b[0]==='n') h+=`<p class="yrn">${esc(b[1])}</p>`;
    });
    return h+(ul?'</ul>':'');
  }
  const blen=b=>b[0]==='t'?b[2].flat().join('').length:(b[0]==='h'?0:(b[1]||'').length);
  function render(bs){
    // 「18.1 作用機序」などの大見出しごとに区切る。長い薬は作用機序と最初の項目だけ開いて、ほかは畳む
    const secs=[];
    bs.forEach(b=>{ if(b[0]==='h'&&b[1]===1) secs.push({t:b[2],b:[]}); else { if(!secs.length) secs.push({t:'',b:[]}); secs[secs.length-1].b.push(b); } });
    const long=bs.reduce((s,b)=>s+blen(b),0)>OPEN;
    return secs.map((s,i)=>{
      const moa=/作用機序/.test(s.t), inner=blockHtml(s.b);
      if(!long||moa||i===0) return `<div class="yrsec${moa?' moa':''}">${s.t?`<div class="yr1">${esc(s.t)}</div>`:''}${inner}</div>`;
      return `<details class="yrsec"><summary class="yr1">${esc(s.t)}(クリックで表示)</summary>${inner}</details>`;
    }).join('');
  }
  function links(g){
    const rep=g.list[0], withIf=g.list.find(e=>e.i);
    let h=`<div class="yrlinks">出典: ${pdfLinks(g.sp.tops)}`;
    h+=withIf
      ? `もっと詳しく(試験の中身など): <a href="${esc(ifPdf(withIf.i))}" data-hl="${esc(withIf.n)}" target="_blank" rel="noopener">📘 ${esc(withIf.n)} のIF(PDF) ↗</a><span class="small">「Ⅵ. 薬効薬理に関する項目」の章</span>`
      : `<span class="small">この製品のIFはPMDAに載っていません。</span><a href="../if/index.html#${encodeURIComponent(rep.g)}">📘 同じ成分のIFを探す →</a>`;
    return h+'</div>';
  }
  async function open(div){
    const g=groups[+div.dataset.i], box=div.querySelector('.fkbody');
    if(box.dataset.done){ box.hidden=!box.hidden; return; }
    box.dataset.done='1'; box.hidden=false;
    if(!g.h){ box.innerHTML='<p>この添付文書には「薬効薬理」の章がありません。</p>'+links(g); return; }
    box.innerHTML='<p class="small">読み込み中…</p>';
    let d;
    try{ d=await body(g.h); }catch(e){ box.innerHTML='<p class="err">読み込めませんでした。時間をおいて開き直してください。</p>'; delete box.dataset.done; return; }
    if(!d){ box.innerHTML='<p class="err">データが見つかりませんでした。</p>'+links(g); return; }
    box.innerHTML=(render(d.b||[])||'<p>薬効薬理の章に本文がありません。</p>')+links(g);
  }
  let groups=[];
  res.addEventListener('click',ev=>{
    const a=ev.target.closest('a');
    if(a&&a.classList.contains('fkopen')){ ev.preventDefault(); const w=q.value.normalize('NFKC').trim(); if(hist&&w)hist.addQuery(w); open(a.closest('.hit')); return; }
    if(a&&hist&&a.dataset.hl) hist.addOpen(a.dataset.hl,a.href);
  });
  function run(){
    const kw=findWords(q.value,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    if(!kw.length){ cnt.textContent=`全${items.length.toLocaleString()}製品。薬剤名を入力してください`; res.innerHTML=''; groups=[]; if(hist)hist.show(); return; }
    if(hist)hist.hide();
    const k0=kw[0];
    const hits=items.filter(e=>kw.every(k=>e._h.includes(k)));
    hits.forEach(e=>{ e._s=(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._g.includes(k0)||e._n.includes(k0))?1:2; });
    hits.sort((a,b)=>a._s-b._s||a.n.localeCompare(b.n,'ja'));
    // 薬効薬理の記載がまったく同じ製品(後発品どうしなど)は1つにまとめる。IFのある製品を代表にする
    const m=new Map();
    hits.forEach(e=>{ const k=e.h||'-'+(e._g||e._n); if(!m.has(k)) m.set(k,{h:e.h,list:[]}); m.get(k).list.push(e); });   // 章が無い製品(h=空)は成分ごとに分ける
    groups=[...m.values()];
    groups.forEach(g=>{ g._s=Math.min(...g.list.map(e=>e._s)); g.list.sort((a,b)=>a._s-b._s||(b.i?1:0)-(a.i?1:0)); g.g=g.list[0].g; });
    groups.sort((a,b)=>a._s-b._s||(a.h?0:1)-(b.h?0:1)||a.g.localeCompare(b.g,'ja')||b.list.length-a.list.length||a.list[0].n.localeCompare(b.list[0].n,'ja'));
    const total=groups.length, none=groups.filter(g=>!g.h).length; groups=groups.slice(0,100);
    cnt.textContent=`${hits.length.toLocaleString()}製品・記載の違い${(total-none).toLocaleString()}通り`+(none?`・「薬効薬理」の章なし${none.toLocaleString()}成分`:'')+(total>100?'(先頭100個を表示。もう少し絞ってください)':'')+(total?'。薬の名前をクリックすると薬理作用が出ます':'');
    res.innerHTML=groups.map((g,i)=>{
      const sp=g.sp=splitSame(g.list), n=sp.rest.length;
      const same=n?`<details class="more"><summary>${g.h?'ほかに同じ記載の製品':'ほかに章が無い同じ成分の製品'} ${n}件</summary><div class="sjbr">${sp.rest.map(x=>`<a href="${esc(PDFB+x.u)}" data-hl="${esc(x.n)}" target="_blank" rel="noopener">${esc(x.n)} <span class="small">${esc(x.c)}</span> ↗</a>`+(x.i?`<a href="${esc(ifPdf(x.i))}" data-hl="${esc(x.n)}" target="_blank" rel="noopener"><span class="small">📘 IF ↗</span></a>`:'')).join('')}</div></details>`:'';
      return `<div class="hit" data-i="${i}">${headHtml(g,'🧬')}${same}<div class="fkbody" hidden></div></div>`;
    }).join('');
    if(groups.length===1) open(res.querySelector('.hit'));   // 候補が1つなら最初から開く
  }
  q.addEventListener('input',run);
  if(location.hash){ q.value=decodeURIComponent(location.hash.slice(1)); }
  run();
})();
"""


def render_yakuri_page(store: dict | None, n_items: int, n_if: int) -> str:
    """薬理作用検索。薬剤名を打つ → 候補(記載が同じ製品はまとめる) → クリックで添付文書の「18. 薬効薬理」を表示+IFのPDFへのリンク。
    中身は docs/yakuri/b/*.json に分けてあり、開いたときに読む(全部を最初に読むと重いため)。
    IFの本文は載せない(製薬企業の著作物で、PMDAが無断の転載をお断りしているため。2026-10-25 決定)"""
    note = yakuri_summary(store, n_items, n_if)
    js = (YAKURI_JS.replace("__NORM__", NORM_JS).replace("__SAME__", SAME_JS).replace("__PDFB__", json.dumps(TENPU_PDF_BASE)).replace("__PACKB__", json.dumps(PACK_HTML_BASE))
          .replace("__IFB__", json.dumps(IF_PDF_BASE)).replace("__NB__", str(yakuri_index.BUCKETS))
          .replace("__OPEN__", str(YAKURI_OPEN_CHARS)))
    return f"""
<h1>🧬 {YAKURI_TITLE}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: エンパグリフロジン / ジャディアンス / ロキソプロフェン" autofocus autocomplete="off">
  <a class="btn" href="{PMDA_SEARCH_URL}" target="_blank" rel="noopener" title="PMDAの医療用医薬品 情報検索を別タブで開きます">PMDAで添付文書を検索 ↗</a>
</div>
<details class="help" open><summary>使い方</summary><p class="small">薬剤名(一般名・販売名)を入れて候補をクリックすると、添付文書の「<b>18. 薬効薬理</b>」(作用機序=どうやって効くのか・薬理作用)を出します。
長い薬は「作用機序」と最初の項目だけ開いて、ほかの項目は畳んであります(クリックで表示)。もっと詳しく知りたいときは、下の「📘 IF(PDF)」から<b>インタビューフォームの「Ⅵ. 薬効薬理に関する項目」</b>を開いてください。
書き方がまったく同じ製品は1つにまとめます。錠とOD錠のように名前がちがうものは並べて出し、会社や規格だけがちがう製品は「ほかに同じ記載の製品 ◯件」に畳みます。ひらがな/全角半角の違いは気にしなくてOK。</p></details>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。元データは<a href="{TENPULIST_URL}" target="_blank" rel="noopener">PMDAの添付文書 ↗</a>の「18. 薬効薬理」の章(自宅PCの自動更新が、改版された添付文書を毎日確認して差し替えます)。
文献番号は省いています。図は文字にできないので題名だけ出しています(図は添付文書のPDFで見てください)。
<b>インタビューフォームの本文はこのページには載せていません</b>(各製薬企業が作成した資料のため。PDFへのリンクだけ置いています)。
<b>必ず最新の添付文書・インタビューフォームで確認してください。</b></p>
<script src="../assets/hist.js"></script>
<script>{js}</script>
"""


# ---------------------------------------------------------------- 重篤副作用疾患別対応マニュアル(PMDA・厚労省)
# 略語・よくある書き方 → 検索で引っかかるように足す言葉(画面には出さない)。わたし(ネームレス)が足した補助で、本家の表には無い
JUUTOKU_ALIASES = {
    "スティーヴンス・ジョンソン症候群": "SJS スティーブンスジョンソン",
    "中毒性表皮壊死融解症": "TEN",
    "薬剤性過敏症症候群": "DIHS DRESS",
    "急性汎発性発疹性膿疱症": "AGEP",
    "播種性血管内凝固": "DIC",
    "急性呼吸窮迫症候群": "ARDS",
    "薬剤関連顎骨壊死": "MRONJ ARONJ BRONJ ビスホスホネート",
    "間質性肺炎": "ILD 薬剤性肺障害",
    "急性腎障害": "AKI",
    "悪性症候群": "NMS",
    "偽膜性大腸炎": "CDI クロストリディオイデス ディフィシル",
    "横紋筋融解症": "CK上昇",
    "薬物性肝障害": "DILI 肝機能障害",
    "腫瘍崩壊症候群": "TLS",
    "偽アルドステロン症": "甘草 低カリウム",
}


# ---------------------------------------------------------------- 併用禁忌チェック
def heiyo_summary(store: dict | None, stats: dict | None) -> str:
    if not store:
        return "一覧データ未作成(自宅PCで python src/heiyo_index.py を実行して作成)"
    m = store.get("meta") or {}
    st = stats or {}
    s = (f"一覧データ: {str(m.get('updated_at') or '')[:10]} 時点・添付文書 {m.get('docs', 0):,}/{m.get('targets', 0):,}件を確認済み"
         f"(うち併用禁忌の記載あり {m.get('with_ci', 0):,}件・書き方の違い {m.get('bodies', 0):,}通り)")
    if st.get("rows"):
        s += f"。併用禁忌の行 {st['rows']:,}行のうち、名前で照合できない行 {st.get('free_rows', 0):,}行"
    if m.get("pending"):
        s += f"。データ収集中: 残り {m['pending']:,}件は毎日の自動更新で順次読み込みます(まだ読めていない薬も、相手の薬の添付文書からは確認できます)"
    return s


HEIYO_JS = r"""
(async function(){
  const PDFB=__PDFB__, PACKB=__PACKB__, NB=__NB__, SK='tenpu-watch:heiyo:mine', SUGMAX=30;
  const box=document.getElementById('hqs'), cnt=document.getElementById('cnt'), res=document.getElementById('res');
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
__NORM__  const br=s=>esc(s).replace(/\n/g,'<br>');
  const co=c=>(c||'').split(' / ')[0].replace(/^[^／]*／/,'');   // 会社名は最初の1社だけ(「製造販売元／」などは外す)
  const pdf=e=>`<a href="${esc(PDFB+e.u)}" target="_blank" rel="noopener">📕 ${esc(e.n)} の添付文書(PDF) ↗</a> ｜ <a href="${esc(PACKB+e.u.substring(e.u.indexOf('_')+1)+'/')}" target="_blank" rel="noopener">HTML版 ↗</a>`;
  cnt.textContent='薬の一覧を読み込み中…';
  let data;
  try{ data=await (await fetch('index.json')).json(); }catch(e){ cnt.textContent='一覧データを読み込めませんでした。時間をおいて開き直してください'; return; }
  const items=data.items||[], cores=data.cores||[];
  items.forEach(e=>{ e._n=norm(e.n); e._g=norm(e.g); e._h=e._g+' '+e._n+' '+norm(e.c); e._k=new Set(e.k||[]); });
  // 中身(併用禁忌の表)は b/00.json〜 に分けてあり、選んだ薬のぶんだけ読む
  const files={};
  function body(h){
    const k=String(parseInt(h.slice(0,2),16)%NB).padStart(2,'0');
    if(!files[k]) files[k]=fetch('b/'+k+'.json').then(r=>{
      if(!r.ok) throw new Error('添付文書データの読込失敗');
      return r.json();
    });
    return files[k].then(d=>d[h]);
  }

  // ---- 入力欄: 打つと候補が出る → 選ぶとその欄に確定 ----
  const EX=['バイアグラ','ニトロペン','クラリス'];
  function addRow(e,focus){
    const row=document.createElement('div'); row.className='ckrow hyrow';
    row.innerHTML=`<div class="hybox"><input type="text" class="cqi" autocomplete="off" enterkeyhint="search" role="combobox" aria-autocomplete="list" placeholder="例: ${EX[box.children.length%EX.length]}"><div class="hysel small" hidden></div><div class="hysug" role="listbox" hidden></div></div><button type="button" class="ckdel" title="この欄を消す" aria-label="この欄を消す">✕</button>`;
    box.appendChild(row);
    if(e) fix(row,e,true);
    if(focus) row.querySelector('input').focus();
    return row;
  }
  function fix(row,e,quiet){
    const i=row.querySelector('input'), sel=row.querySelector('.hysel');
    row.dataset.u=e.u; row._e=e; i.value=e.n; i.classList.add('fixed');
    sel.hidden=false; sel.textContent=`✔ ${e.g} ｜ ${co(e.c)}`;
    closeSug(row);
    if(!quiet){
      save(); check();
      // 空いている欄が無ければ1つ足して、そこへ移る(続けて入れやすいように)
      const empty=[...box.querySelectorAll('.hyrow')].find(r=>!r._e&&!r.querySelector('input').value.trim());
      (empty||addRow(null)).querySelector('input').focus();
    }
  }
  function unfix(row){
    if(!row._e) return;
    delete row.dataset.u; row._e=null;
    row.querySelector('input').classList.remove('fixed');
    row.querySelector('.hysel').hidden=true;
    save(); check();
  }
  function closeSug(row){ const s=row.querySelector('.hysug'); s.hidden=true; s.innerHTML=''; row._hits=[]; row._act=-1; }
  function suggest(row){
    const i=row.querySelector('input'), s=row.querySelector('.hysug');
    const kw=findWords(i.value,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    if(!kw.length){ closeSug(row); return; }
    const k0=kw[0];
    let hits=items.filter(e=>kw.every(k=>e._h.includes(k)));
    hits.forEach(e=>{ e._s=(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._g.includes(k0)||e._n.includes(k0))?1:2; });
    hits.sort((a,b)=>a._s-b._s||a.g.localeCompare(b.g,'ja')||a.n.localeCompare(b.n,'ja'));
    const total=hits.length; hits=hits.slice(0,SUGMAX);
    row._hits=hits; row._act=-1;
    s.innerHTML=hits.length
      ? hits.map((e,j)=>`<button type="button" class="hyopt" role="option" data-j="${j}"><b>${esc(e.n)}</b><span class="small">${esc(e.g)} ｜ ${esc(co(e.c))}</span></button>`).join('')
        +(total>SUGMAX?`<div class="small hymore">ほか ${total-SUGMAX}件。もう少し詳しく入れてください(スペースで区切って会社名なども使えます)</div>`:'')
      : '<div class="small hymore">見つかりません。名前を短くするか、一般名・販売名で試してください</div>';
    s.hidden=false;
  }
  function move(row,d){
    const opts=row.querySelectorAll('.hyopt'); if(!opts.length) return;
    row._act=(row._act+d+opts.length)%opts.length;
    opts.forEach((o,j)=>o.classList.toggle('act',j===row._act));
    opts[row._act].scrollIntoView({block:'nearest'});
  }
  box.addEventListener('input',ev=>{
    const row=ev.target.closest('.hyrow'); if(!row) return;
    unfix(row); suggest(row);
  });
  box.addEventListener('focusin',ev=>{ const row=ev.target.closest('.hyrow'); if(row&&ev.target.matches('input')&&!row._e&&ev.target.value.trim()) suggest(row); });
  box.addEventListener('keydown',ev=>{
    const row=ev.target.closest('.hyrow'); if(!row||!ev.target.matches('input')) return;
    if(ev.isComposing||ev.keyCode===229) return;   // 日本語の変換中のキーでは動かない
    if(ev.key==='ArrowDown'){ ev.preventDefault(); if(row.querySelector('.hysug').hidden) suggest(row); move(row,1); }
    else if(ev.key==='ArrowUp'){ ev.preventDefault(); move(row,-1); }
    else if(ev.key==='Escape'){ closeSug(row); }
    else if(ev.key==='Enter'){
      ev.preventDefault();
      const hs=row._hits||[];
      if(row._act>=0&&hs[row._act]) fix(row,hs[row._act]);
      else if(hs.length===1) fix(row,hs[0]);
      else if(hs.length) move(row,1);
    }
  });
  // 候補のクリック(入力欄のフォーカスが外れる前に拾う)
  box.addEventListener('pointerdown',ev=>{
    const o=ev.target.closest('.hyopt'); if(!o) return;
    ev.preventDefault();
    const row=o.closest('.hyrow'); fix(row,row._hits[+o.dataset.j]);
  });
  box.addEventListener('click',ev=>{
    const o=ev.target.closest('.hyopt');
    if(o){ const row=o.closest('.hyrow'); if(row._hits&&row._hits[+o.dataset.j]&&!row._e) fix(row,row._hits[+o.dataset.j]); return; }
    const b=ev.target.closest('.ckdel'); if(!b) return;
    const row=b.closest('.hyrow');
    if(box.children.length>1) row.remove(); else { row.querySelector('input').value=''; unfix(row); closeSug(row); }
    save(); check();
  });
  document.addEventListener('pointerdown',ev=>{ if(!ev.target.closest('.hybox')) box.querySelectorAll('.hyrow').forEach(closeSug); });
  document.getElementById('hqadd').addEventListener('click',()=>addRow(null,true));
  // 選んだ薬はこの端末にだけ覚えておく
  function save(){
    try{ localStorage.setItem(SK,JSON.stringify([...box.querySelectorAll('.hyrow')].filter(r=>r._e).map(r=>[r._e.u,r._e.n]))); }catch(e){}
  }
  let saved=[];
  try{ saved=JSON.parse(localStorage.getItem(SK)||'[]'); }catch(e){}
  const byU=new Map(items.map(e=>[e.u,e]));
  saved.forEach(([u,n])=>{ const e=byU.get(u)||items.find(x=>x.n===n); if(e) addRow(e); });
  addRow(null);
  box.addEventListener('focusout',()=>setTimeout(()=>{ if(!box.contains(document.activeElement)) box.querySelectorAll('.hyrow').forEach(closeSug); },150));

  // ---- 判定 ----
  const hitRow=(g,K)=>(g||[]).some(alts=>alts.some(a=>a.length&&a.every(i=>K.has(i))));
  // 目で確かめる行: 名前で照合できない行と、名前は照合できても「β刺激薬(ベネトリン等)」のように相手が省略されている行
  const noName=r=>!(r[3]||[]).length, etcRow=r=>!noName(r)&&/等|など/.test(r[0]);
  function mark(text,K){
    // 相手の薬の欄の中で、もう一方の薬の成分名に色を付ける(なぜ当たったかが分かるように)
    let h=br(text);
    [...K].map(i=>cores[i]).filter(Boolean).sort((a,b)=>b.length-a.length).forEach(c=>{
      const re=new RegExp(esc(c).replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'g'); h=h.replace(re,m=>`<mark>${m}</mark>`);
    });
    return h;
  }
  function rowHtml(r,K){
    return `<div class="hyr"><div class="hyn"><span class="hylb">相手の薬</span>${K?mark(r[0],K):br(r[0])}</div>`
      +(r[1]?`<div><span class="hylb">臨床症状・措置方法</span>${br(r[1])}</div>`:'')
      +(r[2]?`<div class="small"><span class="hylb">機序・危険因子</span>${br(r[2])}</div>`:'')+'</div>';
  }
  let seq=0;
  async function check(){
    const s=++seq;
    const rows=[...box.querySelectorAll('.hyrow')];
    const sel=rows.filter(r=>r._e).map(r=>r._e);
    const loose=rows.filter(r=>!r._e&&r.querySelector('input').value.trim()).length;
    const warn=loose?`(候補から選んでいない欄が${loose}つあります。候補をクリックして確定してください)`:'';
    if(sel.length<1){ cnt.textContent='調べたい薬の名前を入れて、出てきた候補から選んでください'+warn; res.innerHTML=''; return; }
    cnt.textContent='確認中…';
    res.innerHTML='';
    const bodies=new Map();
    for(const e of sel){
      if(e.h&&!bodies.has(e.h)){ try{ bodies.set(e.h,await body(e.h)); }catch(err){ bodies.set(e.h,null); } }
    }
    if(s!==seq) return;
    const pairs=[], nohit=[], pending=[];
    for(let a=0;a<sel.length;a++) for(let b=a+1;b<sel.length;b++){
      const A=sel[a], B=sel[b], found=[], issues=[];
      for(const [X,Y] of [[A,B],[B,A]]){
        if(X.h==='') continue; // 確認済み：索引に10.1の記載なし
        if(!X.h){ issues.push({e:X, reason:'添付文書が未取得'}); continue; }
        const d=bodies.get(X.h);
        if(!d||!Array.isArray(d.r)){ issues.push({e:X, reason:'併用禁忌データを読み込めない'}); continue; }
        const rs=d.r.filter(r=>hitRow(r[3],Y._k));
        if(rs.length) found.push({X,Y,rs});
        if(d.x||d.r.some(noName)) issues.push({e:X, reason:'自動照合できない行・本文あり'});
        if(d.r.some(etcRow)) issues.push({e:X, reason:'「等」「など」で相手の薬が省略された行あり'});
        if(d.r.length&&!Y._k.size) issues.push({e:Y, reason:'照合に使う成分を特定できない'});
      }
      (found.length?pairs:issues.length?pending:nohit).push({A,B,found,issues});
    }
    const nPair=sel.length*(sel.length-1)/2;
    cnt.innerHTML=sel.length<2
      ? '薬をもう1つ以上選ぶと、組み合わせを確認します'+esc(warn)
      : `${sel.length}種類の薬・${nPair}通りの組み合わせ: `
        +(pairs.length?`<b class="hyng">🚫 併用禁忌の記載あり ${pairs.length}組</b>`:'<b>🚫 併用禁忌の記載あり 0組</b>')+` ・👀 未確認・要目視 ${pending.length}組 ・➖ 自動照合では一致なし（10.1のみ） ${nohit.length}組`+esc(warn);
    const issueList=p=>`<ul>${p.issues.map(i=>`<li>${esc(i.e.n)}：${esc(i.reason)}（${pdf(i.e)}）</li>`).join('')}</ul>`;
    let h='';
    h+=pairs.map(p=>`<div class="hyhit"><div class="hyh">🚫 <b>${esc(p.A.n)}</b> × <b>${esc(p.B.n)}</b></div>`
      +p.found.map(f=>`<div class="hysrc">📕 <b>${esc(f.X.n)}</b> の添付文書の「併用禁忌」に、${esc(f.Y.g||f.Y.n)} の記載があります</div>`
        +f.rs.map(r=>rowHtml(r,f.Y._k)).join('')+`<p class="small">出典: ${pdf(f.X)}</p>`).join('')
      +(p.issues.length?`<details class="more hyfree"><summary>👀 別途確認が必要な箇所</summary>${issueList(p)}</details>`:'')
      +'</div>').join('');
    if(pending.length) h+=`<details class="more hyfree" open><summary>👀 未確認・要目視 ${pending.length}組</summary><ul>${pending.map(p=>`<li><b>${esc(p.A.n)} × ${esc(p.B.n)}</b>${issueList(p)}</li>`).join('')}</ul></details>`;
    if(nohit.length) h+=`<details class="more hyno"><summary>➖ 自動照合では一致なし（10.1のみ） ${nohit.length}組</summary><ul>${nohit.map(p=>`<li>${esc(p.A.n)} × ${esc(p.B.n)}</li>`).join('')}</ul></details>`;
    // 薬ごとの併用禁忌(名前で照合できない行=分類で書かれた行などは、ここで目で確かめてもらう)
    h+='<h2 class="hy2">💊 薬ごとの併用禁忌</h2>'+sel.map(e=>{
      let t=`<div class="ckdrug"><div class="ckh">💊 ${esc(e.n)}</div><div class="small">${esc(e.g)} ｜ ${esc(co(e.c))}</div>`;
      if(e.h==='') return t+`<p class="small">取得済みのデータでは、10.1の記載は見つかっていません。</p><p class="small">出典: ${pdf(e)}</p></div>`;
      if(!e.h) return t+`<p class="small">この薬の添付文書は未取得です。原文で確認してください。</p><p class="small">出典: ${pdf(e)}</p></div>`;
      const d=bodies.get(e.h);
      if(!d||!Array.isArray(d.r)) return t+`<p class="err">併用禁忌データを読み込めませんでした。原文で確認してください。</p><p class="small">出典: ${pdf(e)}</p></div>`;
      const rs=d.r, free=rs.filter(noName), etc=rs.filter(etcRow);
      if(free.length||d.x) t+=`<details class="more hyfree" open><summary>👀 名前で照合できなかった行 ${free.length+(d.x?1:0)}件(目で確かめてください)</summary><p class="small">「骨髄抑制を起こす薬剤」のように分類で書かれた相手や、いまは販売されていない薬の名前など。ほかの薬が当てはまらないか確認してください。</p>${free.map(r=>rowHtml(r)).join('')}${d.x?`<div class="hyr"><div class="hyn"><span class="hylb">表になっていない記載</span>${br(d.x)}</div></div>`:''}</details>`;
      if(etc.length) t+=`<details class="more hyfree" open><summary>👀 「等」「など」で相手の薬が省略された行 ${etc.length}件(目で確かめてください)</summary><p class="small">「β刺激薬(ベネトリン等)」のように、書かれていない薬も相手に含まれる行です。ほかの薬が当てはまらないか確認してください。</p>${etc.map(r=>rowHtml(r)).join('')}</details>`;
      t+=`<details class="more"><summary>この薬の併用禁忌をすべて見る(${rs.length}行)</summary>${rs.map(r=>rowHtml(r)).join('')}</details>`;
      return t+`<p class="small">出典: ${pdf(e)}</p></div>`;
    }).join('');
    res.innerHTML=h;
  }
  check();
})();
"""


def render_heiyo_page(store: dict | None, stats: dict | None) -> str:
    """併用禁忌チェック。薬を1つの欄に1つずつ(打つと候補 → 選ぶと確定)→ 組み合わせごとに添付文書の「併用禁忌」の記載を出す。
    中身(併用禁忌の表)は docs/heiyo/b/*.json に分けてあり、選んだ薬のぶんだけ読む"""
    note = heiyo_summary(store, stats)
    js = (HEIYO_JS.replace("__NORM__", NORM_JS).replace("__PDFB__", json.dumps(TENPU_PDF_BASE)).replace("__PACKB__", json.dumps(PACK_HTML_BASE))
          .replace("__NB__", str(heiyo_index.BUCKETS)))
    return f"""
<h1>🚫 {HEIYO_TITLE}</h1>
<div class="ckin hyin">
  <div class="cklab">💊 調べたい薬(1つの欄に1つずつ。名前を入れて、出てきた候補から選ぶ)</div>
  <div id="hqs"></div>
  <button type="button" id="hqadd" class="ckadd">＋ 薬を追加</button>
</div>
<details class="help" open><summary>使い方</summary><p class="small">薬の名前(一般名・販売名・会社名。スペースで区切って絞り込み)を入れると候補が出ます。<b>候補をクリック(またはEnter)で、その欄に確定</b>します。確定すると次の欄が出ます。✕でその欄を消せます(選んだ薬はこの端末にだけ覚えておきます)。
薬が2つ以上そろうと、すべての組み合わせについて、<b>どちらかの添付文書の「併用禁忌」に、もう一方の成分の名前が書いてあるか</b>を出します。</p>
<p class="small"><b class="hyng">「自動照合では一致なし」は「一緒に使っても安全」という意味ではありません。</b>自動照合の対象は、取得済みの添付文書の「10.1 併用禁忌」の表だけです（併用注意・ほかの章は対象外）。添付文書を読めない場合や、表に自動照合できない行・「等」「など」で相手の薬が省略された行・表になっていない記載がある場合は「未確認・要目視」に分けます。
名前の突き合わせは機械的なので、「CYP3A4を強く阻害する薬剤」のような<b>分類での書き方は照合できません</b>。下の「💊 薬ごとの併用禁忌」の「👀」の行も確認してください。<b>必ず最新の添付文書で確認してください。</b></p></details>
<p class="small" id="cnt"></p>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。元データは<a href="{TENPULIST_URL}" target="_blank" rel="noopener">PMDAの添付文書 ↗</a>の「10.1 併用禁忌」の表(自宅PCの自動更新が、改版された添付文書を毎日確認して差し替えます)。
成分の名前は、添付文書一覧の一般名から塩・水和物などを外したもの(ワルファリンカリウム → ワルファリン)と販売名で突き合わせています。「・」でつながった配合剤の書き方(例: ボノプラザン・アモキシシリン・クラリスロマイシン)は、全部の成分を含む薬だけに当てています。</p>
<script>{js}</script>
"""


def render_juutoku_page(idx: dict | None) -> str:
    """副作用名・病型・症状のことばで絞り込む → クリックでPMDAのPDF(別タブ)。
    約80件と少ないので、一覧は最初からHTMLに書いておき(臓器別に畳む)、入力で表示/非表示を切り替えるだけ"""
    hc_url = juutoku_index.HC_URL
    if not idx or not idx.get("items"):
        return (f"<h1>🚨 {JUUTOKU_FULL}</h1><p>一覧データ未作成(python src/run.py --build-only --juutoku-index で作成)。"
                f'<a href="{hc_url}" target="_blank" rel="noopener">PMDAの一覧を開く ↗</a></p>')
    m = idx.get("meta") or {}
    cats = idx.get("cats") or []
    items = idx.get("items") or []

    norm = norm_text   # JS側(NORM_JS)と同じそろえ方

    def a(u: str, t: str, cls: str = "") -> str:
        return f'<a{f" class={chr(34)}{cls}{chr(34)}" if cls else ""} href="{esc(u)}" target="_blank" rel="noopener">{t}</a>'

    out = [f"""<h1>🚨 {JUUTOKU_FULL}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: 間質性肺炎 / SJS / めまい / せん妄" autocomplete="off">
  {a(hc_url, "PMDAの一覧を開く ↗", "btn")}
</div>
<details class="help" open><summary>使い方</summary><p class="small">厚生労働省が作成し、PMDAのサイトで公開している「{JUUTOKU_FULL}」
(重い副作用ごとに、早く見つけるポイント・見分け方・治療法などをまとめたPDF)を探せます。
<b>副作用名</b>(例: <code>横紋筋融解症</code>)、<b>病型・略語</b>(例: <code>SJS</code> <code>DIC</code>)、<b>症状のことば</b>(例: <code>めまい</code>)で絞り込めます。
<b>副作用名をクリックすると医療関係者向けのPDFが新しいタブで開きます</b>。「👤 患者向け」は患者・一般の方向けの版です。
スペース区切りで絞り込み。ひらがな/全角半角の違いは気にしなくてOK。</p></details>
<p class="small" id="cnt">全{len(items)}件・{len(cats)}区分(臓器別)。区分名をタップすると開きます</p>"""]
    if m.get("irae"):
        ir = m["irae"]
        out.append(f'<p class="small">🛡 横断的なマニュアル: {a(ir["u"], esc(ir["n"]) + " ↗")}'
                   f'(関連する各マニュアルとあわせて読む前提のもの)</p>')
    out.append('<div id="jlist">')
    for ci, c in enumerate(cats):
        rows = [it for it in items if it.get("c") == ci]
        hits = []
        for it in rows:
            alias = " ".join(v for k, v in JUUTOKU_ALIASES.items() if k in it["n"])
            sn = norm(" ".join([it["n"], it.get("pn") or ""] + (it.get("sub") or []) + [alias]))
            sy = norm(it.get("sym") or "")
            when = f'{it["made"]}作成' + "".join(f"・{r}" for r in it.get("rev") or [])
            links = []
            if it.get("pu"):
                links.append(a(it["pu"], "👤 患者向け ↗"))
            for x in it.get("x") or []:
                links.append(a(x["u"], esc(x["t"]) + " ↗"))
            h = (f'<div class="hit jhit" data-n="{esc(sn)}" data-y="{esc(sy)}">'
                 f'{a(it["u"], "📕 " + esc(it["n"]), "ifa")} <span class="small">{esc(it.get("z") or "")}</span>'
                 f'<br><span class="small">📅 {esc(when)}</span>')
            if it.get("sub"):
                h += f'<br><span class="small">病型・別名: {esc("／".join(it["sub"]))}</span>'
            if links:
                h += f'<br><span class="small">{" ｜ ".join(links)}</span>'
            if it.get("sym"):
                h += (f'<details class="more jsym"><summary>主な症状(患者さんが気づく症状)</summary>'
                      f'<p class="small">{esc(it["sym"]).replace(chr(10), "<br>")}</p></details>')
            hits.append(h + "</div>")
        src = []
        if c.get("mhlw"):
            src.append(a(c["mhlw"], f"厚生労働省の「{esc(c['n'])}」のページ ↗") + (f"({esc(c['mhlw_t'])})" if c.get("mhlw_t") else "")
                       + "…旧版・分冊(患者の皆様へ/医療関係者の皆様へ/引用文献)もここ")
        src.append(a(c.get("anchor") or hc_url, "PMDAの表 ↗"))
        out.append(f'<details class="jcat"><summary>{esc(c["n"])} <span class="small">({len(rows)})</span></summary>'
                   + "".join(hits) + f'<p class="small jsrc">{" ｜ ".join(src)}</p></details>')
    out.append("</div>")
    srcs = m.get("sources") or {}
    out.append(f"""<p class="small" id="ifmeta">一覧データ: {esc(str(m.get("fetched_at") or "")[:10])} 時点・{len(items)}件。
出典: 独立行政法人医薬品医療機器総合機構(PMDA)ウェブサイト「{a(srcs.get("hc") or hc_url, JUUTOKU_FULL + "(医療関係者向け)")}」
「{a(srcs.get("pub") or juutoku_index.PUB_URL, "同(患者・一般の方向け)")}」、厚生労働省ウェブサイト「{a(srcs.get("mhlw") or juutoku_index.MHLW_URL, JUUTOKU_FULL)}」をもとに作成
(表を区分ごとに並べ直し、略語での検索を足す加工をしています。{a(srcs.get("policy") or juutoku_index.PMDA_POLICY_URL, "PMDAサイトポリシー(公共データ利用規約 第1.0版)")})。
一覧は毎日1回取り直しています。PDF本体はこのサイトには保存していません(PMDAのサイトからそのまま開きます)。
<b>マニュアルの内容は作成・改定時点の情報です。個々の薬の最新情報は必ず添付文書等で確認してください</b>。</p>
<script>
(function(){{
  const q=document.getElementById('q'), cnt=document.getElementById('cnt'), list=document.getElementById('jlist');
  const cats=[...list.querySelectorAll('details.jcat')], hits=[...list.querySelectorAll('.jhit')];
  const base=cnt.textContent;
{NORM_JS}  function run(){{
    const kw=words(q.value);
    if(!kw.length){{
      hits.forEach(h=>{{h.hidden=false; const d=h.querySelector('.jsym'); if(d)d.open=false;}});
      cats.forEach(c=>{{c.hidden=false; c.open=false;}});
      cnt.textContent=base; return;
    }}
    let n=0;
    hits.forEach(h=>{{
      const nm=h.dataset.n, sy=h.dataset.y;
      const ok=kw.every(k=>nm.includes(k)||sy.includes(k));
      h.hidden=!ok; if(ok)n++;
      const d=h.querySelector('.jsym'); if(d)d.open=ok&&!kw.every(k=>nm.includes(k));   // 症状で引っかかったときは症状を開いて見せる
    }});
    cats.forEach(c=>{{ const any=[...c.querySelectorAll('.jhit')].some(h=>!h.hidden); c.hidden=!any; c.open=any; }});
    cnt.textContent=n?`${{n}}件`:'見つかりませんでした。ことばを短くするか、PMDAの一覧も見てください';
  }}
  q.addEventListener('input',run);
  if(location.hash){{ q.value=decodeURIComponent(location.hash.slice(1)); }}
  if(q.value) run();
}})();
</script>""")
    return "\n".join(out)


# ---------------------------------------------------------------- 透析投薬ガイドライン検索(白鷺病院)
def touseki_summary(idx: dict | None) -> str:
    if not idx:
        return "一覧データ未作成(python src/run.py --build-only --touseki-index で作成)"
    m = idx.get("meta") or {}
    s = f"一覧データ: {str(m.get('fetched_at') or '')[:10]} 時点・{m.get('count', len(idx.get('items') or [])):,}件"
    src = " / ".join(x for x in (m.get("edition") or "", (m.get("db_updated") + " 更新") if m.get("db_updated") else "") if x)
    if src:
        s += f"(白鷺病院のデータベース: {src})"
    return s


def render_touseki_page(idx: dict | None) -> str:
    """薬剤名を打つ → 候補が即出る → クリックで白鷺病院のガイドラインPDF(別タブ)。
    保険で「白鷺病院の索引(◯行)を開く」ボタンも付ける(入力の先頭文字から行を決める)"""
    note = touseki_summary(idx)
    idx_base = touseki_index.INDEX_URL.replace("{key}.html", "")   # …/pdf/index/index-  (+ key + .html)
    return f"""
<h1>🩸 {TOUSEKI_TITLE}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: アーチスト / カルベジロール / バクタ" autofocus autocomplete="off">
  <a id="rowlink" class="btn" href="{touseki_index.INDEX_TOP_URL}" target="_blank" rel="noopener" title="白鷺病院の五十音順索引(元ページ)を別タブで開きます。入力した薬剤名の頭文字の行に飛びます">白鷺病院の索引を開く ↗</a>
</div>
<details class="help" open><summary>使い方</summary><p class="small">白鷺病院 薬剤科が公開している「<a href="{touseki_index.GATE_URL}" target="_blank" rel="noopener">透析患者に対する投薬ガイドライン ↗</a>」
(透析患者・保存期CKD患者への投与方法の目安、薬物動態、透析性などを薬剤ごとにまとめたPDF)を薬剤名で探せます。
商品名(先発品名が中心)で検索。一般名(例: カルベジロール)でも多くの薬がヒットします。<b>候補をクリックするとPDFが新しいタブで開きます</b>(白鷺病院サイト上のPDF)。
スペース区切りで絞り込み(例: <code>アーチスト 錠</code>)。ひらがな/全角半角の違いは気にしなくてOK。</p></details>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。一覧は白鷺病院の五十音順索引(ア行〜ワ行の44ページ)から作った写しで、毎日0:15に取り直しています。PDF本体はこのサイトには保存していません(白鷺病院サイトからそのまま開きます)。
索引の「▼◎○△」は白鷺病院内の採用区分なので省いています。一般名はPMDA添付文書一覧との突き合わせで自動的に補ったもので、付いていない薬・合わない薬もあります。
<b>ガイドラインの内容は改訂時点の情報です。最新情報は必ず添付文書等で確認してください</b>
(<a href="{touseki_index.TEBIKI_URL}" target="_blank" rel="noopener">利用の手引き ↗</a> ｜ <a href="{touseki_index.REFS_URL}" target="_blank" rel="noopener">引用文献 ↗</a> ｜ <a href="{touseki_index.INDEX_TOP_URL}" target="_blank" rel="noopener">元の五十音順索引 ↗</a>)。</p>
<script src="../assets/hist.js"></script>
<script>
(async function(){{
  const PDFB={json.dumps(touseki_index.PDF_BASE)}, IDXB={json.dumps(idx_base)}, IDXT={json.dumps(touseki_index.INDEX_TOP_URL)};
  const KANA={json.dumps(touseki_index.KANA_ROW, ensure_ascii=False)};
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt'), rowlink=document.getElementById('rowlink');
  const hist=window.searchHistory?window.searchHistory({{key:'tenpu-watch:touseki',box:document.getElementById('hist'),rerun:w=>{{q.value=w;run();}}}}):null;
  res.addEventListener('click',ev=>{{ const a=ev.target.closest('a'); if(a&&hist&&a.dataset.hl){{ hist.addOpen(a.dataset.hl,a.href); const w=q.value.normalize('NFKC').trim(); if(w)hist.addQuery(w); }} }});
  let data;
  try{{ data=await (await fetch('index.json')).json(); }}catch(e){{ cnt.textContent='一覧データを読み込めませんでした'; return; }}
  const items=data.items||[], rows=(data.meta||{{}}).rows||{{}};
{NORM_JS}  items.forEach(e=>{{ e._s=(e.s||[]).map(norm); e._g=(e.g||[]).map(norm); e._h=norm(e.n)+' '+e._g.join(' '); }});
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  // 入力の先頭文字 → 白鷺病院の索引ページ(ひらがな→カタカナ、濁点・半濁点と小書きは基本の字に直す)
  function rowKey(w){{
    let c=(w||'').normalize('NFKC').trim(); if(!c) return '';
    c=c.replace(/[\\u3041-\\u3096]/g,ch=>String.fromCharCode(ch.charCodeAt(0)+0x60));
    c=c[0].normalize('NFD')[0];
    const small='ァィゥェォャュョッヮ', big='アイウエオヤユヨツワ'; const i=small.indexOf(c); if(i>=0) c=big[i];
    return KANA[c]||'';
  }}
  function run(){{
    const any=w=>items.some(e=>w.every(k=>e._h.includes(k)));
    let kw=findWords(q.value,any), cut='';
    if(kw.length&&!any(kw)){{   // この一覧には規格(500mg など)が載っていないので、規格を入れて当たらないときは規格を外して探す
      const all=toWords(cutNum(q.value)), z=all.filter(w=>!/^\\d[\\d.,]*(mg|g|ml|%|μg)?$/.test(w));
      if(z.length&&z.length<all.length&&any(z)){{ kw=z; cut='(この一覧には規格が載っていないので、規格を外して探しました)'; }}
    }}
    const rk=rowKey(q.value);
    rowlink.href=rk?IDXB+rk+'.html':IDXT; rowlink.textContent=rk?`白鷺病院の索引(${{rows[rk]||rk}})を開く ↗`:'白鷺病院の索引を開く ↗';
    if(!kw.length){{ cnt.textContent=`全${{items.length.toLocaleString()}}件。薬剤名を入力してください`; res.innerHTML=''; if(hist)hist.show(); return; }}
    if(hist)hist.hide();
    const k0=kw[0];
    let hits=items.filter(e=>kw.every(k=>e._h.includes(k)));
    hits.forEach(e=>{{ e._sc=(e._s.some(s=>s.startsWith(k0))||e._g.some(g=>g.startsWith(k0)))?0:e._s.some(s=>s.includes(k0))?1:2; }});
    hits.sort((a,b)=>a._sc-b._sc||a.n.localeCompare(b.n,'ja'));
    const total=hits.length; hits=hits.slice(0,200);
    cnt.textContent=`${{total.toLocaleString()}}件`+cut+(total>200?'(先頭200件を表示。もう少し絞ってください)':'');
    res.innerHTML=hits.map(e=>{{
      const gen=(e.g||[]).length?`一般名: ${{esc(e.g.join('，'))}} ｜ `:'';
      const rl=(e.r||[]).map(k=>`<a href="${{esc(IDXB+k+'.html')}}" target="_blank" rel="noopener">${{esc(rows[k]||k)}} ↗</a>`).join(' ');
      return `<div class="hit"><a class="ifa" href="${{esc(PDFB+e.i+'.pdf')}}" data-hl="${{esc(e.n)}}" target="_blank" rel="noopener">🩸 ${{esc(e.n)}}</a><br><span class="small">${{gen}}白鷺病院の索引: ${{rl}}</span></div>`;
    }}).join('');
  }}
  q.addEventListener('input',run);
  if(location.hash){{ q.value=decodeURIComponent(location.hash.slice(1)); }}
  run();
}})();
</script>
"""


# ---------------------------------------------------------------- 供給状況検索(2026-12-02 追加)
def render_kyokyu_page(idx: dict | None) -> str:
    """薬の名前を打つ → 厚労省「医療用医薬品供給状況」の写しから、製品ごとの出荷対応(色つき)・出荷量・理由・見込みが即出る。
    製品名をクリックすると DSJP の検索結果(包装ごとの状況)を別タブで開く。DSJPは規約でスクレイピング禁止なのでリンクだけ"""
    m = (idx or {}).get("meta") or {}
    src_url = m.get("page") or kyokyu_index.PAGE_URL
    used = str(m.get("fetched_at") or "")[:10]
    note = (f"一覧データ: {esc(kyokyu_index.summary(idx))}(厚労省のExcel・{esc(used)} 取得)" if m
            else "一覧データ未作成(python src/run.py --build-only --kyokyu-index で作成)")
    a = lambda u, t: f'<a href="{esc(u)}" target="_blank" rel="noopener">{esc(t)} ↗</a>'   # noqa: E731
    return f"""
<h1>📦 {KYOKYU_TITLE}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="例: アムロジピン / カロナール / ポララミン 散" autofocus autocomplete="off">
  <a id="dsjp" class="btn" href="{kyokyu_index.DSJP_URL}" target="_blank" rel="noopener" title="入力した言葉で DSJP(医療用医薬品供給状況データベース)の検索結果を別タブで開きます">DSJPで検索 ↗</a>
  <a class="btn" href="{kyokyu_index.SYSTEM_URL}" target="_blank" rel="noopener" title="厚労省「医薬品安定供給・流通確認システム」の供給状況一覧を別タブで開きます">厚労省の一覧 ↗</a>
</div>
<details class="help" open><summary>使い方</summary><p class="small">厚生労働省が公開している「医療用医薬品供給状況」(製造販売業者からの届出の一覧)を、薬の名前で探せます。
製品名・一般名(成分名)・会社名・薬効分類で検索。スペース区切りで絞り込み(例: <code>アムロジピン 10mg</code>)。ひらがな/全角半角の違いは気にしなくてOK。
<b>製品名をクリックすると、DSJPでその製品の包装ごとの状況が新しいタブで開きます</b>。
色: <span class="badge s1">通常出荷</span> <span class="badge s2">限定出荷</span> <span class="badge s5">供給停止</span>
(「供給停止」には販売中止で薬価削除に向かっている品目も含まれます)。</p></details>
<div class="tiers" id="mode">
  <button class="tierbtn kk on" data-m="all" type="button">すべて</button>
  <button class="tierbtn s2" data-m="bad" type="button">限定出荷・供給停止だけ</button>
  <button class="tierbtn kk" data-m="new" type="button">今回の更新(NEW)だけ</button>
</div>
<p class="small" id="cnt"></p>
<div id="hist"></div>
<div id="res" class="kyo"></div>
<p class="small" id="ifmeta">{note}。厚労省の掲載はほぼ営業日ごとで、このサイトは毎日0:15に確認して、新しいExcelが出ていれば取り直しています。
<b>出荷の状況は日々変わります。発注・切り替えの判断の前に、卸・各社・{a(kyokyu_index.DSJP_URL, "DSJP")}・{a(kyokyu_index.SYSTEM_URL, "厚労省のシステム")}で最新を確認してください。</b><br>
出典: 厚生労働省ホームページ「{a(src_url, "医療用医薬品供給状況")}」({esc(m.get("as_of") or "")}のExcel、{esc(used)}に利用)を加工して作成
(検索用に並べ替え・表記を半角にそろえ、番号付きの区分名を短くしています。{a(kyokyu_index.MHLW_POLICY_URL, "厚労省の利用規約(公共データ利用規約 第1.0版)")})。
DSJP(一般社団法人asTas)は別の団体のサイトです。DSJPの利用規約で自動取得が禁止されているため、このページはDSJPのデータを使わず、検索結果へのリンクだけを置いています。</p>
<script src="../assets/hist.js"></script>
<script>
(async function(){{
  const DSJP={json.dumps(kyokyu_index.DSJP_SEARCH)}, DSJPTOP={json.dumps(kyokyu_index.DSJP_URL)}, MAX={KYOKYU_MAX};
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt'), dsjp=document.getElementById('dsjp');
  const hist=window.searchHistory?window.searchHistory({{key:'tenpu-watch:kyokyu',box:document.getElementById('hist'),rerun:w=>{{q.value=w;run();}}}}):null;
  res.addEventListener('click',ev=>{{ const a=ev.target.closest('a'); if(a&&hist&&a.dataset.hl){{ hist.addOpen(a.dataset.hl,a.href); const w=q.value.normalize('NFKC').trim(); if(w)hist.addQuery(w); }} }});
  let mode='all';
  document.querySelectorAll('#mode .tierbtn').forEach(b=>b.addEventListener('click',()=>{{
    mode=b.dataset.m; document.querySelectorAll('#mode .tierbtn').forEach(x=>x.classList.toggle('on',x===b)); run(); }}));
  let data;
  cnt.textContent='一覧を読み込み中…(約1.6万品目)';
  try{{ data=await (await fetch('index.json')).json(); }}catch(e){{ cnt.textContent='一覧データを読み込めませんでした'; return; }}
  const items=data.items||[], T=(data.meta||{{}}).t||{{}};
  const tt=(k,i)=>((T[k]||[])[i])||'';
  // 出荷対応の名前 → 色(通常出荷=s1・限定出荷=s2・供給停止=s5)
  const stc=s=>/停止/.test(s)?'s5':/限定/.test(s)?'s2':'s1';
{NORM_JS}  items.forEach(e=>{{ e._n=norm(e[5]); e._g=norm(e[2]); e._st=stc(tt('ship',e[10]));
    e._h=e._n+' '+e._g+' '+norm(e[3])+' '+norm(tt('maker',e[6]))+' '+norm(tt('yakko',e[1])); }});
  const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
  const md=d=>{{ const m=/^(\\d{{4}})-(\\d{{2}})-(\\d{{2}})$/.exec(d||''); return m?`${{+m[1]}}/${{+m[2]}}/${{+m[3]}}`:(d||''); }};
  const tally=list=>{{ const c={{s1:0,s2:0,s5:0}}; list.forEach(e=>c[e._st]++); return `通常出荷 ${{c.s1.toLocaleString()}}・限定出荷 ${{c.s2.toLocaleString()}}・供給停止 ${{c.s5.toLocaleString()}}`; }};
  function card(e){{
    const ship=tt('ship',e[10]), why=[];
    const rs=tt('reason',e[12]), ol=tt('outlook',e[13]), im=tt('improve',e[16]);
    if(rs) why.push(`理由: ${{esc(rs)}}`);
    if(ol||e[14]) why.push(`解除・解消の見込み: ${{esc([ol,e[14]].filter(Boolean).join('・'))}}`);
    if(im||e[17]) why.push(`出荷量の改善見込み: ${{esc([im,e[17]].filter(Boolean).join('・'))}}`);
    const tags=[tt('seihin',e[7])]; if(e[8]) tags.push('基礎的医薬品'); if(e[9]) tags.push(`供給確保医薬品(${{esc(e[9])}})`);
    const upd=e[11]?`出荷対応の更新: ${{md(e[11])}}`:(e[18]?`更新: ${{md(e[18])}}`:'');
    return `<div class="hit"><span class="badge ${{e._st}}">${{esc(ship)}}</span>${{e[19]?' <span class="badge new">NEW</span>':''}} `
      +`<a class="ifa" href="${{esc(DSJP+encodeURIComponent(e[5]))}}" data-hl="${{esc(e[5])}}" target="_blank" rel="noopener" title="DSJPでこの製品の包装ごとの状況を開きます">${{esc(e[5])}}</a>`
      +` <span class="small">(${{esc(tt('maker',e[6]))}})</span><br>`
      +`<span class="small">規格: ${{esc(e[3])}} ｜ 一般名: ${{esc(e[2])}} ｜ ${{esc(tags.filter(Boolean).join('・'))}} ｜ 出荷量: ${{esc(tt('qty',e[15])||'-')}}${{upd?' ｜ '+upd:''}}</span>`
      +(why.length?`<div class="small why">${{why.join(' ｜ ')}}</div>`:'')+`</div>`;
  }}
  function run(){{
    const w=q.value.normalize('NFKC').trim();
    dsjp.href=w?DSJP+encodeURIComponent(w):DSJPTOP; dsjp.textContent=w?`DSJPで「${{w.length>12?w.slice(0,12)+'…':w}}」を検索 ↗`:'DSJPで検索 ↗';
    const kw=findWords(w,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    if(!kw.length&&mode!=='new'){{
      cnt.textContent=`全${{items.length.toLocaleString()}}品目(${{tally(items)}})。薬の名前を入力してください`;
      res.innerHTML=''; if(hist)hist.show(); return; }}
    if(hist)hist.hide();
    const all=items.filter(e=>kw.every(k=>e._h.includes(k)));
    let hits=mode==='bad'?all.filter(e=>e._st!=='s1'):mode==='new'?all.filter(e=>e[19]):all;
    const k0=kw[0]||'';
    hits.forEach(e=>{{ e._sc=!k0?0:(e._n.startsWith(k0)||e._g.startsWith(k0))?0:(e._n.includes(k0)||e._g.includes(k0))?1:2; }});
    hits.sort((a,b)=>a._sc-b._sc||a[2].localeCompare(b[2],'ja')||a[3].localeCompare(b[3],'ja',{{numeric:true}})||a[5].localeCompare(b[5],'ja'));
    const total=hits.length, hits0=hits; hits=hits.slice(0,MAX);
    cnt.textContent=total?`${{total.toLocaleString()}}品目(${{tally(hits0)}})`+(total>MAX?`(先頭${{MAX}}件を表示。もう少し絞ってください)`:'')
      :!all.length?'見つかりませんでした(DSJPや厚労省の一覧でも探せます)'
      :mode==='bad'?`限定出荷・供給停止の品目はありません(通常出荷 ${{all.length.toLocaleString()}}品目)`:`今回の更新(NEW)の品目はありません(全部で ${{all.length.toLocaleString()}}品目)`;
    res.innerHTML=hits.map(card).join('');
  }}
  q.addEventListener('input',run);
  if(location.hash){{ q.value=decodeURIComponent(location.hash.slice(1)); }}
  run();
}})();
</script>
"""


# ---------------------------------------------------------------- 「◯◯のとき注意する薬」チェック(術前休薬・禁忌チェック/造影剤チェック)
# テーマごとのページ設定。拾う言葉・仕分けの条件は src/chuui_index.py の THEMES、ここは見せ方(名前・区分名・説明文)だけ。
# テーマを足すとき: chuui_index.THEMES に1つ足す → ここに1つ足す → top_nav と README の並びに足す
# (機能タイル feature_tiles は CHUUI_PAGES をループして自動で1枚ずつ並ぶ。ほかの新機能は feature_tiles の items に1行足す)
#   tiers: 区分の名前(番号は chuui_index の TIER_*: 0=禁忌 1=対応あり 2=その他 3=使う側の添付文書の記載)
#   on   : 最初から表示しておく区分(それ以外は畳んでおく)
CHUUI_PAGES: dict[str, dict] = {
    "shujutsu": {
        "dir": "shujutsu", "emoji": "🏥", "title": SHUJUTSU_TITLE,
        "tiers": ["🚫 禁忌", "⏸ 手術時の対応あり", "📎 その他"], "on": [0, 1],
        "placeholder": "例: クロピドグレル / プラビックス / 抗血小板 / 14日",
        "help": """添付文書の「禁忌」「重要な基本的注意」「特定の背景を有する患者」「相互作用」などの章から、<b>手術に触れている文</b>を集めて一般名ごとにまとめた一覧です。
薬剤名(一般名・販売名)や薬効(例: <code>抗血小板</code>)、文中の言葉(例: <code>14日</code>)で絞り込めます。スペース区切りでAND。ひらがな/全角半角の違いは気にしなくてOK。
区分ボタンで出し分け(<b>🚫 禁忌</b>=禁忌の章に手術の記載 / <b>⏸ 手術時の対応あり</b>=休薬・中止・◯日前・用量調節などの記載 / <b>📎 その他</b>=それ以外の手術関連の注意。最初は畳んであります)。
黄色のマーカーが手術に触れている文。「出典 ↗」でその添付文書(PDF)が開きます。""",
        "caveat": """<b>載っているのは「添付文書に手術の記載がある薬」だけです。</b>現場で術前に休薬する薬でも、添付文書に記載が無ければ載りません(院内の術前休薬一覧・各学会ガイドラインの代わりにはなりません)。
決まった言葉(手術・術前・術後・周術期 など)で機械的に拾っているため、言い回しによっては漏れ・余計なものが混じることがあります。""",
        "toolbox": "添付文書に「手術時は禁忌」「手術前は休薬・中止」などの記載がある薬を、一般名ごとの一覧で確認できます。",
    },
    "zouei": {
        "dir": "zouei", "emoji": "💉", "title": ZOUEI_TITLE, "tile": "造影剤チェック",   # tile=機能タイルに出す短い名前
        "tiers": ["🚫 禁忌", "⏸ 造影剤使用時の対応あり", "📎 その他", "🧪 造影剤側の添付文書の記載"],
        "on": [0, 1, 3],   # 件数が少ないので🧪も最初から開いておく(2026-09-20 指示)。畳むのは📎だけ
        "placeholder": "例: メトホルミン / メトグルコ / ビグアナイド / 48時間",
        "help": """添付文書の「禁忌」「重要な基本的注意」「特定の背景を有する患者」「相互作用」などの章から、<b>造影剤(ヨード造影剤・ガドリニウム造影剤など)に触れている文</b>を集めて一般名ごとにまとめた一覧です。
薬剤名(一般名・販売名)や薬効(例: <code>ビグアナイド</code>)、文中の言葉(例: <code>48時間</code>)で絞り込めます。スペース区切りでAND。ひらがな/全角半角の違いは気にしなくてOK。
区分ボタンで出し分け(<b>🚫 禁忌</b>=禁忌の章に造影剤の記載 / <b>⏸ 造影剤使用時の対応あり</b>=休薬・中止・再開の時期などの記載 / <b>📎 その他</b>=それ以外の注意 /
<b>🧪 造影剤側の添付文書の記載</b>=造影剤そのものの添付文書の「相互作用」に書いてある相手の薬。📎は最初は畳んであります)。
黄色のマーカーが造影剤に触れている文。「出典 ↗」でその添付文書(PDF)が開きます。""",
        "caveat": """<b>載っているのは「添付文書に造影剤の記載がある薬」だけです。</b>薬の側の添付文書に記載が無くても、造影剤側の添付文書(🧪)にだけ相手の薬として書かれていることがあります。
腎機能に応じた休薬などは各学会のガイドライン・院内の取り決めも確認してください(その代わりにはなりません)。
決まった言葉(造影剤・造影検査)で機械的に拾っているため、言い回しによっては漏れ・余計なものが混じることがあります。""",
        "toolbox": "添付文書に「造影剤を使うときは休薬・中止」などの記載がある薬と、造影剤側の添付文書に書いてある相手の薬を、一覧で確認できます。",
    },
}


def chuui_summary(store: dict | None, items: list[dict], theme: str) -> str:
    if not store:
        return "一覧データ未作成(自宅PCで python src/chuui_index.py を実行して作成)"
    m = store.get("meta") or {}
    tiers = CHUUI_PAGES[theme]["tiers"]
    counts = "/".join(f"{t.split(' ', 1)[-1]} {sum(1 for it in items if it['k'] == k):,}" for k, t in enumerate(tiers))
    s = f"一覧データ: {str(m.get('updated_at') or '')[:10]} 時点・一般名 {len(items):,}種類({counts})"
    if m.get("pending"):
        s += f"。データ収集中: 添付文書 {m.get('fetched', 0):,}/{m.get('targets', 0):,}件を確認済み(残りは毎日の自動更新で順次)"
    return s


CHUUI_JS = r"""
(async function(){
  const PDFB=__PDFB__, TIERS=__TIERS__, ON=__ON__;
  const q=document.getElementById('q'), res=document.getElementById('res'), cnt=document.getElementById('cnt'), tiers=document.getElementById('tiers'), sortSel=document.getElementById('sort');
  let data;
  try{ data=await (await fetch('index.json')).json(); }catch(e){ cnt.textContent='一覧データを読み込めませんでした'; return; }
  const items=data.items||[];
__NORM__  items.forEach(e=>{ e._g=norm(e.g); e._b=(e.b||[]).map(b=>norm(b.n)); e._h=e._g+' '+norm(e.c)+' '+e._b.join(' ')+' '+(e.h||[]).map(h=>norm(h.ch+(h.t||'')+(h.b||'')+(h.p||''))).join(' '); });
  const esc=s=>(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const on=new Set(ON);   // 最初に表示する区分(それ以外は畳んでおく)
  const ks=TIERS.map((_,k)=>k);
  function drawTiers(){
    tiers.querySelectorAll('.tierbtn').forEach(b=>{ const k=+b.dataset.k; b.classList.toggle('on',on.has(k)); b.querySelector('b').textContent=items.filter(e=>e.k===k).length.toLocaleString(); });
  }
  tiers.addEventListener('click',ev=>{ const b=ev.target.closest('.tierbtn'); if(!b)return; const k=+b.dataset.k; if(on.has(k))on.delete(k); else on.add(k); drawTiers(); run(); });
  function hitHtml(h){
    let t=esc(h.t);
    (h.s||[]).forEach(s=>{ const es=esc(s); if(es) t=t.split(es).join('<mark>'+es+'</mark>'); });
    t=t.replace(/\n/g,'<br>');
    const path=h.p?' › '+esc(h.p).replace(/\n/g,' ').replace(/ &gt; /g,' › '):'';
    const body=h.b?` <span class="sjb">— ${esc(h.b)}</span>`:'';
    const src=h.u?` <a class="small" href="${esc(PDFB+h.u)}" target="_blank" rel="noopener">出典: ${esc((h.n||'添付文書').split('／')[0])} ↗</a>`:'';   // 規格違いが「／」で並ぶ長い販売名は先頭だけ
    return `<div class="sjh k${h.k}"><span class="small">${esc(h.ch)}${path}</span><br>${t}${body}${src}</div>`;
  }
  function run(){
    const kw=findWords(q.value,w=>items.some(e=>w.every(k=>e._h.includes(k))));
    let all=kw.length?items.filter(e=>kw.every(k=>e._h.includes(k))):items.slice();
    let hits=all.filter(e=>on.has(e.k));
    if(kw.length){ const k0=kw[0]; hits.forEach(e=>{ e._sc=(e._g.startsWith(k0)||e._b.some(b=>b.startsWith(k0)))?0:(e._g.includes(k0)||e._b.some(b=>b.includes(k0)))?1:2; }); }   // 薬の名前で当たったものを、文中に出てくるだけの薬より先に
    const byName=(a,b)=>a.g.localeCompare(b.g,'ja');
    hits.sort((a,b)=>(kw.length?a._sc-b._sc:0)||(sortSel.value==='name'?byName(a,b):(a.y.localeCompare(b.y)||byName(a,b))));
    const hidden=ks.filter(k=>!on.has(k)).map(k=>[k,all.filter(e=>e.k===k).length]).filter(x=>x[1]);
    cnt.innerHTML=`${hits.length.toLocaleString()}件(一般名ごと)`+(hidden.length?' ｜ 表示していない区分: '+hidden.map(x=>`<a href="#" data-k="${x[0]}">${esc(TIERS[x[0]])} ${x[1]}件を表示</a>`).join(' '):'');
    cnt.querySelectorAll('a[data-k]').forEach(a=>a.addEventListener('click',ev=>{ ev.preventDefault(); on.add(+a.dataset.k); drawTiers(); run(); }));
    res.innerHTML=hits.map(e=>{
      const br=(e.b||[]).map(b=>`<a href="${esc(PDFB+b.u)}" target="_blank" rel="noopener">${esc(b.n)} ↗</a>`).join('');
      return `<div class="hit"><b class="sjname">${esc(e.g)}</b> <span class="badge k${e.k}">${esc(TIERS[e.k])}</span> <span class="small">${esc(e.c)}</span>`
        +(e.h||[]).map(hitHtml).join('')
        +`<details class="more"><summary>販売名 ${(e.b||[]).length}件(クリックで添付文書PDF)</summary><div class="sjbr">${br}</div></details></div>`;
    }).join('');
  }
  q.addEventListener('input',run); sortSel.addEventListener('change',run);
  if(location.hash){ q.value=decodeURIComponent(location.hash.slice(1)); }
  drawTiers(); run();
})();
"""


def render_chuui_page(theme: str, store: dict | None, items: list[dict]) -> str:
    """添付文書に「(手術/造影剤の)ときは禁忌/休薬・中止など」と書いてある薬の一覧。薬剤名で絞り込み、区分ボタンで出し分け。
    文は添付文書からそのまま引き、どの添付文書の文か(出典リンク)を必ず添える"""
    pg = CHUUI_PAGES[theme]
    note = chuui_summary(store, items, theme)
    btns = "".join(f'<button type="button" class="tierbtn k{k}" data-k="{k}">{esc(t)} <b></b></button>' for k, t in enumerate(pg["tiers"]))
    js = (CHUUI_JS.replace("__NORM__", NORM_JS).replace("__PDFB__", json.dumps(TENPU_PDF_BASE)).replace("__TIERS__", json.dumps(pg["tiers"], ensure_ascii=False))
          .replace("__ON__", json.dumps(pg["on"])))
    return f"""
<h1>{pg["emoji"]} {pg["title"]}</h1>
<div class="ifbar">
  <input id="q" type="search" placeholder="{esc(pg["placeholder"])}" autocomplete="off">
  <a class="btn" href="{PMDA_SEARCH_URL}" target="_blank" rel="noopener" title="PMDAの医療用医薬品 情報検索を別タブで開きます">PMDAで添付文書を検索 ↗</a>
</div>
<details class="help" open><summary>使い方</summary><p class="small">{pg["help"]}</p></details>
<div class="tiers" id="tiers">{btns}
  <select id="sort" title="並び順"><option value="yj">薬効分類順</option><option value="name">五十音順</option></select></div>
<p class="small" id="cnt"></p>
<div id="res"></div>
<p class="small" id="ifmeta">{esc(note)}。元データは<a href="{TENPULIST_URL}" target="_blank" rel="noopener">PMDAの添付文書 ↗</a>(自宅PCの自動更新が、改版された添付文書を毎日確認して差し替えます)。
{pg["caveat"]}
メーカーごとの細かい言い回しの違いは、いちばん多い表現にまとめています。
<b>必ず最新の添付文書で確認してください。</b></p>
<script>{js}</script>
"""


def feature_tiles(rel: str, days: list[dict], tools: list[dict]) -> str:
    """ホームとツールボックスのトップに並べる「機能タイル」(アイコン+名前。タップでその機能のページへ)。
    2026-11-25 指示: 機能が増えて文字とスクロールが多くなったので、スマホのホーム画面のようなタイルにする。
    並び順は使用頻度の高い順(top_nav のプルダウン・README の階層図と同じ順にそろえる)。
    添付文書更新情報のタイルにだけ、最新の記録日と更新件数の小さいバッジを付ける。
    手作りツール(tools/*.html)のアイコンは、そのHTMLの <meta name="tile-emoji" content="…"> で決める(無ければ🧮)。
    タイルの大きさは CSS の --tile(PC) / --tilem(スマホ) の1か所で変える"""
    badge = ""
    if days:
        d = days[0]
        ups = d.get("updates") or []
        n_imp = sum(1 for u in ups if render_entry(u)[1])
        _, m, dd = d["date"].split("-")
        badge = (f'<span class="tb">{int(m)}/{int(dd)} 更新{len(ups)}件</span>'
                 + (f'<span class="tb imp">⚠重要{n_imp}件</span>' if n_imp else ""))
    items = [
        ("📄", WATCH_TITLE, "watch/index.html", badge),
        ("📕", TENPU_TITLE, "tenpu/index.html", ""),
        ("📘", IF_TITLE, "if/index.html", ""),
        ("🔎", SHIKI_TITLE, "shikibetsu/index.html", ""),
        ("📊", FUKU_TITLE, "fukusayo/index.html", ""),
        ("🧬", YAKURI_TITLE, "yakuri/index.html", ""),
        ("🩸", TOUSEKI_TITLE, "touseki/index.html", ""),
    ]
    for pg in CHUUI_PAGES.values():
        items.append((pg["emoji"], pg.get("tile") or pg["title"], f'{pg["dir"]}/index.html', ""))
    items += [(t.get("emoji") or "🧮", t["title"], f'tools/{t["file"]}', "") for t in main_tools(tools)]
    items.append(("🚨", JUUTOKU_TITLE, "juutoku/index.html", ""))   # 2026-12-02「使用頻度めちゃくちゃ低いから下の方で」→ 一番最後
    items.append(("📦", KYOKYU_TITLE, "kyokyu/index.html", ""))      # 2026-12-02「とりあえず一番最後で。必要なら上げていく」
    items.append(("🚫", HEIYO_TITLE, "heiyo/index.html", ""))        # 2026-12-06 使う頻度を聞けていないので、いったん一番最後(あとで上げる)
    items.append(("🗂️", SONOTA_TITLE, "sonota/index.html", ""))      # 2026-12-16「たまーに使う表とかを格納する」→ いつも一番最後
    return tiles_html(rel, items)


def tiles_html(rel: str, items: list[tuple]) -> str:
    """(絵文字, 名前, リンク先, バッジ) の一覧をタイルに並べる。トップ(feature_tiles)と「その他」(render_sonota_page)で共通"""
    # タイルの色(2026-11-25 指示: パステルカラー・全部ちがう色)。色相を枚数で均等に割って1枚ずつずらす
    # (並び順に虹のように変わる。枚数が増えても同じ色にならない)。始まりの色は TILE_HUE_START、
    # 淡さ・濃さは CSS の --tile-s / --tile-l(明るい画面)と --tile-sd / --tile-ld(暗い画面)の1か所で変える
    n = max(len(items), 1)

    def _ico(href: str, emoji: str) -> str:
        # ドット絵(2026-11-26 指示)。docs/assets/tiles/<キー>.png があればそれ、無ければ絵文字。
        # キー=機能ページのフォルダ名(watch …)/手作りツールのファイル名(days.html → days)。絵は scripts/make_tile_icons.py で作る
        # お役立ちの表(oyakudachi/camera.html)のキーは oyaku_camera
        key = Path(href).stem if href.startswith("tools/") else href.split("/")[0]
        if href.startswith("oyakudachi/") and href != OYAKU_HOME:
            key = "oyaku_" + Path(href).stem
        if (TILE_ICON_DIR / f"{key}.png").exists():
            return f'<img class="pix" src="{rel}assets/tiles/{key}.png" alt="" width="16" height="16">'
        return emoji

    return '<div class="tiles">' + "".join(
        f'<a class="tile" style="--h:{round(TILE_HUE_START + i * 360 / n) % 360}" href="{rel}{esc(href)}">'
        f'<span class="ico" aria-hidden="true">{_ico(href, ico)}</span>'
        f'<span class="nm">{esc(name).replace("ツールボックス", "<wbr>ツールボックス")}</span>{b}</a>' for i, (ico, name, href, b) in enumerate(items)) + "</div>"


def render_sonota_page(tools: list[dict]) -> str:
    """「その他」のページ(2026-12-16 依頼: たまに使う表などをしまっておく場所)。
    docs/tools/ のHTMLのうち <meta name="tool-group" content="sonota"> と書いたものを、トップと同じタイルで並べる
    (同日の指示「機能が増えたときに見づらくなりそうなのでパネルに」。説明文は出さず、入った先のページで見せる)"""
    items = [(t["emoji"] or "📋", t["title"], f'tools/{t["file"]}', "") for t in tools if t.get("group") == "sonota"]
    return (f'<h1>🗂️ {SONOTA_TITLE}</h1>\n<p class="small">たまに使う表などの置き場所です。</p>\n'
            + (tiles_html("../", items) if items else "<p>まだ何も入っていません(準備中)。</p>"))


def render_home(cfg: dict, days: list[dict], tools: list[dict]) -> str:
    """トップ(入口)。site/home.json の sections を「カテゴリのパネル」(タイル)で並べる。
    2026-12-18 指示: 薬以外のコンテンツも置くので、トップはカテゴリだけ。「薬剤師ツールボックス」のパネルを押すと、
    今までの薬の機能パネルが出る(toolbox/index.html)。カテゴリを足すときは home.json の sections に
    {"emoji", "title", "href"} を1つ足す(ドット絵は scripts/make_tile_icons.py に、href の先頭のフォルダ名で足す)。
    前の形(2026-11-25: トップに薬の機能パネルをそのまま並べる)に戻したいときは、その項目に "live": "toolbox" と書く"""
    out = [f"<h1>{esc(cfg.get('title') or HOME_TITLE)}</h1>"]
    if cfg.get("lead"):
        out.append(f'<p class="small">{esc(cfg["lead"])}</p>')
    cats = []

    def flush() -> None:
        if cats:
            out.append(tiles_html("", cats))
            cats.clear()

    for sec in cfg.get("sections") or []:
        if sec.get("live") == "toolbox":
            flush()
            out.append(f'<h2 class="tileh">{esc(sec.get("emoji") or "")} {esc(sec.get("title") or "")}</h2>')
            out.append(feature_tiles("", days, tools))
            continue
        cats.append((sec.get("emoji") or "📁", sec.get("title") or "", sec.get("href") or "#", ""))
    flush()
    return "\n".join(out)


def render_toolbox(days: list[dict], tools: list[dict]) -> str:
    """薬剤師ツールボックスのトップ。機能タイルだけを並べる(2026-11-25 指示: 文字とスクロールを減らす)。
    各機能の説明・データ件数・変更リストは、それぞれの機能のページ側にある"""
    return f"<h1>💊 {SITE_TITLE}</h1>\n" + feature_tiles("../", days, tools)


def render_oyaku(tools: list[dict]) -> str:
    """お役立ちツールボックスのトップ(2026-12-23 指示: 薬とは別のパネル。「一枚の表をたくさん置いてく予定」)。
    増えていくので最初からタイルで並べる。表は site/oyakudachi.json の items に1つ足すだけで、パネル・メニュー・ページができる。
    動くツールは docs/tools/ に置いて tool-group を oyaku にすると、表のうしろに並ぶ(2026-12-23 ラインボイルメーカーで追加)"""
    items = [(it.get("emoji") or "📋", it["title"], f'oyakudachi/{it["key"]}.html', "") for it in OYAKU["items"]]
    items += [(t["emoji"] or "🔧", t["title"], f'tools/{t["file"]}', "") for t in oyaku_tools(tools)]
    return (f'<h1>{esc(OYAKU["emoji"])} {esc(OYAKU["title"])}</h1>\n'
            + (f'<p class="small">{esc(OYAKU["lead"])}</p>\n' if OYAKU.get("lead") else "")
            + (tiles_html("../", items) if items else "<p>まだ何も入っていません(準備中)。</p>"))


def render_oyaku_sheet(it: dict) -> str:
    """お役立ちの「1枚の表」のページ。表の画像を大きく1枚出し、押すと画像だけが開く(スマホは指で広げて拡大できる)。
    image のかわりに html(site/sheets/ のファイル名)を書くと、画像ではなく「動く表」としてその中身をそのまま入れる(2026-12-25 追加)"""
    src = it.get("source") or {}
    ref = (f'<p class="small">🔗 参考: <a href="{esc(src["url"])}" target="_blank" rel="noopener">{esc(src["label"])} ↗</a>'
           f'{("<br>" + esc(it["note"])) if it.get("note") else ""}</p>') if src.get("url") else ""
    if it.get("html"):
        body = (SHEETS_DIR / it["html"]).read_text(encoding="utf-8")
        return f"""<h1>{esc(it.get("emoji") or "📋")} {esc(it["title"])}</h1>
<p class="small">{esc(it.get("lead") or "")}</p>
{body}{ref}"""
    img = f'img/{esc(it["image"])}'
    return f"""<h1>{esc(it.get("emoji") or "📋")} {esc(it["title"])}</h1>
<p class="small">{esc(it.get("lead") or "")}</p>
<p class="sheetbar"><a class="btn" href="{img}" target="_blank" rel="noopener">🔍 大きく見る</a> <a class="btn" href="{img}" download="{esc(it["title"])}{Path(it["image"]).suffix}">⬇ 画像を保存</a></p>
<a class="sheet" href="{img}" target="_blank" rel="noopener"><img src="{img}" alt="{esc(it["title"])}"></a>
{ref}"""


def build(root: Path) -> None:
    days_dir = root / "data" / "days"
    docs = root / "docs"
    watch = docs / "watch"
    (watch / "days").mkdir(parents=True, exist_ok=True)
    (docs / "assets").mkdir(parents=True, exist_ok=True)
    (docs / "tools").mkdir(parents=True, exist_ok=True)
    files = sorted(days_dir.glob("*.json"), reverse=True)
    days = [json.loads(f.read_text(encoding="utf-8")) for f in files]
    # 「最終生成」は実行時刻ではなくデータの最終更新時刻にする(中身が同じなら出力も同じ→無駄なコミットが出ない)
    stamps = [d.get("updated_at") or d.get("created_at") or "" for d in days]
    built_at = (max(stamps) + " JST") if any(stamps) else "-"
    dates = [d["date"] for d in days]
    tools = scan_tools(docs)
    home = load_home(root)
    OYAKU.update(load_oyaku(root))
    if_idx = load_if_index(root)
    tenpu_idx = load_if_index(root, "tenpu_index.json")
    shiki = load_if_index(root, "shikibetsu_index.json")
    shiki_rows = shikibetsu_items(tenpu_idx, shiki)
    touseki_idx = load_if_index(root, "touseki_index.json")
    chuui = load_if_index(root, "chuui_index.json")
    chuui_items = {th: chuui_index.build_items(tenpu_idx, chuui, th) for th in CHUUI_PAGES}
    fuku = fukusayo_index.load(root)
    fuku_items, fuku_files = fukusayo_index.site_data(tenpu_idx, fuku)
    yakuri = fukusayo_index.load(root, yakuri_index.OUT_NAME)
    yakuri_items, yakuri_files = yakuri_index.site_data(tenpu_idx, yakuri, if_idx)
    global HOME_TITLE
    HOME_TITLE = home.get("title") or HOME_TITLE   # ヘッダー左上のロゴ名も home.json の title に合わせる

    (docs / "assets" / "style.css").write_text(
        CSS.strip().replace("__MOBILE1__", str(MOBILE_MAX + 1)).replace("__MOBILE__", str(MOBILE_MAX)) + "\n",
        encoding="utf-8", newline="\n")
    (docs / ".nojekyll").write_text("", encoding="utf-8", newline="\n")
    # 共通ヘッダー用JS: (1) 手作りページ(tools/)の <div id="site-nav" data-rel="../"></div> にヘッダーを差し込む
    #                   (2) プルダウンメニューの外をクリックしたら閉じる(全ページ)
    nav_js = ("// 自動生成: build_site.py\n"
              "(function(){var el=document.getElementById('site-nav');if(el){"
              "var rel=el.getAttribute('data-rel')||'';"
              "var h=" + json.dumps(top_nav("__REL__", tools), ensure_ascii=False) + ";"
              "el.outerHTML=h.split('__REL__').join(rel);}"
              "document.addEventListener('click',function(e){"
              "document.querySelectorAll('details.menu[open]').forEach(function(d){if(!d.contains(e.target))d.removeAttribute('open');});});"
              # (3) 検索ページの「使い方」は HTML では開いた状態にしておき、スマホ幅のときだけ畳む(幅の境目は MOBILE_MAX)。
              #     JSが効かなくても「説明が見えている」側に倒れる。幅0(描画前)のときは判定しない
              "var w=window.innerWidth;if(w>0&&w<=" + str(MOBILE_MAX) + "){document.querySelectorAll('details.help').forEach(function(d){d.open=false;});}"
              # (4) 手作りページ(tools/)にも、ホーム画面用のアイコン・名前(manifest)とタブ用アイコンを差し込む
              #     (生成ページは layout() の head_extra() が直接書いているので、manifest が無いページだけ)
              "if(el&&!document.querySelector('link[rel=manifest]')){"
              "var tags=" + json.dumps(head_extra("__REL__"), ensure_ascii=False) + ".split('__REL__').join(rel);"
              "document.head.insertAdjacentHTML('beforeend',tags);}"
              # (5) 手作りページ(tools/)のフッターにも免責の文言(DISCLAIMER)を足す。生成ページは layout() が書いているので、まだ無いときだけ
              #     お役立ち(薬以外)に入れたツールは、免責の文も「パネル一覧」「ひとつもどる」の行き先も、お役立ち用にする
              "var oy=el&&document.querySelector('meta[name=tool-group][content=oyaku]');"
              "var ft=document.querySelector('footer.foot');if(ft&&!ft.querySelector('.disc')){"
              "var dp=document.createElement('p');dp.className='disc';dp.textContent=oy?" + json.dumps(DISCLAIMER_GENERAL, ensure_ascii=False)
              + ":" + json.dumps(DISCLAIMER, ensure_ascii=False) + ";ft.appendChild(dp);}"
              "var gp=document.getElementById('gopanel');if(oy&&gp)gp.href=rel+'" + OYAKU_HOME + "';"
              # (6) 「← ひとつもどる」: このサイトの中で前のページがあればそこへ戻る。無ければ1つ上のページ(href)へ。
              #     サイトの外(検索結果など)へは戻さない。Navigation API が無いブラウザは、来た元(referrer)で見分ける
              "var gb=document.getElementById('goback');if(gb){"
              "if(el&&document.querySelector('meta[name=tool-group][content=sonota]'))gb.href=rel+'sonota/index.html';"
              "if(oy)gb.href=rel+'" + OYAKU_HOME + "';"
              "var root=new URL('.',document.querySelector('.top .brand').href).href;"
              "gb.addEventListener('click',function(e){if(e.ctrlKey||e.metaKey||e.shiftKey)return;e.preventDefault();var ok=false;"
              "if(window.navigation&&navigation.entries&&navigation.currentEntry){var p=navigation.entries()[navigation.currentEntry.index-1];ok=!!(p&&p.url&&p.url.indexOf(root)===0);}"
              "else ok=history.length>1&&document.referrer.indexOf(root)===0;"
              "if(ok)history.back();else location.replace(gb.href);});}"
              "})();\n")
    (docs / "assets" / "nav.js").write_text(nav_js, encoding="utf-8", newline="\n")
    (docs / "assets" / "hist.js").write_text(HIST_JS.strip() + "\n", encoding="utf-8", newline="\n")
    # ホーム画面に追加したときの名前・アイコン(Android/Chrome は manifest、iPhone は head の apple-touch-icon を見る)。
    # display は "minimal-ui"(戻るボタンなどの最小限の枠を残す)。全画面のアプリ風にしたければ "standalone" に変える
    manifest = {
        "name": HOME_TITLE, "short_name": HOME_TITLE, "description": home.get("lead") or "",
        "lang": "ja", "start_url": "./index.html", "scope": "./", "display": "minimal-ui",
        "background_color": "#ffffff", "theme_color": THEME_COLOR,
        "icons": [{"src": "assets/icon-192.png", "sizes": "192x192", "type": "image/png"},
                  {"src": "assets/icon-512.png", "sizes": "512x512", "type": "image/png"},
                  {"src": "assets/icon-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }
    (docs / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")

    search_rows = []
    arch_rows = []
    for d in days:
        body = render_day(d)
        page = layout(f"{fmt_date(d['date'])} の更新", body, "../../", dates, d["date"], built_at, tools, up="watch/index.html")
        (watch / "days" / f"{d['date']}.html").write_text(page, encoding="utf-8", newline="\n")
        n_imp = 0
        for u in d.get("updates") or []:
            meta = u.get("meta") or {}
            paths = [" > ".join(r.get("path") or []) for r in (u.get("revised") or [])]
            imp = entry_important(u)
            n_imp += int(imp)
            search_rows.append({
                "d": d["date"], "k": u.get("packins_no") or "",
                "t": " / ".join(meta.get("brands") or []) or u.get("brand", ""),
                "g": meta.get("generic_name") or "", "c": u.get("company") or "",
                "r": u.get("reason") or "", "p": " / ".join(sorted(set(p for p in paths if p))),
                "i": imp,
            })
        ups = d.get("updates") or []
        arch_rows.append((d["date"],
                          sum(1 for u in ups if u.get("reason") == "更新"),
                          sum(1 for u in ups if u.get("reason") == "新規"),
                          len(d.get("deletes") or []), n_imp))

    if days:
        latest = days[0]
        body = (f'<p class="small">最新の記録日: {fmt_date(latest["date"])}(PMDAの掲載は通常、営業日ごと)</p>'
                + RSS_BOX.replace("__FEED__", esc(SITE_URL + "watch/feed.xml")) + render_day(latest))
        (watch / "index.html").write_text(layout(WATCH_TITLE, body, "../", dates, latest["date"], built_at, tools), encoding="utf-8", newline="\n")
    else:
        (watch / "index.html").write_text(layout(WATCH_TITLE, "<h1>まだデータがありません</h1>", "../", dates, None, built_at, tools), encoding="utf-8", newline="\n")

    rows = "".join(
        f'<tr><td><a href="days/{d}.html">{fmt_date(d)}</a></td><td>{a}</td><td>{b}</td><td>{c}</td><td>{("⚠ " + str(i)) if i else "-"}</td></tr>'
        for d, a, b, c, i in arch_rows)
    body = ("<h1>バックナンバー</h1>"
            '<table class="arch"><tr><th>日付</th><th>更新</th><th>新規</th><th>削除</th><th>重要項目</th></tr>'
            + rows + "</table>")
    (watch / "archive.html").write_text(layout("バックナンバー", body, "../", dates, None, built_at, tools, up="watch/index.html"), encoding="utf-8", newline="\n")

    # RSS(更新のお知らせ。2026-12-06 追加。1日=1件・直近 FEED_DAYS 日分)
    (watch / "feed.xml").write_text(render_feed(days), encoding="utf-8", newline="\n")
    (watch / "search.json").write_text(json.dumps(search_rows, ensure_ascii=False), encoding="utf-8", newline="\n")
    (watch / "search.html").write_text(layout("検索", SEARCH_JS, "../", dates, None, built_at, tools, up="watch/index.html"), encoding="utf-8", newline="\n")

    # インタビューフォーム検索(データは data/if_index.json の写し。無ければページだけ作る)
    # IFが1つだけの行は題名(t)を落として軽くする(画面では販売名を出すので使わない)
    slim_items = [dict(it, f=[{"u": x["u"]} for x in it["f"]]) if len(it.get("f") or []) == 1 else it
                  for it in ((if_idx or {}).get("items") or [])]
    (docs / "if").mkdir(parents=True, exist_ok=True)
    (docs / "if" / "index.json").write_text(
        json.dumps({"meta": {k: v for k, v in ((if_idx or {}).get("meta") or {}).items() if k in ("fetched_at", "count", "categories")},
                    "items": slim_items}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    (docs / "if" / "index.html").write_text(
        layout(IF_TITLE, render_if_page(if_idx), "../", dates, None, built_at, tools, side=False), encoding="utf-8", newline="\n")

    # 添付文書検索(データは data/tenpu_index.json の写し。無ければページだけ作る)
    # 各項目に規格ごとの薬価("p")を付ける(厚労省の薬価リスト × 添付文書ごとの規格の対応表。どちらか無ければ薬価なしで作る)
    yakka = load_if_index(root, "yakka_index.json")
    tenpu_items, ystats = yakka_index.attach((tenpu_idx or {}).get("items") or [], load_if_index(root, "yj_index.json"), yakka)
    (docs / "tenpu").mkdir(parents=True, exist_ok=True)
    (docs / "tenpu" / "index.json").write_text(
        json.dumps({"meta": {k: v for k, v in ((tenpu_idx or {}).get("meta") or {}).items() if k in ("fetched_at", "count", "categories")},
                    "items": tenpu_items}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    (docs / "tenpu" / "index.html").write_text(
        layout(TENPU_TITLE, render_tenpu_page(tenpu_idx, yakka, ystats), "../", dates, None, built_at, tools, side=False),
        encoding="utf-8", newline="\n")

    # 識別コード検索(添付文書一覧×識別コード一覧の突き合わせ。データが無ければページだけ作る)
    (docs / "shikibetsu").mkdir(parents=True, exist_ok=True)
    (docs / "shikibetsu" / "index.json").write_text(
        json.dumps({"meta": {"updated_at": ((shiki or {}).get("meta") or {}).get("updated_at"),
                             "categories": ((tenpu_idx or {}).get("meta") or {}).get("categories") or {}},
                    "items": shiki_rows}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    n_img_rows = sum(1 for r in shiki_rows if r.get("m"))
    (docs / "shikibetsu" / "index.html").write_text(
        layout(SHIKI_TITLE, render_shikibetsu_page(shiki, len(shiki_rows), n_img_rows), "../", dates, None, built_at, tools, side=False), encoding="utf-8", newline="\n")

    # 副作用検索(添付文書一覧×副作用の記録の突き合わせ。中身は b/00.json〜 に分けて、開いたときに読む。データが無ければページだけ作る)
    fdir = docs / "fukusayo"
    (fdir / "b").mkdir(parents=True, exist_ok=True)
    (fdir / "index.json").write_text(
        json.dumps({"meta": {"updated_at": str(((fuku or {}).get("meta") or {}).get("updated_at") or "")[:10]},
                    "items": fuku_items}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    for k, v in fuku_files.items():
        (fdir / "b" / f"{k}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    for f in (fdir / "b").glob("*.json"):
        if f.stem not in fuku_files:   # BUCKETS を減らしたときの古いファイル
            f.unlink()
    # 副作用から探す(逆引き)用。ページで「副作用から探す」に切り替えたときだけ読む
    (fdir / "rev.json").write_text(json.dumps(fukusayo_index.rev_data(fuku_items, fuku), ensure_ascii=False, separators=(",", ":")),
                                   encoding="utf-8", newline="\n")
    (fdir / "index.html").write_text(
        layout(FUKU_TITLE, render_fukusayo_page(fuku, len(fuku_items)), "../", dates, None, built_at, tools, side=False),
        encoding="utf-8", newline="\n")

    # その他(たまに使う表などの置き場所。中身は docs/tools/ の、tool-group が sonota のHTML)
    (docs / "sonota").mkdir(parents=True, exist_ok=True)
    (docs / "sonota" / "index.html").write_text(
        layout(SONOTA_TITLE, render_sonota_page(tools), "../", dates, None, built_at, tools, side=False),
        encoding="utf-8", newline="\n")

    # 薬理作用検索(副作用検索と同じ形。中身は b/00.json〜 に分けて、開いたときに読む。データが無ければページだけ作る)
    ydir = docs / "yakuri"
    (ydir / "b").mkdir(parents=True, exist_ok=True)
    (ydir / "index.json").write_text(
        json.dumps({"meta": {"updated_at": str(((yakuri or {}).get("meta") or {}).get("updated_at") or "")[:10]},
                    "items": yakuri_items}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    for k, v in yakuri_files.items():
        (ydir / "b" / f"{k}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    for f in (ydir / "b").glob("*.json"):
        if f.stem not in yakuri_files:   # BUCKETS を減らしたときの古いファイル
            f.unlink()
    (ydir / "index.html").write_text(
        layout(YAKURI_TITLE, render_yakuri_page(yakuri, len(yakuri_items), sum(1 for x in yakuri_items if x.get("i"))),
               "../", dates, None, built_at, tools, side=False),
        encoding="utf-8", newline="\n")

    # 透析投薬ガイドライン検索(データは data/touseki_index.json の写し。無ければページだけ作る)
    (docs / "touseki").mkdir(parents=True, exist_ok=True)
    (docs / "touseki" / "index.json").write_text(
        json.dumps({"meta": {k: v for k, v in ((touseki_idx or {}).get("meta") or {}).items()
                             if k in ("fetched_at", "count", "edition", "db_updated", "rows")},
                    "items": (touseki_idx or {}).get("items") or []}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    (docs / "touseki" / "index.html").write_text(
        layout(TOUSEKI_TITLE, render_touseki_page(touseki_idx), "../", dates, None, built_at, tools, side=False), encoding="utf-8", newline="\n")

    # 術前休薬・禁忌チェック/造影剤チェック(添付文書一覧×テーマごとの記載の突き合わせ。データが無ければページだけ作る)
    for th, pg in CHUUI_PAGES.items():
        (docs / pg["dir"]).mkdir(parents=True, exist_ok=True)
        (docs / pg["dir"] / "index.json").write_text(
            json.dumps({"meta": {k: (str(v)[:10] if k == "updated_at" else v) for k, v in ((chuui or {}).get("meta") or {}).items()
                                 if k in ("updated_at", "targets", "fetched", "pending")},
                        "items": chuui_items[th]}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8", newline="\n")
        (docs / pg["dir"] / "index.html").write_text(
            layout(pg["title"], render_chuui_page(th, chuui, chuui_items[th]), "../", dates, None, built_at, tools, side=False),
            encoding="utf-8", newline="\n")

    # 重篤副作用マニュアル(データは data/juutoku_index.json。約80件なので一覧をHTMLに直接書く。無ければ案内だけのページ)
    juutoku_idx = load_if_index(root, "juutoku_index.json")
    (docs / "juutoku").mkdir(parents=True, exist_ok=True)
    (docs / "juutoku" / "index.html").write_text(
        layout(JUUTOKU_FULL, render_juutoku_page(juutoku_idx), "../", dates, None, built_at, tools, side=False), encoding="utf-8", newline="\n")

    # 供給状況検索(データは data/kyokyu_index.json の写し=厚労省の供給状況Excel。無ければページだけ作る)
    kyokyu_idx = kyokyu_index.load(root)
    (docs / "kyokyu").mkdir(parents=True, exist_ok=True)
    (docs / "kyokyu" / "index.json").write_text(
        json.dumps({"meta": {k: v for k, v in ((kyokyu_idx or {}).get("meta") or {}).items()
                             if k in ("fetched_at", "as_of", "count", "new", "t")},
                    "items": (kyokyu_idx or {}).get("items") or []}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    (docs / "kyokyu" / "index.html").write_text(
        layout(KYOKYU_TITLE, render_kyokyu_page(kyokyu_idx), "../", dates, None, built_at, tools, side=False), encoding="utf-8", newline="\n")

    # 併用禁忌チェック(データは data/heiyo_index.json。中身は b/00.json〜 に分けて、選んだ薬のぶんだけ読む。データが無ければページだけ作る)
    heiyo = heiyo_index.load(root)
    heiyo_items, heiyo_files, heiyo_stats = heiyo_index.site_data(tenpu_idx, heiyo)
    hdir = docs / "heiyo"
    (hdir / "b").mkdir(parents=True, exist_ok=True)
    (hdir / "index.json").write_text(
        json.dumps({"meta": {"updated_at": str(((heiyo or {}).get("meta") or {}).get("updated_at") or "")[:10], **heiyo_stats},
                    "cores": heiyo_index.match_keys((tenpu_idx or {}).get("items") or [])[0], "items": heiyo_items},
                   ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8", newline="\n")
    for k, v in heiyo_files.items():
        (hdir / "b" / f"{k}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    for f in (hdir / "b").glob("*.json"):
        if f.stem not in heiyo_files:   # BUCKETS を減らしたときの古いファイル
            f.unlink()
    (hdir / "index.html").write_text(
        layout(HEIYO_TITLE, render_heiyo_page(heiyo, heiyo_stats), "../", dates, None, built_at, tools, side=False),
        encoding="utf-8", newline="\n")

    # お役立ちツールボックス(薬以外の「1枚の表」。画像は docs/oyakudachi/img/)
    odir = docs / "oyakudachi"
    odir.mkdir(parents=True, exist_ok=True)
    (odir / "index.html").write_text(
        layout(OYAKU["title"], render_oyaku(tools), "../", dates, None, built_at, tools, side=False,
               up="index.html", panel=False, home=OYAKU_HOME), encoding="utf-8", newline="\n")
    for it in OYAKU["items"]:
        (odir / f'{it["key"]}.html').write_text(
            layout(it["title"], render_oyaku_sheet(it), "../", dates, None, built_at, tools, side=False,
                   up=OYAKU_HOME, home=OYAKU_HOME), encoding="utf-8", newline="\n")

    (docs / "toolbox").mkdir(parents=True, exist_ok=True)
    (docs / "toolbox" / "index.html").write_text(
        layout(SITE_TITLE, render_toolbox(days, tools),
               "../", dates, None, built_at, tools, side=False, up="index.html", panel=False), encoding="utf-8", newline="\n")
    (docs / "index.html").write_text(
        layout(home.get("title") or HOME_TITLE, render_home(home, days, tools), "", dates, None, built_at, tools, side=False),
        encoding="utf-8", newline="\n")
    print(f"site built: {len(days)} days, {len(search_rows)} entries, {len(tools)} tools, "
          f"IF {len((if_idx or {}).get('items') or [])}, 添付文書 {len((tenpu_idx or {}).get('items') or [])}, "
          f"識別コード {len(shiki_rows)}, 副作用 {len(fuku_items)}, 薬理作用 {len(yakuri_items)}, 透析GL {len((touseki_idx or {}).get('items') or [])}, 術前休薬 {len(chuui_items["shujutsu"])}, 造影剤 {len(chuui_items["zouei"])}, 重篤副作用マニュアル {len((juutoku_idx or {}).get("items") or [])}, 供給状況 {len((kyokyu_idx or {}).get("items") or [])}, 併用禁忌 {heiyo_stats.get("with_ci", 0)}/{len(heiyo_items)} -> {docs}")


if __name__ == "__main__":
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    build(root)
