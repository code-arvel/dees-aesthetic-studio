# Lash Studio

A Flask site for a lash studio. Visitors can browse active styles and continue to the studio’s booking page. Studio staff can add styles through the catalog API.

## Local setup

You’ll need Python, Docker, and the Docker Compose plugin. The project was verified with Python 3.14.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -e .env || cp .env.example .env
docker compose up -d mongodb
flask --app main run --debug
```

Open `http://127.0.0.1:5000` for the homepage and `/lashes` for the catalog. A fresh database shows the catalog’s empty state until you add an active style. The Compose service binds MongoDB to localhost and stores its data in a named volume.

## Configuration

Set these values in `.env` for local development, then restart Flask after editing the file.

| Variable | Purpose |
| --- | --- |
| `MONGO_URI` | MongoDB connection string with a database name. The example targets the local Compose service. |
| `SECRET_KEY` | Flask signing key for features that use sessions. Generate a unique value before enabling those features. |
| `LASH_ADMIN_TOKEN` | Shared bearer token for creating styles. Leave it blank to disable creation. |
| `BOOKING_URL` | Full HTTPS URL for the studio’s booking page. An empty value displays a booking availability message. |

Generate a separate random value for each secret with `python -c 'import secrets; print(secrets.token_urlsafe(32))'`. Keep real values in `.env` or the deployment environment.

## Routes

| Method and path | Behavior |
| --- | --- |
| `GET /` | Renders the studio homepage. |
| `GET /lashes` | Renders active styles from MongoDB. |
| `GET /api/lashes` | Returns active styles as a JSON object with a `lashes` array. |
| `POST /api/lashes` | Requires the admin bearer token and creates a style. |

### Add a style locally

After setting `LASH_ADMIN_TOKEN` and restarting Flask, run this example in Bash. Enter the same value when prompted.

```bash
read -rsp 'Admin token: ' lash_admin_token
printf '\n'
printf 'Authorization: Bearer %s\n' "$lash_admin_token" |
  curl -i --request POST http://127.0.0.1:5000/api/lashes \
    --header @- \
    --header 'Content-Type: application/json' \
    --data '{"name":"Soft volume","description":"Airy, natural-looking dimension.","active":true}'
unset lash_admin_token
```

A successful request returns `201 Created`. Set `active` to `false` to keep a new style out of the public catalog. Both `name` and `description` must contain text, and `active` must be a JSON boolean.

## Development

Run the route tests with `python -m unittest discover -s tests -v`. They run with a test double for MongoDB. For a local integration check, create a style using the example above, then confirm it appears on both catalog routes.

- [Development guide](docs/development.md) explains the request flow, testing, and troubleshooting.
- [Roadmap](docs/roadmap.md) lists the next product decisions and how to verify each milestone.
