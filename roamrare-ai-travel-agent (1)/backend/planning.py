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
    TransportEstimate,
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


TRANSPORT_MODES: tuple[str, ...] = ("Bike", "Car", "Bus", "Train", "Flight")


def recommended_transport(road_distance: int | None) -> str:
    if road_distance is None:
        return "Train or flight to the nearest hub"
    if road_distance <= 280:
        return "Car or bike"
    if road_distance <= 700:
        return "Overnight train, Volvo bus, or road trip"
    return "Flight to the nearest airport plus local transfer"


def resolve_transport_mode(transport: str, road_distance: int | None) -> str:
    if transport != "Recommend for me":
        return transport
    if road_distance is None:
        return "Train"
    if road_distance <= 280:
        return "Car"
    if road_distance <= 700:
        return "Train"
    return "Flight"


def format_duration(minutes: int) -> str:
    if minutes <= 0:
        return ""
    hrs, mins = divmod(minutes, 60)
    if hrs and mins:
        return f"{hrs} hr{'s' if hrs != 1 else ''} {mins} min"
    if hrs:
        return f"{hrs} hr{'s' if hrs != 1 else ''}"
    return f"{mins} min"


def format_hours(hours: float | None) -> str:
    if hours is None:
        return ""
    return format_duration(nearest(hours * 60))


def _transport_leg_metrics(
    mode: str,
    travellers: int,
    road_distance: int | None,
    straight_km: int | None,
) -> tuple[int, int, int, int | None, float | None, str]:
    """Return (arrival_total, fuel, tolls, vehicles, one_way_hours, summary)."""
    if road_distance is None or straight_km is None:
        return 0, 0, 0, None, None, "Add a mapped starting city to estimate round-trip cost."
    km = road_distance * 2
    if mode in ("Bike", "Car"):
        bike = mode == "Bike"
        capacity = 2 if bike else 4
        vehicles = math.ceil(travellers / capacity)
        mileage = 40 if bike else 15
        fuel = nearest(km / mileage * 105 * vehicles)
        tolls = 0 if bike else nearest(km * 1.2 * vehicles)
        total = fuel + tolls
        hours = round(max(1.5, road_distance / (40 if bike else 48)), 1)
        label = "bike" if bike else "car"
        plural = "s" if vehicles != 1 else ""
        detail = (
            f"Fuel {rupees(fuel)} ({vehicles} {label}{plural}, {km} km round trip)"
            if bike
            else f"Fuel {rupees(fuel)} + Tolls {rupees(tolls)} ({vehicles} {label}{plural}, {km} km round trip)"
        )
        return total, fuel, tolls, vehicles, hours, detail
    if mode == "Flight":
        per_person = nearest((3500 + straight_km * 3) * 2)
        total = per_person * travellers
        hours = round(1.5 + max(0.75, straight_km / 700) + 1.0, 1)
        return (
            total,
            0,
            0,
            None,
            hours,
            f"{travellers} × {rupees(per_person)} round-trip flight + gateway transfer est.",
        )
    rate = 1.8 if mode == "Bus" else 1.1
    per_person = nearest(max(350, road_distance * rate) * 2)
    total = per_person * travellers
    speed = 42 if mode == "Bus" else 55
    hours = round(max(2.0, road_distance / speed), 1)
    return total, 0, 0, None, hours, f"{travellers} × {rupees(per_person)} round-trip {mode.lower()} est."


def season_summary(d: Destination, p: Preferences) -> tuple[str, str]:
    month = effective_month(p)
    if not month:
        return "flexible", f"Best season for {d.name}: {d.season}."
    month_label = calendar.month_name[month]
    if month in d.months:
        return (
            "ideal",
            f"{month_label} is an ideal time to visit {d.name} (best season: {d.season}).",
        )
    return (
        "off-peak",
        f"{month_label} falls outside the peak window for {d.name} (best season: {d.season}). Check weather, road access, and closures closely.",
    )


