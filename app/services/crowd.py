from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import httpx
from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import CrowdCache, Location


NOTICE = "통신 데이터를 기반으로 한 추정값이며 실제 인구와 다를 수 있습니다."


class CrowdResponse(BaseModel):
    available: bool
    location_id: int
    area_code: str | None = None
    area_name: str | None = None
    congestion_level: str | None = None
    population_min: int | None = None
    population_max: int | None = None
    population_estimate: int | None = None
    updated_at: datetime | None = None
    notice: str


def _response(location_id: int, cache: CrowdCache) -> CrowdResponse:
    estimate = None
    if cache.population_min is not None and cache.population_max is not None:
        estimate = (cache.population_min + cache.population_max) // 2
    return CrowdResponse(
        available=True, location_id=location_id, area_code=cache.area_code, area_name=cache.area_name,
        congestion_level=cache.congestion_level, population_min=cache.population_min,
        population_max=cache.population_max, population_estimate=estimate,
        updated_at=cache.source_updated_at or cache.cached_at, notice=NOTICE,
    )


def _parse_time(value: object) -> datetime | None:
    if not value:
        return None
    text = str(value)
    for fmt in ("%Y-%m-%d %H:%M", "%Y%m%d%H%M%S"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone(timedelta(hours=9)))
        except ValueError:
            continue
    return None


async def get_crowd(db: Session, location_id: int) -> CrowdResponse:
    location = db.get(Location, location_id)
    if location is None:
        raise HTTPException(404, "장소를 찾을 수 없습니다.")
    if not location.crowd_area_code or not location.crowd_area_name:
        return CrowdResponse(available=False, location_id=location_id, notice="이 장소는 서울 실시간 인구 제공 지역에 매핑되지 않았습니다.")

    now = datetime.now(timezone.utc)
    cached = db.get(CrowdCache, location.crowd_area_code)
    if cached:
        cached_at = cached.cached_at if cached.cached_at.tzinfo else cached.cached_at.replace(tzinfo=timezone.utc)
        if now - cached_at < timedelta(minutes=5):
            return _response(location_id, cached)

    settings = get_settings()
    if not settings.seoul_api_key:
        raise HTTPException(503, "서울시 API 키를 적어야 해요.")
    url = f"http://openapi.seoul.go.kr:8088/{settings.seoul_api_key}/json/citydata/1/5/{quote(location.crowd_area_name, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=settings.external_api_timeout) as client:
            response = await client.get(url)
            response.raise_for_status()
            payload = response.json()
        citydata = payload.get("CITYDATA") or payload.get("citydata") or {}
        if isinstance(citydata, list):
            citydata = citydata[0] if citydata else {}
        population = citydata.get("LIVE_PPLTN_STTS") or []
        population = population[0] if isinstance(population, list) and population else {}
        if not population:
            raise ValueError("LIVE_PPLTN_STTS missing")
        values = {
            "area_name": citydata.get("AREA_NM") or location.crowd_area_name,
            "congestion_level": population.get("AREA_CONGEST_LVL"),
            "population_min": int(population["AREA_PPLTN_MIN"]) if population.get("AREA_PPLTN_MIN") else None,
            "population_max": int(population["AREA_PPLTN_MAX"]) if population.get("AREA_PPLTN_MAX") else None,
            "source_updated_at": _parse_time(population.get("PPLTN_TIME")),
            "cached_at": now,
        }
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(502, "서울시 실시간 인구 정보를 가져오지 못했습니다.") from exc

    if cached is None:
        cached = CrowdCache(area_code=location.crowd_area_code, **values)
        db.add(cached)
    else:
        for key, value in values.items():
            setattr(cached, key, value)
    db.commit(); db.refresh(cached)
    return _response(location_id, cached)
