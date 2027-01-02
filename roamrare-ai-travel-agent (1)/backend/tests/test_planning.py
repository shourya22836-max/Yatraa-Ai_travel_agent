import json
import unittest
from unittest.mock import AsyncMock

import httpx

from backend.intelligence import TravelIntelligence
from backend.models import ChatRequest, Preferences
from backend.planning import (
    BY_ID,
    DESTINATIONS,
    budget_for,
    itinerary_for,
    rank,
)


class PlanningTests(unittest.TestCase):
    def test_budgets_balance_for_every_style_and_mode(self):
        for d in DESTINATIONS:
            for style in ("budget", "balanced", "premium"):
                for transport in ("Bike", "Car", "Flight", "Bus", "Train", "Recommend for me"):
                    p = Preferences(style=style, transport=transport, startCity="Delhi", travellers=5, days=5)
                    costs = budget_for(d, p)
                    self.assertEqual(
                        costs.total,
                        sum(
                            [
                                costs.accommodation,
                                costs.food,
                                costs.experiences,
                                costs.local_transport,
                                costs.arrival,
                            ]
                        ),
                    )
                    self.assertTrue(costs.arrival_included)
                    if transport in ("Bike", "Car"):
                        self.assertEqual(costs.arrival, costs.fuel + costs.tolls)
                    if transport == "Bike":
                        self.assertEqual(costs.tolls, 0)
        # Known pre-migration fixture, including car fuel and toll estimates.
        self.assertEqual(
            budget_for(BY_ID["tirthan"], Preferences(startCity="Delhi", transport="Car")).total, 29782
        )

    def test_matching_dates_unknown_departures_and_all_durations(self):
        p = Preferences(
            dateMode="dates", startDate="2027-03-02", endDate="2027-03-06", destination="South Goa"
        )
        self.assertEqual(p.days, 5)
        self.assertEqual(rank(p)[0].id, "agonda")
        c = budget_for(BY_ID["agonda"], p)
        self.assertIsNone(c.road_distance)
        self.assertFalse(c.arrival_included)
        for days in (1, 2, 4, 8, 14):
            plan = itinerary_for(BY_ID["gurez"], Preferences(days=days, startCity="Srinagar", transport="Car"))
            self.assertEqual(len(plan.days), days)
            self.assertTrue(all(len(day.activities) >= 4 for day in plan.days))
            self.assertEqual(plan.days[0].activities[0].kind, "transport")
            self.assertEqual(plan.days[-1].activities[-1].kind, "return")
            self.assertTrue(
                all(a.time_slot and a.duration_minutes > 0 for day in plan.days for a in day.activities)
            )
            self.assertTrue(
                all(
                    [a.time for a in day.activities][0] == "Morning"
                    and [a.time for a in day.activities][-1] == "Evening"
                    for day in plan.days
                )
            )

    def test_couple_scaling_two_day_flow_transport_and_practical_budget(self):
        solo = budget_for(
            BY_ID["tirthan"],
            Preferences(party="Solo", travellers=1, days=2, startCity="Delhi", transport="Train", style="budget"),
        )
        couple = budget_for(
            BY_ID["tirthan"],
            Preferences(party="Couple", travellers=2, days=2, startCity="Delhi", transport="Train", style="budget"),
        )
        # Linear per-person modes (Train/Bus/Flight) double cleanly from 1 person (X) to Couple (2X).
        self.assertEqual(couple.local_total, solo.local_total * 2)
        self.assertEqual(couple.arrival, solo.arrival * 2)
        self.assertEqual(couple.total, solo.total * 2)
        self.assertEqual(couple.per_person_total, solo.total)
        self.assertGreaterEqual(couple.practical_budget_total, couple.total)
        self.assertEqual(couple.buffer_amount, couple.practical_budget_total - couple.total)
        self.assertEqual(len(couple.transport_options), 5)
        self.assertIn("2 ×", couple.scaling_note)
        self.assertIn("Couple", couple.scaling_note)

        # Shared-vehicle mode (Car) doubles local costs while sharing 1 car between 2 people.
        solo_car = budget_for(
            BY_ID["tirthan"],
            Preferences(party="Solo", travellers=1, days=2, startCity="Delhi", transport="Car", style="balanced"),
        )
        couple_car = budget_for(
            BY_ID["tirthan"],
            Preferences(party="Couple", travellers=2, days=2, startCity="Delhi", transport="Car", style="balanced"),
        )
        self.assertEqual(couple_car.local_total, solo_car.local_total * 2)
        self.assertEqual(couple_car.arrival, solo_car.arrival)
        self.assertEqual(couple_car.vehicle_count, 1)
        self.assertIn("sharing 1 car", couple_car.scaling_note)

        # Complete 2-day couple itinerary covers transport -> residency -> all 4 stops -> return home.
        plan = itinerary_for(
            BY_ID["tirthan"],
            Preferences(
                party="Couple",
                travellers=2,
                days=2,
                dateMode="month",
                month="April",
                startCity="Delhi",
                transport="Train",
                style="balanced",
                budget=25000,
            ),
        )
        self.assertEqual(plan.season_fit, "ideal")
        self.assertEqual(plan.best_season, BY_ID["tirthan"].season)
        self.assertTrue(plan.residency_name)
        self.assertGreater(plan.residency_nightly_total, 0)
        self.assertEqual(plan.days[0].activities[0].kind, "transport")
        self.assertEqual(plan.days[0].activities[1].kind, "stay")
        self.assertEqual(plan.days[1].activities[-1].kind, "return")
        explored = [a.place for day in plan.days for a in day.activities if a.kind == "explore"]
        self.assertEqual(len(explored), 4)
        self.assertEqual(set(explored), {s.name for s in BY_ID["tirthan"].stops})

    def test_all_parameters_shape_itinerary_and_ranking(self):
        # Typed startCity scores proximity without requiring browser GPS coordinates.
        from_delhi = rank(Preferences(startCity="Delhi", transport="Car", interests=["Mountains"]))
        self.assertIn(from_delhi[0].id, ("tirthan", "binsar"))

        prefs = Preferences(
            party="Family",
            travellers=4,
            days=3,
            dateMode="dates",
            startDate="2027-04-10",
            endDate="2027-04-12",
            interests=["Forests", "Lakes & waterfalls"],
            startCity="Delhi",
            destination="",
            recommend=True,
            transport="Car",
            budget=60000,
            style="balanced",
        )
        plan = itinerary_for(BY_ID["tirthan"], prefs)
        self.assertIn("family", plan.note.lower())
        self.assertIn("4 travellers", plan.note)
        self.assertIn("balanced", plan.note)
        self.assertIn("2027-04-10 to 2027-04-12", plan.note)
        self.assertIn("Car", plan.note)
        self.assertIn("Delhi", plan.note)
        self.assertIn("Forests", plan.note)
        self.assertIn("Delhi", plan.days[0].activities[0].description)
        self.assertIn("car(s)", plan.days[0].activities[0].description)

        # All three styles produce distinct guidance.
        budget_plan = itinerary_for(BY_ID["tirthan"], prefs.model_copy(update={"style": "budget"}))
        premium_plan = itinerary_for(BY_ID["tirthan"], prefs.model_copy(update={"style": "premium"}))
        self.assertNotEqual(
            budget_plan.days[1].activities[0].description,
            plan.days[1].activities[0].description,
        )
        self.assertNotEqual(
            plan.days[1].activities[0].description,
            premium_plan.days[1].activities[0].description,
        )


class AiContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_validated_langgraph_ai_cannot_change_costs_or_pins(self):
        async with httpx.AsyncClient() as client:
            agent = TravelIntelligence(client)
            agent.key = "openrouter-test-token"
            d, p = BY_ID["binsar"], Preferences(days=2)
            base = itinerary_for(d, p)
            rewritten = {
                "days": [
                    {
                        "day": day.day,
                        "title": "A personal chapter",
                        "activities": [
                            {
                                "id": a.id,
                                "title": "An unhurried morning",
                                "description": "Take the permitted forest path with your local guide.",
                                "lat": 0,
                                "lng": 0,
                            }
                            for a in day.activities
                        ],
                    }
                    for day in base.days
                ],
                "budget": {"total": 1},
            }
            agent._ask = AsyncMock(return_value=json.dumps(rewritten))
            result = await agent.itinerary(d, p)
            self.assertEqual(result.mode, "ai-assisted")
            self.assertIn("OpenRouter & LangGraph", result.note)
            self.assertEqual(result.budget, base.budget)
            self.assertEqual(result.days[0].activities[0].lat, base.days[0].activities[0].lat)
            rewritten["days"][1]["activities"][0]["id"] = "unknown-activity"
            agent._ask = AsyncMock(return_value=json.dumps(rewritten))
            self.assertEqual(await agent.itinerary(d, p), base)

    async def test_openrouter_request_format_and_chat_graph(self):
        captured = {}

        async def mock_openrouter(request: httpx.Request):
            captured["url"] = str(request.url)
            captured["auth"] = request.headers.get("authorization")
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "Consider Tirthan Valley for your family road trip from Delhi.",
                            }
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(mock_openrouter)) as client:
            agent = TravelIntelligence(client)
            agent.key = "sk-or-test-key"
            reply = await agent.chat(
                ChatRequest(
                    message="Best quiet place for us?",
                    preferences=Preferences(party="Family", travellers=4, startCity="Delhi", transport="Car"),
                )
            )
            self.assertTrue(captured["url"].endswith("/chat/completions"))
            self.assertEqual(captured["auth"], "Bearer sk-or-test-key")
            self.assertEqual(reply.mode, "ai")
            self.assertIn("tirthan", reply.destination_ids)
            sent_payload = json.loads(captured["body"]["messages"][1]["content"])
            self.assertEqual(sent_payload["parameters"]["party"], "Family")
            self.assertEqual(sent_payload["parameters"]["startCity"], "Delhi")
            self.assertEqual(sent_payload["parameters"]["transport"], "Car")

    async def test_provider_failure_is_not_presented_as_ai(self):
        async def offline(request):
            return httpx.Response(503, json={"error": "unavailable"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(offline)) as client:
            agent = TravelIntelligence(client)
            agent.key = "offline-test-token"
            result = await agent.recommendations(Preferences())
            self.assertEqual(result.mode, "curated")
            self.assertEqual(len(result.recommendations), 4)
            self.assertEqual(
                await agent.itinerary(BY_ID["tirthan"], Preferences()),
                itinerary_for(BY_ID["tirthan"], Preferences()),
            )
            chat = await agent.chat(ChatRequest(message="A 5-day bike trip under ₹12000 for friends"))
            self.assertEqual(chat.mode, "curated")
            self.assertTrue(len(chat.destination_ids) > 0)

    async def test_deep_two_stage_analysis_and_json_mode_retry(self):
        d, p = BY_ID["tirthan"], Preferences(party="Couple", travellers=2, days=2, startCity="Delhi", transport="Train")
        base = itinerary_for(d, p)
        seen_calls = []

        async def mock_openrouter(request: httpx.Request):
            body = json.loads(request.content)
            seen_calls.append(body)
            # First call simulates a model that rejects response_format; second call succeeds.
            if len(seen_calls) == 1:
                return httpx.Response(400, json={"error": "response_format not supported"})
            if len(seen_calls) == 2:
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "message": {
                                    "content": (
                                        "<think>Checking train timing and couple pace.</think>"
                                        + json.dumps(
                                            {
                                                "pacingStrategy": "Keep Day 1 gentle after the train arrival from Delhi.",
                                                "transportLogistics": "Train is the lowest-cost balanced option at ~₹2,002 round trip.",
                                                "budgetAdvice": "Reserve the buffer for local Aut-to-Gushaini taxis.",
                                            }
                                        )
                                    )
                                }
                            }
                        ]
                    },
                )
            if len(seen_calls) == 3:
                rewritten = {
                    "days": [
                        {
                            "day": day.day,
                            "title": f"Thoughtful Day {day.day}",
                            "activities": [
                                {
                                    "id": a.id,
                                    "title": a.title,
                                    "description": f"{a.description} Tailored for your unhurried couple pace.",
                                }
                                for a in day.activities
                            ],
                        }
                        for day in base.days
                    ]
                }
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": json.dumps(rewritten)}}]},
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "analysis": "Tirthan Valley balances mountain calm with affordable Delhi train access.",
                                        "rankedIds": ["tirthan", "binsar", "orchha", "agonda"],
                                        "reasons": {"tirthan": "Best value and shortest train transfer from Delhi."},
                                    }
                                )
                            }
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(mock_openrouter)) as client:
            agent = TravelIntelligence(client)
            agent.key = "sk-or-deep-test"
            plan = await agent.itinerary(d, p)
            self.assertEqual(plan.mode, "ai-assisted")
            self.assertEqual(plan.budget, base.budget)
            self.assertIn("Strategy insight:", plan.note)
            self.assertIn("Train is the lowest-cost", plan.note)
            self.assertIn("response_format", seen_calls[0])
            self.assertNotIn("response_format", seen_calls[1])
            sent_writer_payload = json.loads(seen_calls[2]["messages"][1]["content"])
            self.assertIsNotNone(sent_writer_payload["strategyAnalysis"])
            self.assertEqual(
                plan.days[0].activities[0].time_slot, base.days[0].activities[0].time_slot
            )

            recs = await agent.recommendations(p)
            self.assertEqual(recs.mode, "ai-assisted")
            self.assertEqual(recs.recommendations[0].destination.id, "tirthan")
            self.assertIn("AI analysis via OpenRouter & LangGraph:", recs.note)
            self.assertIn("Top pick:", recs.note)
            self.assertEqual(len(recs.recommendations), 4)
