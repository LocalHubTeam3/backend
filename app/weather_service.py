import asyncio
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from urllib.parse import unquote

import httpx

from .config import settings


KST = timezone(timedelta(hours=9))
SHORT_URL = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"
MID_LAND_URL = "https://apis.data.go.kr/1360000/MidFcstInfoService/getMidLandFcst"
MID_TEMPERATURE_URL = "https://apis.data.go.kr/1360000/MidFcstInfoService/getMidTa"
BASE_TIMES = (2, 5, 8, 11, 14, 17, 20, 23)
SKY_LABELS = {"1": "맑음", "3": "구름 많음", "4": "흐림"}
PTY_LABELS = {"1": "비", "2": "비 또는 눈", "3": "눈", "4": "소나기"}


def _number(value: object) -> float | None:
    try:
        return float(str(value).replace("℃", "").strip())
    except (TypeError, ValueError):
        return None


def _near_noon(values: list[dict[str, str]]) -> str | None:
    return min(values, key=lambda item: abs(int(item.get("fcstTime", "1200")) - 1200)).get("fcstValue") if values else None


def latest_short_base() -> datetime:
    current = datetime.now(KST) - timedelta(minutes=10)
    hours = [hour for hour in BASE_TIMES if hour <= current.hour]
    return datetime.combine(current.date() if hours else current.date() - timedelta(days=1), time(hour=hours[-1] if hours else 23), tzinfo=KST)


def latest_mid_base() -> datetime:
    current = datetime.now(KST) - timedelta(minutes=10)
    if current.hour >= 18:
        day, hour = current.date(), 18
    elif current.hour >= 6:
        day, hour = current.date(), 6
    else:
        day, hour = current.date() - timedelta(days=1), 18
    return datetime.combine(day, time(hour=hour), tzinfo=KST)


async def _fetch(url: str, params: dict[str, object]) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=settings.external_api_timeout) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        payload = response.json().get("response", {})
    if str(payload.get("header", {}).get("resultCode")) != "00":
        raise ValueError(payload.get("header", {}).get("resultMsg", "KMA API error"))
    items = payload.get("body", {}).get("items", {}).get("item", [])
    if not isinstance(items, list):
        raise ValueError("Unexpected KMA response")
    return items


def _aggregate_short(rows: list[dict[str, Any]], start: date, end: date) -> list[dict]:
    grouped = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[str(row.get("fcstDate", ""))][str(row.get("category", ""))].append({
            "fcstTime": str(row.get("fcstTime", "")), "fcstValue": str(row.get("fcstValue", "")),
        })
    result = []
    current = start
    while current <= end:
        values = grouped.get(current.strftime("%Y%m%d"))
        if values:
            temperatures = [_number(item["fcstValue"]) for item in values.get("TMP", [])]
            temperatures = [value for value in temperatures if value is not None]
            minimum, maximum = _number(_near_noon(values.get("TMN", []))), _number(_near_noon(values.get("TMX", [])))
            rain_types = [item["fcstValue"] for item in values.get("PTY", []) if item["fcstValue"] != "0"]
            probabilities = [_number(item["fcstValue"]) for item in values.get("POP", [])]
            probabilities = [value for value in probabilities if value is not None]
            wind = [_number(item["fcstValue"]) for item in values.get("WSD", [])]
            wind = [value for value in wind if value is not None]
            result.append({
                "date": current, "forecast_type": "short",
                "condition": PTY_LABELS.get(rain_types[0], "강수") if rain_types else SKY_LABELS.get(_near_noon(values.get("SKY", [])) or "", "날씨 정보"),
                "temperature_min": minimum if minimum is not None else (min(temperatures) if temperatures else None),
                "temperature_max": maximum if maximum is not None else (max(temperatures) if temperatures else None),
                "precipitation_probability": int(max(probabilities)) if probabilities else None,
                "humidity": int(_number(_near_noon(values.get("REH", []))) or 0),
                "wind_speed": max(wind) if wind else None,
            })
        current += timedelta(days=1)
    return result


