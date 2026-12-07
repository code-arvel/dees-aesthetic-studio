# Development guide

## Follow a booking

1. A visitor clicks **Book an appointment**. Flask sends guests to sign in and prompts customers with unverified email addresses to verify first.
2. The customer chooses a service and date. The booking module offers start times in the studio’s time zone at 15-minute intervals. It applies the 24-hour notice period and 30-day booking window, then checks weekly hours, closures, the service duration, and reserved times.
3. Submitting a request repeats the availability check. MongoDB enforces unique reservation units across appointments, so simultaneous requests for overlapping times cannot both succeed. A request holds its time for 24 hours.
4. The artist’s response updates the booking and queues customer email in the same MongoDB document. Declined, withdrawn, cancelled, and expired requests release their reserved units. A confirmed appointment can be cancelled online by the customer until 24 hours before it starts.
5. The background job expires pending requests and sends due email. The appointment record remains available in the app when email delivery fails. Retry attempts reuse the same delivery identifier. Delivery failures appear in the worker logs.

Start with [the booking routes](../app/routes/booking.py), then follow [the scheduling functions](../app/appointments.py) and [the email worker](../app/notifications.py). The existing `lash_styles` collection powers the public catalog and the booking service list. A service must be active and have a duration to appear in the booking form.

## Verify accounts during development

Use a sandbox sender or a dedicated development MongoDB database. Without email credentials, the worker leaves messages queued. You can retrieve a verification link for your own local test account with `mongosh` or the MongoDB shell inside the Compose container.

```sh
docker compose exec mongodb mongosh lash_studio --quiet --eval '
  const user = db.users.findOne({email: "test@example.com"});
  if (user) print(user.notifications.findLast(job => job.subject.startsWith("Verify"))?.text);
'
```

Use the database name from `MONGO_URI` and the email you registered with. Exercise this flow on a local test account only. Queued verification and reset messages contain private one-time links.

## Set up staging

1. Run the Flask app behind HTTPS with a production WSGI server and a separate MongoDB database. On a host with a reverse proxy on the same machine, run `gunicorn --bind 127.0.0.1:8000 main:app` and forward the public HTTPS scheme and host. Use restricted database access and assign a backup schedule.
2. Set `APP_BASE_URL` to the staging origin. Create a Google OAuth web client and register `<APP_BASE_URL>/auth/google/callback` as an authorized redirect URI. Use separate Google clients for staging and production and add test accounts if your staging consent screen restricts access.
3. Verify a domain in Resend. Configure `MAIL_FROM`, `RESEND_API_KEY`, and the artist’s notification and cancellation contact addresses. Use staging inboxes when testing.
4. Run `flask --app main studio-init`, provision the artist with `create-artist`, and run `flask --app main studio-check`. Configure a scheduled process to run `flask --app main process-studio-jobs` every minute with the same environment and working directory as the web process. Send worker errors to your application logs.
5. On a phone, try both login methods, request an appointment, receive the artist email, accept the request, and verify the customer sees a confirmed appointment and receives the confirmation email. Repeat for a declined request and a cancellation.

Keep secret values out of Git. Keep passwords out of command history by using the prompt in `create-artist`. Omit verification and reset token paths from reverse proxy access logs. Use the standard web login to manage appointments and services. The optional catalog write token applies to the existing API route.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Catalog loads but booking is unavailable | Confirm a nonempty `SECRET_KEY` and restart Flask. |
| Service missing from booking | Check that it is active and has a duration between 15 and 480 minutes. |
| No times for a date | Check weekly hours, days off, the studio time zone, notice period, and overlapping requests. |
| Sign-in returns to email verification | Open the latest verification email. Check the worker logs if it hasn’t arrived. |
| Google redirects back with an error | Check the OAuth redirect URI, consent screen, registered test users, and app origin. |
| Email stays queued | Check the worker schedule, `RESEND_API_KEY`, `MAIL_FROM`, and the sending domain. |
| A notification failed | Check the worker’s logged HTTP status and the provider dashboard. Review and respond to the booking from the studio dashboard. |
