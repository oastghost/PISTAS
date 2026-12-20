-- 011: the ANA supervisor can remove airlines and ground handling companies.
-- reservation.handler keeps the company's name as text, like reservation.company already does,
-- so past requests still show who handled them after the company is gone. A new request is
-- still checked against handling_company when it is made.

ALTER TABLE reservation DROP FOREIGN KEY fk_reservation_handler;