def _scaling_explanation(
    p: Preferences,
    per_person_local: int,
    local_total: int,
    arrival: int,
    per_person_arrival: int,
    total: int,
    effective_mode: str,
    vehicle_count: int | None,
    arrival_included: bool,
) -> str:
    days_label = f"{p.days} day{'s' if p.days != 1 else ''}"
    party_label = f"{p.party}" if p.travellers > 1 else "Solo"
    if not arrival_included:
        if p.travellers == 1:
            return (
                f"For 1 person ({days_label}): ~{rupees(per_person_local)} for stay, food, local travel & experiences "
                "(arrival transport excluded until a mapped starting city is added)."
            )
        return (
            f"For 1 person ({days_label}): ~{rupees(per_person_local)} local. "
            f"For {p.travellers} people ({party_label}): {p.travellers} × {rupees(per_person_local)} = "
            f"~{rupees(local_total)} total (arrival transport not yet included)."
        )
    if effective_mode in ("Car", "Bike") and vehicle_count is not None:
        unit = "bike" if effective_mode == "Bike" else "car"
        one_vehicle_cost = nearest(arrival / max(1, vehicle_count))
        solo_total = per_person_local + one_vehicle_cost
        if p.travellers == 1:
            return (
                f"For 1 person ({days_label}): ~{rupees(per_person_local)} local + "
                f"~{rupees(one_vehicle_cost)} {effective_mode.lower()} round trip (1 {unit}) = ~{rupees(solo_total)}."
            )
        if vehicle_count == 1:
            return (
                f"For 1 person ({days_label}): ~{rupees(per_person_local)} local + ~{rupees(one_vehicle_cost)} "
                f"(1 {unit} round trip) = ~{rupees(solo_total)}. "
                f"For {p.travellers} people ({party_label}): {p.travellers} × {rupees(per_person_local)} = "
                f"~{rupees(local_total)} local + ~{rupees(arrival)} shared {unit} = ~{rupees(total)} "
                f"(saving ~{rupees(one_vehicle_cost * (p.travellers - 1))} by sharing 1 {unit})."
            )
        plural = "s" if vehicle_count != 1 else ""
        return (
            f"For 1 person ({days_label}): ~{rupees(per_person_local)} local + ~{rupees(per_person_arrival)} "
            f"transport share = ~{rupees(per_person_local + per_person_arrival)}. "
            f"For {p.travellers} people ({party_label}): {p.travellers} × {rupees(per_person_local)} = "
            f"~{rupees(local_total)} local + ~{rupees(arrival)} ({vehicle_count} {unit}{plural}) = ~{rupees(total)}."
        )
    solo_total = per_person_local + per_person_arrival
    if p.travellers == 1:
        return (
            f"For 1 person ({days_label}): ~{rupees(per_person_local)} local + "
            f"~{rupees(per_person_arrival)} round-trip {effective_mode.lower()} = ~{rupees(total)}."
        )
    return (
        f"For 1 person ({days_label}): ~{rupees(per_person_local)} local + ~{rupees(per_person_arrival)} "
        f"{effective_mode.lower()} = ~{rupees(solo_total)}. "
        f"For {p.travellers} people ({party_label}): {p.travellers} × {rupees(solo_total)} = ~{rupees(total)}."
    )


def _practical_budget_guidance(
    p: Preferences,
    total: int,
    practical_total: int,
    practical_per_person: int,
    buffer_amount: int,
) -> str:
    if p.budget >= practical_total:
        return (
            f"Your {rupees(p.budget)} budget is practical and comfortable — it covers the "
            f"~{rupees(total)} estimate plus a ~{rupees(buffer_amount)} buffer for extras."
        )
    if p.budget >= total:
        return (
            f"Your {rupees(p.budget)} budget covers the base estimate (~{rupees(total)}), "
            f"but keeping ~{rupees(practical_total)} (~{rupees(practical_per_person)}/person) adds a safer "
            f"~{rupees(buffer_amount)} contingency buffer."
        )
    return (
        f"A practical budget for this trip is ~{rupees(practical_total)} "
        f"(~{rupees(practical_per_person)}/person, including a ~{rupees(buffer_amount)} buffer), "
        f"which is ~{rupees(practical_total - p.budget)} above your {rupees(p.budget)} target. "
        "Try Budget mode, cheaper transport, or fewer days."
    )


