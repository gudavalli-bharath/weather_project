import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from app import create_app


class WeatherRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "OPENWEATHER_API_KEY": "test-key"})
        self.client = self.app.test_client()

    def test_homepage_uses_configurable_default_location(self):
        app = create_app(
            {"TESTING": True, "DEFAULT_CITY": "Oslo", "DEFAULT_COUNTRY": "NO"}
        )
        response = app.test_client().get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('value="Oslo"', response.get_data(as_text=True))
        self.assertIn('data-default-country="NO"', response.get_data(as_text=True))

    def test_health_route_reports_mysql_status(self):
        with patch("app.database.get_connection") as connect:
            connect.return_value.close = Mock()
            response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["database"], "connected")

    @patch("app.database.get_connection", side_effect=Exception("database offline"))
    def test_health_reports_database_failure(self, _connect):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["database"], "unavailable")

    def test_current_requires_city(self):
        response = self.client.get("/api/weather/current")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())

    def test_weather_responses_are_not_cached(self):
        response = self.client.get("/api/weather/current")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.headers["Cache-Control"], "no-store, max-age=0")

    @patch("routes.weather.requests.get")
    def test_location_suggestions_return_city_region_and_coordinates(self, request_get):
        provider_response = Mock(status_code=200, ok=True)
        provider_response.json.return_value = [
            {"name": "Springfield Township", "state": "Illinois", "country": "US", "lat": 39.8, "lon": -89.6},
            {"name": "Springfield", "state": "Missouri", "country": "US", "lat": 37.2, "lon": -93.3},
        ]
        request_get.return_value = provider_response

        response = self.client.get("/api/weather/locations?q=Springfield&country=US")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()["locations"]), 2)
        self.assertEqual(response.get_json()["locations"][0]["state"], "Missouri")
        self.assertEqual(response.get_json()["locations"][1]["lat"], 39.8)
        self.assertEqual(request_get.call_args.kwargs["params"]["q"], "Springfield,US")
        self.assertEqual(request_get.call_args.kwargs["params"]["limit"], 5)

    @patch("routes.weather.requests.get")
    def test_location_suggestions_accept_two_character_queries(self, request_get):
        provider_response = Mock(status_code=200, ok=True)
        provider_response.json.return_value = [
            {"name": "Trenton", "state": "New Jersey", "country": "US", "lat": 40.2, "lon": -74.8}
        ]
        request_get.return_value = provider_response

        response = self.client.get("/api/weather/locations?q=Tr&country=US")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["locations"][0]["name"], "Trenton")
        self.assertEqual(request_get.call_args.kwargs["params"]["q"], "Tr,US")

    @patch("routes.weather.requests.get")
    def test_current_weather_uses_selected_coordinates(self, request_get):
        provider_response = Mock(status_code=200, ok=True)
        provider_response.json.return_value = {
            "name": "Alipur",
            "sys": {"country": "IN"},
            "main": {"temp": 27, "feels_like": 29, "humidity": 68, "pressure": 1005},
            "wind": {"speed": 8.7},
            "weather": [{"description": "clear sky", "icon": "01d"}],
        }
        request_get.return_value = provider_response

        response = self.client.get(
            "/api/weather/current?city=Visakhapatnam&country=IN&lat=17.69&lon=83.29"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["city"], "Visakhapatnam")
        self.assertEqual(request_get.call_args.kwargs["params"]["lat"], 17.69)
        self.assertEqual(request_get.call_args.kwargs["params"]["lon"], 83.29)
        self.assertNotIn("q", request_get.call_args.kwargs["params"])

    def test_current_weather_rejects_out_of_range_coordinates(self):
        with patch("routes.weather.requests.get") as request_get:
            response = self.client.get(
                "/api/weather/current?city=Vijayawada&country=IN&lat=91&lon=80"
            )
        self.assertEqual(response.status_code, 400)
        request_get.assert_not_called()

    @patch("routes.weather.requests.get")
    def test_current_weather_maps_provider_payload(self, request_get):
        response_from_provider = Mock()
        response_from_provider.status_code = 200
        response_from_provider.ok = True
        response_from_provider.json.return_value = {
            "name": "Vijayawada",
            "sys": {"country": "IN"},
            "dt": 100,
            "timezone": 19800,
            "main": {"temp": 27, "feels_like": 29, "humidity": 68, "pressure": 1005},
            "wind": {"speed": 8.7},
            "visibility": 10000,
            "weather": [{"description": "light rain", "icon": "10d"}],
        }
        request_get.return_value = response_from_provider
        response = self.client.get("/api/weather/current?city=Vijayawada&country=IN")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["temp"], 27)
        self.assertEqual(response.get_json()["city"], "Vijayawada")
        self.assertEqual(response.get_json()["datetime"], 100)
        self.assertEqual(response.get_json()["timezone"], 19800)

    @patch("routes.weather.requests.get")
    def test_invalid_city_is_reported_as_not_found(self, request_get):
        weather_response = Mock(status_code=404, ok=False)
        geocode_response = Mock(status_code=200, ok=True)
        geocode_response.json.return_value = []
        request_get.side_effect = [weather_response, geocode_response]
        response = self.client.get("/api/weather/current?city=not-a-city")
        self.assertEqual(response.status_code, 404)

    @patch("routes.weather.requests.get")
    def test_current_weather_resolves_common_spelling_variant(self, request_get):
        weather_miss = Mock(status_code=404, ok=False)
        geocode_response = Mock(status_code=200, ok=True)
        geocode_response.json.return_value = [
            {"name": "Visakhapatnam", "country": "IN", "lat": 17.69, "lon": 83.29}
        ]
        weather_response = Mock(status_code=200, ok=True)
        weather_response.json.return_value = {
            "name": "Alipur",
            "sys": {"country": "IN"},
            "main": {"temp": 27, "feels_like": 29, "humidity": 68, "pressure": 1005},
            "wind": {"speed": 8.7},
            "weather": [{"description": "clear sky", "icon": "01d"}],
        }
        request_get.side_effect = [weather_miss, geocode_response, weather_response]

        response = self.client.get("/api/weather/current?city=visakapatnam&country=IN")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["city"], "Visakhapatnam")
        self.assertEqual(request_get.call_count, 3)
        self.assertEqual(
            request_get.call_args_list[1].kwargs["params"]["q"],
            "Visakhapatnam,IN",
        )
        self.assertEqual(request_get.call_args.kwargs["params"]["lat"], 17.69)
        self.assertEqual(request_get.call_args.kwargs["params"]["lon"], 83.29)

    @patch("routes.weather.requests.get")
    def test_forecast_uses_metric_units_and_local_calendar_dates(self, request_get):
        utc_first = int(datetime(2026, 10, 26, 23, tzinfo=timezone.utc).timestamp())
        utc_second = int(datetime(2026, 10, 27, 1, tzinfo=timezone.utc).timestamp())
        entries = [
            {
                "dt": timestamp,
                "dt_txt": datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "main": {"temp_max": high, "temp_min": low},
                "weather": [{"description": "clear sky", "icon": "01d"}],
                "pop": probability,
            }
            for timestamp, high, low, probability in [
                (utc_first, 22, 16, 0.1),
                (utc_second, 25, 18, 0.4),
                (int(datetime(2026, 10, 27, 10, tzinfo=timezone.utc).timestamp()), 23, 17, 0.2),
                (int(datetime(2026, 10, 27, 16, tzinfo=timezone.utc).timestamp()), 24, 17, 0.9),
            ]
        ]
        provider_response = Mock(status_code=200, ok=True)
        provider_response.json.return_value = {
            "city": {"name": "Vijayawada", "timezone": 7200},
            "list": entries,
        }
        request_get.return_value = provider_response
        response = self.client.get("/api/weather/forecast?city=Vijayawada&country=IN")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["forecast"][0]["date"], "2026-10-27")
        self.assertEqual(response.get_json()["forecast"][0]["temp_max"], 25)
        self.assertEqual(response.get_json()["forecast"][0]["pop"], 0.2)
        self.assertEqual(response.get_json()["forecast"][0]["pop_time"], "12:00")
        self.assertEqual(request_get.call_args.kwargs["params"]["units"], "metric")

    def test_missing_api_key_is_explicit(self):
        app = create_app({"TESTING": True, "OPENWEATHER_API_KEY": ""})
        response = app.test_client().get("/api/weather/current?city=Vijayawada")
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
