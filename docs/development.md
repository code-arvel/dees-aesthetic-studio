# Development guide

## Where the code lives

| Path | Responsibility |
| --- | --- |
| [main.py](../main.py) | Creates the Flask application for the CLI or a WSGI server. |
| [app/__init__.py](../app/__init__.py) | Loads configuration, initializes extensions, and registers blueprints. |
| [app/config.py](../app/config.py) | Reads configuration from the environment and local `.env`. |
| [app/extensions.py](../app/extensions.py) | Defines the shared Flask-PyMongo extension. The app factory configures it. |
| [app/routes/public.py](../app/routes/public.py) | Renders the studio homepage. |
| [app/routes/lashes.py](../app/routes/lashes.py) | Reads the catalog, validates authorized writes, and handles database errors. |
| [app/templates](../app/templates) | Contains the shared page layout, landing page, and catalog. |
| [app/static](../app/static) | Holds the stylesheet, mobile menu JavaScript, and image directory. |
| [tests/test_lashes.py](../tests/test_lashes.py) | Exercises the route contracts through Flask’s test client. |

## Follow a request

1. A visitor opens `/lashes`. Flask dispatches the request to `get_lashes()` in the lashes blueprint.
2. The route uses the shared PyMongo extension to query the `lash_styles` collection for documents with `active: true`.
3. Flask passes the results to `lashes.html`. Jinja renders the cards or the empty-state message. If MongoDB raises a driver error, the app logs the exception and returns a catalog page with status `503`.
4. `GET /api/lashes` uses the same query and converts each MongoDB `_id` to a string for the JSON response.

For a write, Flask checks the bearer token, parses the JSON object, validates the fields, and inserts one document. The application accepts `name`, `description`, and `active`. MongoDB supplies `_id`. This ordering lets the API reject unauthorized or malformed requests before touching the database.

## How to work on a change

1. Define the behavior a visitor or staff member should see. For example, adding an inactive style should return `201` while leaving the public catalog unchanged.
2. Start with the route that owns the behavior. Follow its query, template, and response before adding new components.
3. Run the route tests, then exercise the affected browser or API flow against the local database. Verify both the ordinary case and the failure state the change can introduce.
4. Update the README if a setup step, environment variable, or API contract changes.

To practice tracing a feature, create one active style and one inactive style using different names. Compare the response from each POST with the results of `GET /api/lashes` and the cards on `/lashes`. Then find the filter shared by both readers.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Flask fails during startup | Confirm `MONGO_URI` is present and includes a database name. |
| The catalog returns `503` | Run `docker compose ps` and check the Flask log for the MongoDB error. Confirm Flask is configured to use the database you started. |
| The catalog shows an empty state | Create an active style and check that the API and page use the same `MONGO_URI`. |
| Creation returns `401` | Check the `Authorization: Bearer …` header and the configured token. |
| Creation returns `400` | Check that the request contains a JSON object with text fields and a boolean `active` value. |
| Creation is unavailable before validation | Set `LASH_ADMIN_TOKEN` and restart Flask. |
| Start booking stays on the current page | Set `BOOKING_URL` to the studio’s live booking page and restart Flask. |
