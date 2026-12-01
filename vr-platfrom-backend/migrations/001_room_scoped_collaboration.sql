-- Reference migration for the room-scoped collaboration schema.
-- scripts/migrate.py applies the same changes with information_schema guards
-- so partially upgraded student databases can be migrated safely.

ALTER TABLE rooms
    ADD COLUMN is_system BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE rooms
    MODIFY COLUMN created_by VARCHAR(36) NULL;

ALTER TABLE vr_furniture
    ADD COLUMN room_id VARCHAR(36) NOT NULL DEFAULT 'default',
    ADD COLUMN created_by VARCHAR(36) NULL;

CREATE INDEX idx_vr_furniture_room ON vr_furniture (room_id);
CREATE INDEX idx_vr_furniture_room_updated ON vr_furniture (room_id, updated_at);

ALTER TABLE vr_users
    ADD COLUMN account_id VARCHAR(36) NULL,
    ADD COLUMN username VARCHAR(50) NULL,
    ADD COLUMN client_type VARCHAR(16) NOT NULL DEFAULT 'legacy',
    ADD COLUMN room_id VARCHAR(36) NOT NULL DEFAULT 'default';

INSERT INTO rooms
    (id, name, scene_id, created_by, is_active, is_system, created_at, updated_at)
VALUES
    ('default', 'Legacy Default Room', NULL, NULL, TRUE, TRUE, NOW(), NOW());

UPDATE vr_furniture SET room_id = 'default'
WHERE room_id IS NULL OR room_id = '';
