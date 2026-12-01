# -*- coding: utf-8 -*-
"""
取りこぼしの見張り(2026-12-01 追加)— GitHub Actions(.github/workflows/alert.yml)から毎朝呼ばれる

やること:
  1. PMDA「過去1週間以内に更新された添付文書情報」(1week.html)を読む
  2. そこに出ている「昨日以前」の日付の行が、サイトの記録(data/days/日付.json)に入っているかを見る
     (昨日の分は「記録がまるごと無い」ときだけ。夜に足された数行は朝6:30の取り込みを待つ=find_missing の説明)
  3. 入っていない行があれば Discord に知らせて、終了コード1で終わる(Actionsの画面でも赤くなる)

取り込み役のPC(scripts/update_pc.txt)が止まっていても、クラウド側のこの見張りは動くので気づける。
「取り込みが走ったか」ではなく「PMDAに出ている更新が載っているか」で見るので、更新の無い土日には鳴らない。

使い方:
  python src/alert_check.py            # 見張り(取りこぼしがあればDiscordへ)
  python src/alert_check.py --test     # Discordにテストの知らせを1通送るだけ
  python src/alert_check.py --dry      # 判定だけして、Discordには送らない(手元の確認用)
Discordの届け先は環境変数 DISCORD_WEBHOOK_URL(GitHubのSecretsに登録。値はコードやログに書かない)。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pmda_watch  # noqa: E402  (1week.html の取得と読み取りを流用)

ROOT = Path(__file__).resolve().parent.parent
DAYS_DIR = ROOT / "data" / "days"
SITE_URL = "https://analogmanx1.github.io/tenpu-watch/watch/"
ACTIONS_URL = "https://github.com/analogmanx1/tenpu-watch/actions"
UA = "tenpu-watch-alert (https://github.com/analogmanx1/tenpu-watch, 1.0)"


def stored_keys(date: str) -> tuple[set, set] | None:
    p = DAYS_DIR / f"{date}.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text(encoding="utf-8"))
    # エラー行(XMLが無い等)も「載っている」扱い。ここで見るのは「行ごと抜けているか」だけ
    ups = {u.get("packins_no") for u in d.get("updates", []) if u.get("packins_no")}
    dels = {(x.get("brand"), x.get("company")) for x in d.get("deletes", [])}
    return ups, dels


def find_missing(days: list[dict], today: str) -> list[dict]:
    """取りこぼしを探す。
    - 今日の分: 見ない(夕方・翌朝の取り込みを待つ)
    - 昨日の分: 記録が「まるごと無い」ときだけ数える(=夕方17:30の取り込みが動かなかった)。
      PMDAは夜(17:30より後)に行を足すことがあり、それは朝6:30の取り込みが拾うので、朝5:30の見張りでは待つ
    - おととい以前: 1行でも足りなければ数える
    """
    yesterday = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    out = []
    for day in sorted(days, key=lambda x: x["date"]):
        date = day["date"]
        if date >= today:
            continue
        if date == yesterday and (DAYS_DIR / f"{date}.json").exists():
            continue
        want_up = [u for u in day["updates"] if u.get("packins_no")]
        want_del = day["deletes"]
        if not want_up and not want_del:
            continue
        have = stored_keys(date)
        if have is None:
            miss_up, miss_del = len(want_up), len(want_del)
        else:
            ups, dels = have
            miss_up = sum(1 for u in want_up if u["packins_no"] not in ups)
            miss_del = sum(1 for x in want_del if (x["brand"], x["company"]) not in dels)
        if miss_up or miss_del:
            out.append({"date": date, "file": have is not None,
                        "miss_up": miss_up, "miss_del": miss_del,
                        "all_up": len(want_up), "all_del": len(want_del)})
    return out


def latest_day() -> str:
    files = sorted(DAYS_DIR.glob("*.json"))
    return files[-1].stem if files else "(なし)"


def send_discord(text: str) -> None:
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url:
        raise SystemExit("!! DISCORD_WEBHOOK_URL が設定されていません(GitHubのSecretsに登録してください)")
    body = json.dumps({"content": text[:1900], "allowed_mentions": {"parse": []}}).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        print(f"Discordへ送信しました(HTTP {r.status})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="Discordにテストの知らせを送るだけ")
    ap.add_argument("--dry", action="store_true", help="判定だけしてDiscordには送らない")
    a = ap.parse_args()

    today = datetime.now(pmda_watch.JST).strftime("%Y-%m-%d")

    if a.test:
        send_discord("🔔 **添付文書更新情報の見張り**: テストの知らせです。これが届いていれば、"
                     "取りこぼしがあった朝にここへ知らせが来ます。\n"
                     f"(いまサイトに載っている最新の記録日: {latest_day()})")
        return 0

    try:
        days = pmda_watch.parse_week_page(pmda_watch.http_get(pmda_watch.WEEK_URL))
    except Exception as e:  # PMDAが読めないと判定できない → それも知らせる
        msg = ("⚠️ **添付文書更新情報の見張り**: PMDAの更新一覧が読めず、取りこぼしを確かめられませんでした。\n"
               f"理由: {type(e).__name__}: {str(e)[:200]}\n"
               "1回だけなら一時的な不調のことが多いです。続くようなら見張りの作りを見直します。\n"
               f"記録: {ACTIONS_URL}")
        print(msg)
        if not a.dry:
            send_discord(msg)
        return 1

    print(f"今日(JST): {today} / PMDA一覧の日付: {[d['date'] for d in days]} / 最新の記録日: {latest_day()}")
    missing = find_missing(days, today)
    if not missing:
        print("OK: 昨日までのPMDAの更新は、すべてサイトに載っています")
        return 0

    lines = ["🚨 **添付文書更新情報が止まっているかも**",
             "PMDAに出ている更新のうち、サイトにまだ載っていないものがあります。"]
    for m in missing:
        detail = f"更新 {m['miss_up']}/{m['all_up']}件・削除 {m['miss_del']}/{m['all_del']}件が未掲載"
        lines.append(f"・{m['date']}: {detail}" + ("" if m["file"] else "(この日の記録がまるごと無し)"))
    lines += [f"サイトの最新の記録日: {latest_day()}",
              "👉 取り込み役のPC(scripts/update_pc.txt に書いたPC)の電源・スリープ・Googleドライブを確かめてね。"
              "そのPCで開いたチャットで「添付文書の取り込みを1回手で流して」と頼めば追いつきます。",
              f"サイト: {SITE_URL}"]
    msg = "\n".join(lines)
    print(msg)
    if not a.dry:
        send_discord(msg)
    return 1


if __name__ == "__main__":
    sys.exit(main())
