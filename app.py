import logging

from flask import Flask, jsonify, render_template, request

import database
from config import Config
from routes.favorites import favorites_bp
from routes.weather import weather_bp


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    app.register_blueprint(weather_bp)
    app.register_blueprint(favorites_bp)

    @app.after_request
    def prevent_weather_response_caching(response):
        if request.path.startswith("/api/weather/"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
        return response

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/health")
    def health():
        try:
            connection = database.get_connection()
            connection.close()
            return jsonify(status="ok", database="connected")
        except Exception:
            logging.getLogger(__name__).exception("Health check could not connect to MySQL.")
            return jsonify(status="degraded", database="unavailable"), 503

    return app


app = create_app()


if __name__ == "__main__":
    with app.app_context():
        try:
            database.initialize_database()
            app.logger.info("WeatherHub database is ready.")
        except Exception:
            app.logger.exception(
                "Could not initialize MySQL. The website will start, but favourites require a working database."
            )
    app.run(host="127.0.0.1", port=5000, debug=False)
