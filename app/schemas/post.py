from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PostCreate(BaseModel):
    category: str = Field(min_length=1, max_length=50)
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=10000)
    password: str = Field(min_length=1, max_length=100)


class PostUpdate(PostCreate):
    pass


class PasswordRequest(BaseModel):
    password: str = Field(min_length=1, max_length=100)


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str
    title: str
    content: str
    views: int
    created_at: datetime
    updated_at: datetime


class PostList(BaseModel):
    items: list[PostOut]
    page: int
    size: int
    total: int
