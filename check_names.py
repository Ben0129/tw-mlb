"""檢查譯名表：每個 mlb_id 在 StatsAPI 上的英文名，是否和表裡寫的一致。

新增球員、手動改 ID 之後跑一次，可以抓出填錯 ID 的情況。

用法：
    python check_names.py
    python check_names.py --export-legacy ../MLB_Auto_Vlog/data/player_name_zh.csv
        → 另外輸出舊格式（中文名,英文名）給影片程式用；寫入前會先備份舊檔
"""
from __future__ import annotations

import argparse
import csv
import shutil
from datetime import datetime
from pathlib import Path

import lookup as L
from fetch_players import API, get_json


def check() -> int:
    rows = L.players_zh()
    ids = list(rows)
    problems = 0
    for start in range(0, len(ids), 50):
        chunk = ids[start:start + 50]
        people = {p["id"]: p for p in get_json(f"{API}/people?personIds={','.join(map(str, chunk))}").get("people", [])}
        for pid in chunk:
            row, person = rows[pid], people.get(pid)
            if not person:
                problems += 1
                print(f"✗ {pid} {row['中文名']}：StatsAPI 查無此 ID")
            elif L.fold(person["fullName"]) != L.fold(row["英文名"]):
                problems += 1
                print(f"✗ {pid} {row['中文名']}：表上寫 {row['英文名']}，StatsAPI 是 {person['fullName']}")
    dup = {}
    for pid, row in rows.items():
        for name in [row["中文名"], *L.player_nicknames(pid)]:
            dup.setdefault(name, []).append(pid)
    for name, pids in dup.items():
        if name and len(pids) > 1:
            problems += 1
            print(f"⚠ 中文名「{name}」對到多位球員：{pids}")
    print(f"\n檢查 {len(ids)} 位，{'全部正確 ✓' if not problems else f'有 {problems} 個問題'}")
    return problems


def export_legacy(path: Path) -> None:
    if path.exists():
        backup = path.with_name(f"{path.name}.bak_{datetime.now():%Y%m%d_%H%M}")
        shutil.copy2(path, backup)
        print(f"舊檔已備份：{backup}")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["中文名", "英文名"])
        for zh, en in L.legacy_name_table().items():
            writer.writerow([zh, en])
    print(f"已輸出舊格式譯名表：{path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export-legacy", type=Path, help="輸出舊格式（中文名,英文名）到指定路徑")
    args = parser.parse_args()
    check()
    if args.export_legacy:
        export_legacy(args.export_legacy)


if __name__ == "__main__":
    main()
