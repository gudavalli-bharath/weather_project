import logging

from flask import Blueprint, jsonify, request
from mysql.connector import IntegrityError, Error as MySQLError

import database

favorites_bp = Blueprint("favorites", __name__, url_prefix="/api/favorites")
logger = logging.getLogger(__name__)


def _favorite_input():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return None, (jsonify(error="A JSON object is required."), 400)
    city = body.get("city")
    country = body.get("country")
    nickname = body.get("nickname")
    if not isinstance(city, str) or not city.strip():
        return None, (jsonify(error="City is required."), 400)
    if not isinstance(country, str) or not country.strip():
        return None, (jsonify(error="Country is required."), 400)
    city = city.strip()
    country = country.strip().upper()
    if len(city) > 100 or len(country) > 10:
        return None, (jsonify(error="City or country code is too long."), 400)
    if nickname is not None:
        if not isinstance(nickname, str):
            return None, (jsonify(error="Nickname must be text."), 400)
        nickname = nickname.strip() or None
        if nickname and len(nickname) > 100:
            return None, (jsonify(error="Nickname must be 100 characters or fewer."), 400)
    return {"city": city, "country": country, "nickname": nickname}, None


def _db_error(error):
    logger.exception("Favorites database operation failed: %s", error)
    return jsonify(error="The database is temporarily unavailable."), 500


@favorites_bp.get("")
def list_favorites():
    try:
        with database.cursor(dictionary=True) as (_, db_cursor):
            db_cursor.execute(
                "SELECT id, city, country, nickname, created_at FROM favorites ORDER BY created_at DESC, id DESC"
            )
            rows = db_cursor.fetchall()
        return jsonify(rows)
    except MySQLError as error:
        return _db_error(error)


@favorites_bp.get("/<int:favorite_id>")
def get_favorite(favorite_id):
    try:
        with database.cursor(dictionary=True) as (_, db_cursor):
            db_cursor.execute(
                "SELECT id, city, country, nickname, created_at FROM favorites WHERE id = %s",
                (favorite_id,),
            )
            row = db_cursor.fetchone()
        if row is None:
            return jsonify(error="Favourite city not found."), 404
        return jsonify(row)
    except MySQLError as error:
        return _db_error(error)


@favorites_bp.post("")
def create_favorite():
    values, error = _favorite_input()
    if error:
        return error
    try:
        with database.cursor(dictionary=True) as (_, db_cursor):
            db_cursor.execute(
                "INSERT INTO favorites (city, country, nickname) VALUES (%s, %s, %s)",
                (values["city"], values["country"], values["nickname"]),
            )
            favorite_id = db_cursor.lastrowid
            db_cursor.execute(
                "SELECT id, city, country, nickname, created_at FROM favorites WHERE id = %s",
                (favorite_id,),
            )
            row = db_cursor.fetchone()
        return jsonify(row), 201
    except IntegrityError:
        return jsonify(error="That city is already in your favourites."), 409
    except MySQLError as error:
        return _db_error(error)


@favorites_bp.put("/<int:favorite_id>")
def update_favorite(favorite_id):
    values, error = _favorite_input()
    if error:
        return error
    try:
        with database.cursor(dictionary=True) as (_, db_cursor):
            db_cursor.execute(
                "UPDATE favorites SET city = %s, country = %s, nickname = %s WHERE id = %s",
                (values["city"], values["country"], values["nickname"], favorite_id),
            )
            if db_cursor.rowcount == 0:
                db_cursor.execute("SELECT id FROM favorites WHERE id = %s", (favorite_id,))
                if db_cursor.fetchone() is None:
                    return jsonify(error="Favourite city not found."), 404
            db_cursor.execute(
                "SELECT id, city, country, nickname, created_at FROM favorites WHERE id = %s",
                (favorite_id,),
            )
            row = db_cursor.fetchone()
        return jsonify(row)
    except IntegrityError:
        return jsonify(error="That city is already in your favourites."), 409
    except MySQLError as error:
        return _db_error(error)


@favorites_bp.delete("/<int:favorite_id>")
def delete_favorite(favorite_id):
    try:
        with database.cursor() as (_, db_cursor):
            db_cursor.execute("DELETE FROM favorites WHERE id = %s", (favorite_id,))
            if db_cursor.rowcount == 0:
                return jsonify(error="Favourite city not found."), 404
        return jsonify(message="Favourite city deleted.")
    except MySQLError as error:
        return _db_error(error)
