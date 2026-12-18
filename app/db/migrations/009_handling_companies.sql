-- 009: ground handling companies become their own table, managed by the ANA supervisor.
-- Before this the list was "every company that has a handler account".
-- light_aircraft_only: ANAC licenses some companies only for aircraft up to 10 t MTOW or 20
-- seats (business and general aviation). aircraft_type.light marks the types that qualify.

CREATE TABLE handling_company (
  name                VARCHAR(40) NOT NULL PRIMARY KEY,
  light_aircraft_only TINYINT(1)  NOT NULL DEFAULT 0,
  created_at          DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Keep every company already in use, so existing accounts and requests stay valid.
INSERT IGNORE INTO handling_company (name)
  SELECT DISTINCT company FROM app_user WHERE role = 'handler' AND company IS NOT NULL;
INSERT IGNORE INTO handling_company (name)
  SELECT DISTINCT handler FROM reservation WHERE handler IS NOT NULL;

ALTER TABLE reservation
  ADD CONSTRAINT fk_reservation_handler FOREIGN KEY (handler) REFERENCES handling_company (name);

ALTER TABLE aircraft_type
  ADD COLUMN light TINYINT(1) NOT NULL DEFAULT 0;
