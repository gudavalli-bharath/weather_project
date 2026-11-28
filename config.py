import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "weatherhub-local-development")
    OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY", "")
    OPENWEATHER_BASE_URL = "https://api.openweathermap.org/data/2.5"
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3307"))
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "weatherhub_db")
    DEFAULT_CITY = os.getenv("DEFAULT_CITY", "Vijayawada")
    DEFAULT_COUNTRY = os.getenv("DEFAULT_COUNTRY", "IN")
    WEATHER_TIMEOUT_SECONDS = 8