def budget_for(d: Destination, p: Preferences) -> Budget:
    daily = (
        d.daily_premium
        if p.style == "premium"
        else nearest(d.daily_budget * 1.55)
        if p.style == "balanced"
        else d.daily_budget
    )
    per_person_local = daily * p.days
    local = per_person_local * p.travellers
    accommodation, food, experiences = (nearest(local * ratio) for ratio in (0.43, 0.24, 0.13))
    local_transport = local - accommodation - food - experiences
    start = start_point(p)
    straight_km = distance_km(start, d) if start else None
    road_distance = nearest(straight_km * 1.35) if straight_km is not None else None
    effective_mode = resolve_transport_mode(p.transport, road_distance)
    rec_label = recommended_transport(road_distance)
    arrival, fuel, tolls, vehicle_count, one_way_hours, _ = _transport_leg_metrics(
        effective_mode, p.travellers, road_distance, straight_km
    )
    arrival_included = road_distance is not None
    total = local + arrival
    per_person_arrival = nearest(arrival / p.travellers) if arrival_included else 0
    per_person_total = per_person_local + per_person_arrival
    practical_budget_total = math.ceil(total * 1.12 / 500) * 500
    buffer_amount = practical_budget_total - total
    practical_budget_per_person = nearest(practical_budget_total / p.travellers)

    transport_options: list[TransportEstimate] = []
    if arrival_included:
        rec_mode = resolve_transport_mode("Recommend for me", road_distance)
        for mode in TRANSPORT_MODES:
            opt_total, opt_fuel, opt_tolls, opt_vehicles, opt_hours, opt_summary = _transport_leg_metrics(
                mode, p.travellers, road_distance, straight_km
            )
            transport_options.append(
                TransportEstimate(
                    mode=mode,  # type: ignore[arg-type]
                    total=opt_total,
                    per_person=nearest(opt_total / p.travellers),
                    vehicle_count=opt_vehicles,
                    fuel=opt_fuel,
                    tolls=opt_tolls,
                    one_way_hours=opt_hours,
                    summary=opt_summary,
                    recommended=(mode == rec_mode),
                )
            )

    scaling_note = _scaling_explanation(
        p,
        per_person_local,
        local,
        arrival,
        per_person_arrival,
        total,
        effective_mode,
        vehicle_count,
        arrival_included,
    )
    return Budget(
        accommodation=accommodation,
        food=food,
        experiences=experiences,
        local_transport=local_transport,
        arrival=arrival,
        total=total,
        road_distance=road_distance,
        fuel=fuel,
        tolls=tolls,
        arrival_included=arrival_included,
        per_person_daily=daily,
        per_person_local=per_person_local,
        per_person_arrival=per_person_arrival,
        per_person_total=per_person_total,
        local_total=local,
        accommodation_per_person=nearest(accommodation / p.travellers),
        food_per_person=nearest(food / p.travellers),
        experiences_per_person=nearest(experiences / p.travellers),
        local_transport_per_person=nearest(local_transport / p.travellers),
        transport_mode=effective_mode,
        recommended_transport=rec_label,
        vehicle_count=vehicle_count,
        one_way_hours=one_way_hours,
        practical_budget_per_person=practical_budget_per_person,
        practical_budget_total=practical_budget_total,
        buffer_amount=buffer_amount,
        scaling_note=scaling_note,
        transport_options=transport_options,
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
    from_phrase = f" from {origin_label}" if origin_label else ""
    mode = costs.transport_mode or resolve_transport_mode(p.transport, costs.road_distance)
    hours_text = f" (~{format_hours(costs.one_way_hours)} one-way)" if costs.one_way_hours else ""
    dist = f" (~{costs.road_distance} km one-way est.)" if costs.road_distance is not None else ""
    chosen_note = (
        f" (recommended best fit for this distance)"
        if p.transport == "Recommend for me"
        else ""
    )
    if mode == "Bike":
        vehicles = costs.vehicle_count or math.ceil(p.travellers / 2)
        return (
            f"Ride{from_phrase} to {d.name}{dist}{hours_text} by bike{chosen_note} assuming {vehicles} bike(s). "
            f"Estimated round-trip fuel: {rupees(costs.fuel)} total (~{rupees(costs.per_person_arrival)}/person). "
            "Start early, pack rain gear, check road conditions, and take short breaks."
        )
    if mode == "Car":
        vehicles = costs.vehicle_count or math.ceil(p.travellers / 4)
        return (
            f"Drive{from_phrase} to {d.name}{dist}{hours_text} by car{chosen_note} assuming {vehicles} car(s). "
            f"Estimated round-trip fuel {rupees(costs.fuel)} + tolls {rupees(costs.tolls)} = {rupees(costs.arrival)} "
            f"(~{rupees(costs.per_person_arrival)}/person). Pause for scenic breaks and check hill/weather advisories."
        )
    if mode == "Flight":
        cost_part = (
            f" Estimated round-trip flight & transfer: {rupees(costs.arrival)} total (~{rupees(costs.per_person_arrival)}/person)."
            if costs.arrival_included
            else ""
        )
        return (
            f"Fly{from_phrase} to the nearest gateway airport for {d.name}{dist}{hours_text}{chosen_note} "
            f"and continue by local transfer.{cost_part} {d.access}"
        )
    cost_part = (
        f" Estimated round-trip {mode.lower()} fare: {rupees(costs.arrival)} total (~{rupees(costs.per_person_arrival)}/person)."
        if costs.arrival_included
        else ""
    )
    return (
        f"Take a {mode.lower()}{from_phrase} toward {d.name}{dist}{hours_text}{chosen_note} "
        f"and arrange a local onward transfer.{cost_part} {d.access}"
    )


def _return_text(d: Destination, p: Preferences, costs: Budget) -> str:
    origin_label = p.start_city.strip()
    to_phrase = f" to {origin_label}" if origin_label else " home"
    mode = costs.transport_mode or resolve_transport_mode(p.transport, costs.road_distance)
    hours_text = f" (~{format_hours(costs.one_way_hours)} one-way)" if costs.one_way_hours else ""
    dist = f" (~{costs.road_distance} km)" if costs.road_distance is not None else ""
    half_cost = nearest(costs.arrival / 2) if costs.arrival_included else 0
    cost_line = (
        f" Return leg is already included in your {rupees(costs.arrival)} round-trip transport estimate (~{rupees(half_cost)} this leg)."
        if costs.arrival_included
        else " Check local return fares once your starting city is set."
    )
    stay_checkout = "Pack up and check out of your residency. " if p.days > 1 else "Collect your bags and wrap up your day visit. "
    return (
        f"{stay_checkout}Head back{to_phrase} by {mode.lower()}{dist}{hours_text}.{cost_line} "
        "Leave a comfortable buffer before departure for mountain roads, traffic, or weather delays."
    )


def _format_transit_slot(label: str, hours: float | None, default_slot: str) -> str:
    if hours is None or hours <= 0:
        return default_slot
    if hours <= 4.5:
        return f"{label} (~{format_hours(hours)})"
    return f"{label} · ~{format_hours(hours)} transit"


def _lower_lead(text: str) -> str:
    if not text:
        return text
    return text[0].lower() + text[1:]


def itinerary_for(d: Destination, p: Preferences) -> Itinerary:
    costs = budget_for(d, p)
    ordered_stops = prioritize_stops(d, p)
    party_morning, party_afternoon, party_evening = _party_notes(p)
    season_fit, season_note = season_summary(d, p)
    window = travel_window_label(p)
    people = f"{p.travellers} traveller{'s' if p.travellers != 1 else ''}"
    interest_text = (
        ", ".join(p.interests)
        if p.interests and p.interests != ["Surprise me"]
        else ("quiet offbeat discovery" if "Surprise me" in p.interests else d.tags[0].lower())
    )
    nights = max(0, p.days - 1)
    residency_nightly_total = nearest(costs.accommodation / nights) if nights > 0 else costs.accommodation
    residency_nightly_per_person = nearest(residency_nightly_total / p.travellers)

    stay_label = (
        d.premium_stay
        if p.style == "premium"
        else (
            f"Comfortable private-room guesthouse ({_lower_lead(d.stay)})"
            if p.style == "balanced"
            else d.stay
        )
    )
    stay_prose = _lower_lead(stay_label)
    style_morning_prefix = (
        "Arrange a private local guide. "
        if p.style == "premium"
        else (
            "Book a trusted local guide or go self-guided with a relaxed start. "
            if p.style == "balanced"
            else "Start early with shared local transit or on foot for a quieter, lower-cost visit. "
        )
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
    meal_slot_cost = nearest(costs.food / (p.days * 2))
    exp_slot_cost = nearest(costs.experiences / max(1, p.days * 2))
    outbound_cost = nearest(costs.arrival / 2) if costs.arrival_included else 0
    mode_label = costs.transport_mode or resolve_transport_mode(p.transport, costs.road_distance)
    outbound_minutes = nearest((costs.one_way_hours or 3.0) * 60)
    transport_summary = (
        f"{mode_label}{' (recommended)' if p.transport == 'Recommend for me' else ''} · "
        f"{rupees(costs.arrival)} round-trip total (~{rupees(costs.per_person_arrival)}/person)"
        + (f" · ~{costs.road_distance} km one-way" if costs.road_distance is not None else "")
        if costs.arrival_included
        else f"{mode_label} selected · add a mapped starting city for transport cost estimates"
    )
    practical_budget_note = _practical_budget_guidance(
        p,
        costs.total,
        costs.practical_budget_total,
        costs.practical_budget_per_person,
        costs.buffer_amount,
    )

    titles = [
        "Arrive, settle in & first discoveries",
        "Explore deeper & head home" if p.days == 2 else "Take the scenic route",
        "A little deeper, a little slower",
        "The local side of life",
        "Make room for the unexpected",
        "Your kind of slow day",
        "One more beautiful morning",
    ]

    def stop_at(idx: int) -> Stop:
        return ordered_stops[idx % len(ordered_stops)]

    def leg(from_stop: Stop, to_stop: Stop) -> tuple[int, int]:
        dist = nearest(distance_km(from_stop, to_stop) * 1.35)
        mins = max(10, nearest(dist / 25 * 60)) if dist > 0 else 0
        return dist, mins

    days: list[Day] = []
    stop_cursor = 0
    last_stop = stop_at(0)

    outbound_slot = _format_transit_slot("Morning Departure", costs.one_way_hours, "06:00 AM – 09:30 AM")
    return_slot = _format_transit_slot("Afternoon Return", costs.one_way_hours, "03:30 PM – 07:30 PM")
    for i in range(p.days):
        is_first = i == 0
        is_last = i == p.days - 1
        activities: list[Activity] = []

        if is_first and is_last:
            # Complete 1-day itinerary: transport in -> 2 stops -> lunch -> return home
            s1 = stop_at(0)
            s2 = stop_at(1)
            d12, m12 = leg(s1, s2)
            activities = [
                Activity(
                    id=f"{i}-morning-transport",
                    time="Morning",
                    time_slot=outbound_slot,
                    duration_minutes=outbound_minutes,
                    kind="transport",
                    cost_estimate=outbound_cost,
                    title=f"Journey to {d.name} by {mode_label}",
                    description=f"{_arrival_text(d, p, costs)} {party_morning}",
                    place=f"{p.start_city.strip() or 'Origin'} → {d.name}",
                    distance=costs.road_distance or 0,
                    travel_minutes=outbound_minutes if costs.arrival_included else 0,
                    lat=d.lat,
                    lng=d.lng,
                ),
                Activity(
                    id=f"{i}-morning-explore",
                    time="Morning",
                    time_slot="09:45 AM – 11:45 AM",
                    duration_minutes=120,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Explore {s1.name}",
                    description=f"{style_morning_prefix}{s1.activity} Plan roughly 2 hours here including slow walks and photos.",
                    place=s1.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-food",
                    time="Afternoon",
                    time_slot="12:00 PM – 01:00 PM",
                    duration_minutes=60,
                    kind="food",
                    cost_estimate=meal_slot_cost,
                    title="Local lunch break",
                    description=f"{d.food} Budget about 1 hour for a relaxed meal and short rest.",
                    place=s1.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-explore",
                    time="Afternoon",
                    time_slot="01:30 PM – 03:30 PM",
                    duration_minutes=120,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Visit {s2.name}",
                    description=f"{s2.activity} Allow around 2 hours here. Tailored for {interest_text}: {party_afternoon}",
                    place=s2.name,
                    distance=d12,
                    travel_minutes=m12,
                    lat=s2.lat,
                    lng=s2.lng,
                ),
                Activity(
                    id=f"{i}-evening-return",
                    time="Evening",
                    time_slot=return_slot,
                    duration_minutes=outbound_minutes,
                    kind="return",
                    cost_estimate=outbound_cost,
                    title=f"Return journey by {mode_label}",
                    description=f"{_return_text(d, p, costs)}",
                    place=f"{d.name} → {p.start_city.strip() or 'Home'}",
                    distance=costs.road_distance or 0,
                    travel_minutes=outbound_minutes if costs.arrival_included else 0,
                    lat=d.lat,
                    lng=d.lng,
                ),
            ]
        elif is_first:
            # Day 1 of multi-day trip: Transport -> Residency Check-in -> Stop 1 -> Lunch -> Stop 2 -> Evening & Overnight Stay
            s1 = stop_at(stop_cursor)
            stop_cursor += 1
            s2 = stop_at(stop_cursor)
            stop_cursor += 1
            d12, m12 = leg(s1, s2)
            last_stop = s2
            activities = [
                Activity(
                    id=f"{i}-morning-transport",
                    time="Morning",
                    time_slot=outbound_slot,
                    duration_minutes=outbound_minutes,
                    kind="transport",
                    cost_estimate=outbound_cost,
                    title=f"Depart & travel to {d.name} ({mode_label})",
                    description=f"{_arrival_text(d, p, costs)}",
                    place=f"{p.start_city.strip() or 'Origin'} → {d.name}",
                    distance=costs.road_distance or 0,
                    travel_minutes=outbound_minutes if costs.arrival_included else 0,
                    lat=d.lat,
                    lng=d.lng,
                ),
                Activity(
                    id=f"{i}-morning-checkin",
                    time="Morning",
                    time_slot="10:00 AM – 10:45 AM",
                    duration_minutes=45,
                    kind="stay",
                    cost_estimate=residency_nightly_total,
                    title="Check into your residency",
                    description=(
                        f"Settle into {stay_prose} (~{rupees(residency_nightly_total)}/night for {people}, "
                        f"about {rupees(residency_nightly_per_person)}/person/night). "
                        f"Drop luggage, freshen up, and confirm local directions with your host. {party_morning}"
                    ),
                    place=f"{d.name} — {stay_label.split('(')[0].strip()}",
                    distance=0,
                    travel_minutes=0,
                    lat=d.lat,
                    lng=d.lng,
                ),
                Activity(
                    id=f"{i}-morning-explore",
                    time="Morning",
                    time_slot="11:00 AM – 12:45 PM",
                    duration_minutes=105,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Explore {s1.name}",
                    description=f"{s1.activity} Plan roughly 1 hr 45 min here to take it in without rushing.",
                    place=s1.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-food",
                    time="Afternoon",
                    time_slot="01:00 PM – 02:00 PM",
                    duration_minutes=60,
                    kind="food",
                    cost_estimate=meal_slot_cost,
                    title="A first taste of local life",
                    description=f"{d.food} Set aside about 1 hour for lunch and a breather.",
                    place=s1.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-explore",
                    time="Afternoon",
                    time_slot="02:30 PM – 04:30 PM",
                    duration_minutes=120,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Afternoon at {s2.name}",
                    description=(
                        f"{s2.activity} Allow roughly 2 hours to explore. "
                        f"Tailored for {interest_text}: {party_afternoon}"
                    ),
                    place=s2.name,
                    distance=d12,
                    travel_minutes=m12,
                    lat=s2.lat,
                    lng=s2.lng,
                ),
                Activity(
                    id=f"{i}-evening",
                    time="Evening",
                    time_slot="05:30 PM – 08:30 PM",
                    duration_minutes=180,
                    kind="leisure",
                    cost_estimate=meal_slot_cost,
                    title="Sunset, dinner & overnight stay",
                    description=f"{style_evening} {party_evening} Overnight rest back at {stay_prose}.",
                    place=s2.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s2.lat,
                    lng=s2.lng,
                ),
            ]
        elif is_last:
            # Final day: Breakfast -> Morning stop -> Lunch -> Afternoon stop -> Checkout & Return transport home
            s1 = stop_at(stop_cursor)
            stop_cursor += 1
            s2 = stop_at(stop_cursor)
            stop_cursor += 1
            d_prev, m_prev = leg(last_stop, s1)
            d12, m12 = leg(s1, s2)
            activities = [
                Activity(
                    id=f"{i}-morning-explore",
                    time="Morning",
                    time_slot="08:00 AM – 10:30 AM",
                    duration_minutes=150,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Morning at {s1.name}",
                    description=f"{style_morning_prefix}{s1.activity} Plan about 2 hrs 30 min including a slow start after breakfast. {party_morning}",
                    place=s1.name,
                    distance=d_prev,
                    travel_minutes=m_prev,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-food",
                    time="Afternoon",
                    time_slot="11:30 AM – 12:30 PM",
                    duration_minutes=60,
                    kind="food",
                    cost_estimate=meal_slot_cost,
                    title="Local lunch & final flavours",
                    description=f"{d.food} Allow 1 hour for a relaxed meal and picking up any local snacks for the ride back.",
                    place=s1.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-explore",
                    time="Afternoon",
                    time_slot="01:00 PM – 03:00 PM",
                    duration_minutes=120,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Final stop: {s2.name}",
                    description=f"{s2.activity} Give yourself about 2 hours here before heading back. {party_afternoon}",
                    place=s2.name,
                    distance=d12,
                    travel_minutes=m12,
                    lat=s2.lat,
                    lng=s2.lng,
                ),
                Activity(
                    id=f"{i}-evening-return",
                    time="Evening",
                    time_slot=return_slot,
                    duration_minutes=outbound_minutes,
                    kind="return",
                    cost_estimate=outbound_cost,
                    title=f"Check out & return by {mode_label}",
                    description=f"{_return_text(d, p, costs)}",
                    place=f"{d.name} → {p.start_city.strip() or 'Home'}",
                    distance=costs.road_distance or 0,
                    travel_minutes=outbound_minutes if costs.arrival_included else 0,
                    lat=d.lat,
                    lng=d.lng,
                ),
            ]
        else:
            # Middle day: Morning stop -> Lunch -> Afternoon stop -> Evening & overnight stay
            s1 = stop_at(stop_cursor)
            stop_cursor += 1
            s2 = stop_at(stop_cursor)
            stop_cursor += 1
            revisit = stop_cursor - 2 >= len(ordered_stops)
            d_prev, m_prev = leg(last_stop, s1)
            d12, m12 = leg(s1, s2)
            last_stop = s2
            activities = [
                Activity(
                    id=f"{i}-morning-explore",
                    time="Morning",
                    time_slot="08:30 AM – 11:30 AM",
                    duration_minutes=180,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Revisit {s1.name} at your own pace" if revisit else f"Discover {s1.name}",
                    description=f"{style_morning_prefix}{s1.activity} Plan roughly 3 hours including unhurried stops. {party_morning}",
                    place=s1.name,
                    distance=d_prev,
                    travel_minutes=m_prev,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-food",
                    time="Afternoon",
                    time_slot="12:30 PM – 01:30 PM",
                    duration_minutes=60,
                    kind="food",
                    cost_estimate=meal_slot_cost,
                    title="Local flavours & midday pause",
                    description=f"{d.food} Budget about 1 hour to recharge before the afternoon.",
                    place=s1.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s1.lat,
                    lng=s1.lng,
                ),
                Activity(
                    id=f"{i}-afternoon-explore",
                    time="Afternoon",
                    time_slot="02:00 PM – 04:30 PM",
                    duration_minutes=150,
                    kind="explore",
                    cost_estimate=exp_slot_cost,
                    title=f"Explore {s2.name}",
                    description=(
                        f"{s2.activity} Allow around 2 hrs 30 min. "
                        f"Tailored for {interest_text}: {party_afternoon} Confirm any activity or guide fees directly."
                    ),
                    place=s2.name,
                    distance=d12,
                    travel_minutes=m12,
                    lat=s2.lat,
                    lng=s2.lng,
                ),
                Activity(
                    id=f"{i}-evening",
                    time="Evening",
                    time_slot="05:30 PM – 08:30 PM",
                    duration_minutes=180,
                    kind="leisure",
                    cost_estimate=meal_slot_cost,
                    title="A thoughtfully arranged evening" if p.style == "premium" else "Golden hour & dinner",
                    description=f"{style_evening} {party_evening} Overnight at {stay_prose}.",
                    place=s2.name,
                    distance=0,
                    travel_minutes=0,
                    lat=s2.lat,
                    lng=s2.lng,
                ),
            ]

        day_title = (
            "A full day in " + d.name
            if is_first and is_last
            else (
                "Explore deeper & head home"
                if is_last and p.days == 2
                else ("One last morning & journey home" if is_last else titles[i % len(titles)])
            )
        )
        days.append(
            Day(
                day=i + 1,
                title=day_title,
                activities=activities,
                estimate=nearest((costs.total - costs.arrival) / p.days),
            )
        )

    notes = [
        f"Planned for {p.party.lower()} ({people}), {p.days} day{'s' if p.days != 1 else ''}, {p.style} style, {window}, focus: {interest_text}.",
        costs.scaling_note,
        season_note,
        practical_budget_note,
    ]
    if costs.arrival_included:
        notes.append(f"Includes round-trip travel estimate for {p.transport}{' from ' + p.start_city if p.start_city else ''}.")
    else:
        notes.append("Arrival/return travel is excluded because the starting city was not mapped.")
    if p.destination and not destination_in_catalog(p.destination):
        notes.append(f"Shown as an India catalog alternative to “{p.destination}”.")
    notes.append(
        "Curated planning guide, not a reservation. All costs and durations are heuristic estimates, not provider quotes. Verify weather, opening hours, permits, access, and all prices locally."
    )
    return Itinerary(
        days=days,
        budget=costs,
        mode="curated",
        note=" ".join(notes),
        best_season=d.season,
        season_fit=season_fit,  # type: ignore[arg-type]
        season_note=season_note,
        residency_name=stay_label,
        residency_nightly_total=residency_nightly_total,
        residency_nightly_per_person=residency_nightly_per_person,
        transport_summary=transport_summary,
        practical_budget_note=practical_budget_note,
    )


def rupees(value: int) -> str:
    digits = str(value)
    tail, prefix = digits[-3:], digits[:-3]
    while prefix:
        tail = prefix[-2:] + "," + tail
        prefix = prefix[:-2]
    return "₹" + tail