def _aggregate_mid(land: dict, temperature: dict, base: date, start: date, end: date) -> list[dict]:
    result = []
    for offset in range(3, 11):
        forecast_date = base + timedelta(days=offset)
        if not start <= forecast_date <= end:
            continue
        suffixes = [str(offset)] if offset >= 8 else [f"{offset}Am", f"{offset}Pm"]
        conditions = list(dict.fromkeys(str(land.get(f"wf{suffix}") or "").strip() for suffix in suffixes))
        conditions = [value for value in conditions if value]
        probabilities = [_number(land.get(f"rnSt{suffix}")) for suffix in suffixes]
        probabilities = [value for value in probabilities if value is not None]
        result.append({
            "date": forecast_date, "forecast_type": "mid", "condition": " / ".join(conditions) or "날씨 정보",
            "temperature_min": _number(temperature.get(f"taMin{offset}")), "temperature_max": _number(temperature.get(f"taMax{offset}")),
            "precipitation_probability": int(max(probabilities)) if probabilities else None, "humidity": None, "wind_speed": None,
        })
    return result


async def _short(key: str, start: date, end: date) -> tuple[datetime, list[dict]]:
    base = latest_short_base()
    rows = await _fetch(SHORT_URL, {"serviceKey": unquote(key.strip()), "pageNo": 1, "numOfRows": 1000, "dataType": "JSON", "base_date": base.strftime("%Y%m%d"), "base_time": base.strftime("%H%M"), "nx": 60, "ny": 127})
    return base, _aggregate_short(rows, start, end)


async def _mid(key: str, start: date, end: date) -> tuple[datetime, list[dict]]:
    base = latest_mid_base()
    common = {"serviceKey": unquote(key.strip()), "pageNo": 1, "numOfRows": 10, "dataType": "JSON", "tmFc": base.strftime("%Y%m%d%H%M")}
    land_rows, temp_rows = await asyncio.gather(
        _fetch(MID_LAND_URL, {**common, "regId": "11B00000"}),
        _fetch(MID_TEMPERATURE_URL, {**common, "regId": "11B10101"}),
    )
    return base, _aggregate_mid(land_rows[0] if land_rows else {}, temp_rows[0] if temp_rows else {}, base.date(), start, end)


def fallback_forecast(start: date, end: date) -> dict:
    labels = ["맑음", "구름 많음", "흐림"]
    items, current, index = [], start, 0
    while current <= end:
        items.append({"date": current, "forecast_type": "short" if index < 4 else "mid", "condition": labels[(start.day + index) % 3], "temperature_min": 21 + index % 3, "temperature_max": 27 + index % 4, "precipitation_probability": [10, 20, 40][(start.day + index) % 3], "humidity": 55 + index % 4 * 5, "wind_speed": 1.5 + index % 3 * 0.4})
        current, index = current + timedelta(days=1), index + 1
    return {"location": "서울", "source": "예시 예보", "is_fallback": True, "items": items}


async def seoul_forecast(start: date, end: date) -> dict:
    short_key = settings.kma_short_service_key or settings.kma_service_key
    mid_key = settings.kma_mid_service_key or settings.kma_service_key
    if not short_key and not mid_key:
        return fallback_forecast(start, end)
    today, tasks = datetime.now(KST).date(), []
    if short_key and start <= today + timedelta(days=4):
        tasks.append(_short(short_key, start, end))
    if mid_key and end >= today + timedelta(days=3):
        tasks.append(_mid(mid_key, start, end))
    if not tasks:
        return fallback_forecast(start, end)
    try:
        forecasts = await asyncio.gather(*tasks)
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return fallback_forecast(start, end)
    merged = {}
    for _, items in reversed(forecasts):
        for item in items:
            merged[item["date"]] = item
    return {"location": "서울", "source": "기상청 단기·중기예보", "is_fallback": False, "items": sorted(merged.values(), key=lambda item: item["date"])}
