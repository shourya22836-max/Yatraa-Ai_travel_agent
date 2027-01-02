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
    ai_analysis: str
    mode: Mode
    result: Recommendations


class ItineraryState(TypedDict, total=False):
    destination: Destination
    preferences: Preferences
    base: Itinerary
    analysis: dict[str, Any] | None
    proposal: Any
    result: Itinerary


class ChatState(TypedDict, total=False):
    request: ChatRequest
    preferences: Preferences
    current: Destination | None
    ai_text: str | None
    result: ChatReply


def _strip_thinking(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"<think>[\s\S]*?</think>", "", text, flags=re.IGNORECASE).strip()


def _extract_json(text: str | None) -> Any:
    cleaned = _strip_thinking(text)
    if not cleaned:
        return None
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


def _catalog_analysis_payload(d: Destination, p: Preferences, cost: Budget) -> dict[str, Any]:
    month = effective_month(p)
    fit, season_note = season_summary(d, p)
    return {
        "id": d.id,
        "name": d.name,
        "region": d.region,
        "tagline": d.tagline,
        "description": d.description,
        "tags": d.tags,
        "activities": d.activities,
        "food": d.food,
        "stay": d.stay,
        "premiumStay": d.premium_stay,
        "crowd": d.crowd,
        "crowdNote": d.crowd_note,
        "season": d.season,
        "months": d.months,
        "seasonFit": fit,
        "seasonNote": season_note,
        "matchesSelectedMonth": (month in d.months) if month else None,
        "access": d.access,
        "caution": d.caution,
        "perPersonTotalINR": cost.per_person_total,
        "estimatedGroupCostINR": cost.total,
        "practicalBudgetTotalINR": cost.practical_budget_total,
        "bufferINR": cost.buffer_amount,
        "withinBudget": cost.total <= p.budget,
        "fitsPracticalBudget": cost.practical_budget_total <= p.budget,
        "scalingNote": cost.scaling_note,
        "roadDistanceKm": cost.road_distance,
        "arrivalIncluded": cost.arrival_included,
        "chosenTransport": cost.transport_mode,
        "chosenTransportCostINR": cost.arrival,
        "oneWayHours": cost.one_way_hours,
        "suggestedTransport": (
            recommended_transport(cost.road_distance)
            if p.transport == "Recommend for me"
            else p.transport
        ),
        "allTransportOptions": [
            {
                "mode": opt.mode,
                "totalINR": opt.total,
                "perPersonINR": opt.per_person,
                "oneWayHours": opt.one_way_hours,
                "recommended": opt.recommended,
            }
            for opt in cost.transport_options
        ],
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
        raw = await agent._ask(
            (
                "You are RoamRare's senior India travel analyst. Deeply evaluate EVERY supplied catalog destination "
                "against ALL traveler parameters: party type & pace, number of travellers, trip duration (penalize remote "
                "multi-leg trips for short 1–2 day escapes), exact dates/month season match, interests, starting city "
                "distance & transport feasibility (compare allTransportOptions travel hours and cost), single-person vs "
                "group cost scaling, practical budget fit (including buffer), stay style, crowd comfort, permits, and safety cautions. "
                'Return ONLY a JSON object: {"analysis":"2-3 crisp sentences comparing the best trade-offs for this exact trip","rankedIds":["id1","id2","id3","id4"],"reasons":{"id1":"one concrete reason grounded in the data"}}. '
                "Use only supplied distinct catalog IDs. Never invent destinations, prices, live fares, or availability."
            ),
            {
                "parameters": _all_parameters_summary(p),
                "catalog": [_catalog_analysis_payload(d, p, costs[d.id]) for d in DESTINATIONS],
            },
            900,
            temperature=0.15,
            json_mode=True,
            timeout_seconds=18.0,
        )
        parsed = _extract_json(raw)
        raw_ids: list[Any] = []
        analysis_parts: list[str] = []
        if isinstance(parsed, dict):
            if isinstance(parsed.get("rankedIds"), list):
                raw_ids = parsed["rankedIds"]
            summary = parsed.get("analysis")
            if isinstance(summary, str) and summary.strip():
                analysis_parts.append(summary.strip()[:450])
            reasons = parsed.get("reasons")
            if isinstance(reasons, dict) and raw_ids and isinstance(raw_ids[0], str):
                top_reason = reasons.get(raw_ids[0])
                if isinstance(top_reason, str) and top_reason.strip():
                    analysis_parts.append(f"Top pick: {top_reason.strip()[:220]}")
        elif isinstance(parsed, list):
            raw_ids = parsed
        ids = list(dict.fromkeys(x for x in raw_ids if isinstance(x, str) and x in BY_ID))
        if len(ids) >= 3:
            return {"ai_ids": ids, "ai_analysis": " ".join(analysis_parts), "mode": "ai-assisted"}
        return {"ai_ids": [], "ai_analysis": "", "mode": "curated"}

    def rec_finalize_node(state: RecommendationState) -> dict[str, Any]:
        p = state["preferences"]
        ordered = state["ranked"]
        costs = state["costs"]
        ai_ids = state.get("ai_ids") or []
        ai_analysis = (state.get("ai_analysis") or "").strip()
        mode: Mode = state.get("mode", "curated")
        if len(ai_ids) >= 3:
            ordered = [BY_ID[x] for x in ai_ids] + [d for d in ordered if d.id not in ai_ids]
        meets_location = destination_in_catalog(p.destination)
        interests_label = ", ".join(p.interests) if p.interests else "flexible interests"
        summary = (
            f"Matched for {p.party.lower()} ({p.travellers}), {p.days} day{'s' if p.days != 1 else ''}, "
            f"{travel_window_label(p)}, {p.transport}, {p.style} style, {rupees(p.budget)} budget, {interests_label}."
        )
        prefix = f"AI analysis via OpenRouter & LangGraph: {ai_analysis} " if mode == "ai-assisted" and ai_analysis else ""
        if meets_location:
            note = (
                f"{prefix}{summary} Crowd levels and costs are estimates, not live measurements or booking quotes."
            )
        else:
            note = (
                f"Our current guide covers selected places in India, not “{p.destination}”. "
                f"These are alternatives based on your other preferences. {prefix}{summary}"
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
        return {
            "base": itinerary_for(state["destination"], state["preferences"]),
            "analysis": None,
            "proposal": None,
        }

    def itin_route(state: ItineraryState) -> str:
        return "openrouter_analyze" if agent.key else "finalize_itinerary"

    async def itin_analyze_node(state: ItineraryState) -> dict[str, Any]:
        d = state["destination"]
        p = state["preferences"]
        base = state["base"]
        raw = await agent._ask(
            (
                "You are RoamRare's senior trip strategist. Perform a deep pre-planning analysis using EVERY traveler "
                "parameter and ONLY the supplied destination facts and server-computed figures. "
                "Cover: (1) pacing & party dynamics for this exact group size and duration, "
                "(2) door-to-door transport logistics, fatigue/rest breaks, and how the chosen mode compares to alternatives in transportOptions, "
                "(3) exact 1-person vs group budget scaling, shared-vehicle savings if applicable, and practical budget buffer advice, "
                "(4) seasonal/weather suitability and practical packing cues, and (5) safety/permit reminders. "
                'Return ONLY a JSON object: {"pacingStrategy":"1-2 sentences","transportLogistics":"1-2 sentences","budgetAdvice":"1-2 sentences","seasonWeatherNote":"1 sentence","safetyReminders":"1 sentence","dayFocus":[{"day":1,"focus":"short angle for this day"}]}. '
                "Never invent hotels, restaurants, live fares, opening hours, or bookings."
            ),
            {
                "parameters": _all_parameters_summary(p),
                "computedBudgetINR": base.budget.wire(),
                "bestSeason": base.best_season,
                "seasonFit": base.season_fit,
                "seasonNote": base.season_note,
                "residencyName": base.residency_name,
                "residencyNightlyTotalINR": base.residency_nightly_total,
                "residencyNightlyPerPersonINR": base.residency_nightly_per_person,
                "transportSummary": base.transport_summary,
                "practicalBudgetNote": base.practical_budget_note,
                "destination": d.wire(),
                "stopCount": len(d.stops),
                "daysOutline": [
                    {"day": day.day, "title": day.title, "stops": [a.place for a in day.activities if a.kind == "explore"]}
                    for day in base.days
                ],
            },
            750,
            temperature=0.2,
            json_mode=True,
            timeout_seconds=13.0,
        )
        parsed = _extract_json(raw)
        if isinstance(parsed, dict) and any(
            isinstance(parsed.get(k), str) and parsed[k].strip()
            for k in ("pacingStrategy", "transportLogistics", "budgetAdvice")
        ):
            return {"analysis": parsed}
        return {"analysis": None}

    async def itin_ai_node(state: ItineraryState) -> dict[str, Any]:
        d = state["destination"]
        p = state["preferences"]
        base = state["base"]
        analysis = state.get("analysis")
        raw = await agent._ask(
            (
                "Personalize the provided day-by-day travel guide with deep, practical, locally grounded writing. "
                "Apply the supplied strategyAnalysis and account for EVERY traveler parameter: party type, travellers count, "
                "duration, exact dates or month, interests, starting city/origin, transport mode, total budget, and comfort style. "
                "Keep the full start-to-end flow: outbound transport (distance, transit time, round-trip & per-person cost, last-mile access), "
                "residency check-in (stay type and nightly group/per-person cost), each place explored with realistic time spent, "
                "regional meal suggestions, transfer pacing between stops, seasonal/weather & safety reminders, and final-day checkout and return transport. "
                "Weave in the single-person (X) vs group (N×X) cost logic and practical budget buffer naturally where helpful. "
                "Use ONLY supplied places, local food, activities, stay types, and server-computed costs/durations. "
                "Never claim bookings, confirmed services, live fares, or guaranteed travel times. "
                "Never invent hotels, restaurants, admission fees, or permit rules. Preserve all safety and permit cautions. "
                'Return ONLY JSON: {"days":[{"day":1,"title":"short evocative day title","activities":[{"id":"existing activity ID","title":"short clear activity title","description":"2-4 concrete, practical, well-paced sentences"}]}]}. '
                "Retain every day and ALL of its original activity IDs exactly. Do not change costs, durations, time slots, or coordinates."
            ),
            {
                "parameters": _all_parameters_summary(p),
                "strategyAnalysis": analysis,
                "computedBudgetINR": base.budget.wire(),
                "bestSeason": base.best_season,
                "seasonNote": base.season_note,
                "residencyName": base.residency_name,
                "residencyNightlyTotalINR": base.residency_nightly_total,
                "transportSummary": base.transport_summary,
                "practicalBudgetNote": base.practical_budget_note,
                "destination": d.wire(),
                "days": [day.wire() for day in base.days],
            },
            1000 + p.days * 700,
            temperature=0.35,
            json_mode=True,
            timeout_seconds=20.0,
        )
        return {"proposal": _extract_json(raw)}

    def itin_finalize_node(state: ItineraryState) -> dict[str, Any]:
        base = state["base"]
        proposal = state.get("proposal")
        analysis = state.get("analysis")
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
                    activity.description = text(rewritten[activity.id]["description"], 1200)
        except (TypeError, ValueError, KeyError):
            return {"result": base}
        enriched.mode = "ai-assisted"
        insight_bits = []
        if isinstance(analysis, dict):
            for key in ("pacingStrategy", "transportLogistics", "budgetAdvice"):
                val = analysis.get(key)
                if isinstance(val, str) and val.strip():
                    insight_bits.append(val.strip()[:280])
        insight_prefix = f"Strategy insight: {' '.join(insight_bits)} " if insight_bits else ""
        enriched.note = "AI-assisted writing via OpenRouter & LangGraph. " + insight_prefix + base.note
        return {"result": enriched}

    itin_builder = StateGraph(ItineraryState)
    itin_builder.add_node("build_base_plan", itin_base_node)
    itin_builder.add_node("openrouter_analyze", itin_analyze_node)
    itin_builder.add_node("openrouter_personalize", itin_ai_node)
    itin_builder.add_node("finalize_itinerary", itin_finalize_node)
    itin_builder.add_edge(START, "build_base_plan")
    itin_builder.add_conditional_edges(
        "build_base_plan",
        itin_route,
        {"openrouter_analyze": "openrouter_analyze", "finalize_itinerary": "finalize_itinerary"},
    )
    itin_builder.add_edge("openrouter_analyze", "openrouter_personalize")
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
                "You are RoamRare, a thoughtful, analytical India travel advisor. Answer in plain text, under 220 words, "
                "using crisp short paragraphs or simple '-' bullets when comparing options. "
                "Ground every answer in ALL traveler parameters (party, travellers, days, dates/month, interests, "
                "starting city, transport, budget, style), the current destination, recent history, and the supplied catalog. "
                "When relevant, explicitly analyze: 1-person (X) vs group (N×X) cost scaling, chosen transport cost & travel time "
                "versus cheaper/faster options in allTransportOptions, practical budget with buffer, best season match, "
                "residency type, and specific permit/weather/safety cautions. "
                "Do not invent places, hotels, restaurants, verified prices, live crowd counts, availability, or bookings. "
                "All costs are planning estimates. Disclose catalog limits if a requested place isn't listed. "
                "You cannot edit the trip directly; guide the user to the style selector or activity editor."
            ),
            {
                "question": body.message,
                "parameters": _all_parameters_summary(p),
                "currentDestination": current.wire() if current else None,
                "currentDestinationBudget": budget_for(current, p).wire() if current else None,
                "history": [{"role": h.role, "content": h.content[:2000]} for h in body.history[-6:]],
                "catalog": [_catalog_analysis_payload(d, p, budget_for(d, p)) for d in DESTINATIONS],
            },
            700,
            temperature=0.35,
            timeout_seconds=18.0,
        )
        cleaned = _strip_thinking(ai)
        return {"ai_text": cleaned or None}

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
