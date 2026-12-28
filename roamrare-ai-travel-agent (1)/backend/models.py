"""Typed, documented API contracts. Camel-case JSON preserves existing clients."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=250)]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r"^[a-z0-9-]+$")]
Style = Literal["budget", "balanced", "premium"]
Mode = Literal["curated", "ai-assisted"]


class Model(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    def wire(self) -> dict:
        return self.model_dump(mode="json", by_alias=True, exclude_none=True)


class Coordinates(Model):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Preferences(Model):
    party: Literal["Solo", "Couple", "Family", "Friends"] = "Couple"
    days: int = Field(default=4, ge=1, le=14)
    date_mode: Literal["dates", "month"] = "month"
    start_date: str = Field(default="", max_length=10)
    end_date: str = Field(default="", max_length=10)
    month: ShortText = ""
    interests: list[ShortText] = Field(default_factory=list, max_length=8)
    start_city: ShortText = ""
    destination: ShortText = ""
    recommend: bool = True
    coordinates: Coordinates | None = None
    transport: Literal["Bike", "Car", "Flight", "Bus", "Train", "Recommend for me"] = "Recommend for me"
    budget: int = Field(default=20000, ge=1000, le=1000000)
    style: Style = "balanced"
    travellers: int = Field(default=2, ge=1, le=20)

    @field_validator("month")
    @classmethod
    def known_month(cls, value: str) -> str:
        if value and value not in calendar.month_name:
            raise ValueError("Choose a calendar month or leave it flexible.")
        return value

    @model_validator(mode="after")
    def date_range(self) -> Preferences:
        if self.date_mode == "dates":
            try:
                start, end = date.fromisoformat(self.start_date), date.fromisoformat(self.end_date)
            except ValueError as exc:
                raise ValueError("Enter a valid starting date and return date.") from exc
            duration = (end - start).days + 1
            if not 1 <= duration <= 14:
                raise ValueError("Choose a date range of 1–14 days.")
            self.days = duration
        return self


class Stop(Coordinates):
    name: str
    activity: str


class Destination(Coordinates):
    id: Identifier
    name: str
    region: str
    tagline: str
    description: str
    image: str
    image_note: str
    tags: list[str]
    crowd: Literal["Very Peaceful", "Less Crowded", "Moderately Crowded"]
    crowd_note: str
    season: str
    months: list[int]
    activities: list[str]
    daily_budget: int
    daily_premium: int
    access: str
    source: str
    source_name: str
    food: str
    stay: str
    premium_stay: str
    caution: str
    stops: list[Stop] = Field(min_length=1)


class TransportEstimate(Model):
    mode: Literal["Bike", "Car", "Bus", "Train", "Flight"]
    total: int
    per_person: int
    vehicle_count: int | None = None
    fuel: int = 0
    tolls: int = 0
    one_way_hours: float | None = None
    summary: str = ""
    recommended: bool = False


class Budget(Model):
    accommodation: int
    food: int
    experiences: int
    local_transport: int
    arrival: int
    total: int
    road_distance: int | None = None
    fuel: int
    tolls: int
    arrival_included: bool
    per_person_daily: int = 0
    per_person_local: int = 0
    per_person_arrival: int = 0
    per_person_total: int = 0
    local_total: int = 0
    accommodation_per_person: int = 0
    food_per_person: int = 0
    experiences_per_person: int = 0
    local_transport_per_person: int = 0
    transport_mode: str = ""
    recommended_transport: str = ""
    vehicle_count: int | None = None
    one_way_hours: float | None = None
    practical_budget_per_person: int = 0
    practical_budget_total: int = 0
    buffer_amount: int = 0
    scaling_note: str = ""
    transport_options: list[TransportEstimate] = Field(default_factory=list)


class Activity(Coordinates):
    id: str
    time: Literal["Morning", "Afternoon", "Evening"]
    title: str
    description: str
    place: str
    distance: int
    travel_minutes: int
    time_slot: str = ""
    duration_minutes: int = 0
    kind: Literal["transport", "stay", "explore", "food", "leisure", "return"] | None = None
    cost_estimate: int = 0


class Day(Model):
    day: int
    title: str
    activities: list[Activity]
    estimate: int


class Itinerary(Model):
    days: list[Day]
    budget: Budget
    note: str
    mode: Mode = "curated"
    best_season: str = ""
    season_fit: Literal["ideal", "off-peak", "flexible"] = "flexible"
    season_note: str = ""
    residency_name: str = ""
    residency_nightly_total: int = 0
    residency_nightly_per_person: int = 0
    transport_summary: str = ""
    practical_budget_note: str = ""


class Trip(Model):
    id: UUID
    destination_id: Identifier
    title: str
    preferences: Preferences
    itinerary: Itinerary
    created_at: str


class PlaceRequest(Model):
    destination_id: Identifier


class CreateTrip(PlaceRequest):
    preferences: Preferences = Field(default_factory=Preferences)


class TripId(Model):
    id: UUID


class StyleUpdate(TripId):
    action: Literal["style"]
    style: Style


class ActivityUpdate(TripId):
    action: Literal["edit"]
    activity_id: Identifier
    description: str = Field(min_length=1, max_length=2000)


class HistoryEntry(Model):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=12000)


class ChatRequest(Model):
    message: str = Field(min_length=1, max_length=2000)
    preferences: Preferences = Field(default_factory=Preferences)
    destination_id: Identifier | None = None
    history: list[HistoryEntry] = Field(default_factory=list, max_length=6)


class ChatReply(Model):
    message: str
    mode: Literal["ai", "curated"]
    destination_ids: list[str]


class Match(Model):
    destination: Destination
    estimate: int
    arrival_included: bool
    budget_detail: Budget | None = None
    season_fit: Literal["ideal", "off-peak", "flexible"] = "flexible"
    season_note: str = ""


class Recommendations(Model):
    recommendations: list[Match]
    preferences: Preferences
    mode: Mode
    note: str


class TripResponse(Model):
    trip: Trip


class TripList(Model):
    trips: list[Trip]


class SavedList(Model):
    ids: list[str]


class SavedState(Model):
    saved: bool


class Deleted(Model):
    deleted: bool


class Capabilities(Model):
    ai_available: bool
    provider: Literal["openrouter"] = "openrouter"
    orchestrator: Literal["langgraph"] = "langgraph"
    providers_connected: list[str] = Field(default_factory=list)


class Health(Model):
    ok: bool
    backend: Literal["fastapi"] = "fastapi"
    database: Literal["connected", "unavailable"]
