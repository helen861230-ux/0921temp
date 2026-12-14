"""Best-effort, Python-only refresh for an ephemeral Streamlit demo.

The public UI never exposes an unthrottled update action. On restart, the
recent history is reconstructed from CWA CODiS; current readings require the
CWA_API_KEY configured in the hosting service's secret settings.
"""
import os
import sqlite3
import threading
import time
from datetime import datetime, timedelta

import requests

from backfill_history import STATIONS, TAIPEI, fetch_daily
from database import query_forecasts, save_station_history
from forecast_config import DB_PATH
from parse_weather import date_of, temperature

_lock = threading.Lock()
_last_attempt = 0.0
_latest_result = None
_CWA_URL = 'https://opendata.cwa.gov.tw/api/v1/rest/datastore/O-A0003-001'


def current_readings(today, api_key, previous=()):
    """Return only valid readings from the six representative stations."""
    if not api_key:
        return []
    response = requests.get(_CWA_URL, params={'Authorization': api_key}, timeout=20)
    response.raise_for_status()
    payload = response.json()
    if payload.get('success') not in ('true', True):
        raise ValueError('CWA 即時觀測回應未成功。')
    stations = payload.get('records', {}).get('Station')
    if not isinstance(stations, list):
        raise ValueError('CWA 即時觀測格式不正確。')
    by_id = {row['StationId']: row for row in stations if isinstance(row, dict) and 'StationId' in row}
    prior = {row['stationId']: row for row in previous if row.get('isPartial') and row.get('dataDate') == today.isoformat()}
    result = []
    for region, (station_id, station_name) in STATIONS.items():
        item = by_id.get(station_id)
        if not item:
            continue
        timestamp = item.get('ObsTime', {}).get('DateTime')
        if not timestamp or date_of(timestamp) != today.isoformat():
            continue
        value = temperature(item.get('WeatherElement', {}).get('AirTemperature'))
        if value is None:
            continue
        old = prior.get(station_id)
        result.append(dict(regionName=region, dataDate=today.isoformat(),
                           mint=min(value, old['mint']) if old else value,
                           maxt=max(value, old['maxt']) if old else value,
                           stationId=station_id, stationName=station_name,
                           source='CWA O-A0003-001 已收集樣本（未完整）', isPartial=1))
    return result


def refresh(today=None, db_path=DB_PATH, api_key=None):
    """Recover 30 days of official daily data and refresh today's sample."""
    today = today or datetime.now(TAIPEI).date()
    yesterday = today - timedelta(days=1)
    try:
        previous = query_forecasts(db_path=db_path)
    except (sqlite3.Error, OSError):
        previous = []
    rows = []
    # A missing local DB is normal after a Community Cloud restart.
    if yesterday >= today - timedelta(days=30):
        complete = {}
        for row in previous:
            if row.get('isPartial') == 0:
                complete.setdefault(row['dataDate'], set()).add(row['regionName'])
        start = today - timedelta(days=30)
        while start <= yesterday and len(complete.get(start.isoformat(), set())) == len(STATIONS):
            start += timedelta(days=1)
        if start <= yesterday:
            for region, (station_id, station_name) in STATIONS.items():
                rows.extend(fetch_daily(region, station_id, station_name, start, yesterday))
    if rows:
        save_station_history(rows, db_path)
    # A failure of the optional current reading must not erase official history.
    sample = []
    try:
        sample = current_readings(today, api_key, previous)
        if sample:
            save_station_history(sample, db_path)
    except (requests.RequestException, ValueError, TypeError, KeyError):
        pass
    if not rows and not previous and not sample:
        return False, '目前無法取得歷史資料；稍後重新整理會再嘗試。'
    return True, '已檢查最新歷史與即時觀測；當日資料僅為已收集樣本。'


def refresh_if_due():
    """At most one attempt per process every 15 minutes, including visitors' reruns."""
    global _last_attempt, _latest_result
    with _lock:
        if time.monotonic() - _last_attempt < 900:
            return _latest_result
        _last_attempt = time.monotonic()
        try:
            _latest_result = refresh(api_key=os.environ.get('CWA_API_KEY'))
        except (requests.RequestException, ValueError, sqlite3.Error, OSError):
            _latest_result = (False, '資料更新暫時失敗；既有資料仍可查詢。')
        return _latest_result
