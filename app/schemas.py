from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


CommunityCategory = Literal["관광지", "레포츠", "문화시설", "쇼핑", "숙박", "축제"]


class PostCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    content: str = Field(min_length=2, max_length=10000)
    password: str = Field(min_length=2, max_length=100)
    category: CommunityCategory = "관광지"


class PostUpdate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    content: str = Field(min_length=2, max_length=10000)
    password: str = Field(min_length=2, max_length=100)
    category: CommunityCategory = "관광지"


class PasswordCheck(BaseModel):
    password: str


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    content: str
    category: str
    views: int
    created_at: datetime
    updated_at: datetime


class ReviewCreate(BaseModel):
    author: str = Field(min_length=1, max_length=40)
    content: str = Field(min_length=1, max_length=2000)
    password: str = Field(min_length=2, max_length=100)


class ReviewUpdate(BaseModel):
    author: str = Field(min_length=1, max_length=40)
    content: str = Field(min_length=1, max_length=2000)
    password: str = Field(min_length=2, max_length=100)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    post_id: int
    author: str
    content: str
    created_at: datetime
    updated_at: datetime


class LocationReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    author_nickname: str
    rating: int = Field(ge=1, le=5)
    content: str
    created_at: datetime
    is_synthetic: bool


class LocationReviewSummary(BaseModel):
    content_id: str
    average_rating: float
    review_count: int
    recent_reviews: list[LocationReviewOut]


class CoursePlace(BaseModel):
    contentid: str
    title: str
    category: str
    addr1: str = ""
    firstimage: str = ""
    mapx: str = ""
    mapy: str = ""


class CourseCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    password: str = Field(min_length=2, max_length=100)
    start_date: date
    duration: int = Field(default=1, ge=1, le=5)
    places: list[CoursePlace] = Field(default_factory=list, max_length=100)
    daily_places: dict[date, list[CoursePlace]] | None = None

    @model_validator(mode="after")
    def validate_daily_course(self):
        if self.daily_places is None:
            if len(self.places) < 2:
                raise ValueError("코스에는 장소를 2곳 이상 담아야 합니다.")
            return self

        last_date = self.start_date + timedelta(days=self.duration - 1)
        if any(day < self.start_date or day > last_date for day in self.daily_places):
            raise ValueError("날짜별 코스는 선택한 여행 기간 안에 있어야 합니다.")
        if any(len(places) > 20 for places in self.daily_places.values()):
            raise ValueError("하루 코스에는 장소를 최대 20곳까지 담을 수 있습니다.")
        if sum(len(places) for places in self.daily_places.values()) < 2:
            raise ValueError("코스에는 전체 장소를 2곳 이상 담아야 합니다.")
        return self


class CourseDescriptionRequest(BaseModel):
    places: list[CoursePlace] = Field(min_length=2, max_length=100)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=500)


class PlannerWeatherItem(BaseModel):
    date: date
    forecast_type: Literal["short", "mid"] | None = None
    condition: str = Field(min_length=1, max_length=100)
    temperature_min: float | None = None
    temperature_max: float | None = None
    precipitation_probability: int | None = Field(default=None, ge=0, le=100)
    humidity: int | None = Field(default=None, ge=0, le=100)
    wind_speed: float | None = Field(default=None, ge=0)


class PlannerAnalysisRequest(BaseModel):
    places: list[CoursePlace] = Field(min_length=2, max_length=20)
    weather: list[PlannerWeatherItem] = Field(default_factory=list, max_length=10)
    request: str | None = Field(default=None, min_length=1, max_length=2000)
