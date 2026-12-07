# Lash Studio

A Flask site for a single lash artist. Customers browse services, sign in to request an appointment, and track it from **My appointments**. The artist uses a private dashboard to set hours, manage services, and respond to requests.

## Run locally

You’ll need Python, Docker, and Docker Compose. The project is tested with Python 3.14 and MongoDB 8.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -e .env || cp .env.example .env
docker compose up -d mongodb
```

Generate a local signing key with `python -c 'import secrets; print(secrets.token_urlsafe(32))'` and set it as `SECRET_KEY` in `.env`. Use the example database URL for a fresh project or keep the existing `MONGO_URI` to keep your catalog.

```sh
flask --app main studio-init
flask --app main create-artist --name "Lash Artist" --email artist@example.com
flask --app main run --debug
```

Visit `http://127.0.0.1:5000` and sign in as the artist. Under **Services**, add a service or give an existing style a duration and make it visible. Under **Working hours**, add hours for at least one future date. Existing styles without a duration remain in the public catalog until you edit them.

Create a separate customer account to test booking, or use the automated integration tests. Local lookup of verification links and background processing commands are in the [development guide](docs/development.md).

## Configuration

| Variable | Purpose |
| --- | --- |
| `MONGO_URI` | MongoDB connection string with a database name. |
| `SECRET_KEY` | Random signing key for sessions and forms. |
| `APP_BASE_URL` | App origin for email links and the Google callback. Use the same address in your browser. |
| `STUDIO_TIME_ZONE` | IANA time zone for the studio. The example uses `Africa/Lagos`. |
| `STUDIO_CONTACT_EMAIL` | Public contact address for changes within 24 hours. |
| `STUDIO_NOTIFICATION_EMAIL` | Artist’s address for appointment alerts. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google web application credentials for **Continue with Google**. |
| `RESEND_API_KEY`, `MAIL_FROM` | Resend API key and verified sender address. |
| `LASH_ADMIN_TOKEN` | Optional bearer token for the existing `POST /api/lashes` route. |

Restart the app after editing `.env`. The booking buttons now lead to `/book`. The legacy `BOOKING_URL` variable can be removed from local and deployment configuration.

## Main routes

| Path | Purpose |
| --- | --- |
| `/`, `/lashes`, `GET /api/lashes` | Public homepage and active catalog. |
| `/sign-in`, `/sign-up`, `/forgot-password` | Customer authentication and password recovery. |
| `/book`, `/appointments` | Service selection, booking requests, and appointment history. |
| `/admin/`, `/admin/hours`, `/admin/services` | Artist dashboard, weekly hours, closures, and service editor. |

## Checks

```sh
python -m unittest discover -s tests -v
STUDIO_TEST_MONGO_URI=mongodb://127.0.0.1:27017 python -m unittest discover -s tests -v
```

The second command creates and removes isolated test databases. It exercises booking, authentication, the artist dashboard, and email retry logic with real MongoDB and simulated email and Google responses.

- [Development guide](docs/development.md) explains the booking flow, maintenance commands, and staging walkthrough.
- [Roadmap](docs/roadmap.md) lists what the artist needs to verify before launch and what can follow.
