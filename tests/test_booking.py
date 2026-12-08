import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from threading import Barrier
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit, urlunsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import redirect

from app import create_app
from app.appointments import available_starts, parse_hours, reserved_units
from app.extensions import mongo
from app.notifications import deliver_due_emails, now_utc


PASSWORD = "a-long-test-password"
ARTIST_EMAIL = "artist@example.com"
TEST_URI = os.getenv("STUDIO_TEST_MONGO_URI")


class ScheduleTests(unittest.TestCase):
    def test_hours_normalize_and_merge_adjacent_intervals(self):
        self.assertEqual(parse_hours("13:00-17:00, 09:00-12:00, 12:00-13:00"), [["09:00", "17:00"]])
        self.assertEqual(parse_hours(""), [])
        for value in ("09:00-12:00, 11:00-14:00", "17:00-09:00", "09:15:30-17:00", "bad"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_hours(value)

    def test_reservation_covers_service_duration_and_excludes_endpoint(self):
        start = datetime(2030, 1, 1, 9, tzinfo=UTC)
        self.assertEqual(len(list(reserved_units(start, start + timedelta(minutes=40)))), 3)
        self.assertNotIn(start + timedelta(minutes=45), reserved_units(start, start + timedelta(minutes=45)))


@unittest.skipUnless(TEST_URI, "Set STUDIO_TEST_MONGO_URI to run the MongoDB integration tests")
class BookingIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.database_name = "lash_studio_tests_" + uuid4().hex
        uri = urlsplit(TEST_URI)
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "local-test-signing-key",
            "MONGO_URI": urlunsplit(uri._replace(path="/" + self.database_name)),
            "STUDIO_TIME_ZONE": "Africa/Lagos",
            "SESSION_COOKIE_SECURE": False,
            "APP_BASE_URL": "http://localhost",
            "STUDIO_CONTACT_EMAIL": ARTIST_EMAIL,
            "STUDIO_NOTIFICATION_EMAIL": ARTIST_EMAIL,
            "GOOGLE_CLIENT_ID": "test-google-client",
            "GOOGLE_CLIENT_SECRET": "test-google-secret",
            "RESEND_API_KEY": "",
            "MAIL_FROM": "",
        })
        self.addCleanup(self.clean_database, mongo.cx)
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["create-artist", "--name", "Lash Artist", "--email", ARTIST_EMAIL],
                               input=f"{PASSWORD}\n{PASSWORD}\n")
        self.assertEqual(result.exit_code, 0, result.output or str(result.exception))
        zone = ZoneInfo("Africa/Lagos")
        self.day = now_utc().astimezone(zone).date() + timedelta(days=3)
        self.start = datetime.combine(self.day, time(10), zone).astimezone(UTC)
        self.service = {
            "name": "Soft volume", "description": "Airy finish.", "duration_minutes": 60, "active": True,
        }
        mongo.db.lash_styles.insert_one(self.service)
        mongo.db.studio.insert_one({
            "_id": "schedule",
            "weekly": {str(self.day.weekday()): [["09:00", "12:00"], ["13:00", "17:00"]]},
        })

    def clean_database(self, connection):
        connection.drop_database(self.database_name)
        connection.close()

    def csrf(self, client, location):
        response = client.get(location, follow_redirects=True)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        return match.group(1).decode()

    def post(self, client, location, source, **data):
        return client.post(location, data={**data, "csrf_token": self.csrf(client, source)})

    def mail_link(self, email, action):
        user = mongo.db.users.find_one({"email": email})
        job = [job for job in user["notifications"] if action in job["subject"]][-1]
        return urlsplit(job["text"].splitlines()[-1]).path

    def login(self, client, email, password=PASSWORD):
        return self.post(client, "/sign-in", "/sign-in", email=email, password=password)

    def customer(self, email="customer@example.com"):
        client = self.app.test_client()
        response = self.post(client, "/sign-up", "/sign-up", email=email, password=PASSWORD, name="Customer")
        self.assertEqual(response.status_code, 302)
        link = self.mail_link(email, "Verify")
        self.assertFalse(mongo.db.users.find_one({"email": email})["verified"])
        self.assertEqual(self.post(client, link, link).status_code, 302)
        self.assertEqual(self.login(client, email).location, "/book")
        return client

    def artist(self):
        client = self.app.test_client()
        self.assertEqual(self.login(client, ARTIST_EMAIL).location, "/admin/")
        return client

    def request_slot(self, client, start=None):
        selection = f"/book?service={self.service['_id']}&day={self.day}"
        return self.post(client, "/book", selection, service=str(self.service["_id"]),
                         day=str(self.day), start=(start or self.start).isoformat(), duration="60")

    def test_customer_can_sign_out_from_booking_and_public_pages(self):
        customer = self.customer()
        for path in ("/book", "/", "/appointments"):
            with self.subTest(path=path):
                response = customer.get(path)
                self.assertIn(b'class="nav-sign-out" method="post" action="/sign-out"', response.data)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(customer.post("/sign-out").status_code, 400)
        self.assertEqual(self.post(customer, "/sign-out", "/book").location, "/")
        self.assertEqual(customer.get("/book").location, "/sign-in")
        self.assertNotIn(b'class="nav-sign-out"', customer.get("/").data)
        self.assertEqual(self.login(customer, ARTIST_EMAIL).location, "/admin/")

    def test_artist_approves_and_customer_controls_only_their_own_appointment(self):
        customer = self.customer()
        artist = self.artist()
        stranger = self.customer("other@example.com")

        self.assertEqual(customer.get("/admin/").status_code, 403)
        self.assertEqual(customer.post("/book").status_code, 400)
        self.assertEqual(self.request_slot(customer).location, "/appointments")
        appointment = mongo.db.appointments.find_one()
        self.assertEqual(appointment["status"], "pending")
        self.assertEqual({job["to"] for job in appointment["notifications"]},
                         {ARTIST_EMAIL, "customer@example.com"})
        self.assertEqual(self.request_slot(stranger).status_code, 409)
        self.assertNotIn(b"Soft volume", stranger.get("/appointments").data)
        self.assertEqual(self.post(stranger, f"/appointments/{appointment['_id']}/cancel",
                                   "/appointments").status_code, 404)

        self.assertIn(b"customer@example.com", artist.get("/admin/").data)
        self.assertEqual(self.post(artist, f"/admin/appointments/{appointment['_id']}/accept",
                                   "/admin/").location, "/admin/")
        self.assertIn(b"Confirmed", customer.get("/appointments").data)
        self.assertEqual(self.post(customer, f"/appointments/{appointment['_id']}/cancel",
                                   "/appointments").location, "/appointments")
        appointment = mongo.db.appointments.find_one({"_id": appointment["_id"]})
        self.assertEqual(appointment["status"], "cancelled")
        self.assertNotIn("reserved_units", appointment)
        self.assertEqual(self.request_slot(stranger).status_code, 302)

    def test_concurrent_overlapping_requests_cannot_both_win(self):
        first = self.customer()
        second = self.customer("second@example.com")
        barrier = Barrier(2)

        def simultaneous_availability(*args):
            starts = available_starts(*args)
            barrier.wait(timeout=10)
            return starts

        with patch("app.appointments.available_starts", side_effect=simultaneous_availability):
            with ThreadPoolExecutor(2) as pool:
                results = [
                    pool.submit(self.request_slot, first, self.start),
                    pool.submit(self.request_slot, second, self.start + timedelta(minutes=30)),
                ]
                self.assertEqual(sorted(result.result(timeout=15).status_code for result in results), [302, 409])
        self.assertEqual(mongo.db.appointments.count_documents({}), 1)

    def test_hours_closures_and_service_updates_keep_original_appointments(self):
        artist = self.artist()
        customer = self.customer()
        response = self.post(artist, "/admin/hours", "/admin/hours",
                             **{f"day_{self.day.weekday()}": "09:00-12:00, 13:00-15:00"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.request_slot(customer, self.start + timedelta(hours=1, minutes=15)).status_code, 409)
        self.assertEqual(self.request_slot(customer).status_code, 302)
        service_path = f"/admin/services/{self.service['_id']}"
        self.assertEqual(self.post(artist, service_path, service_path, name="Soft volume extended",
                                   description="Airy finish.", duration_minutes="90", active="true").status_code, 302)
        self.assertEqual(self.post(artist, "/admin/hours/closures", "/admin/hours",
                                   day=str(self.day), action="add").status_code, 302)
        booking = mongo.db.appointments.find_one()
        self.assertEqual(booking["service_name"], "Soft volume")
        self.assertEqual(booking["end_at"] - booking["start_at"], timedelta(hours=1))
        selection = f"/book?service={self.service['_id']}&day={self.day}"
        self.assertIn(b"No times are available", customer.get(selection).data)
        self.assertEqual(self.post(artist, "/admin/hours/closures", "/admin/hours",
                                   day=str(self.day), action="remove").status_code, 302)
        self.assertNotIn(b"No times are available", customer.get(selection).data)

    def test_expired_hold_releases_time_and_cannot_be_accepted(self):
        customer = self.customer()
        artist = self.artist()
        self.request_slot(customer)
        booking = mongo.db.appointments.find_one()
        mongo.db.appointments.update_one({"_id": booking["_id"]}, {"$set": {"expires_at": now_utc() - timedelta(seconds=1)}})
        result = self.app.test_cli_runner().invoke(args=["process-studio-jobs"])
        self.assertEqual(result.exit_code, 0, result.output or str(result.exception))
        self.assertEqual(self.post(artist, f"/admin/appointments/{booking['_id']}/accept",
                                   "/admin/").status_code, 302)
        updated = mongo.db.appointments.find_one({"_id": booking["_id"]})
        self.assertEqual(updated["status"], "expired")
        self.assertNotIn("reserved_units", updated)
        self.assertIn("Request expired", updated["notifications"][-1]["subject"])
        self.assertEqual(self.request_slot(customer).status_code, 302)

    def test_decline_and_withdraw_each_release_the_requested_time(self):
        customer = self.customer()
        artist = self.artist()
        self.assertEqual(self.request_slot(customer).status_code, 302)
        booking = mongo.db.appointments.find_one({"status": "pending"})
        self.post(artist, f"/admin/appointments/{booking['_id']}/decline", "/admin/")
        self.assertEqual(mongo.db.appointments.find_one({"_id": booking["_id"]})["status"], "declined")
        self.assertEqual(self.request_slot(customer).status_code, 302)

        booking = mongo.db.appointments.find_one({"status": "pending"})
        self.post(customer, f"/appointments/{booking['_id']}/cancel", "/appointments")
        updated = mongo.db.appointments.find_one({"_id": booking["_id"]})
        self.assertEqual(updated["status"], "cancelled")
        self.assertEqual(updated["notifications"][-1]["to"], ARTIST_EMAIL)
        self.assertEqual(self.request_slot(customer).status_code, 302)

    def test_confirmed_cancellation_cutoff_and_artist_cancellation(self):
        customer = self.customer()
        artist = self.artist()
        self.request_slot(customer)
        booking = mongo.db.appointments.find_one()
        self.post(artist, f"/admin/appointments/{booking['_id']}/accept", "/admin/")
        appointment_window = booking["start_at"] - timedelta(hours=23)
        with patch("app.routes.booking.now_utc", return_value=appointment_window):
            self.assertNotIn(b"Cancel appointment", customer.get("/appointments").data)
            self.post(customer, f"/appointments/{booking['_id']}/cancel", "/appointments")
        self.assertEqual(mongo.db.appointments.find_one()["status"], "confirmed")
        self.post(artist, f"/admin/appointments/{booking['_id']}/cancel", "/admin/")
        self.assertEqual(mongo.db.appointments.find_one()["status"], "cancelled")

    def test_password_reset_is_single_use_and_invalidates_old_sessions(self):
        customer = self.customer()
        recovery = self.app.test_client()
        self.post(recovery, "/forgot-password", "/forgot-password", email="customer@example.com")
        link = self.mail_link("customer@example.com", "Reset")
        response = self.post(recovery, link, link, password="another-long-password")
        self.assertEqual(response.location, "/sign-in")
        self.assertEqual(recovery.get(link).status_code, 400)
        self.assertEqual(customer.get("/appointments").location, "/sign-in")
        self.assertEqual(self.login(recovery, "customer@example.com", "another-long-password").location, "/book")

    def test_google_requires_explicit_link_for_an_existing_account(self):
        customer = self.customer("customer@gmail.com")
        guest = self.app.test_client()
        google = Mock()
        google.authorize_redirect.side_effect = lambda callback, state: redirect("https://accounts.example.com/auth")
        google.authorize_access_token.return_value = {"userinfo": {
            "sub": "google-identity", "email": "customer@gmail.com", "email_verified": True, "name": "Customer",
        }}
        self.app.extensions["studio_google"] = google

        self.post(guest, "/auth/google", "/sign-in")
        state = google.authorize_redirect.call_args.kwargs["state"]
        self.assertEqual(guest.get("/auth/google/callback?state=wrong").location, "/sign-in")
        google.authorize_access_token.assert_not_called()
        self.assertEqual(guest.get(f"/auth/google/callback?state={state}").location, "/sign-in")
        self.assertNotIn("google_sub", mongo.db.users.find_one({"email": "customer@gmail.com"}))

        self.post(customer, "/auth/google/link", "/appointments")
        state = google.authorize_redirect.call_args.kwargs["state"]
        self.assertEqual(customer.get(f"/auth/google/callback?state={state}").location, "/appointments")
        self.post(guest, "/auth/google", "/sign-in")
        state = google.authorize_redirect.call_args.kwargs["state"]
        self.assertEqual(guest.get(f"/auth/google/callback?state={state}").location, "/book")
        self.assertEqual(mongo.db.users.count_documents({"email": "customer@gmail.com"}), 1)

    def test_google_authorization_redirect_uses_state_nonce_and_pkce(self):
        google = self.app.extensions["studio_google"]
        google.server_metadata.update({
            "_loaded_at": True,
            "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
        })
        response = self.post(self.app.test_client(), "/auth/google", "/sign-in")
        destination = urlsplit(response.location)
        parameters = parse_qs(destination.query)
        self.assertEqual(destination.netloc, "accounts.google.com")
        self.assertEqual(parameters["redirect_uri"], ["http://localhost/auth/google/callback"])
        self.assertEqual(parameters["code_challenge_method"], ["S256"])
        for parameter in ("state", "nonce", "code_challenge"):
            self.assertTrue(parameters[parameter][0])

    def test_email_retry_does_not_change_booking_or_duplicate_a_sent_job(self):
        customer = self.customer()
        self.request_slot(customer)
        self.app.config.update(RESEND_API_KEY="test", MAIL_FROM="booking@example.com")
        # Deliver only appointment mail in this test.
        mongo.db.users.update_many({}, {"$unset": {"notifications": ""}})
        error = HTTPError("https://api.resend.com/emails", 429, "rate limited", {}, None)
        with self.app.app_context(), patch("app.notifications.resend", side_effect=[error, None, None]) as send:
            self.assertEqual(deliver_due_emails(), 2)
            failed = mongo.db.appointments.find_one()["notifications"][0]
            self.assertEqual(failed["state"], "pending")
            mongo.db.appointments.update_one(
                {"notifications._id": failed["_id"]}, {"$set": {"notifications.$.next_attempt": now_utc()}}
            )
            self.assertEqual(deliver_due_emails(), 1)
            self.assertEqual(deliver_due_emails(), 0)
            self.assertEqual(send.call_args_list[0].args[0]["_id"], send.call_args_list[2].args[0]["_id"])
        booking = mongo.db.appointments.find_one()
        self.assertEqual(booking["status"], "pending")
        self.assertTrue(all(job["state"] == "sent" and "text" not in job for job in booking["notifications"]))
