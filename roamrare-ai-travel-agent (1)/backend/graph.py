"""LangGraph workflows orchestrating recommendations, itineraries, and travel chat.

All deterministic math, coordinates, and fallback routes remain inside server-controlled
state nodes so OpenRouter output can never alter calculated costs or coordinates.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .models import (
    Budget,
    ChatReply,
    ChatRequest,
    Destination,
    Itinerary,
    Match,
    Mode,
    Preferences,
    Recommendations,
)
from .planning import (
    BY_ID,
    DESTINATIONS,
    budget_for,
    destination_in_catalog,
    effective_month,
    itinerary_for,
    rank,
    recommended_transport,
    rupees,
    season_summary,
    travel_window_label,
)

if TYPE_CHECKING:
    from .intelligence import TravelIntelligence


class RecommendationState(TypedDict, total=False):
    preferences: Preferences
    ranked: list[Destination]
    costs: dict[str, Budget]
    ai_ids: list[str]
    mode: Mode
    result: Recommendations


class ItineraryState(TypedDict, total=False):
    destination: Destination
    preferences: Preferences
    base: Itinerary
    proposal: Any
    result: Itinerary


class ChatState(TypedDict, total=False):
    request: ChatRequest
    preferences: Preferences
    current: Destination | None
    ai_text: str | None
    result: ChatReply


def _extract_json(text: str | None) -> Any:
    if not text:
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    try:
        return json.loads(cleaned)
    except ValueError:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
        if not match:
            return None
        try:
            return json.loads(match.group(1))
        except ValueError:
            return None


def _all_parameters_summary(p: Preferences) -> dict[str, Any]:
    return {
        "party": p.party,
        "travellers": p.travellers,
        "days": p.days,
        "dateMode": p.date_mode,
        "startDate": p.start_date,
        "endDate": p.end_date,
        "month": p.month,
        "travelWindow": travel_window_label(p),
        "effectiveMonth": effective_month(p) or None,
        "interests": p.interests,
        "startCity": p.start_city,
        "coordinates": p.coordinates.wire() if p.coordinates else None,
        "requestedDestination": p.destination,
        "recommend": p.recommend,
        "transport": p.transport,
        "budgetINR": p.budget,
        "style": p.style,
    }


def _extract_mentioned_ids(text: str) -> list[str]:
    lower = text.casefold()
    found = [d.id for d in DESTINATIONS if d.name.casefold() in lower]
    return found[:3]


def build_graphs(agent: TravelIntelligence):
    # ------------------------------------------------------------------
    # 1. Recommendation Graph
    # ------------------------------------------------------------------
    def rec_score_node(state: RecommendationState) -> dict[str, Any]:
        p = state["preferences"]
        return {
            "ranked": rank(p),
            "costs": {d.id: budget_for(d, p) for d in DESTINATIONS},
            "ai_ids": [],
            "mode": "curated",
        }

    def rec_route(state: RecommendationState) -> str:
        return "openrouter_rank" if agent.key else "finalize_recommendations"

    async def rec_ai_node(state: RecommendationState) -> dict[str, Any]:
        p = state["preferences"]
        costs = state["costs"]
        month = effective_month(p)
        raw = await agent._ask(
            (
                "Rank only the supplied India destination IDs for this traveler. "
                "Account for EVERY parameter provided: party type, number of travellers, trip duration, "
                "dates/month season match, interests, starting city/coordinates distance, requested destination, "
                "transport mode, total budget, and comfort style. "
                "Return ONLY a JSON array of four distinct IDs from the catalog. "
                "Never invent places, prices, or availability."
            ),
            {
                "parameters": _all_parameters_summary(p),
                "catalog": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "region": d.region,
                        "tags": d.tags,
                        "crowd": d.crowd,
                        "months": d.months,
                        "matchesSelectedMonth": (month in d.months) if month else None,
                        "caution": d.caution,
                        "estimatedGroupCostINR": costs[d.id].total,
                        "withinBudget": costs[d.id].total <= p.budget,
                        "roadDistanceKm": costs[d.id].road_distance,
                        "arrivalIncluded": costs[d.id].arrival_included,
                        "suggestedTransport": (
                            recommended_transport(costs[d.id].road_distance)
                            if p.transport == "Recommend for me"
                            else p.transport
                        ),
                    }
                    for d in DESTINATIONS
                ],
            },
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, list):
            ids = list(dict.fromkeys(x for x in parsed if isinstance(x, str) and x in BY_ID))
            if len(ids) >= 3:
                return {"ai_ids": ids, "mode": "ai-assisted"}
        return {"ai_ids": [], "mode": "curated"}

    def rec_finalize_node(state: RecommendationState) -> dict[str, Any]:
        p = state["preferences"]
        ordered = state["ranked"]
        costs = state["costs"]
        ai_ids = state.get("ai_ids") or []
        mode: Mode = state.get("mode", "curated")
        if len(ai_ids) >= 3:
            ordered = [BY_ID[x] for x in ai_ids] + [d for d in ordered if d.id not in ai_ids]
        meets_location = destination_in_catalog(p.destination)
        interests_label = ", ".join(p.interests) if p.interests else "flexible interests"
        summary = (
            f"Matched for {p.party.lower()} ({p.travellers}), {p.days} day{'s' if p.days != 1 else ''}, "
            f"{travel_window_label(p)}, {p.transport}, {p.style} style, {rupees(p.budget)} budget, {interests_label}."
        )
        if meets_location:
            note = (
                f"{summary} Crowd levels and costs are estimates, not live measurements or booking quotes."
            )
        else:
            note = (
                f"Our current guide covers selected places in India, not “{p.destination}”. "
                f"These are alternatives based on your other preferences. {summary}"
            )
        if any(not costs[d.id].arrival_included for d in ordered[:4]):
            note += " Arrival/return travel is excluded because the starting city could not be mapped."
        return {
            "result": Recommendations(
                recommendations=[
                    Match(
                        destination=d,
                        estimate=costs[d.id].total,
                        arrival_included=costs[d.id].arrival_included,
                        budget_detail=costs[d.id],
                        season_fit=season_summary(d, p)[0],  # type: ignore[arg-type]
                        season_note=season_summary(d, p)[1],
                    )
                    for d in ordered[:4]
                ],
                preferences=p,
                mode=mode,
                note=note,
            )
        }

    rec_builder = StateGraph(RecommendationState)
    rec_builder.add_node("normalize_and_score", rec_score_node)
    rec_builder.add_node("openrouter_rank", rec_ai_node)
    rec_builder.add_node("finalize_recommendations", rec_finalize_node)
    rec_builder.add_edge(START, "normalize_and_score")
    rec_builder.add_conditional_edges(
        "normalize_and_score",
        rec_route,
        {"openrouter_rank": "openrouter_rank", "finalize_recommendations": "finalize_recommendations"},
    )
    rec_builder.add_edge("openrouter_rank", "finalize_recommendations")
    rec_builder.add_edge("finalize_recommendations", END)

    # ------------------------------------------------------------------
    # 2. Itinerary Graph
    # ------------------------------------------------------------------
    def itin_base_node(state: ItineraryState) -> dict[str, Any]:
        return {"base": itinerary_for(state["destination"], state["preferences"]), "proposal": None}

    def itin_route(state: ItineraryState) -> str:
        return "openrouter_personalize" if agent.key else "finalize_itinerary"

    async def itin_ai_node(state: ItineraryState) -> dict[str, Any]:
        d = state["destination"]
        p = state["preferences"]
        base = state["base"]
        raw = await agent._ask(
            (
                "Personalize the provided day-by-day guide using EVERY traveler parameter: "
                "party type, travellers count, duration, exact dates or month, interests, starting city/origin, "
                "transport mode, total budget, and comfort style (budget/balanced/premium). "
                "Keep the full start-to-end flow: outbound transport with cost/time, residency check-in, "
                "each place explored with how much time it takes, local meals, and final-day checkout and return transport. "
                "Mention the single-person vs group cost logic and best season where natural. "
                "Use only supplied places, local food, activities, and stay types. "
                "Never claim bookings, confirmed services, live fares, or exact travel times. "
                "Never invent hotels, restaurants, admission fees, or permit rules. Preserve seasonal and safety cautions. "
                'Return JSON only: {"days":[{"day":1,"title":"short day title","activities":[{"id":"existing activity ID","title":"short activity title","description":"one to three helpful sentences"}]}]}. '
                "Retain every day and ALL of its original activity IDs exactly. Do not change costs, durations, time slots, or coordinates."
            ),
            {
                "parameters": _all_parameters_summary(p),
                "computedBudgetINR": base.budget.wire(),
                "bestSeason": base.best_season,
                "seasonNote": base.season_note,
                "residencyName": base.residency_name,
                "transportSummary": base.transport_summary,
                "practicalBudgetNote": base.practical_budget_note,
                "destination": d.wire(),
                "days": [day.wire() for day in base.days],
            },
            900 + p.days * 650,
        )
        return {"proposal": _extract_json(raw)}

    def itin_finalize_node(state: ItineraryState) -> dict[str, Any]:
        base = state["base"]
        proposal = state.get("proposal")
        if (
            not isinstance(proposal, dict)
            or not isinstance(proposal.get("days"), list)
            or len(proposal["days"]) != len(base.days)
        ):
            return {"result": base}

        def text(value: Any, limit: int) -> str:
            if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
                raise ValueError("Invalid description")
            return value.strip()

        # Validate a deep copy; a partially valid provider response never leaks into the fallback.
        enriched = base.model_copy(deep=True)
        try:
            for day, item in zip(enriched.days, proposal["days"], strict=True):
                if (
                    item["day"] != day.day
                    or not isinstance(item["activities"], list)
                    or len(item["activities"]) != len(day.activities)
                ):
                    return {"result": base}
                rewritten = {a["id"]: a for a in item["activities"]}
                if set(rewritten) != {a.id for a in day.activities}:
                    return {"result": base}
                day.title = text(item["title"], 100)
                for activity in day.activities:
                    activity.title = text(rewritten[activity.id]["title"], 120)
                    activity.description = text(rewritten[activity.id]["description"], 900)
        except (TypeError, ValueError, KeyError):
            return {"result": base}
        enriched.mode = "ai-assisted"
        enriched.note = "AI-assisted writing via OpenRouter & LangGraph. " + base.note
        return {"result": enriched}

    itin_builder = StateGraph(ItineraryState)
    itin_builder.add_node("build_base_plan", itin_base_node)
    itin_builder.add_node("openrouter_personalize", itin_ai_node)
    itin_builder.add_node("finalize_itinerary", itin_finalize_node)
    itin_builder.add_edge(START, "build_base_plan")
    itin_builder.add_conditional_edges(
        "build_base_plan",
        itin_route,
        {"openrouter_personalize": "openrouter_personalize", "finalize_itinerary": "finalize_itinerary"},
    )
    itin_builder.add_edge("openrouter_personalize", "finalize_itinerary")
    itin_builder.add_edge("finalize_itinerary", END)

    # ------------------------------------------------------------------
    # 3. Chat Graph
    # ------------------------------------------------------------------
    def chat_prepare_node(state: ChatState) -> dict[str, Any]:
        body = state["request"]
        return {
            "preferences": body.preferences.model_copy(deep=True),
            "current": BY_ID.get(body.destination_id or ""),
            "ai_text": None,
        }

    def chat_route(state: ChatState) -> str:
        return "openrouter_chat" if agent.key else "curated_chat"

    async def chat_ai_node(state: ChatState) -> dict[str, Any]:
        body = state["request"]
        p = state["preferences"]
        current = state["current"]
        ai = await agent._ask(
            (
                "You are RoamRare, a thoughtful India travel companion. Answer in plain text, under 160 words. "
                "Tailor your answer to ALL traveler parameters (party, travellers, days, dates/month, interests, "
                "starting city, transport, budget, style), the current destination, recent conversation, and the India catalog. "
                "Do not claim verified prices, live crowd counts, availability, or bookings. "
                "All costs are planning estimates. Disclose coverage limits and applicable permit/access cautions. "
                "You cannot edit the trip directly; guide the user to the style selector or activity editor."
            ),
            {
                "question": body.message,
                "parameters": _all_parameters_summary(p),
                "currentDestination": current.wire() if current else None,
                "history": [{"role": h.role, "content": h.content[:2000]} for h in body.history[-6:]],
                "catalog": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "region": d.region,
                        "tags": d.tags,
                        "season": d.season,
                        "access": d.access,
                        "caution": d.caution,
                        "estimatedGroupCostINR": budget_for(d, p).total,
                    }
                    for d in DESTINATIONS
                ],
            },
        )
        return {"ai_text": ai}

    def chat_after_ai_route(state: ChatState) -> str:
        if state.get("ai_text"):
            return "finalize_ai_chat"
        return "curated_chat"

    def chat_finalize_ai_node(state: ChatState) -> dict[str, Any]:
        text = state["ai_text"] or ""
        return {
            "result": ChatReply(
                message=text,
                mode="ai",
                destination_ids=_extract_mentioned_ids(text),
            )
        }

    def chat_curated_node(state: ChatState) -> dict[str, Any]:
        body = state["request"]
        p = state["preferences"].model_copy(deep=True)
        current = state["current"]
        q = body.message.casefold()
        amount = re.search(r"(?:under|budget|₹|rs\.?)[\s₹]*(\d{1,9})", q.replace(",", ""))
        duration = re.search(r"(\d{1,3})[-\s]?day", q)
        if amount:
            p.budget = max(1000, min(1000000, int(amount[1])))
            p.style = "budget"
        if duration:
            p.days = max(1, min(14, int(duration[1])))
        if re.search(r"manali|himachal", q):
            p.destination = "Himachal"
        if "bike" in q:
            p.transport = "Bike"
            if "Mountains" not in p.interests:
                p.interests = [*p.interests, "Mountains"]
            if "Adventure" not in p.interests:
                p.interests = [*p.interests, "Adventure"]
        if re.search(r"beach|coast", q):
            p.interests = ["Beaches"]
        if re.search(r"luxur|premium", q):
            p.style = "premium"
        if re.search(r"solo", q):
            p.party = "Solo"
            p.travellers = 1
        elif re.search(r"family|kids|parents", q):
            p.party = "Family"
        elif re.search(r"couple|honeymoon|romantic", q):
            p.party = "Couple"
            p.travellers = 2
        elif re.search(r"friends|group", q):
            p.party = "Friends"

        matches = rank(p)[:2]
        if current and re.search(r"cheap|reach|transport|train|bus|flight|drive|car|bike", q):
            cost = budget_for(current, p)
            arrival_line = (
                f"Estimated {p.transport} round-trip allowance from {p.start_city}: ~{rupees(cost.arrival)}."
                if cost.arrival_included
                else "Add a mapped starting city to include intercity travel estimates."
            )
            reply = (
                f"For {current.name} ({p.party.lower()}, {p.travellers} traveller(s), {p.days} days): {current.access}\n\n"
                f"{arrival_line} A train or public bus with a shared local transfer is often a lower-cost approach. "
                f"Check operator fares directly; I don't have live prices. {current.caution}"
            )
        elif current and re.search(r"luxur|premium", q):
            reply = (
                f"For extra comfort on your {p.days}-day {p.party.lower()} trip, consider {current.premium_stay.lower()}. "
                "Switch to Premium in your itinerary to rebuild your daily plan and estimate. "
                "Check rates and availability with the property; nothing is booked automatically."
            )
        else:
            origin = f" from {p.start_city}" if p.start_city else ""
            places = []
            for d in matches:
                b = budget_for(d, p)
                places.append(
                    f"{d.name}, {d.region} — {d.tagline} "
                    f"1 person ({p.days}d): ~{rupees(b.per_person_total)} | "
                    f"{p.travellers} ({p.party.lower()}){origin} via {b.transport_mode}: ~{rupees(b.total)} "
                    f"(practical budget: ~{rupees(b.practical_budget_total)}). Best season: {d.season}."
                )
            reply = (
                "Two places tailored to your preferences:\n\n"
                + "\n\n".join(places)
                + "\n\nThese are curated matches and estimated costs, not a live AI response or booking quote."
            )
            if all(budget_for(d, p).total > p.budget for d in matches):
                reply += (
                    f" Both estimates exceed your {rupees(p.budget)} budget; "
                    "consider fewer days, a nearer destination, or Budget mode."
                )
        return {
            "result": ChatReply(
                message=reply,
                mode="curated",
                destination_ids=[d.id for d in matches],
            )
        }

    chat_builder = StateGraph(ChatState)
    chat_builder.add_node("prepare_context", chat_prepare_node)
    chat_builder.add_node("openrouter_chat", chat_ai_node)
    chat_builder.add_node("finalize_ai_chat", chat_finalize_ai_node)
    chat_builder.add_node("curated_chat", chat_curated_node)
    chat_builder.add_edge(START, "prepare_context")
    chat_builder.add_conditional_edges(
        "prepare_context",
        chat_route,
        {"openrouter_chat": "openrouter_chat", "curated_chat": "curated_chat"},
    )
    chat_builder.add_conditional_edges(
        "openrouter_chat",
        chat_after_ai_route,
        {"finalize_ai_chat": "finalize_ai_chat", "curated_chat": "curated_chat"},
    )
    chat_builder.add_edge("finalize_ai_chat", END)
    chat_builder.add_edge("curated_chat", END)

    return (
        rec_builder.compile(),
        itin_builder.compile(),
        chat_builder.compile(),
    )
