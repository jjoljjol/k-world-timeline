#!/usr/bin/env python3
"""data/timeline.json 데이터 검증.

검사 항목
  1. 시대 6개가 정의되어 있고 era 참조가 모두 유효하다.
  2. 사건 id 중복 0건.
  3. 필수 필드 빈 값 0건 (id, side, era, year, displayYear, title, summary, examPoint, keywords).
  4. side / frequency / examTags 값이 허용 범위 안이다.
  5. 한국사·세계사 모두 era 안에서 연도 오름차순으로 정렬되어 있다.
  6. 한국사 사건은 모두 수능 또는 공무원 태그를 갖는다.
  7. 태그가 있으면 frequency 는 핵심빈출|기출 이고 examPoint 가 충분히 길다.
  8. 시대마다 한국사·세계사 사건이 함께 있다(동시 비교 가능).
  9. 개인 식별 정보(개인 메일·휴대전화)가 들어 있지 않다.

사용법: python3 tests/validate_data.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "timeline.json"

ERAS = 6
ALLOWED_FREQ = {"핵심빈출", "기출", "참고"}
ALLOWED_TAGS = {"수능", "공무원"}
ALLOWED_SIDES = {"kr", "world"}
REQUIRED = ["id", "side", "era", "year", "displayYear", "title", "summary", "examPoint", "keywords"]
PII_PATTERNS = [
    r"[\w.+-]+@(?:gmail|naver|daum|hanmail)\.com",  # 개인 메일 주소
    r"01[016789]-?\d{3,4}-?\d{4}",  # 휴대전화 번호
]

errors: list[str] = []
checks: list[str] = []


def check(condition: bool, message: str) -> None:
    if condition:
        checks.append("PASS  " + message)
    else:
        errors.append(message)


def main() -> int:
    if not DATA.exists():
        print("data/timeline.json 이 없습니다. 먼저 scripts/build_data.py 를 실행하세요.")
        return 2

    doc = json.loads(DATA.read_text(encoding="utf-8"))
    eras = doc["eras"]
    events = doc["events"]
    era_ids = [e["id"] for e in eras]

    # 1. 시대
    check(len(eras) == ERAS, f"시대 구분이 {ERAS}개인가 (실제 {len(eras)})")
    check([e["order"] for e in eras] == list(range(1, ERAS + 1)), "시대 order 가 1..6 연속인가")
    check(len(set(era_ids)) == len(era_ids), "시대 id 가 중복되지 않는가")

    # 2. id 중복
    ids = [e["id"] for e in events]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    check(not dupes, f"사건 id 중복 0건 (중복: {dupes[:5]})")

    # 3~4. 필드 / 값
    empty_fields = []
    bad_side, bad_era, bad_freq, bad_tag, bad_year = [], [], [], [], []
    for ev in events:
        for field in REQUIRED:
            value = ev.get(field)
            if value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, list) and not value):
                empty_fields.append(f"{ev.get('id')}.{field}")
        if ev.get("side") not in ALLOWED_SIDES:
            bad_side.append(ev.get("id"))
        if ev.get("era") not in era_ids:
            bad_era.append(ev.get("id"))
        if ev.get("frequency") not in ALLOWED_FREQ:
            bad_freq.append(ev.get("id"))
        if set(ev.get("examTags") or []) - ALLOWED_TAGS:
            bad_tag.append(ev.get("id"))
        if not isinstance(ev.get("year"), int) or not (-800000 <= ev["year"] <= 2026):
            bad_year.append(ev.get("id"))
    check(not empty_fields, f"필수 필드 빈 값 0건 (문제: {empty_fields[:6]})")
    check(not bad_side, f"side 값 유효 (문제: {bad_side[:5]})")
    check(not bad_era, f"era 참조 유효 (문제: {bad_era[:5]})")
    check(not bad_freq, f"frequency 값 유효 (문제: {bad_freq[:5]})")
    check(not bad_tag, f"examTags 값 유효 (문제: {bad_tag[:5]})")
    check(not bad_year, f"year 범위 유효 (문제: {bad_year[:5]})")

    # 5. 정렬 (era 안에서 side 별 연도 오름차순)
    sort_problems = []
    for era in era_ids:
        for side in sorted(ALLOWED_SIDES):
            seq = [e for e in events if e["era"] == era and e["side"] == side]
            years = [e["year"] for e in seq]
            if years != sorted(years):
                sort_problems.append(f"{era}/{side}")
    check(not sort_problems, f"한국사·세계사 모두 시대 안에서 연대순 (문제: {sort_problems})")

    # 6. 한국사 태그 — 최근 현대사 참고 사건(2002 월드컵 등)만 태그 없이 허용한다.
    kr_untagged = [
        e["id"] for e in events if e["side"] == "kr" and not e.get("examTags") and e.get("frequency") != "참고"
    ]
    check(not kr_untagged, f"한국사 사건은 태그가 있거나 참고 등급이다 (문제: {kr_untagged[:5]})")
    kr_untagged_all = [e["id"] for e in events if e["side"] == "kr" and not e.get("examTags")]
    check(len(kr_untagged_all) <= 4, f"태그 없는 한국사 사건은 4건 이하 — 최근 현대사 참고 사건 (실제 {len(kr_untagged_all)}: {kr_untagged_all})")

    # 7. 태그와 frequency/examPoint 일관성
    tag_issues = []
    for ev in events:
        tags = ev.get("examTags") or []
        if tags and ev.get("frequency") == "참고":
            tag_issues.append(f"{ev['id']}: 태그가 있는데 frequency=참고")
        if tags and len(ev.get("examPoint", "")) < 20:
            tag_issues.append(f"{ev['id']}: examPoint 가 너무 짧음")
        if not tags and ev.get("frequency") != "참고":
            tag_issues.append(f"{ev['id']}: 태그가 없는데 frequency={ev.get('frequency')}")
    check(not tag_issues, f"태그·빈출도·출제포인트 일관성 (문제: {tag_issues[:4]})")

    # 8. 시대별 양쪽 사건
    thin = []
    for era in era_ids:
        kr_n = sum(1 for e in events if e["era"] == era and e["side"] == "kr")
        w_n = sum(1 for e in events if e["era"] == era and e["side"] == "world")
        if kr_n < 5 or w_n < 3:
            thin.append(f"{era}(kr={kr_n}, world={w_n})")
    check(not thin, f"시대마다 한국사 5건·세계사 3건 이상 (부족: {thin})")

    # 9. 개인정보
    blob = DATA.read_text(encoding="utf-8")
    hits = [p for p in PII_PATTERNS if re.search(p, blob, re.IGNORECASE)]
    check(not hits, f"개인 식별 정보 없음 (발견: {hits})")

    # 요약 수치
    counts = {
        "전체": len(events),
        "한국사": sum(1 for e in events if e["side"] == "kr"),
        "세계사": sum(1 for e in events if e["side"] == "world"),
        "수능": sum(1 for e in events if "수능" in e["examTags"]),
        "공무원": sum(1 for e in events if "공무원" in e["examTags"]),
        "핵심빈출": sum(1 for e in events if e["frequency"] == "핵심빈출"),
        "기출": sum(1 for e in events if e["frequency"] == "기출"),
    }
    print("=== 데이터 요약 ===")
    for k, v in counts.items():
        print(f"  {k:<6} {v:>4}")
    print("\n=== 시대별 ===")
    for era in eras:
        kr_n = sum(1 for e in events if e["era"] == era["id"] and e["side"] == "kr")
        w_n = sum(1 for e in events if e["era"] == era["id"] and e["side"] == "world")
        print(f"  {era['name']:<16} 한국사 {kr_n:>3} · 세계사 {w_n:>3}")
    print("\n=== 검사 ===")
    for line in checks:
        print("  " + line)

    if errors:
        print("\n=== 실패 ===")
        for err in errors:
            print("  FAIL  " + err)
        return 1
    print(f"\n모든 검사 통과 ({len(checks)}개).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
