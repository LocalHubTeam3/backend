from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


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
    duration: int = Field(default=1, ge=1, le=10)
    places: list[CoursePlace] = Field(min_length=2, max_length=20)


class CourseDescriptionRequest(BaseModel):
    places: list[CoursePlace] = Field(min_length=2, max_length=20)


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
