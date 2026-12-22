import json
import unittest
from unittest.mock import AsyncMock

import httpx

from backend.intelligence import TravelIntelligence
from backend.models import Preferences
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


class AiContractTests(unittest.IsolatedAsyncioTestCase):
    async def test_validated_ai_cannot_change_costs_or_pins(self):
        async with httpx.AsyncClient() as client:
            agent = TravelIntelligence(client)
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
            self.assertEqual(result.budget, base.budget)
            self.assertEqual(result.days[0].activities[0].lat, base.days[0].activities[0].lat)
            rewritten["days"][1]["activities"][0]["id"] = "unknown-activity"
            agent._ask = AsyncMock(return_value=json.dumps(rewritten))
            self.assertEqual(await agent.itinerary(d, p), base)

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
