from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Season = Literal["winter", "spring", "summer", "autumn", "monsoon"]


class SearchRequest(BaseModel):
    region: Literal["all", "india", "international"] = "all"
    query: str = Field(default="", max_length=500)
    method: Literal["keyword", "dense", "hybrid"] = "hybrid"
    state: str = Field(default="", max_length=100)
    category: str = Field(default="", max_length=60)
    season: Season | None = None
    activities: list[Short] = Field(default_factory=list, max_length=8)
    days: int = Field(default=3, ge=1, le=14)
    budget: int | None = Field(default=None, gt=0, le=10_000_000)
    limit: int = Field(default=12, ge=1, le=60)
    personalize: bool = False


class Credentials(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
    password: str = Field(min_length=12, max_length=128)


class Profile(BaseModel):
    origin: str = Field(default="", max_length=100)
    budget: int = Field(default=12000, gt=0, le=10_000_000)
    interests: list[Short] = Field(default_factory=list, max_length=20)
    food: str = Field(default="", max_length=100)
    accommodation: str = Field(default="", max_length=100)
    transportation: str = Field(default="", max_length=100)
    pace: Literal["relaxed", "balanced", "packed"] = "balanced"


class City(BaseModel):
    name: Short
    country: str = Field(default="", max_length=120)
    country_code: str = Field(default="", pattern=r"^(?:[A-Z]{2})?$")
    admin: str = Field(default="", max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    catalog_id: str | None = Field(default=None, max_length=64)


class TripRequest(BaseModel):
    region: Literal["all", "india", "international"] = "all"
    destination_id: str | None = Field(default=None, max_length=64)
    destination_city: City | None = None
    origin_city: City | None = None
    query: str = Field(default="", max_length=1200)
    origin: str = Field(default="", max_length=100)
    days: int = Field(default=3, ge=1, le=14)
    budget: int = Field(default=12000, gt=0, le=10_000_000)
    start_date: date | None = None
    end_date: date | None = None
    stay_per_night: int | None = Field(default=None, ge=0, le=500_000)


    @model_validator(mode="after")
    def travel_dates(self):
        if self.end_date:
            if not self.start_date:
                raise ValueError("Choose a start date before adding an end date.")
            duration = (self.end_date - self.start_date).days + 1
            if not 1 <= duration <= 14:
                raise ValueError("Choose travel dates spanning 1–14 days.")
            self.days = duration
        return self


class Day(BaseModel):
    morning: Short
    afternoon: Short
    evening: Short


class TripEdit(BaseModel):
    revision: int = Field(ge=1)
    schedule: list[Day] | None = Field(default=None, min_length=1, max_length=14)
    budget: int | None = Field(default=None, gt=0, le=10_000_000)
    start_date: date | None = None
    end_date: date | None = None
    stay_per_night: int | None = Field(default=None, ge=0, le=500_000)

    @model_validator(mode="after")
    def has_updates(self):
        if self.model_fields_set == {"revision"}:
            raise ValueError("Provide at least one change")
        return self


class Feedback(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ChatRequest(BaseModel):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    itinerary_id: str | None = Field(default=None, max_length=36)
    request: TripRequest = Field(default_factory=TripRequest)


class TripCreate(TripRequest):
    schedule_origin: Literal["ai", "local"] | None = None
    schedule: list[Day] | None = Field(default=None, min_length=1, max_length=14)
