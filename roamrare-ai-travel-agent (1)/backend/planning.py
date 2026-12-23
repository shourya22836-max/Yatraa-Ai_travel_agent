"""Deterministic travel planning tailored to every user trip parameter.
No live fares, availability, or footfall claims.
"""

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
    Stop,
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

INTEREST_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Mountains": ("peak", "pass", "ridge", "view", "summit", "valley", "mountain", "meadow", "trek"),
    "Beaches": ("beach", "shore", "coast", "sunset", "cove", "kayak", "sea", "wave"),
    "Forests": ("forest", "sanctuary", "pine", "deodar", "estate", "coffee", "bird", "trail", "wood"),
    "Lakes & waterfalls": ("lake", "river", "waterfall", "falls", "stream", "pool", "ghat", "water", "island"),
    "Historical places": ("fort", "palace", "temple", "monastery", "satra", "chhatri", "heritage", "museum", "cenotaph"),
    "Villages": ("village", "hamlet", "market", "craft", "homestay", "local", "tribe", "community", "farm"),
    "Adventure": ("trek", "hike", "raft", "ride", "climb", "kayak", "angling", "walk", "pass", "camp"),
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


def start_point(p: Preferences) -> Coordinates | None:
    if p.coordinates:
        return p.coordinates
    city_key = p.start_city.split(",")[0].strip().lower()
    return CITIES.get(city_key) if city_key else None


def effective_month(p: Preferences) -> int:
    if p.date_mode == "dates" and p.start_date:
        return date.fromisoformat(p.start_date).month
    if p.month and p.month in calendar.month_name:
        return list(calendar.month_name).index(p.month)
    return 0


def travel_window_label(p: Preferences) -> str:
    if p.date_mode == "dates" and p.start_date and p.end_date:
        return f"{p.start_date} to {p.end_date}"
    if p.month:
        return p.month
    return "flexible dates"


def destination_in_catalog(name: str) -> bool:
    if not name.strip():
        return True
    needle = name.casefold()
    return any(needle in f"{d.name} {d.region} India".casefold() for d in DESTINATIONS)


def recommended_transport(road_distance: int | None) -> str:
    if road_distance is None:
        return "Train or flight to the nearest hub"
    if road_distance <= 280:
        return "Car or bike"
    if road_distance <= 700:
        return "Overnight train, Volvo bus, or road trip"
    return "Flight to the nearest airport plus local transfer"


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
    start = start_point(p)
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
    month = effective_month(p)
    origin = start_point(p)
    interest_set = {i for i in p.interests if i != "Surprise me"}

    def score(d: Destination) -> float:
        value = (
            30 if p.destination and p.destination.casefold() in f"{d.name} {d.region} india".casefold() else 0
        )
        if interest_set:
            value += 5 * len(interest_set.intersection(d.tags))
        elif "Surprise me" in p.interests:
            value += 3 if d.crowd == "Very Peaceful" else 1
        if month:
            value += 4 if month in d.months else -1.5
        value += 2 if d.crowd == "Very Peaceful" else 0
        total = budget_for(d, p).total
        value += 5 if total <= p.budget else -min(8, (total - p.budget) / p.budget * 4)
        if origin:
            km = distance_km(origin, d)
            value += max(0, 12 - km / 80)
            if p.transport in ("Bike", "Car") and km <= 450:
                value += 2.5
            elif p.transport == "Flight" and km >= 600:
                value += 1.5
        if p.party == "Family" and d.id in ("orchha", "chikmagalur", "agonda", "tirthan"):
            value += 2
        elif p.party == "Friends" and "Adventure" in d.tags:
            value += 1.5
        elif p.party == "Couple" and d.crowd in ("Very Peaceful", "Less Crowded"):
            value += 1.5
        elif p.party == "Solo" and d.crowd in ("Very Peaceful", "Less Crowded"):
            value += 1.5
        if p.days < 3 and d.id in ("gurez", "ziro", "majuli"):
            value -= 6
        return value

    return sorted(DESTINATIONS, key=score, reverse=True)


