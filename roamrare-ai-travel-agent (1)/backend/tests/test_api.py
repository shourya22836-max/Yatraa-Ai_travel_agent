"""Integration checks run against the real FastAPI app and PostgreSQL repository.
Tests use private, disposable sessions and remove the records they create.
"""

import asyncio
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import Preferences
from backend.planning import BY_ID, itinerary_for
from backend.security import COOKIE
from backend.storage import Repository


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = patch.dict(
            os.environ, {"OPENROUTER_API_KEY": "", "ROAMRARE_COOKIE_SECURE": "true", "ROAMRARE_PUBLIC_ORIGIN": ""}
        )
        cls.settings.start()
        cls.client = TestClient(app, base_url="https://testserver")
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.settings.stop()

    def setUp(self):
        self.client.cookies.clear()

    def test_health_and_documentation(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json(), {"ok": True, "backend": "fastapi", "database": "connected"})
        self.assertEqual(res.headers["x-roamrare-backend"], "FastAPI")
        self.assertIn("/api/trips", self.client.get("/api/openapi.json").json()["paths"])
        self.assertIn("SwaggerUIBundle", self.client.get("/api/docs").text)

    def test_cookie_and_catalog(self):
        res = self.client.get("/api/saved")
        self.assertEqual(res.json(), {"ids": []})
        cookie = res.headers["set-cookie"].lower()
        for value in (COOKIE, "httponly", "secure", "samesite=lax", "path=/"):
            self.assertIn(value, cookie)
        self.assertEqual(len(self.client.get("/api/destinations").json()), 8)
        self.assertEqual(
            self.client.get("/api/destinations", params={"tag": "beaches"}).json()[0]["id"], "agonda"
        )
        self.assertEqual(self.client.get("/api/destinations/no-such-place").status_code, 404)
        caps = self.client.get("/api/recommendations").json()
        self.assertFalse(caps["aiAvailable"])
        self.assertEqual(caps["provider"], "openrouter")
        self.assertEqual(caps["orchestrator"], "langgraph")

    def test_saved_place_idempotency_and_isolation(self):
        for _ in range(2):
            self.assertEqual(
                self.client.post("/api/saved", json={"destinationId": "ziro"}).json(), {"saved": True}
            )
        self.assertEqual(self.client.get("/api/saved").json()["ids"], ["ziro"])
        self.assertEqual(
            self.client.get("/api/saved", headers={"cookie": f"{COOKIE}={uuid4()}"}).json()["ids"], []
        )
        self.assertEqual(
            self.client.request("DELETE", "/api/saved", json={"destinationId": "ziro"}).json(),
            {"saved": False},
        )
        self.assertEqual(self.client.get("/api/saved").json()["ids"], [])

    def test_validation_and_same_origin_guards(self):
        for data in (
            {"days": 0},
            {"budget": -1},
            {"travellers": 100},
            {"style": "unrecognized"},
            {"dateMode": "dates", "startDate": "2027-05-10", "endDate": "2027-05-01"},
            {"coordinates": {"lat": 100, "lng": 70}},
        ):
            response = self.client.post("/api/recommendations", json=data)
            self.assertEqual(response.status_code, 422, response.text)
            self.assertIn("error", response.json())
        self.assertEqual(self.client.post("/api/chat", json={"message": " "}).status_code, 422)
        self.assertEqual(
            self.client.post(
                "/api/saved",
                json={"destinationId": "agonda"},
                headers={"origin": "https://unrelated.example"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/chat", content="x" * 66000, headers={"content-type": "application/json"}
            ).status_code,
            413,
        )
        self.assertEqual(
            self.client.post(
                "/api/chat", content="not json", headers={"content-type": "text/plain"}
            ).status_code,
            415,
        )
        self.assertEqual(self.client.post("/api/saved", json={"destinationId": "unknown"}).status_code, 404)

    def test_matching_and_contextual_chat(self):
        match = self.client.post(
            "/api/recommendations",
            json={
                "destination": "Paris",
                "startCity": "Unmapped city",
                "interests": ["Beaches"],
                "dateMode": "dates",
                "startDate": "2027-04-01",
                "endDate": "2027-04-03",
            },
        )
        self.assertEqual(match.status_code, 200, match.text)
        data = match.json()
        self.assertEqual(data["preferences"]["days"], 3)
        self.assertEqual(data["mode"], "curated")
        self.assertIn("not “Paris”", data["note"])
        self.assertEqual(len(data["recommendations"]), 4)
        self.assertFalse(data["recommendations"][0]["arrivalIncluded"])
        res = self.client.post(
            "/api/chat", json={"message": "How do I reach this place by bus?", "destinationId": "tirthan"}
        )
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["mode"], "curated")
        self.assertIn(BY_ID["tirthan"].access, res.json()["message"])

    def test_trip_create_edit_replan_delete_and_isolation(self):
        res = self.client.post(
            "/api/trips",
            json={
                "destinationId": "tirthan",
                "preferences": {
                    "days": 3,
                    "party": "Solo",
                    "travellers": 1,
                    "startCity": "Delhi",
                    "style": "budget",
                    "transport": "Car",
                },
            },
        )
        self.assertEqual(res.status_code, 201, res.text)
        trip = res.json()["trip"]
        trip_id = trip["id"]
        self.assertNotIn("sessionId", trip)
        try:
            self.assertEqual(len(trip["itinerary"]["days"]), 3)
            self.assertEqual(trip["itinerary"]["mode"], "curated")
            edit = self.client.patch(
                "/api/trips",
                json={
                    "id": trip_id,
                    "action": "edit",
                    "activityId": "0-morning",
                    "description": "Enjoy a quiet local breakfast.",
                },
            )
            self.assertEqual(edit.status_code, 200, edit.text)
            self.assertEqual(
                self.client.get("/api/trips").json()["trips"][0]["itinerary"]["days"][0]["activities"][0][
                    "description"
                ],
                "Enjoy a quiet local breakfast.",
            )
            other = {"cookie": f"{COOKIE}={uuid4()}"}
            self.assertEqual(self.client.get("/api/trips", headers=other).json(), {"trips": []})
            self.assertEqual(
                self.client.patch(
                    "/api/trips", headers=other, json={"id": trip_id, "action": "style", "style": "premium"}
                ).status_code,
                404,
            )
            self.assertEqual(
                self.client.request("DELETE", "/api/trips", headers=other, json={"id": trip_id}).status_code,
                404,
            )
            premium = self.client.patch(
                "/api/trips", json={"id": trip_id, "action": "style", "style": "premium"}
            )
            self.assertEqual(premium.status_code, 200, premium.text)
            self.assertGreater(
                premium.json()["trip"]["itinerary"]["budget"]["total"], trip["itinerary"]["budget"]["total"]
            )
            self.assertEqual(
                self.client.get("/api/trips").json()["trips"][0]["preferences"]["style"], "premium"
            )
        finally:
            self.assertEqual(
                self.client.request("DELETE", "/api/trips", json={"id": trip_id}).status_code, 200
            )
        self.assertEqual(self.client.get("/api/trips").json()["trips"], [])

    def test_pre_migration_record_and_cookie_are_compatible(self):
        # Seed the legacy JSON shape (no mode; nullable road distance) via Drizzle.
        session, trip_id = str(uuid4()), str(uuid4())
        prefs = Preferences()
        old_plan = itinerary_for(BY_ID["ziro"], prefs).model_dump(by_alias=True, mode="json")
        old_plan.pop("mode")

        async def insert_old_record():
            store = Repository()
            try:
                await store.call(
                    "trips.create",
                    session,
                    id=trip_id,
                    destinationId="ziro",
                    title="A saved Ziro adventure",
                    preferences=prefs.wire(),
                    itinerary=old_plan,
                )
            finally:
                await store.close()

        asyncio.run(insert_old_record())
        headers = {"cookie": f"{COOKIE}={session}"}
        try:
            res = self.client.get("/api/trips", headers=headers)
            self.assertEqual(res.status_code, 200, res.text)
            self.assertEqual(res.json()["trips"][0]["id"], trip_id)
            self.assertIsNone(res.json()["trips"][0]["itinerary"]["budget"]["roadDistance"])
            self.assertEqual(
                self.client.patch(
                    "/api/trips",
                    headers=headers,
                    json={
                        "id": trip_id,
                        "action": "edit",
                        "activityId": "0-morning",
                        "description": "A new note on an existing trip.",
                    },
                ).status_code,
                200,
            )
        finally:
            self.client.request("DELETE", "/api/trips", headers=headers, json={"id": trip_id})
