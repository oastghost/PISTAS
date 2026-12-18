-- 008: ANA decides on each controller report: remove the allocation or keep it.
-- NULL decision = still to be handled. The decision is stored once; the controller sees it.

ALTER TABLE report
  ADD COLUMN decision   ENUM('removed', 'kept') NULL,
  ADD COLUMN decided_by BIGINT   NULL,
  ADD COLUMN decided_at DATETIME NULL,
  ADD CONSTRAINT fk_report_decided_by FOREIGN KEY (decided_by) REFERENCES app_user (id);
