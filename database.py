import logging
import re
from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error

from flask import current_app

logger = logging.getLogger(__name__)

SAVED_QUERIES = (
    (
        "list_favorites",
        "List all saved cities",
        "SELECT id, city, country, nickname, created_at FROM favorites ORDER BY created_at DESC, id DESC",
        10,
    ),
    (
        "find_favorite",
        "Find one city by its id (replace 1)",
        "SELECT id, city, country, nickname, created_at FROM favorites WHERE id = 1",
        20,
    ),
    (
        "add_favorite",
        "Add a city (edit values before running)",
        "INSERT INTO favorites (city, country, nickname) VALUES ('Example City', 'IN', 'Example')",
        30,
    ),
    (
        "update_favorite",
        "Update a city (replace id and values)",
        "UPDATE favorites SET city = 'Example City', country = 'IN', nickname = 'Example' WHERE id = 1",
        40,
    ),
    (
        "delete_favorite",
        "Delete a city (replace id; this permanently deletes that row)",
        "DELETE FROM favorites WHERE id = 1",
        50,
    ),
)


def _connection_config(include_database=True):
    config = {
        "host": current_app.config["DB_HOST"],
        "port": current_app.config["DB_PORT"],
        "user": current_app.config["DB_USER"],
        "password": current_app.config["DB_PASSWORD"],
        "connection_timeout": 5,
    }
    if include_database:
        config["database"] = current_app.config["DB_NAME"]
    return config


def get_connection():
    return mysql.connector.connect(**_connection_config())


def initialize_database():
    database_name = current_app.config["DB_NAME"]
    if not re.fullmatch(r"[A-Za-z0-9_]+", database_name):
        raise ValueError("DB_NAME must contain only letters, numbers, and underscores.")

    connection = None
    cursor = None
    try:
        connection = mysql.connector.connect(**_connection_config(include_database=False))
        cursor = connection.cursor()
        cursor.execute(
            "CREATE DATABASE IF NOT EXISTS `{}` CHARACTER SET utf8mb4 "
            "COLLATE utf8mb4_unicode_ci".format(database_name)
        )
        cursor.close()
        cursor = None
        connection.close()
        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS favorites (
                id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
                city VARCHAR(100) NOT NULL,
                country VARCHAR(10) NOT NULL,
                nickname VARCHAR(100) NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_favorites_city_country (city, country)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_queries (
                query_key VARCHAR(64) NOT NULL PRIMARY KEY,
                description VARCHAR(255) NOT NULL,
                sql_statement TEXT NOT NULL,
                sort_order INT NOT NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """
        )
        cursor.executemany(
            """
            INSERT INTO saved_queries (query_key, description, sql_statement, sort_order)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                description = VALUES(description),
                sql_statement = VALUES(sql_statement),
                sort_order = VALUES(sort_order)
            """,
            SAVED_QUERIES,
        )
        connection.commit()
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None and connection.is_connected():
            connection.close()


@contextmanager
def cursor(dictionary=False):
    connection = get_connection()
    db_cursor = None
    try:
        db_cursor = connection.cursor(dictionary=dictionary)
        yield connection, db_cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        if db_cursor is not None:
            db_cursor.close()
        if connection.is_connected():
            connection.close()


def database_error_response(error):
    logger.exception("Database operation failed: %s", error)
    return {"error": "The database is temporarily unavailable."}, 500
