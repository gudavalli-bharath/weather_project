import logging
import math
from datetime import datetime, timezone

import requests
from flask import Blueprint, current_app, jsonify, request

weather_bp = Blueprint("weather", __name__, url_prefix="/api/weather")
logger = logging.getLogger(__name__)
CITY_SEARCH_ALIASES = {"visakapatnam": "Visakhapatnam"}


def _required_location():
    city = (request.args.get("city") or "").strip()
    country = (request.args.get("country") or "").strip().upper()
    if not city:
        return None, (jsonify(error="The city query parameter is required."), 400)
    if len(city) > 100 or len(country) > 10:
        return None, (jsonify(error="City or country code is too long."), 400)
    return (city, country), None


def _requested_coordinates():
    latitude = request.args.get("lat")
    longitude = request.args.get("lon")
    if latitude is None and longitude is None:
        return None, None
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return None, (jsonify(error="Both latitude and longitude must be valid numbers."), 400)
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        return None, (jsonify(error="The requested coordinates are out of range."), 400)
    return {"lat": latitude, "lon": longitude}, None


def _geocode_city_name(city):
    return CITY_SEARCH_ALIASES.get(city.casefold(), city)


def _provider_get(url, params):
    try:
        return requests.get(
            url,
            params=params,
            timeout=current_app.config["WEATHER_TIMEOUT_SECONDS"],
        ), None
    except requests.Timeout:
        return None, (jsonify(error="Weather service request timed out. Please try again."), 504)
    except requests.RequestException:
        logger.exception("Weather service request failed.")
        return None, (jsonify(error="Weather service is temporarily unavailable."), 502)


def _provider_response_error(response):
    if response.status_code == 404:
        return jsonify(error="City not found. Check the city name and country code."), 404
    if response.status_code == 401:
        return jsonify(error="Weather service rejected the API key. Check OPENWEATHER_API_KEY."), 502
    if response.status_code == 429:
        return jsonify(error="Weather service rate limit reached. Try again shortly."), 429
    if response.status_code >= 500:
        return jsonify(error="Weather service is temporarily unavailable."), 502
    if not response.ok:
        return jsonify(error="Weather service could not process the request."), 502
    return None


@weather_bp.get("/locations")
def location_suggestions():
    query = (request.args.get("q") or "").strip()
    country = (request.args.get("country") or "").strip().upper()
    if len(query) < 2:
        return jsonify(locations=[])
    if len(query) > 100 or len(country) > 10:
        return jsonify(error="City or country code is too long."), 400

    api_key = current_app.config.get("OPENWEATHER_API_KEY")
    if not api_key or api_key == "YOUR_OPENWEATHER_API_KEY":
        return jsonify(error="Weather service is not configured. Add OPENWEATHER_API_KEY to .env."), 503
    geocode_query = _geocode_city_name(query)
    params = {
        "q": "{},{}".format(geocode_query, country) if country else geocode_query,
        "limit": 5,
        "appid": api_key,
    }
    response, error = _provider_get(
        "https://api.openweathermap.org/geo/1.0/direct",
        params,
    )
    if error:
        return error
    error = _provider_response_error(response)
    if error:
        return error
    try:
        locations = response.json()
    except ValueError:
        logger.warning("Weather service geocoding response was invalid JSON.")
        return jsonify(error="Weather service returned an invalid response."), 502
    if not isinstance(locations, list):
        return jsonify(error="Weather service returned an invalid response."), 502

    try:
        results = [
            {
                "name": item["name"],
                "state": item.get("state", ""),
                "country": item["country"],
                "lat": float(item["lat"]),
                "lon": float(item["lon"]),
            }
            for item in locations[:5]
        ]
    except (KeyError, TypeError, ValueError):
        logger.warning("Weather service geocoding response was missing expected fields.")
        return jsonify(error="Weather service returned incomplete location data."), 502
    if any(not math.isfinite(item["lat"]) or not math.isfinite(item["lon"]) for item in results):
        logger.warning("Weather service geocoding response contained invalid coordinates.")
        return jsonify(error="Weather service returned incomplete location data."), 502
    normalized_query = query.casefold()
    results.sort(
        key=lambda item: (
            0 if item["name"].casefold() == normalized_query else
            1 if item["name"].casefold().startswith(normalized_query) else
            2 if normalized_query in item["name"].casefold() else
            3
        )
    )
    return jsonify(locations=results)


