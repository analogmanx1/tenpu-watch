# -*- coding: utf-8 -*-
"""
併用禁忌チェックの元データを作る。添付文書XMLの「10.1 併用禁忌」の表(<ContraIndicatedCombinations>)から、
相手の薬の名前・臨床症状と措置・機序と危険因子を抜き出して data/heiyo_index.json に溜める。

- 読むのは **PC内のXMLの写し(xml_cache.py)だけ**。PMDAへはアクセスしない(副作用検索 fukusayo_index.py と同じ作り)
  → 毎日の自動更新(run.py --shikibetsu)のついでに、新しい文書・改版された文書だけ読み直す。写しがまだ無い文書は次回拾う
- 書き手は自宅PCだけ(衝突時は ours。scripts/local_update.ps1 の Resolve-StuckMerge に登録済み)
- 中身がまったく同じ添付文書(後発品どうしなど)は1つにまとめて持つ("docs" は文書→中身の番号、"bodies" が中身)

相手の薬の名前と、入力された薬との突き合わせ(どの成分の名前が書いてあるか)はサイト生成時にやる(match_keys / row_ids)
→ 突き合わせ方を直すときは --build-only だけでよい(写しの読み直しは要らない)

使い方: python src/heiyo_index.py            (写しから差分更新。初回・DATA_VERSION を上げた直後は全文書で数分)
        python src/run.py --shikibetsu         (毎日の自動実行と同じ: 識別コード・注意チェックのついでに更新)
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pmda_watch  # noqa: E402  (XMLの名前空間・文字の取り出し)
import shikibetsu_index  # noqa: E402  (対象文書の洗い出しを流用)
import xml_cache  # noqa: E402  (XMLのPC内の写し)
import fukusayo_index  # noqa: E402  (読み書き・中身の番号の作り方を流用)

JST = timezone(timedelta(hours=9))
NS = pmda_watch.NS
OUT_NAME = "heiyo_index.json"
DATA_VERSION = 1            # 抜き出し方・記録の形式。変えたら上げる(全文書を写しから読み直す=数分)
TEXT_MAX = 600              # 1つの欄の長さの上限(まれに表の中に長い説明があるため)


def log(msg: str) -> None:
    print(f"[{datetime.now(JST).strftime('%H:%M:%S')}] {msg}", flush=True)


def _local(tag) -> str:
    return tag.replace(NS, "") if isinstance(tag, str) else ""


def _clean(t: str) -> str:
    """参照記号(HeaderRef)の名残の「,」や空行を落とす"""
    t = re.sub(r"[ \t]+", " ", t or "")
    t = re.sub(r"\s*,+\s*(?=。|\n|$)|(?<=。)\s*,+", "", t)   # 「増強することがある,,,。」の「,,,」
    t = "\n".join(s.strip(" ,、") for s in t.split("\n"))
    return re.sub(r"\n+", "\n", t).strip()


def _ja(el) -> str:
    """要素の中の日本語の文(<Lang xml:lang="ja">)だけをつなぐ。改行(<?enter?>)は残す"""
    parts = []
    for x in el.iter(NS + "Lang"):
        if (x.get("{http://www.w3.org/XML/1998/namespace}lang") or "ja") != "ja":
            continue
        t = _clean(pmda_watch.text_of(x))
        if t:
            parts.append(t)
    return "\n".join(parts)


def extract(xml_text: str) -> dict | None:
    """併用禁忌の表を抜く → {"r": [[相手の薬の名前, 臨床症状・措置方法, 機序・危険因子], …], "x": 表になっていない本文}。
    併用禁忌の節が無ければ None"""
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(xml_text, parser=parser)
    secs = list(root.iter(NS + "ContraIndicatedCombinations"))
    if not secs:
        return None
    rows: list[list[str]] = []
    free: list[str] = []
    for sec in secs:
        drugs = list(sec.iter(NS + "Drug"))
        for drug in drugs:
            name = clin = mech = ""
            for part in drug:
                tag = _local(part.tag)
                if tag == "DrugName":
                    name = _ja(part)
                elif tag == "ClinSymptomsAndMeasures":
                    clin = _ja(part)
                elif tag == "MechanismAndRiskFactors":
                    mech = _ja(part)
            if name or clin:
                rows.append([name[:TEXT_MAX], clin[:TEXT_MAX], mech[:TEXT_MAX]])
        if not drugs:
            # 表になっていない書き方(古い記載要領の文書など)。本文をそのまま持つ
            t = _ja(sec)
            if t:
                free.append(t[:TEXT_MAX * 3])
    if not rows and not free:
        return None
    out: dict = {"r": rows}
    if free:
        out["x"] = "\n".join(free)
    return out


def load(root: Path) -> dict | None:
    return fukusayo_index.load(root, OUT_NAME)


def refresh(root: Path) -> dict:
    """data/heiyo_index.json を差分更新する(新しい文書・改版された文書だけ)。PC内のXMLの写しから読むだけ。中身が変わったときだけ書く
    docs = {PDFコード: [更新日, 中身の番号("" = 併用禁忌の記載なし), 形式の版]} / bodies = {中身の番号: extract() の結果}"""
    root = Path(root)
    tf = root / "data" / "tenpu_index.json"
    if not tf.exists():
        raise RuntimeError("data/tenpu_index.json がありません")
    targets = shikibetsu_index.list_targets(json.loads(tf.read_text(encoding="utf-8")))
    data = load(root) or {}
    docs: dict = data.get("docs") or {}
    bodies: dict = data.get("bodies") or {}
    changed = False
    if len(targets) > 3000:   # 一覧の取得失敗で対象が激減したときに消しすぎない
        for u in [u for u in docs if u not in targets]:
            del docs[u]
            changed = True
    done = no_cache = errors = 0
    for u, t in targets.items():
        r = docs.get(u)
        if r and r[0] == t and r[2] == DATA_VERSION:
            continue
        x = xml_cache.get(u)
        if not x:
            no_cache += 1   # 改版前の記録があればそれを使い続ける
            continue
        try:
            body = extract(x)
        except Exception as e:  # noqa: BLE001
            log(f"  !! {u}: {type(e).__name__}: {e}")
            errors += 1
            continue
        h = ""
        if body is not None:
            h = fukusayo_index._hash(body)
            bodies[h] = body
        docs[u] = [t, h, DATA_VERSION]
        done += 1
        changed = True
    used = {r[1] for r in docs.values() if r[1]}
    for h in [h for h in bodies if h not in used]:
        del bodies[h]
        changed = True
    meta = {
        "targets": len(targets),
        "docs": sum(1 for u in targets if u in docs),
        "pending": sum(1 for u, t in targets.items() if (docs.get(u) or [""])[0] != t),
        "with_ci": sum(1 for r in docs.values() if r[1]),
        "bodies": len(bodies),
    }
    om = {k: v for k, v in (data.get("meta") or {}).items() if k != "updated_at"}
    if changed or om != meta:
        meta = {"updated_at": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), **meta}
        fukusayo_index._write(root / "data" / OUT_NAME,
                              {"meta": meta, "docs": dict(sorted(docs.items())), "bodies": dict(sorted(bodies.items()))})
    else:
        meta = data.get("meta") or meta
    log(f"併用禁忌: 今回{done}文書を写しから読み込み(写し待ち{no_cache}件・エラー{errors}件) / "
        f"全体 {meta['docs']}/{meta['targets']}文書・併用禁忌の記載あり{meta['with_ci']}・中身{meta['bodies']}種類")
    return meta


# ---------------------------------------------------------------- サイト生成時: 成分の名前で突き合わせる
# 一般名の後ろに付く塩・水和物などの言葉。これを外した「成分の芯」で突き合わせる(ワルファリンカリウム → ワルファリン)
_SALT = re.compile(
    r"(?:水和物|無水物|エタノール付加物|エキス|"
    r"(?:塩酸|臭化水素酸|ヨウ化水素酸|硫酸水素|硫酸|硝酸|リン酸二水素|リン酸|酢酸|乳酸|クエン酸|酒石酸|マレイン酸|フマル酸|コハク酸|"
    r"メシル酸|メタンスルホン酸|ベシル酸|トシル酸|エシル酸|シュウ酸|パモ酸|サリチル酸|安息香酸|グルコン酸|アスパラギン酸|リンゴ酸|"
    r"ナパジシル酸|ヒドロキシナフトエ酸|ステアリン酸|パルミチン酸|ラウリル硫酸|プロピオン酸|ジプロピオン酸|フェノールフタリン酸|"
    r"テオクル酸|ヒベンズ酸|カンシル酸|イセチオン酸|エタンジスルホン酸)塩|"
    r"塩化物|臭化物|ヨウ化物|ナトリウム|カリウム|カルシウム|マグネシウム|リチウム|メグルミン|トロメタモール|アルギニン|"
    r"エルビュミン|エルブミン|tert-ブチルアミン|ベンザチン)$")
# 古い書き方の一般名で、塩の名前が前に付くもの(塩酸ペンタゾシン → ペンタゾシン)
_SALT_HEAD = re.compile(r"^(?:塩酸|硫酸|リン酸|酢酸|酒石酸|マレイン酸|クエン酸|臭化水素酸|硝酸|乳酸|フマル酸|メシル酸)(?=[ァ-ヶ])")
_PAREN = re.compile(r"[（(][^（）()]*[）)]")
_NOT_CORE = re.compile(r"(?:化|酸)$")   # 塩を外した結果が「塩化」「硫酸」のようになるものは芯にしない
_FORM = re.compile(r"(?:錠|カプセル|注|散|顆粒|細粒|内用|シロップ|ドライシロップ|テープ|パップ|軟膏|クリーム|ローション|ゲル|坐剤|点眼|点鼻|吸入|"
                   r"液|配合|OD|ＯＤ|徐放|静注|筋注|皮下注|キット|シリンジ|ペン|\d|「|\s).*$")
MIN_CORE = 3      # 成分の芯の最短の長さ(短すぎると別の言葉の一部に当たるため)
MIN_BRAND = 4     # 販売名から取る名前の最短の長さ
# 名前としては使わない言葉(分類の書き方「カリウム保持性利尿剤」「ビタミンK含有食品」などの一部に当たってしまうもの)。
# 試作リストで「当たりすぎ」が見つかったらここに足して --build-only
STOP_KEYS = {
    "カリウム", "カルシウム", "ナトリウム", "マグネシウム", "ビタミン", "アミノ酸", "クエン酸", "酒石酸", "安息香酸", "酢酸", "乳酸",
    "ブドウ糖", "バランス", "パップ剤", "電解質", "維持液", "開始液", "注射用水", "精製水", "生理食塩", "生食溶解", "テルモ糖",
    "テルモ血", "ニコチン", "アルコール", "エタノール", "炭酸水素", "無機塩類", "ヨウ素", "ゼラチン", "グリシン", "タウリン",
}


def norm(s: str) -> str:
    """突き合わせ用に表記をそろえる(全角半角・ひらがな→カタカナ・空白と中黒を落とす)"""
    s = unicodedata.normalize("NFKC", s or "")
    s = "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)
    return re.sub(r"[\s・･　]", "", s)


def ingredients(g: str) -> list[str]:
    """一般名 → 成分の芯の一覧(配合剤は「・」などで分ける)。芯が短すぎるものは落とす"""
    g = unicodedata.normalize("NFKC", g or "")
    g = _PAREN.sub("", _PAREN.sub("", g))
    out = []
    for p in re.split(r"[・/／、,]|\s*配合\s*", g):
        k = norm(p)
        while True:
            k2 = _SALT.sub("", k)
            if k2 == k or len(k2) < MIN_CORE or _NOT_CORE.search(k2):
                break
            k = k2
        k = re.sub(r"^(?:dl-|d-|l-|L-|D-|DL-)", "", k)
        k2 = _SALT_HEAD.sub("", k)
        if len(k2) >= MIN_CORE and not _SALT.search(k2):   # 残りが「マグネシウム」など塩の相手なら外さない(硫酸マグネシウム)
            k = k2
        if len(k) >= MIN_CORE and k not in out:
            out.append(k)
    return out


def brand(n: str) -> str:
    """販売名 → 剤形・規格・会社名を外した名前(「ハロマンス注50mg」→「ハロマンス」)"""
    b = _FORM.sub("", norm(n))
    return b if len(b) >= MIN_BRAND else ""


def match_keys(items: list[dict]) -> tuple[list[str], dict[str, list[frozenset]]]:
    """添付文書一覧の全製品から「名前 → 成分の組」の辞書を作る。
    戻り値: (成分の芯の一覧(番号=位置), {突き合わせに使う名前: [成分の番号の組, …]})
    名前は 一般名そのもの・成分の芯・販売名(剤形を外したもの) の3通り。
    販売名は同じ名前で中身の違う製品があるので(アスパラ=カリウム/カルシウム など)、組を候補として並べて持つ"""
    cores: list[str] = []
    cid: dict[str, int] = {}
    keys: dict[str, list[frozenset]] = {}

    def core_id(c: str) -> int:
        if c not in cid:
            cid[c] = len(cores)
            cores.append(c)
        return cid[c]

    def add(k: str, ids: frozenset) -> None:
        if len(k) >= MIN_CORE and ids not in keys.setdefault(k, []):
            keys[k].append(ids)

    pending = []
    for it in items:
        ids = frozenset(core_id(c) for c in ingredients(it.get("g") or ""))
        if ids:
            pending.append((it, ids))
    for it, ids in pending:
        for i in ids:
            keys[cores[i]] = [frozenset({i})]                 # 成分の芯 → その成分だけ
    for it, ids in pending:
        full = norm(_PAREN.sub("", unicodedata.normalize("NFKC", it.get("g") or "")))
        for k in (full, brand(it.get("n") or "")):
            if k not in cid:
                add(k, ids)                                  # 一般名そのもの・販売名 → その製品の成分ぜんぶ(配合剤なら複数)
    for k in STOP_KEYS:
        keys.pop(k, None)
    return cores, keys


# 相手の薬の欄の区切り(改行・読点・カッコなど)。「・」は区切りではなく配合剤のつなぎとして扱う
_JOIN_GAP = re.compile(r"^[^\n、,，;；（）()〔〕［］\[\]「」/／]{0,12}・$")   # 「ボノプラザンフマル酸塩・」の「フマル酸塩・」


_KATA = re.compile(r"[ァ-ヶー]")
# 名前のすぐ後ろがこの言葉なら、薬の名前ではなく分類の言葉として拾わない。当たりすぎが見つかったら足して --build-only
_CLASS_AFTER = re.compile(r"拮抗|受容体|作動|再取|遮断|作用")


class Matcher:
    """相手の薬の欄の文から、書いてある成分を拾う。
    - 同じ位置では長い名前を優先する(「ハロペリドールデカン酸エステル」の中の「ハロペリドール」は、飲み薬のハロペリドールとしては拾わない)
    - 「・」でつながった名前(ボノプラザン・アモキシシリン・クラリスロマイシン)は配合剤のひとかたまり。
      全部の成分を含む製品だけに当てる(ボノプラザンだけの薬には当てない)
    find() の戻り値: [[成分の番号の組, …(どれか1つを全部含めば当たり)], …(ひとかたまりごと)]"""

    def __init__(self, keys: dict[str, list[frozenset]]):
        self.keys = keys
        self.by_head: dict[str, list[str]] = {}
        for k in keys:
            self.by_head.setdefault(k[:2], []).append(k)
        for v in self.by_head.values():
            v.sort(key=len, reverse=True)

    @staticmethod
    def prep(text: str) -> str:
        s = unicodedata.normalize("NFKC", text or "").replace("･", "・")
        s = "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)
        return re.sub(r"[ \t　]", "", s)

    def find(self, text: str) -> list[list[list[int]]]:
        s = self.prep(text)
        hits: list[tuple[int, int, list[frozenset]]] = []
        i = 0
        last_end = -1
        while i < len(s) - 1:
            hit = next((k for k in self.by_head.get(s[i:i + 2], ()) if s.startswith(k, i)), None)
            if hit and i > 0 and i != last_end and _KATA.match(s[i - 1]):
                hit = None   # カタカナの語の途中から始まる(「プロピオン酸」の中の「ロピオン」・「ジヒドロエルゴタミン」の中の「エルゴタミン」)
            if hit and _CLASS_AFTER.match(s, i + len(hit)):
                hit = None   # 分類の言葉の一部(「ドパミン拮抗薬」「ノルアドレナリン再取り込み阻害」「アドレナリン作動薬」)
            if hit:
                last_end = i + len(hit)
                hits.append((i, i + len(hit), self.keys[hit]))
                i += len(hit)
            else:
                i += 1
        groups: list[list[tuple[int, int, list[frozenset]]]] = []
        for h in hits:
            if groups and _JOIN_GAP.match(s[groups[-1][-1][1]:h[0]]):
                groups[-1].append(h)
            else:
                groups.append([h])
        out: list[list[list[int]]] = []
        for g in groups:
            alts = [frozenset()]
            for _a, _b, opts in g:
                alts = list({a | o for a in alts for o in opts})[:8]
            v = sorted(sorted(a) for a in alts)
            if v not in out:
                out.append(v)
        return out


def hits_product(groups: list[list[list[int]]], ids: set[int]) -> bool:
    """その行が、成分 ids の製品に当たるか(ひとかたまりのどれかの組を全部含む)"""
    return any(any(set(a) <= ids for a in alts) for alts in groups)


BUCKETS = 32   # サイトの中身ファイルの数(docs/heiyo/b/00.json〜31.json)。中身の番号の頭2桁で振り分ける(ページのJSにも同じ数を渡す)


def bucket(h: str) -> str:
    return f"{int(h[:2], 16) % BUCKETS:02d}"


def site_data(tenpu: dict | None, store: dict | None) -> tuple[list[dict], dict[str, dict], dict]:
    """サイト用: (製品の一覧, {ファイル番号: {中身の番号: {"r": [[相手の薬, 症状・措置, 機序, 当たる成分の組]], "x": 本文}}}, 集計) を返す。
    製品の一覧は添付文書一覧の行ごと {"n": 販売名, "g": 一般名, "c": 会社, "u": PDFコード, "k": [成分の番号],
    "h": 中身の番号("" = 併用禁忌の記載なし・null = まだ読めていない)}。
    自分の添付文書がまだ読めていない薬も候補に出す(相手の薬の添付文書からは突き合わせられるため)"""
    docs = (store or {}).get("docs") or {}
    bodies = (store or {}).get("bodies") or {}
    titems = (tenpu or {}).get("items") or []
    cores, keys = match_keys(titems)
    cid = {c: i for i, c in enumerate(cores)}
    m = Matcher(keys)
    items: list[dict] = []
    used: set[str] = set()
    for it in titems:
        fs = [fx.get("u") for fx in it.get("f") or [] if fx.get("u") and not fx["u"].endswith("E")]
        if not fs:
            continue
        u = next((x for x in fs if x in docs), fs[0])
        h = docs[u][1] if u in docs else None
        if h and h not in bodies:
            h = None
        ks = sorted({cid[c] for c in ingredients(it.get("g") or "") if c in cid})
        items.append({"n": it.get("n") or "", "g": it.get("g") or "", "c": it.get("c") or "", "u": u, "h": h, "k": ks})
        if h:
            used.add(h)
    files: dict[str, dict] = {f"{i:02d}": {} for i in range(BUCKETS)}
    n_rows = n_free = 0
    for h in sorted(used):
        b = bodies[h]
        rows = []
        for name, clin, mech in b.get("r") or []:
            g = m.find(name)
            rows.append([name, clin, mech, g])
            n_rows += 1
            n_free += 0 if g else 1
        rec: dict = {"r": rows}
        if b.get("x"):
            rec["x"] = b["x"]
        files[bucket(h)][h] = rec
    stats = {"items": len(items), "with_ci": sum(1 for x in items if x["h"]), "unread": sum(1 for x in items if x["h"] is None),
             "rows": n_rows, "free_rows": n_free}
    return items, files, stats


if __name__ == "__main__":
    refresh(Path(__file__).resolve().parent.parent)