def prioritize_stops(d: Destination, p: Preferences) -> list[Stop]:
    active_interests = [i for i in p.interests if i != "Surprise me"]
    if not active_interests:
        return list(d.stops)

    def stop_score(idx_stop: tuple[int, Stop]) -> tuple[int, int]:
        idx, stop = idx_stop
        text = f"{stop.name} {stop.activity}".casefold()
        hits = sum(
            1
            for interest in active_interests
            if any(kw in text for kw in INTEREST_KEYWORDS.get(interest, (interest.casefold(),)))
        )
        return (-hits, idx)

    return [stop for _, stop in sorted(enumerate(d.stops), key=stop_score)]


def _party_notes(p: Preferences) -> tuple[str, str, str]:
    people = f"{p.travellers} traveller{'s' if p.travellers != 1 else ''}"
    if p.party == "Solo":
        return (
            "Solo pace: start early and keep daytime checks simple with your host.",
            "Keep the afternoon flexible for journaling, photography, or a slow café pause.",
            "Return before dark and check tomorrow's local transport with your stay.",
        )
    if p.party == "Couple":
        return (
            "Set an unhurried pace for two with quiet viewpoints before midday.",
            "Leave room for a lingering lunch and an unscheduled scenic walk together.",
            "Wind down somewhere calm for sunset and a quiet dinner.",
        )
    if p.party == "Family":
        return (
            f"Keep mornings gentle for your family group of {people} with regular rest breaks.",
            "Choose shaded, accessible spots and unhurried meal stops after lunch.",
            "Wrap up early so everyone has time to rest before tomorrow.",
        )
    return (
        f"Coordinate early starts for your friends group of {people} so you beat midday traffic.",
        "Build in a shared picnic or viewpoint stop and decide on any group add-ons on the spot.",
        "Swap favourite highlights from the day over a relaxed group dinner.",
    )


def _arrival_text(d: Destination, p: Preferences, costs: Budget) -> str:
    origin_label = p.start_city.strip()
    if p.transport == "Bike":
        vehicles = math.ceil(p.travellers / 2)
        dist = f" (~{costs.road_distance} km one-way est.)" if costs.road_distance is not None else ""
        return (
            f"Ride in{' from ' + origin_label if origin_label else ''}{dist} assuming {vehicles} bike(s) "
            f"(fuel est. {rupees(costs.fuel)} round trip). Pack rain gear, check road conditions, and rest after arrival."
        )
    if p.transport == "Car":
        vehicles = math.ceil(p.travellers / 4)
        dist = f" (~{costs.road_distance} km one-way est.)" if costs.road_distance is not None else ""
        return (
            f"Drive in{' from ' + origin_label if origin_label else ''}{dist} assuming {vehicles} car(s) "
            f"(fuel {rupees(costs.fuel)} + tolls {rupees(costs.tolls)} round trip est.). Pause for scenic breaks and check hill/weather advisories."
        )
    if p.transport == "Flight":
        return (
            f"Fly{' from ' + origin_label if origin_label else ''} to the nearest gateway airport and continue by local transfer. "
            f"{d.access}"
        )
    if p.transport in ("Bus", "Train"):
        mode = p.transport.lower()
        return (
            f"Take a {mode}{' from ' + origin_label if origin_label else ''} and arrange a local onward transfer. "
            f"{d.access}"
        )
    rec = recommended_transport(costs.road_distance)
    return (
        f"Suggested way in{' from ' + origin_label if origin_label else ''}: {rec}. "
        f"{d.access}"
    )


