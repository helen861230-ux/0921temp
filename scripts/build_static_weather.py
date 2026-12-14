"""Publish a CODiS snapshot for the six representative stations on GitHub Pages."""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from backfill_history import STATIONS, TAIPEI, fetch_daily


def build_snapshot(today=None, days=30):
    today = today or datetime.now(TAIPEI).date()
    start, end = today - timedelta(days=days), today - timedelta(days=1)
    records = []
    for region, (station_id, station_name) in STATIONS.items():
        rows = fetch_daily(region, station_id, station_name, start, end)
        records.extend(rows)
        print(f'{region}／{station_name}: {len(rows)} 筆正式日資料', flush=True)

    # Do not claim a six-region comparison for a date lacking any region.
    by_day = {}
    for row in records:
        by_day.setdefault(row['dataDate'], set()).add(row['regionName'])
    complete = [day for day, regions in by_day.items() if regions == set(STATIONS)]
    if not complete:
        raise RuntimeError('CODiS 未提供六區同日資料；保留上一次快照。')
    latest = max(complete)
    ordered = sorted((row for row in records if row['dataDate'] <= latest),
                     key=lambda r: (r['dataDate'], list(STATIONS).index(r['regionName'])))
    return {
        'generated_at': datetime.now(TAIPEI).isoformat(timespec='seconds'),
        'source': 'CWA CODiS representative stations',
        'rows': ordered,
    }


def write_snapshot(target=Path('docs/weather.json')):
    snapshot = build_snapshot()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.tmp')
    try:
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    print(f'已寫入 {target}；最後完整日期：{max(r["dataDate"] for r in snapshot["rows"])}', flush=True)


if __name__ == '__main__':
    write_snapshot()
