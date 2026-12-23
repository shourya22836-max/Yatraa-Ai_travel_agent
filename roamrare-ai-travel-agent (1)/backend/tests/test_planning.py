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
            plan = itinerary_for(BY_ID["gurez"], Preferences(days=days))
            self.assertEqual(len(plan.days), days)
            self.assertTrue(
                all(
                    [a.time for a in day.activities] == ["Morning", "Afternoon", "Evening"]
                    for day in plan.days
                )
            )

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
