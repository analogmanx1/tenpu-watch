# -*- coding: utf-8 -*-
"""
副作用検索の元データを作る。添付文書XMLの「11. 副作用」の章から、副作用を「頻度の帯 × 区分(肝臓・消化器など)」ごとに抜き出して
data/fukusayo_index.json に溜める。

- 読むのは **PC内のXMLの写し(xml_cache.py)だけ**。PMDAへはアクセスしない(写しは識別コード・注意チェックの取得で毎日そろう)
  → 毎日の自動更新(run.py --shikibetsu)のついでに、新しい文書・改版された文書だけ読み直す。写しがまだ無い文書は次回拾う
- 書き手は自宅PCだけ(衝突時は ours。scripts/local_update.ps1 の Resolve-StuckMerge に登録済み)
- 中身がまったく同じ添付文書(後発品どうしなど)は1つにまとめて持つ("docs" は文書→中身の番号、"bodies" が中身)
  → サイトでは「同じ記載の製品: ◯件」としてまとめて見せる

添付文書の書き方(新記載要領のXML):
  重大な副作用 … <SeriousAdverseEvents> の各見出し「劇症肝炎（頻度不明）、肝機能障害、黄疸（0.1%未満）」→ カッコの頻度を前の名前に付ける
                見出しに頻度が無いときは、説明文を読む(serious_rows)。説明文の中で「見出しの名前のすぐ後ろ」にカッコ書きの頻度が
                あるときだけ、その名前の頻度にする。内訳(別の名前)ごとの頻度しか無いときは、どれか1つを見出し全体の頻度にせず、
                帯を「内訳で最大◯%」にして説明文をそのまま添える。説明文に頻度が無ければ 章の前置き →「頻度の記載なし」
  その他の副作用 … <OtherAdverse> の表(区分の行 × 頻度の列)。効能ごとに表が分かれるとき(〈パーキンソン病〉など)は表の見出しを添える
  ※ 頻度はほとんどが「5%以上」「1～5%未満」のような帯。項目ごとのピッタリの%は一部の添付文書にしか書かれていない

使い方: python src/fukusayo_index.py          (写しから差分更新。初回・DATA_VERSION を上げた直後は全文書で数分)
        python src/run.py --shikibetsu        (毎日の自動実行と同じ: 識別コード・注意チェックのついでに更新)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pmda_watch  # noqa: E402  (XMLの名前空間)
import shikibetsu_index  # noqa: E402  (対象文書の洗い出しを流用)
import xml_cache  # noqa: E402  (XMLのPC内の写し)

JST = timezone(timedelta(hours=9))
NS = pmda_watch.NS
OUT_NAME = "fukusayo_index.json"
DATA_VERSION = 2            # 抜き出し方・記録の形式。変えたら上げる(全文書を写しから読み直す=数分)
                            # 2 = 見出しに頻度が無い重大な副作用で、説明文の最初の%を見出し全体に付けるのをやめた(2026-12-12)
NO_FREQ = "頻度の記載なし"
BREAKDOWN = "内訳で最大"     # 見出しに頻度が無く、説明文に内訳ごとの頻度だけがある重大な副作用の帯の頭(例: 内訳で最大39.0%)
SERIOUS = "重大な副作用"
_FREQ = re.compile(r"[0-9０-９.．]+\s*[%％]|頻度不明")
# 頻度の欄・見出しに付く注の印(注1）・a）・※など)。<Sup> の中身がこれなら落とす
_NOTE = re.compile(r"^\s*(?:注\s*[0-9０-９a-zA-Z]*\s*[）)]?|[a-zA-Zａ-ｚ*＊※†‡§]+\s*[）)]?|[0-9０-９]+\s*[）)]|[,、\s]+)+\s*$")


def log(msg: str) -> None:
    print(f"[{datetime.now(JST).strftime('%H:%M:%S')}] {msg}", flush=True)


def _local(tag) -> str:
    return tag.replace(NS, "") if isinstance(tag, str) else ""


def _text(el) -> str:
    """要素内の文字。注の印だけの <Sup> は落とす(「0.1%未満注2）」→「0.1%未満」)"""
    out: list[str] = []

    def rec(e, top=False):
        if isinstance(e.tag, str):
            if _local(e.tag) == "Sup" and _NOTE.match("".join(e.itertext())):
                pass
            else:
                if e.text:
                    out.append(e.text)
                for c in e:
                    rec(c)
        if e.tail and not top:
            out.append(e.tail)

    rec(el, top=True)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def norm_band(s: str) -> str:
    """頻度の帯の表記をそろえる: 「0.1%～5%未満」「0.1〜5％未満」「1%以上5%未満」→「0.1～5%未満」「1～5%未満」"""
    s = unicodedata.normalize("NFKC", s or "").strip()
    s = re.sub(r"[〜~∼]", "～", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(注\d*\)?|[a-z]\))+$", "", s)          # 頻度の欄の末尾に残った注の印
    s = re.sub(r"^(?:いずれも|すべて|全て|各|それぞれ)", "", s)
    parts = re.split(r"[、,]", s)
    if len(parts) > 1 and len(set(parts)) == 1:                # 「頻度不明、頻度不明」(単独・併用の順などで同じ値) → 1つに
        s = parts[0]
    s = re.sub(r"(\d)%～", r"\1～", s)
    s = re.sub(r"(\d)%以上(\d)", r"\1～\2", s)
    s = re.sub(r"(\d)%以上～", r"\1～", s)
    return s or NO_FREQ


def bounds(s: str) -> tuple[float, float]:
    """帯の (下限, 上限)。「5%以上」=(5, 1000)・「1～5%未満」=(1, 5)・「1%未満」=(0, 1)・「72.6%」=(72.6, 72.6)。頻度不明=(-1,-1)・記載なし=(-2,-2)"""
    s = norm_band(s)
    num = r"(\d+(?:\.\d+)?)"
    m = re.search(num + r"%?[～-]" + num + "%", s)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    m = re.search(num + r"%(以上|超|未満|以下)", s)
    if m:
        v = float(m.group(1))
        return (v, 1000.0) if m.group(2) in ("以上", "超") else (0.0, v)
    nums = [float(x) for x in re.findall(num + "%", s)]
    if nums:
        # ピッタリの%(「72.6%」)。「3.9%、49.7%」のように複数並ぶときは大きいほう
        return (max(nums), max(nums))
    return (-2.0, -2.0) if s == NO_FREQ else (-1.0, -1.0)


def band_key(s: str) -> tuple[float, float]:
    """並べ順(大きいほど上)。「◯%以上」は下限、幅・「◯%未満」は上限、ピッタリの%はその値で比べ、同じなら下限が高いほうが上。頻度不明・記載なしは最後
    (例: 72.6% → 20%以上 → 5～20%未満 → 5%以上 → 0.1～5%未満 → 3.2% → 1%未満 → 0.5% → 0.1%未満 → 頻度不明)"""
    lo, hi = bounds(s)
    return (lo if hi >= 1000 else hi, lo)


def _freq_in(text: str) -> str:
    """文中の「（頻度不明）」「（0.1%未満）」などカッコ書きの頻度を1つ拾う"""
    m = re.search(r"[（(]([^（()）]*(?:[0-9０-９]\s*[%％]|頻度不明)[^（()）]*)[）)]", text or "")
    return m.group(1) if m else ""


def split_serious(header: str, fallback: str) -> list[tuple[str, str]]:
    """「劇症肝炎（頻度不明）、肝機能障害、黄疸（0.1%未満）」→ [(頻度不明, 劇症肝炎), (0.1%未満, 肝機能障害、黄疸)]
    頻度のカッコが無い名前は fallback(説明文などから拾った頻度)の帯にする"""
    out: list[tuple[str, str]] = []
    pos = 0
    for m in re.finditer(r"[（(]([^（()）]*(?:[0-9０-９]\s*[%％]|頻度不明)[^（()）]*)[）)]", header):
        name = header[pos:m.start()].strip("、,， ")
        if name:
            out.append((norm_band(m.group(1)), name))
        pos = m.end()
    rest = header[pos:].strip("、,， ")
    if rest:
        out.append((norm_band(fallback) if fallback else NO_FREQ, rest))
    return out


# ---- 見出しに頻度が無い重大な副作用: 説明文の頻度の読み方
_FQ1 = (r"(?:頻度不明|\d+(?:\.\d+)?%?～\d+(?:\.\d+)?%(?:未満|以下)?|\d+(?:\.\d+)?%以上\d+(?:\.\d+)?%未満"
        r"|\d+(?:\.\d+)?%(?:以上|未満|以下|超)?)")
_FQ1_RE = re.compile(_FQ1)
# カッコの中が頻度だけ(「0.1%未満」「頻度不明、2.5%」「各0.1%未満」)。「脱水症として1.9%」のように言葉が付くものは入れない
_CLEAN = re.compile(r"^(?:各|いずれも|すべて|全て|それぞれ)?" + _FQ1 + r"(?:[、,]" + _FQ1 + r")*$")
_HAS_FQ = re.compile(r"\d%|頻度不明")
_PAREN_N = re.compile(r"\(([^()]*)\)")
_INNER = r"(?:\((?![^()]*(?:\d%|頻度不明))[^()]*\))?"      # 名前と頻度の間に入る、頻度ではないカッコ(「（ぶどう膜炎等）」など)
_LB_CH = "、,。.)」・"                                      # 名前の直前がこれなら、名前の始まりとみなす
_LB_WORD = ("及び", "並びに", "又は", "または", "あるいは", "や", "等の", "などの", "を伴う", "に伴う", "による",
            "重篤な", "重度の", "重大な", "重症の", "致死的な")
_SEP = re.compile(r"[、,]|及び|並びに|又は|または")


def _nz(s: str) -> str:
    """突き合わせ用にそろえる(全角→半角・「〜」→「～」・空白なし)。画面に出す文字には使わない"""
    s = unicodedata.normalize("NFKC", s or "")
    return re.sub(r"\s+", "", re.sub(r"[〜~∼]", "～", s))


def _top_split(header: str) -> list[str]:
    """見出しを「、」で名前に分ける(カッコの中の「、」では分けない)"""
    out, cur, depth = [], "", 0
    for ch in header:
        if ch in "（(":
            depth += 1
        elif ch in "）)":
            depth = max(0, depth - 1)
        if ch in "、，," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [x.strip() for x in out if x.strip()]


def _lb_ok(nd: str, i: int) -> bool:
    """nd の i 文字目が「名前の始まり」か(「溶血性貧血」の中の「貧血」を拾わないため)"""
    return i == 0 or nd[i - 1] in _LB_CH or nd[:i].endswith(_LB_WORD)


def _direct(nd: str, nm: str) -> tuple[str, set[int]]:
    """説明文(nd)の中で、名前(nm)のすぐ後ろにカッコ書きの頻度があれば (その頻度, そのカッコの位置)。
    無い・読み切れない・2通りあるときは頻度は ''"""
    found: set[str] = set()
    used: set[int] = set()
    forms = {nm}
    m0 = re.match(r"^(.+?)\([^()]*\)$", nm)      # 「皮膚粘膜眼症候群(Stevens-Johnson症候群)」→ カッコなしの形でも探す
    if m0:
        forms.add(m0.group(1))
    for f in forms:
        if not f:
            continue
        for m in re.finditer(re.escape(f) + _INNER + r"\(([^()]*)\)", nd):
            c = m.group(1)
            if not _HAS_FQ.search(c) or not _lb_ok(nd, m.start()):
                continue
            found.add(norm_band(c) if _CLEAN.match(c) else "")
            used.add(m.start(1))
    return (found.pop() if len(found) == 1 else ""), used


def _group_freqs(nd: str, names: set[str]) -> dict[str, tuple[set[str], set[int]]]:
    """「A、B（いずれも頻度不明）」のように、カッコの前に並んだ言葉が全部 見出しの名前のとき、その名前たちに頻度を付ける。
    {名前: (頻度の集まり, カッコの位置の集まり)}"""
    out: dict[str, tuple[set[str], set[int]]] = {}
    prev = 0
    for m in _PAREN_N.finditer(nd):
        c = m.group(1)
        if not _HAS_FQ.search(c):
            continue
        seg = nd[prev:m.start()]
        prev = m.end()
        seg = seg[seg.rfind("。") + 1:]
        toks = [t for t in _SEP.split(seg) if t]
        if toks and _CLEAN.match(c) and all(t in names for t in toks):
            for t in toks:
                fs, us = out.setdefault(t, (set(), set()))
                fs.add(norm_band(c))
                us.add(m.start(1))
    return out


def _detail_quote(detail: str) -> str:
    """説明文のうち、カッコ書きの頻度が入っている文だけをそのまま(添付文書の文のまま)つなぐ"""
    keep = []
    for sent in re.split(r"(?<=。)", detail or ""):
        t = sent.strip(" ,、，　")
        if t and _freq_in(t):
            keep.append(t)
    return "".join(keep)


def serious_rows(header: str, detail: str, sec_default: str) -> list[tuple[str, str]]:
    """重大な副作用の1項目 → [(帯, 文言), …]。
    見出しに頻度がある → 今までどおり見出しから(split_serious)。
    見出しに頻度が無い → 説明文を読む:
      ①説明文の中で、見出しそのもの/見出しの名前1つずつ のすぐ後ろにカッコ書きの頻度があり、
        それより高い頻度の内訳(見出しに無い名前)が説明文に無い → その名前の頻度(名前ごとに行を分ける)
      ②説明文のカッコ書きの頻度が全部「頻度不明」 → 頻度不明
      ③それ以外(内訳ごとの頻度しか無い・見出しの名前より高い内訳がある・読み切れない)
        → 帯は「内訳で最大◯%」(並べ順・絞り込み用の目安)。文言に説明文をそのまま添える
      ※ 説明文の最初の%を見出し全体の頻度にしない(「下垂体性甲状腺機能低下症（83.3%）、低血糖（頻度不明）」で低血糖が83.3%になっていた)
      ※ 行に付く帯が、同じ項目の中に隠れた頻度より低くならないようにする(「錐体外路障害」に2.0%、内訳の流涎過多11.2%は見えない、を避ける)
      説明文にカッコ書きの頻度が無い → 章の前置き(sec_default) → 無ければ「頻度の記載なし」"""
    if _FREQ.search(header):
        return split_serious(header, "")
    nd = _nz(detail)
    parens: dict[int, list[str]] = {}            # カッコの位置 → その中の頻度
    for m in _PAREN_N.finditer(nd):
        if _HAS_FQ.search(m.group(1)):
            parens[m.start(1)] = _FQ1_RE.findall(m.group(1))
    exprs = [e for es in parens.values() for e in es]
    if not exprs:
        return split_serious(header, sec_default)
    if all(e == "頻度不明" for e in exprs):
        return [("頻度不明", header)]

    def covers(bands: list[str], used: set[int]) -> bool:
        """見出しの名前に付けた頻度(bands)が、付かなかった頻度(内訳)のどれよりも低くないか"""
        low = min(band_key(b) for b in bands)
        rest = [e for pos, es in parens.items() if pos not in used for e in es]
        return all(band_key(norm_band(e)) <= low for e in rest)

    whole, used = _direct(nd, _nz(header))
    if whole and covers([whole], used):
        return [(whole, header)]
    names = _top_split(header)
    nn = [_nz(n) for n in names]
    grp = _group_freqs(nd, set(nn))
    got: list[str] = []
    used = set()
    for n in nn:
        fs, us = grp.get(n) or (set(), set())
        fs, us = set(fs), set(us)
        d, du = _direct(nd, n)
        if d:
            fs.add(d)
        us |= du
        used |= us
        got.append(fs.pop() if len(fs) == 1 else "")
    if all(got) and covers(got, used):
        out: list[tuple[str, str]] = []
        for band, name in zip(got, names):          # 同じ頻度が続く名前は、見出しと同じ「A、B」の形にまとめる
            if out and out[-1][0] == band:
                out[-1] = (band, out[-1][1] + "、" + name)
            else:
                out.append((band, name))
        return out
    top = max((norm_band(e) for e in exprs if e != "頻度不明"), key=band_key)
    quote = _detail_quote(detail)
    return [(BREAKDOWN + top, f"{header}〔説明文: {quote}〕" if quote else header)]


def extract(xml_text: str) -> dict | None:
    """1文書の副作用 → {"r": [[帯, 区分, 副作用の文言, 表の見出し], …], "x": 表になっていない本文(あれば)}。
    重大な副作用は 区分="重大な副作用"。副作用の章が無い文書は None"""
    root = ET.fromstring(xml_text)
    ae = next((e for e in root.iter(NS + "AdverseEvents")), None)
    if ae is None:
        return None
    rows: list[list[str]] = []
    free: list[str] = []
    for sec in ae.iter(NS + "SeriousAdverseEvents"):
        # 章の前置き・注に「いずれも頻度不明」などがあれば、頻度の無い見出しの帯に使う
        intro = " ".join(_text(x) for x in sec.iter() if _local(x.tag) in ("Instructions", "ExplanatoryNotes"))
        sec_default = _freq_in(intro) or ("頻度不明" if "頻度不明" in intro else "")
        for item in sec.iter(NS + "Item"):
            hd = item.find(NS + "Header")
            if hd is None:
                continue
            header = _text(hd)
            if not header:
                continue
            detail = " ".join(_text(d) for d in item.findall(NS + "Detail"))
            for band, name in serious_rows(header, detail, sec_default):
                rows.append([band, SERIOUS, name, ""])
    for ev in ae.iter(NS + "OtherAdverseEvent"):
        label = " ".join(_text(x) for x in ev.findall(NS + "Instructions"))
        label = label if re.match(r"^[〈<＜]", label) else ""   # 〈効能〉の見出しだけ添える(前置きの文は添えない)
        tables = list(ev.iter(NS + "OtherAdverse"))
        got = False
        for tb in tables:
            cats = {c.get("id"): _text(c) for c in tb.iter(NS + "Category")}
            frqs = {c.get("id"): _text(c) for c in tb.iter(NS + "Frequency")}
            for d in tb.iter(NS + "AdverseReactionDescription"):
                t = _text(d)
                if not t:
                    continue
                rows.append([norm_band(frqs.get(d.get("frequencyRef"), "")), cats.get(d.get("categoryRef"), ""), t, label])
                got = True
        if not got:
            t = _text(ev)
            if t:
                free.append(t[:3000])
    if not rows and not free:
        return {"r": []}
    out: dict = {"r": rows}
    if free:
        out["x"] = "\n".join(free)
    return out


def _hash(body: dict) -> str:
    return hashlib.sha1(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def load(root: Path, name: str = OUT_NAME) -> dict | None:
    """data/◯◯.json を読む(薬理作用検索の yakuri_index.py も同じ形のファイルをこれで読む)"""
    f = Path(root) / "data" / name
    if not f.exists():
        return None
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        log(f"!! data/{name} を読めませんでした({e})")
        return None


def _write(f: Path, obj: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp.json")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    tmp.replace(f)


def refresh(root: Path) -> dict:
    """data/fukusayo_index.json を差分更新する(新しい文書・改版された文書だけ)。PC内のXMLの写しから読むだけ。中身が変わったときだけ書く
    docs = {PDFコード: [更新日, 中身の番号("" = 副作用の章なし), 形式の版]} / bodies = {中身の番号: extract() の結果}"""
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
            h = _hash(body)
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
        "with_ae": sum(1 for r in docs.values() if r[1]),
        "bodies": len(bodies),
    }
    om = {k: v for k, v in (data.get("meta") or {}).items() if k != "updated_at"}
    if changed or om != meta:
        meta = {"updated_at": datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S"), **meta}
        _write(root / "data" / OUT_NAME, {"meta": meta, "docs": dict(sorted(docs.items())), "bodies": dict(sorted(bodies.items()))})
    else:
        meta = data.get("meta") or meta
    log(f"副作用: 今回{done}文書を写しから読み込み(写し待ち{no_cache}件・エラー{errors}件) / "
        f"全体 {meta['docs']}/{meta['targets']}文書・副作用の記載あり{meta['with_ae']}・中身{meta['bodies']}種類")
    return meta


# ---------------------------------------------------------------- サイト生成時: 帯ごとにまとめる
def bands(body: dict) -> list[dict]:
    """extract() の結果 → 帯の高い順の [{"f": 帯, "l": 色分け(3=5%以上 2=1%以上 1=1%未満 0=頻度不明・記載なし), "r": [[区分, 文言, 表の見出し], …]}]。
    同じ帯の中は 重大な副作用 → 表の順(区分の並びは添付文書のまま)"""
    groups: dict[str, list] = {}
    for band, cat, text, label in body.get("r") or []:
        groups.setdefault(band, []).append([cat, text, label])
    out = []
    for b in sorted(groups, key=band_key, reverse=True):
        rs = sorted(groups[b], key=lambda r: 0 if r[0] == SERIOUS else 1)
        out.append({"f": b, "l": level(b), "r": rs})
    return out


def level(b: str) -> int:
    """帯の色分け: 3=5%以上 2=1%以上(か上限が5%以上) 1=1%未満 0=頻度不明・記載なし"""
    lo, hi = bounds(b)
    return 0 if lo < 0 else 3 if lo >= 5 else 2 if (lo >= 1 or hi >= 5) else 1


BUCKETS = 64   # サイトの中身ファイルの数(docs/fukusayo/b/00.json〜63.json)。中身の番号の頭2桁で振り分ける(ページのJSにも build_site が同じ数を渡す)


def bucket(h: str) -> str:
    return f"{int(h[:2], 16) % BUCKETS:02d}"


def site_data(tenpu: dict | None, store: dict | None) -> tuple[list[dict], dict[str, dict]]:
    """サイト用: (製品の一覧, {ファイル番号: {中身の番号: {"b": 帯ごと, "x": 表になっていない本文}}}) を返す。
    製品の一覧は添付文書一覧の行ごと {"n": 販売名, "g": 一般名, "c": 会社, "u": PDFコード, "h": 中身の番号("" = 副作用の章なし)}。
    写しがまだ無い文書(記録なし)の製品は載せない"""
    docs = (store or {}).get("docs") or {}
    bodies = (store or {}).get("bodies") or {}
    items: list[dict] = []
    used: set[str] = set()
    for it in (tenpu or {}).get("items") or []:
        u = next((fx.get("u") for fx in it.get("f") or [] if fx.get("u") in docs), "")
        if not u:
            continue
        h = docs[u][1]
        if h and h not in bodies:
            continue
        items.append({"n": it.get("n") or "", "g": it.get("g") or "", "c": it.get("c") or "", "u": u, "h": h})
        if h:
            used.add(h)
    files: dict[str, dict] = {f"{i:02d}": {} for i in range(BUCKETS)}
    for h in sorted(used):
        b = bodies[h]
        rec: dict = {"b": bands(b)}
        if b.get("x"):
            rec["x"] = b["x"]
        files[bucket(h)][h] = rec
    return items, files


def rev_data(items: list[dict], store: dict | None) -> dict:
    """副作用から薬を探す(逆引き)用: docs/fukusayo/rev.json の中身。サイトに載る製品(items)の中身だけを入れる。
    同じ行(帯・重大かどうか・文言)は後発品どうしで何度も出るので1回だけ持ち、中身ごとに行の番号で指す(ファイルを軽くするため)。
      "f": 帯の一覧 [[帯, 色分け, 並べ順1, 並べ順2, 下限%], …](並べ順は band_key。下限は「1%以上だけ」などの絞り込みに使う。頻度不明=-1)
      "r": 行の一覧 [[帯の番号, 重大なら1, 副作用の文言], …]
      "h": {中身の番号: [行の番号, …]}
      "x": [表になっていない本文(x)がある中身の番号, …](「飲んでる薬で確かめる」が、本文も見る必要がある薬だけ b/*.json を読むため)"""
    bodies = (store or {}).get("bodies") or {}
    used = sorted({it["h"] for it in items if it.get("h")})
    band_ix: dict[str, int] = {}
    row_ix: dict[tuple, int] = {}
    fl: list[list] = []
    rl: list[list] = []
    hmap: dict[str, list[int]] = {}
    for h in used:
        ids: list[int] = []
        for band, cat, text, _label in (bodies.get(h) or {}).get("r") or []:
            if band not in band_ix:
                band_ix[band] = len(fl)
                k1, k2 = band_key(band)
                fl.append([band, level(band), k1, k2, bounds(band)[0]])
            key = (band_ix[band], 1 if cat == SERIOUS else 0, text)
            if key not in row_ix:
                row_ix[key] = len(rl)
                rl.append(list(key))
            i = row_ix[key]
            if i not in ids:
                ids.append(i)
        if ids:
            hmap[h] = ids
    xs = [h for h in used if (bodies.get(h) or {}).get("x")]
    return {"f": fl, "r": rl, "h": hmap, "x": xs}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    refresh(Path(__file__).resolve().parent.parent)
