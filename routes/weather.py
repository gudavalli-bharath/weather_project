import logging
from datetime import datetime, timezone

import requests
from flask import Blueprint, current_app, jsonify, request

weather_bp = Blueprint("weather", __name__, url_prefix="/api/weather")
logger = logging.getLogger(__name__)


def _required_location():
    city = (request.args.get("city") or "").strip()
    country = (request.args.get("country") or "").strip().upper()
    if not city:
        return None, (jsonify(error="The city query parameter is required."), 400)
    if len(city) > 100 or len(country) > 10:
        return None, (jsonify(error="City or country code is too long."), 400)
    return (city, country), None


def _fetch_weather(endpoint, city, country):
    api_key = current_app.config.get("OPENWEATHER_API_KEY")
    if not api_key or api_key == "YOUR_OPENWEATHER_API_KEY":
        return None, (jsonify(error="Weather service is not configured. Add OPENWEATHER_API_KEY to .env."), 503)

    params = {
        "q": "{},{}".format(city, country) if country else city,
        "appid": api_key,
        "units": "metric",
    }
    try:
        response = requests.get(
            "{}/{}".format(current_app.config["OPENWEATHER_BASE_URL"], endpoint),
            params=params,
            timeout=current_app.config["WEATHER_TIMEOUT_SECONDS"],
        )
    except requests.Timeout:
        return None, (jsonify(error="Weather service request timed out. Please try again."), 504)
    except requests.RequestException:
        logger.exception("Weather service request failed.")
        return None, (jsonify(error="Weather service is temporarily unavailable."), 502)

    if response.status_code == 404:
        return None, (jsonify(error="City not found. Check the city name and country code."), 404)
    if response.status_code == 401:
        return None, (jsonify(error="Weather service rejected the API key. Check OPENWEATHER_API_KEY."), 502)
    if response.status_code == 429:
        return None, (jsonify(error="Weather service rate limit reached. Try again shortly."), 429)
    if response.status_code >= 500:
        return None, (jsonify(error="Weather service is temporarily unavailable."), 502)
    if not response.ok:
        return None, (jsonify(error="Weather service could not process the request."), 502)
    try:
        payload = response.json()
    except ValueError:
        logger.warning("Weather service returned invalid JSON.")
        return None, (jsonify(error="Weather service returned an invalid response."), 502)
    if not isinstance(payload, dict):
        return None, (jsonify(error="Weather service returned an invalid response."), 502)
    return payload, None


@weather_bp.get("/current")
def current_weather():
    location, error = _required_location()
    if error:
        return error
    payload, error = _fetch_weather("weather", *location)
    if error:
        return error
    try:
        weather = payload["weather"][0]
        result = {
            "city": payload["name"],
            "country": payload["sys"]["country"],
            "datetime": payload.get("dt"),
            "timezone": payload.get("timezone", 0),
            "temp": payload["main"]["temp"],
            "feels_like": payload["main"]["feels_like"],
            "humidity": payload["main"]["humidity"],
            "wind_speed": payload["wind"]["speed"],
            "pressure": payload["main"]["pressure"],
            "visibility": payload.get("visibility"),
            "description": weather["description"],
            "icon": weather["icon"],
        }
    except (KeyError, IndexError, TypeError):
        logger.warning("Weather service current response was missing expected fields.")
        return jsonify(error="Weather service returned incomplete current weather data."), 502
    return jsonify(result)


@weather_bp.get("/forecast")
def weather_forecast():
    location, error = _required_location()
    if error:
        return error
    payload, error = _fetch_weather("forecast", *location)
    if error:
        return error
    try:
        entries = payload["list"]
        timezone_offset = int(payload.get("city", {}).get("timezone", 0))
        grouped = {}
        for entry in entries:
            local_time = datetime.fromtimestamp(
                int(entry["dt"]) + timezone_offset, tz=timezone.utc
            )
            day = local_time.strftime("%Y-%m-%d")
            grouped.setdefault(day, []).append((entry, local_time.hour))
        result = []
        for day, entries_for_day in sorted(grouped.items())[:5]:
            representative = min(
                entries_for_day,
                key=lambda item: abs(item[1] - 12),
            )
            daily_entries = [item[0] for item in entries_for_day]
            representative_entry = representative[0]
            result.append(
                {
                    "date": day,
                    "temp_max": max(item["main"]["temp_max"] for item in daily_entries),
                    "temp_min": min(item["main"]["temp_min"] for item in daily_entries),
                    "description": representative_entry["weather"][0]["description"],
                    "icon": representative_entry["weather"][0]["icon"],
                    "pop": max(item.get("pop", 0) for item in daily_entries),
                }
            )
    except (KeyError, IndexError, TypeError, ValueError):
        logger.warning("Weather service forecast response was missing expected fields.")
        return jsonify(error="Weather service returned incomplete forecast data."), 502
    return jsonify({"city": payload.get("city", {}).get("name"), "forecast": result})
