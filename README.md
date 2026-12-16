# WeatherHub

WeatherHub is a responsive weather dashboard built with Flask, MySQL, and the OpenWeather API. Its layout follows the supplied reference: a fixed navigation rail, city search, weather hero and metrics, five-day outlook, saved locations, and worldwide weather cards.

## Project overview

WeatherHub brings live weather, location search, and saved-city management together in a responsive dashboard.

| | |
|---|---|
| **Built with** | Python, Flask, MySQL, JavaScript, HTML, and CSS |
| **Weather data** | OpenWeather API |
| **Maintainer** | [@gudavalli-bharath](https://github.com/gudavalli-bharath) |

## Features

- Current conditions and five-day forecasts from OpenWeather (no mock weather values).
- Fast city autocomplete from two characters, with location-specific forecasts based on selected coordinates.
- Five-day outlook with rain probability tied to the displayed local 3-hour forecast period.
- Live conditions in representative major cities; select any location suggestion to load its forecast.
- Flask JSON endpoints for weather and complete favourite-city CRUD.
- MySQL-backed saved cities, created automatically when the configured MySQL account has database-creation privileges.
- Responsive dark/light dashboard with remembered theme preference.
- Accessible favourite editor, request feedback, and graceful API/database error messages.
- Locally bundled city and Earth photography so the main dashboard visuals do not depend on remote image hosts.
- The Earth and city photographs were sourced from Unsplash and are bundled locally for reliable display.

## Requirements

- Windows 10/11
- Python 3.10 or later
- MySQL Server running locally (MySQL Workbench is a client, not the database server)
- An OpenWeather API key for live conditions and forecast data

## Install and run (Windows PowerShell)

From the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The local `.env` is configured for the supplied MySQL credentials (`root` / `root`) and MySQL port `3307`. Port `3307` is also the project default. Set `OPENWEATHER_API_KEY` in `.env` to your own OpenWeather API key. The key stays on the server and is never sent to browser code. Do not share or commit `.env`.

The initial city can be changed with `DEFAULT_CITY` and `DEFAULT_COUNTRY` in `.env` (defaults: `Vijayawada` and `IN`).

MySQL initialization creates a persistent `saved_queries` table in `weatherhub_db`, containing copyable SQL for reading, adding, updating, and deleting favourites. These records remain in the database when Workbench closes. In Workbench, expand `weatherhub_db` → **Tables** → `saved_queries`, choose **Select Rows - Limit 1000**, or execute `SELECT query_key, description, sql_statement FROM saved_queries ORDER BY sort_order;` to see the SQL in a result grid.

If automatic database creation is not permitted for your MySQL account, execute [`database.sql`](database.sql) in MySQL Workbench. The script creates the schema and saved-query table, seeds the query library, and displays the saved SQL. Connect on port `3307` and click the lightning-bolt **Execute** button. The example write statements are stored as text and are not run by the script. Set `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, and `DB_NAME` in `.env` if your local connection differs.

Start the application:

```powershell
python app.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/). The server attempts database initialization at startup. If MySQL is not running or the login is wrong, the dashboard still opens; `/api/health` reports the database as unavailable and favourite APIs return an explicit error. Weather endpoints return `503` until an API key is configured.

## Project structure

```text
app.py                  Flask app, health check, blueprint registration
config.py               Environment-based application settings
database.py             MySQL connection and safe schema initialization
database.sql            Optional manual schema setup
routes/weather.py       Current weather and five-day forecast APIs
routes/favorites.py     Favourite city CRUD APIs
templates/index.html    Dashboard markup
static/css/style.css    Responsive styling and themes
static/js/app.js        Browser interactions and API integration
tests/                  Focused Flask route tests
```

## API reference

All responses use JSON. Error responses have an `error` field.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Flask/MySQL status |
| GET | `/api/weather/current?city=Vijayawada&country=IN` | Current conditions in metric units |
| GET | `/api/weather/forecast?city=Vijayawada&country=IN` | Up to five daily summaries from the 3-hour provider forecast |
| GET | `/api/weather/locations?q=Vijayawada&country=IN` | Up to five matching geocoded locations |
| GET | `/api/favorites` | List saved cities |
| GET | `/api/favorites/<id>` | Read one saved city |
| POST | `/api/favorites` | Create a saved city |
| PUT | `/api/favorites/<id>` | Update a saved city |
| DELETE | `/api/favorites/<id>` | Delete a saved city |

Create/update JSON:

```json
{
  "city": "Vijayawada",
  "country": "IN",
  "nickname": "Home"
}
```

Weather current fields: `city`, `country`, `datetime` (Unix seconds), `timezone` (seconds from UTC), `temp`, `feels_like`, `humidity`, `wind_speed` (m/s), `pressure` (hPa), `visibility` (meters), `description`, and `icon`.

Forecast responses contain a `forecast` array with `date`, `temp_max`, `temp_min`, `description`, `icon`, `pop` (probability 0–1), and `pop_time` (local time). Forecast summaries are grouped by the provider's local-calendar timestamps. The description, icon, rain probability, and time refer to the same 3-hour period closest to local noon; `pop` is not a probability for the entire day. Forecasts are estimates and can change as the provider receives updated observations.

Expected errors include `400` invalid input, `404` unknown city/record, `409` duplicate favourite, `429` weather provider limit, `502` provider failure, `503` missing weather configuration/database health, and `504` weather timeout.

## Run tests

```powershell
python -m unittest discover -s tests -v
```

The route tests mock OpenWeather and MySQL interactions so they do not require external credentials. To verify the configured services, run the app and request the endpoints above. Live weather requires a valid API key; favourite persistence requires a running MySQL server.

## Troubleshooting

- **MySQL connection refused:** Start the MySQL Server Windows service, verify host/port, and check credentials. MySQL Workbench itself does not host the database.
- **Database creation denied:** Run `database.sql` in Workbench using an account that can create tables, then restart the app.
- **Weather service is not configured:** Set `OPENWEATHER_API_KEY` in `.env`, restart Flask, and verify that the key is active.
- **City not found:** Include a valid city and, when needed, its two-letter country code (for example `Vijayawada` and `IN`).
- **PowerShell blocks activation:** Use `py -m venv .venv`, then invoke `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe app.py` without activating the environment.
