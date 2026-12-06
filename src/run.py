# -*- coding: utf-8 -*-
"""毎日の実行入口: 取得 → 保存 → サイト生成
使い方:  python src/run.py            (リポジトリ直下を対象)
         python src/run.py --days 1   (最新1日だけ。テスト用)
         python src/run.py --build-only
         python src/run.py --build-only --if-index --tenpu-index
             (インタビューフォーム/添付文書の一覧をPMDAから取り直してサイト生成。
              IFは数分・添付文書は10〜20分かかる。毎日0:15の自動実行と同じ)
         python src/run.py --build-only --touseki-index
             (透析投薬ガイドライン一覧を白鷺病院サイトから取り直してサイト生成。約1分)
         python src/run.py --build-only --yakka-index
             (厚労省の薬価リストの更新を確認してサイト生成。変わっていなければページを1回見るだけ・数秒)
         python src/run.py --build-only --kyokyu-index
             (厚労省の医療用医薬品供給状況のExcelの更新を確認してサイト生成。変わっていなければページを1回見るだけ・数秒)
         python src/run.py --build-only --juutoku-index
             (重篤副作用疾患別対応マニュアルの一覧をPMDA・厚労省から取り直してサイト生成。3ページ・数秒。
              ふだんは --shikibetsu(PC側タスク)のついでに1日1回自動で取り直す)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pmda_watch  # noqa: E402
import build_site  # noqa: E402
import if_index  # noqa: E402
import shikibetsu_index  # noqa: E402
import chuui_index  # noqa: E402
import touseki_index  # noqa: E402
import yakka_index  # noqa: E402
import fukusayo_index  # noqa: E402
import yakuri_index  # noqa: E402
import heiyo_index  # noqa: E402
import juutoku_index  # noqa: E402
import kyokyu_index  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--days", type=int, default=None, help="ページ上の新しい方からN日だけ処理(テスト用)")
    ap.add_argument("--build-only", action="store_true", help="添付文書の取得はせずサイト生成だけ")
    ap.add_argument("--if-index", action="store_true", help="インタビューフォーム一覧(data/if_index.json)をPMDAから取り直す")
    ap.add_argument("--tenpu-index", action="store_true", help="添付文書一覧(data/tenpu_index.json)をPMDAから取り直す")
    ap.add_argument("--shikibetsu", action="store_true",
                    help="識別コード一覧(data/shikibetsu_index.json)と注意チェック(data/chuui_index.json=術前休薬・造影剤)を差分更新(各最大300件/回。自宅PC専用)。"
                         "あわせて薬価用の規格の対応表(data/yj_index.json)・副作用検索(data/fukusayo_index.json)・薬理作用検索(data/yakuri_index.json)・併用禁忌チェック(data/heiyo_index.json)もPC内のXMLの写しから更新")
    ap.add_argument("--touseki-index", action="store_true",
                    help="透析投薬ガイドライン一覧(data/touseki_index.json)を白鷺病院サイトから取り直す(約1分)")
    ap.add_argument("--juutoku-index", action="store_true",
                    help="重篤副作用疾患別対応マニュアルの一覧(data/juutoku_index.json)をPMDA・厚労省のページから取り直す(3ページ・数秒。今日取得済みでも読み直す)")
    ap.add_argument("--yakka-index", action="store_true",
                    help="厚労省の薬価リスト(data/yakka_index.json)の更新を確認し、変わっていれば取り直す(数秒)")
    ap.add_argument("--kyokyu-index", action="store_true",
                    help="厚労省の医療用医薬品供給状況(data/kyokyu_index.json)の更新を確認し、変わっていれば取り直す(数秒)")
    a = ap.parse_args()
    root = Path(a.root)
    if a.touseki_index:
        # 白鷺病院サイトが落ちていても、他の処理(サイト生成など)は止めない。古い一覧のまま続行
        try:
            meta = touseki_index.refresh(root)
            print(json.dumps({k: meta.get(k) for k in ("fetched_at", "count", "with_generic", "requests", "warnings")}, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(f"!! 透析投薬ガイドライン一覧の更新に失敗(古い一覧のまま続行): {e}")
    if a.juutoku_index or a.shikibetsu:
        # 重篤副作用マニュアルの一覧。PC側タスク(--shikibetsu)のついでに1日1回(今日取得済みならスキップ)、--juutoku-index なら必ず読み直す。
        # PMDA・厚労省が落ちていても止めない。古い一覧のまま続行
        try:
            meta = juutoku_index.refresh(root, force=a.juutoku_index)
            print(json.dumps({k: meta.get(k) for k in ("fetched_at", "count", "with_pub", "skipped", "warnings")}, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(f"!! 重篤副作用マニュアル一覧の更新に失敗(古い一覧のまま続行): {e}")
    if a.yakka_index:
        # 厚労省サイトが落ちていても止めない。古い薬価リストのまま続行
        try:
            meta = yakka_index.refresh(root)
            print(json.dumps({k: meta.get(k) for k in ("fetched_at", "applied", "count")}, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(f"!! 薬価リストの更新に失敗(古いリストのまま続行): {e}")
    if a.kyokyu_index:
        # 供給状況検索。厚労省サイトが落ちていても止めない。古い一覧のまま続行
        try:
            meta = kyokyu_index.refresh(root)
            print(json.dumps({k: meta.get(k) for k in ("fetched_at", "as_of", "count", "new")}, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(f"!! 供給状況の更新に失敗(古い一覧のまま続行): {e}")
    if a.shikibetsu:
        # 失敗しても添付文書ウォッチ本体(取得・コミット)は止めない
        # 術前休薬・禁忌チェック/造影剤チェック(data/chuui_index.json)は、識別コードの取得で落としたXMLをそのまま受け取る(PMDAへのアクセスを増やさない)
        shu = None
        try:
            shu = chuui_index.Store(root)
        except Exception as e:  # noqa: BLE001
            print(f"!! 注意チェックの記録を開けませんでした(今回はスキップ): {e}")
        try:
            meta = shikibetsu_index.refresh(root, max_docs=300, on_xml=shu.feed if shu else None)
            print(json.dumps({k: meta.get(k) for k in ("updated_at", "with_codes", "codes", "pending")}, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(f"!! 識別コード一覧の更新に失敗(今回はスキップ。次回やり直し): {e}")
        if shu:
            # 受け取ったぶんを保存し、まだ取れていない文書(識別コード側が取りに行かなかった改版など)を最大300件/回で取得
            try:
                meta = chuui_index.refresh(root, max_docs=300, store=shu)
                print(json.dumps({k: meta.get(k) for k in ("updated_at", "fetched", "with_cands", "pending")}, ensure_ascii=False))
            except Exception as e:  # noqa: BLE001
                print(f"!! 注意チェックの更新に失敗(今回はスキップ。次回やり直し): {e}")
        # 添付文書検索の薬価用: 文書ごとの「販売名→YJコード」の対応表(data/yj_index.json)。上の取得で揃ったPC内のXMLの写しから読むだけ
        try:
            yakka_index.refresh_yj(root)
        except Exception as e:  # noqa: BLE001
            print(f"!! 規格の対応表の更新に失敗(今回はスキップ。次回やり直し): {e}")
        # 副作用検索(data/fukusayo_index.json)。同じくPC内のXMLの写しから読むだけ
        try:
            fukusayo_index.refresh(root)
        except Exception as e:  # noqa: BLE001
            print(f"!! 副作用検索の更新に失敗(今回はスキップ。次回やり直し): {e}")
        # 薬理作用検索(data/yakuri_index.json)。同じくPC内のXMLの写しから読むだけ
        try:
            yakuri_index.refresh(root)
        except Exception as e:  # noqa: BLE001
            print(f"!! 薬理作用検索の更新に失敗(今回はスキップ。次回やり直し): {e}")
        # 併用禁忌チェック(data/heiyo_index.json)。同じくPC内のXMLの写しから読むだけ(2026-12-06 追加)
        try:
            heiyo_index.refresh(root)
        except Exception as e:  # noqa: BLE001
            print(f"!! 併用禁忌チェックの更新に失敗(今回はスキップ。次回やり直し): {e}")
    if a.if_index:
        meta = if_index.refresh(root)
        print(json.dumps({k: meta[k] for k in ("fetched_at", "count", "requests", "warnings")}, ensure_ascii=False))
    if a.tenpu_index:
        meta = if_index.refresh(root, doc="tenpu")
        print(json.dumps({k: meta[k] for k in ("fetched_at", "count", "requests", "warnings")}, ensure_ascii=False))
    if not a.build_only:
        w = pmda_watch.Watcher(root)
        summary = w.run(limit_days=a.days)
        print(json.dumps(summary, ensure_ascii=False))
    build_site.build(root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
