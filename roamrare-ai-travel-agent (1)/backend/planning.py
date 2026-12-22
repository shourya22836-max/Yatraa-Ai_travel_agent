"""Deterministic travel planning. No live fares, availability, or footfall claims."""

from __future__ import annotations

import calendar
import json
import math
from datetime import date
from pathlib import Path

from .models import (
    Activity,
    Budget,
    Coordinates,
    Day,
    Destination,
    Itinerary,
    Preferences,
)

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = [
    Destination.model_validate(row) for row in json.loads((ROOT / "data" / "destinations.json").read_text())
]
BY_ID = {d.id: d for d in DESTINATIONS}
CITIES = {
    name: Coordinates(lat=lat, lng=lng)
    for name, lat, lng in [
        ("delhi", 28.61, 77.21),
        ("mumbai", 19.076, 72.878),
        ("bengaluru", 12.972, 77.595),
        ("bangalore", 12.972, 77.595),
        ("chennai", 13.083, 80.271),
        ("kolkata", 22.573, 88.364),
        ("hyderabad", 17.385, 78.487),
        ("chandigarh", 30.733, 76.779),
        ("pune", 18.52, 73.857),
        ("kochi", 9.931, 76.267),
        ("jaipur", 26.912, 75.787),
        ("manali", 32.243, 77.189),
        ("srinagar", 34.084, 74.797),
    ]
}


def nearest(value: float) -> int:
    """Match JavaScript Math.round for nonnegative monetary amounts and distances."""
    return math.floor(value + 0.5)


def distance_km(a: Coordinates, b: Coordinates) -> int:
    lat = math.radians(b.lat - a.lat)
    lng = math.radians(b.lng - a.lng)
    h = (
        math.sin(lat / 2) ** 2
        + math.cos(math.radians(a.lat)) * math.cos(math.radians(b.lat)) * math.sin(lng / 2) ** 2
    )
    return nearest(6371 * 2 * math.asin(math.sqrt(min(1, max(0, h)))))


def budget_for(d: Destination, p: Preferences) -> Budget:
    daily = (
        d.daily_premium
        if p.style == "premium"
        else nearest(d.daily_budget * 1.55)
        if p.style == "balanced"
        else d.daily_budget
    )
    local = daily * p.days * p.travellers
    accommodation, food, experiences = (nearest(local * ratio) for ratio in (0.43, 0.24, 0.13))
    start = p.coordinates or CITIES.get(p.start_city.split(",")[0].strip().lower())
    road_distance = nearest(distance_km(start, d) * 1.35) if start else None
    arrival = fuel = tolls = 0
    if road_distance is not None:
        km = road_distance * 2
        if p.transport in ("Bike", "Car"):
            bike = p.transport == "Bike"
            vehicles = math.ceil(p.travellers / (2 if bike else 4))
            fuel = nearest(km / (40 if bike else 15) * 105 * vehicles)
            tolls = 0 if bike else nearest(km * 1.2 * vehicles)
            arrival = fuel + tolls
        elif p.transport == "Flight":
            arrival = nearest((3500 + distance_km(start, d) * 3) * 2 * p.travellers)
        else:
            arrival = nearest(
                max(350, road_distance * (1.8 if p.transport == "Bus" else 1.1)) * 2 * p.travellers
            )
    return Budget(
        accommodation=accommodation,
        food=food,
        experiences=experiences,
        local_transport=local - accommodation - food - experiences,
        arrival=arrival,
        total=local + arrival,
        road_distance=road_distance,
        fuel=fuel,
        tolls=tolls,
        arrival_included=road_distance is not None,
    )


