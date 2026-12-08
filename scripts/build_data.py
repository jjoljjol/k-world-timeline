#!/usr/bin/env python3
"""data/parts/*.json 을 하나의 data/timeline.json 으로 합친다.

사용:
    python3 scripts/build_data.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ROOT / "data" / "parts"
OUT = ROOT / "data" / "timeline.json"

ERA_FILE = PARTS / "00-eras.json"


def main() -> int:
    head = json.loads(ERA_FILE.read_text(encoding="utf-8"))
    eras = head["eras"]
    era_ids = [e["id"] for e in eras]

    events: list[dict] = []
    for path in sorted(PARTS.glob("[0-9][0-9]-*.json")):
        if path.name == ERA_FILE.name:
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise SystemExit(f"{path.name}: 배열이 아닙니다.")
        for row in rows:
            if row.get("era") not in era_ids:
                raise SystemExit(f"{path.name}: 알 수 없는 era {row.get('era')} ({row.get('id')})")
            events.append(row)

    # 파일 안의 배열 순서를 seq 로 고정한다(같은 연도 안에서의 순서).
    per_era_count: dict[str, int] = {}
    for ev in events:
        era = ev["era"]
        per_era_count[era] = per_era_count.get(era, 0) + 1
        ev["seq"] = per_era_count[era]

    events.sort(key=lambda e: (e["year"], 0 if e["side"] == "kr" else 1, e["seq"]))

    doc = {
        "meta": head["meta"],
        "eras": eras,
        "counts": {
            "events": len(events),
            "kr": sum(1 for e in events if e["side"] == "kr"),
            "world": sum(1 for e in events if e["side"] == "world"),
            "suneung": sum(1 for e in events if "수능" in e.get("examTags", [])),
            "gongmuwon": sum(1 for e in events if "공무원" in e.get("examTags", [])),
            "core": sum(1 for e in events if e.get("frequency") == "핵심빈출"),
        },
        "events": events,
    }

    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    c = doc["counts"]
    print(f"wrote {OUT.relative_to(ROOT)}")
    print(
        f"  events={c['events']} kr={c['kr']} world={c['world']} "
        f"수능={c['suneung']} 공무원={c['gongmuwon']} 핵심빈출={c['core']}"
    )
    for era in eras:
        n_kr = sum(1 for e in events if e["era"] == era["id"] and e["side"] == "kr")
        n_w = sum(1 for e in events if e["era"] == era["id"] and e["side"] == "world")
        print(f"  {era['name']:<14} kr={n_kr:>3}  world={n_w:>3}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