def itinerary_for(d: Destination, p: Preferences) -> Itinerary:
    costs = budget_for(d, p)
    ordered_stops = prioritize_stops(d, p)
    party_morning, party_afternoon, party_evening = _party_notes(p)
    month = effective_month(p)
    window = travel_window_label(p)
    people = f"{p.travellers} traveller{'s' if p.travellers != 1 else ''}"
    interest_text = (
        ", ".join(p.interests)
        if p.interests and p.interests != ["Surprise me"]
        else ("quiet offbeat discovery" if "Surprise me" in p.interests else d.tags[0].lower())
    )

    stay_label = (
        d.premium_stay if p.style == "premium" else (f"comfortable private-room guesthouse ({d.stay})" if p.style == "balanced" else d.stay)
    )
    style_morning_prefix = (
        "Arrange a private local guide. "
        if p.style == "premium"
        else ("Book a trusted local guide or go self-guided with a relaxed start. " if p.style == "balanced" else "Start early with shared local transit or on foot for a quieter, lower-cost visit. ")
    )
    style_evening = (
        "Ask your lodge to arrange a private seasonal dinner with regional food. Confirm tomorrow's private transfers; arrangements are suggestions, not booked services."
        if p.style == "premium"
        else (
            "Enjoy a relaxed regional dinner at a recommended local kitchen and plan an easy start for tomorrow."
            if p.style == "balanced"
            else "Return before dark, share a simple home-style local dinner, and ask your host about neighbourhood life."
        )
    )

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
        stop, previous = ordered_stops[i % len(ordered_stops)], ordered_stops[max(0, i - 1) % len(ordered_stops)]
        distance = nearest(distance_km(previous, stop) * 1.35) if i else 0
        place = {"place": stop.name, "lat": stop.lat, "lng": stop.lng}
        morning = (
            f"{_arrival_text(d, p, costs)} Check into {stay_label.lower()}. {party_morning}"
            if i == 0
            else f"{style_morning_prefix}{stop.activity} {party_morning}"
        )
        afternoon = (
            f"{d.food} "
            + (
                f"Ease into {stop.name}: {stop.activity}"
                if i == 0
                else f"Tailored for {interest_text}: {party_afternoon} Confirm any activity or guide fees directly."
            )
        )
        evening = f"{style_evening} {party_evening}"
        activities = [
            Activity(
                id=f"{i}-morning",
                time="Morning",
                title=f"Hello, {d.name}"
                if not i
                else f"Revisit {stop.name} at your own pace"
                if i >= len(ordered_stops)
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
                if p.style == "premium"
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

    notes = [
        f"Planned for {p.party.lower()} ({people}), {p.days} day{'s' if p.days != 1 else ''}, {p.style} style, {window}, focus: {interest_text}.",
    ]
    if month:
        if month in d.months:
            notes.append(f"Timing looks well suited for {d.name} (best season: {d.season}).")
        else:
            notes.append(f"Selected timing falls outside the peak window ({d.season}); verify weather and road access closely.")
    if costs.arrival_included:
        notes.append(f"Includes rough return travel for {p.transport}{' from ' + p.start_city if p.start_city else ''}.")
    else:
        notes.append("Arrival/return travel is excluded because the starting city was not mapped.")
    if costs.total <= p.budget:
        notes.append(f"Estimated total ({rupees(costs.total)}) sits within your {rupees(p.budget)} target budget.")
    else:
        notes.append(
            f"Estimated total ({rupees(costs.total)}) is {rupees(costs.total - p.budget)} above your {rupees(p.budget)} target; consider Budget mode, fewer days, or closer transport."
        )
    if p.destination and not destination_in_catalog(p.destination):
        notes.append(f"Shown as an India catalog alternative to “{p.destination}”.")
    notes.append(
        "Curated planning guide, not a reservation. All costs are heuristic estimates, not provider quotes. Verify weather, opening hours, permits, access, and all prices locally."
    )
    return Itinerary(
        days=days,
        budget=costs,
        mode="curated",
        note=" ".join(notes),
    )


def rupees(value: int) -> str:
    digits = str(value)
    tail, prefix = digits[-3:], digits[:-3]
    while prefix:
        tail = prefix[-2:] + "," + tail
        prefix = prefix[:-2]
    return "₹" + tail
