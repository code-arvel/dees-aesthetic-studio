import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bson import ObjectId
from pymongo.errors import AutoReconnect

from app import create_app
from app.extensions import mongo


class LashRoutesTests(unittest.TestCase):
    def setUp(self):
        self.collection = Mock()
        self.collection.find.return_value = []
        self.collection.insert_one.return_value = SimpleNamespace(inserted_id=ObjectId())
        patcher = patch.object(mongo, "init_app")
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(mongo, "db", SimpleNamespace(lash_styles=self.collection))
        patcher.start()
        self.addCleanup(patcher.stop)

        self.app = create_app({
            "TESTING": True,
            "LASH_ADMIN_TOKEN": "test-admin-token",
            "BOOKING_URL": "",
        })
        self.client = self.app.test_client()
        self.admin_headers = {"Authorization": "Bearer test-admin-token"}
        self.style = {"name": "Soft volume", "description": "An airy finish.", "active": True}

    def test_home_links_to_catalog_and_catalog_links_to_home_experience(self):
        home = self.client.get("/")
        catalog = self.client.get("/lashes")

        self.assertEqual(home.status_code, 200)
        self.assertEqual(catalog.status_code, 200)
        self.assertIn(b'href="/lashes">Explore lash styles', home.data)
        self.assertIn(b'href="/#experience"', catalog.data)

    def test_booking_uses_configured_destination_on_both_pages(self):
        self.app.config["BOOKING_URL"] = "https://example.com/studio/book"
        for path in ("/", "/lashes"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertIn(b'href="https://example.com/studio/book">Start booking', response.data)

    def test_booking_keeps_original_buttons_when_unconfigured(self):
        for path in ("/", "/lashes"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertIn(b'href="#booking">Booking', response.data)
                self.assertIn(b'href="#booking">Book a visit', response.data)
                self.assertIn(b'href="#">Start booking', response.data)
                self.assertNotIn(b"Online booking is currently unavailable.", response.data)
        self.assertIn(b'href="#booking">Book an appointment', self.client.get("/").data)

    def test_html_and_json_catalogs_query_active_styles(self):
        lash = {**self.style, "_id": ObjectId(), "description": "<b>An airy finish</b>"}
        self.collection.find.return_value = [lash]

        html = self.client.get("/lashes")
        json = self.client.get("/api/lashes")

        self.assertEqual(html.status_code, 200)
        self.assertIn(b"Soft volume", html.data)
        self.assertIn(b"&lt;b&gt;An airy finish&lt;/b&gt;", html.data)
        self.assertEqual(json.status_code, 200)
        self.assertEqual(json.get_json(), {"lashes": [{**lash, "_id": str(lash["_id"])}]})
        self.assertEqual(self.collection.find.call_count, 2)
        self.collection.find.assert_called_with({"active": True})

    def test_empty_catalog(self):
        self.assertIn(b"No lash styles are listed yet.", self.client.get("/lashes").data)
        self.assertEqual(self.client.get("/api/lashes").get_json(), {"lashes": []})

    def test_creation_requires_a_valid_admin_bearer_token(self):
        for header in ("", "Bearer wrong", "Basic test-admin-token"):
            with self.subTest(header=header):
                response = self.client.post(
                    "/api/lashes", json=self.style, headers={"Authorization": header}
                )
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")
        self.collection.insert_one.assert_not_called()

    def test_creation_is_disabled_without_configured_token(self):
        self.app.config["LASH_ADMIN_TOKEN"] = ""
        response = self.client.post("/api/lashes", json=self.style, headers=self.admin_headers)
        self.assertEqual(response.status_code, 503)
        self.collection.insert_one.assert_not_called()

    def test_creation_validates_json_object_and_field_types(self):
        invalid_bodies = (
            "[1]", "null", '"string"', "true", "1", "{", "{}",
            '{"name":" ", "description":"An airy finish.", "active":true}',
            '{"name":"Soft volume", "description":" ", "active":true}',
            '{"name":"Soft volume", "description":"An airy finish.", "active":1}',
        )
        for body in invalid_bodies:
            with self.subTest(body=body):
                response = self.client.post(
                    "/api/lashes", data=body, content_type="application/json",
                    headers=self.admin_headers,
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())
        self.collection.insert_one.assert_not_called()

    def test_admin_can_create_a_trimmed_style_with_inactive_status(self):
        style = {**self.style, "active": False}
        response = self.client.post(
            "/api/lashes",
            json={**style, "name": "  Soft volume ", "description": " An airy finish.  "},
            headers=self.admin_headers,
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["lash"], {
            **style, "_id": str(self.collection.insert_one.return_value.inserted_id)
        })
        self.collection.insert_one.assert_called_once_with(style)

    def test_database_outages_are_logged_and_return_service_unavailable(self):
        self.collection.find.side_effect = AutoReconnect("database connection failed")
        self.collection.insert_one.side_effect = AutoReconnect("database connection failed")
        with self.assertLogs(self.app.logger, level="ERROR") as logs:
            catalog = self.client.get("/lashes")
            listing = self.client.get("/api/lashes")
            creation = self.client.post(
                "/api/lashes", json=self.style, headers=self.admin_headers
            )

        self.assertEqual(catalog.status_code, 503)
        self.assertIn(b"Lash styles are temporarily unavailable.", catalog.data)
        self.assertNotIn(b"No lash styles are listed yet.", catalog.data)
        for response in (listing, creation):
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.get_json(), {"error": "Lash styles are temporarily unavailable"})
        self.assertEqual(len(logs.records), 3)
        self.assertTrue(all(record.exc_info for record in logs.records))