def _fetch_weather(endpoint, city, country, coordinates=None):
    api_key = current_app.config.get("OPENWEATHER_API_KEY")
    if not api_key or api_key == "YOUR_OPENWEATHER_API_KEY":
        return None, (jsonify(error="Weather service is not configured. Add OPENWEATHER_API_KEY to .env."), 503)

    base_url = current_app.config["OPENWEATHER_BASE_URL"]
    params = {
        "appid": api_key,
        "units": "metric",
    }
    resolved_location = None
    if coordinates:
        params.update(coordinates)
        resolved_location = {"name": city, "country": country}
    else:
        params["q"] = "{},{}".format(city, country) if country else city
    response, error = _provider_get("{}/{}".format(base_url, endpoint), params)
    if error:
        return None, error

    if response.status_code == 404:
        if coordinates:
            return None, (jsonify(error="City not found at the selected location."), 404)
        geocode_city = _geocode_city_name(city)
        geocode_params = {
            "q": "{},{}".format(geocode_city, country) if country else geocode_city,
            "limit": 1,
            "appid": api_key,
        }
        geocode_response, error = _provider_get(
            "https://api.openweathermap.org/geo/1.0/direct",
            geocode_params,
        )
        if error:
            return None, error
        error = _provider_response_error(geocode_response)
        if error:
            return None, error
        try:
            locations = geocode_response.json()
        except ValueError:
            logger.warning("Weather service geocoding response was invalid JSON.")
            return None, (jsonify(error="Weather service returned an invalid response."), 502)
        if not isinstance(locations, list):
            return None, (jsonify(error="Weather service returned an invalid response."), 502)
        if not locations:
            return None, (jsonify(error="City not found. Check the city name and country code."), 404)
        try:
            resolved_location = locations[0]
            latitude = float(resolved_location["lat"])
            longitude = float(resolved_location["lon"])
        except (KeyError, TypeError, ValueError):
            logger.warning("Weather service geocoding response was missing coordinates.")
            return None, (jsonify(error="Weather service returned incomplete location data."), 502)
        coordinate_params = {
            "lat": latitude,
            "lon": longitude,
            "appid": api_key,
            "units": "metric",
        }
        response, error = _provider_get(
            "{}/{}".format(base_url, endpoint),
            coordinate_params,
        )
        if error:
            return None, error

    error = _provider_response_error(response)
    if error:
        return None, error
    try:
        payload = response.json()
    except ValueError:
        logger.warning("Weather service returned invalid JSON.")
        return None, (jsonify(error="Weather service returned an invalid response."), 502)
    if not isinstance(payload, dict):
        return None, (jsonify(error="Weather service returned an invalid response."), 502)
    if resolved_location:
        if endpoint == "weather":
            payload["name"] = resolved_location.get("name", payload.get("name"))
            if isinstance(payload.get("sys"), dict) and resolved_location.get("country"):
                payload["sys"]["country"] = resolved_location["country"]
        elif isinstance(payload.get("city"), dict):
            payload["city"]["name"] = resolved_location.get(
                "name", payload["city"].get("name")
            )
            if resolved_location.get("country"):
                payload["city"]["country"] = resolved_location["country"]
    return payload, None


@weather_bp.get("/current")
def current_weather():
    location, error = _required_location()
    if error:
        return error
    coordinates, error = _requested_coordinates()
    if error:
        return error
    payload, error = _fetch_weather("weather", *location, coordinates=coordinates)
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
    coordinates, error = _requested_coordinates()
    if error:
        return error
    payload, error = _fetch_weather("forecast", *location, coordinates=coordinates)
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
            grouped.setdefault(day, []).append((entry, local_time))
        result = []
        for day, entries_for_day in sorted(grouped.items())[:5]:
            representative = min(
                entries_for_day,
                key=lambda item: abs(
                    item[1].hour * 60 + item[1].minute - 12 * 60
                ),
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
                    "pop": representative_entry.get("pop", 0),
                    "pop_time": representative[1].strftime("%H:%M"),
                }
            )
    except (KeyError, IndexError, TypeError, ValueError):
        logger.warning("Weather service forecast response was missing expected fields.")
        return jsonify(error="Weather service returned incomplete forecast data."), 502
    return jsonify({"city": payload.get("city", {}).get("name"), "forecast": result})