def rank(p: Preferences) -> list[Destination]:
    month = (
        date.fromisoformat(p.start_date).month
        if p.date_mode == "dates"
        else list(calendar.month_name).index(p.month)
    )

    def score(d: Destination) -> float:
        value = (
            30 if p.destination and p.destination.casefold() in f"{d.name} {d.region} india".casefold() else 0
        )
        value += 5 * len(set(p.interests).intersection(d.tags))
        value += 4 if month in d.months else 0
        value += 2 if d.crowd == "Very Peaceful" else 0
        total = budget_for(d, p).total
        value += 5 if total <= p.budget else -min(8, (total - p.budget) / p.budget * 4)
        if p.coordinates:
            value += max(0, 12 - distance_km(p.coordinates, d) / 80)
        if p.days < 3 and d.id in ("gurez", "ziro", "majuli"):
            value -= 6
        return value

    return sorted(DESTINATIONS, key=score, reverse=True)


def itinerary_for(d: Destination, p: Preferences) -> Itinerary:
    costs = budget_for(d, p)
    premium = p.style == "premium"
    titles = [
        "Arrive & find your rhythm",
        "Take the scenic route",
        "A little deeper, a little slower",
        "The local side of life",
        "Make room for the unexpected",
        "Your kind of slow day",
        "One more beautiful morning",
    ]
    days = []
    for i in range(p.days):
        stop, previous = d.stops[i % len(d.stops)], d.stops[max(0, i - 1) % len(d.stops)]
        distance = nearest(distance_km(previous, stop) * 1.35) if i else 0
        place = {"place": stop.name, "lat": stop.lat, "lng": stop.lng}
        morning = (
            f"Arrive and check into {(d.premium_stay if premium else d.stay).lower()}. Leave time to rest; adjust this day to your actual arrival time."
            if i == 0
            else ("Arrange a private local guide. " if premium else "Start early for a quieter experience. ")
            + stop.activity
        )
        afternoon = (
            d.food
            + " "
            + (
                stop.activity
                if i == 0
                else "Keep the afternoon flexible for a host-recommended walk or time at your stay. Confirm any activity and guide fees directly."
            )
        )
        evening = (
            "Ask your lodge to arrange a private seasonal dinner with regional food. Take in the setting and confirm tomorrow's transfers; arrangements are suggestions, not booked services."
            if premium
            else "Return before dark, share a simple local dinner, and ask your host about village life. Keep noise low and leave no trace."
        )
        activities = [
            Activity(
                id=f"{i}-morning",
                time="Morning",
                title=f"Hello, {d.name}"
                if not i
                else f"Revisit {stop.name} at your own pace"
                if i >= len(d.stops)
                else f"Discover {stop.name}",
                description=morning,
                distance=distance,
                travel_minutes=nearest(distance / 25 * 60),
                **place,
            ),
            Activity(
                id=f"{i}-afternoon",
                time="Afternoon",
                title="A first taste of local life" if not i else "Local flavours & an unhurried afternoon",
                description=afternoon,
                distance=0,
                travel_minutes=0,
                **place,
            ),
            Activity(
                id=f"{i}-evening",
                time="Evening",
                title="One last slow evening"
                if i == p.days - 1
                else "A thoughtfully arranged evening"
                if premium
                else "Golden hour, your way",
                description=evening,
                distance=0,
                travel_minutes=0,
                **place,
            ),
        ]
        days.append(
            Day(
                day=i + 1,
                title=titles[i % len(titles)],
                activities=activities,
                estimate=nearest((costs.total - costs.arrival) / p.days),
            )
        )
    return Itinerary(
        days=days,
        budget=costs,
        mode="curated",
        note="Curated planning guide, not a reservation. All costs are heuristic estimates, not provider quotes. Route lines and drive times are approximate and not navigation instructions. Verify weather, opening hours, permits, access, and all prices locally. Longer stays include flexible return visits; customize them to your pace.",
    )


def rupees(value: int) -> str:
    digits = str(value)
    tail, prefix = digits[-3:], digits[:-3]
    while prefix:
        tail = prefix[-2:] + "," + tail
        prefix = prefix[:-2]
    return "₹" + tail
