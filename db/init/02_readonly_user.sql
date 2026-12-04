-- The app connects ONLY as this user. It can read the shop database and nothing else,
-- so even a malicious or buggy generated query cannot change data.
-- Demo password. For anything beyond a local demo, change it here AND in docker-compose.yml.
CREATE USER IF NOT EXISTS 'reader'@'%' IDENTIFIED BY 'reader_pass';
GRANT SELECT ON shop.* TO 'reader'@'%';
FLUSH PRIVILEGES;
