CREATE DATABASE IF NOT EXISTS weatherhub_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE weatherhub_db;

CREATE TABLE IF NOT EXISTS favorites (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  city VARCHAR(100) NOT NULL,
  country VARCHAR(10) NOT NULL,
  nickname VARCHAR(100) NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_favorites_city_country (city, country)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Persistent Workbench query library. These rows remain inside weatherhub_db.
CREATE TABLE IF NOT EXISTS saved_queries (
  query_key VARCHAR(64) NOT NULL PRIMARY KEY,
  description VARCHAR(255) NOT NULL,
  sql_statement TEXT NOT NULL,
  sort_order INT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO saved_queries (query_key, description, sql_statement, sort_order)
VALUES
  ('list_favorites', 'List all saved cities',
   'SELECT id, city, country, nickname, created_at FROM favorites ORDER BY created_at DESC, id DESC', 10),
  ('find_favorite', 'Find one city by its id (replace 1)',
   'SELECT id, city, country, nickname, created_at FROM favorites WHERE id = 1', 20),
  ('add_favorite', 'Add a city (edit values before running)',
   'INSERT INTO favorites (city, country, nickname) VALUES (''Example City'', ''IN'', ''Example'')', 30),
  ('update_favorite', 'Update a city (replace id and values)',
   'UPDATE favorites SET city = ''Example City'', country = ''IN'', nickname = ''Example'' WHERE id = 1', 40),
  ('delete_favorite', 'Delete a city (replace id; this permanently deletes that row)',
   'DELETE FROM favorites WHERE id = 1', 50)
ON DUPLICATE KEY UPDATE
  description = VALUES(description),
  sql_statement = VALUES(sql_statement),
  sort_order = VALUES(sort_order);

-- Inspect the database and table in MySQL Workbench.
SELECT DATABASE() AS selected_database;
SHOW TABLES;
SHOW CREATE TABLE favorites;
SHOW CREATE TABLE saved_queries;

-- This result grid shows the saved SQL statements whenever you want to view them.
SELECT query_key, description, sql_statement
FROM saved_queries
ORDER BY sort_order;

SELECT id, city, country, nickname, created_at
FROM favorites
ORDER BY created_at DESC, id DESC;

-- Favourite CRUD examples.
-- Uncomment and edit these examples before running them.

-- Create:
-- INSERT INTO favorites (city, country, nickname)
-- VALUES ('Vijayawada', 'IN', 'Home');

-- Read all:
-- SELECT id, city, country, nickname, created_at
-- FROM favorites
-- ORDER BY created_at DESC, id DESC;

-- Read one (replace 1 with a real favorite id):
-- SELECT id, city, country, nickname, created_at
-- FROM favorites
-- WHERE id = 1;

-- Update (replace 1 with a real favorite id):
-- UPDATE favorites
-- SET city = 'Vijayawada', country = 'IN', nickname = 'Home'
-- WHERE id = 1;

-- Delete (replace 1 with a real favorite id):
-- DELETE FROM favorites
-- WHERE id = 1;
