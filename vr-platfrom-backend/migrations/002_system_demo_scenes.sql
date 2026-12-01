-- Reference migration for shared read-only demo scenes.
-- scripts/migrate.py applies guarded equivalents and records the version.

ALTER TABLE scenes
    ADD COLUMN is_system BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX idx_scenes_is_system ON scenes (is_system);

INSERT INTO scenes
    (id, name, original_filename, file_path, model_path, collision_path,
     status, `metadata`, user_id, is_system, created_at, updated_at)
VALUES
    ('demo-Basement_props', 'Basement props', 'Basement_props.glb', 'planner/public/assets/models/Basement_props.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Basement_props', 'floor', '-1F', 'position', JSON_ARRAY(0, -3, 0)), NULL, TRUE, NOW(), NOW()),
    ('demo-Bathroom_downstairs', 'Bathroom downstairs', 'Bathroom_downstairs.glb', 'planner/public/assets/models/Bathroom_downstairs.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Bathroom_downstairs', 'floor', '1F', 'position', JSON_ARRAY(-12, 0, 6)), NULL, TRUE, NOW(), NOW()),
    ('demo-Dining_room', 'Dining room', 'Dining_room.glb', 'planner/public/assets/models/Dining_room.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Dining_room', 'floor', '1F', 'position', JSON_ARRAY(8, 0, -4)), NULL, TRUE, NOW(), NOW()),
    ('demo-Hallway_downstairs', 'Hallway downstairs', 'Hallway_downstairs.glb', 'planner/public/assets/models/Hallway_downstairs.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Hallway_downstairs', 'floor', '1F', 'position', JSON_ARRAY(6, 0, -3)), NULL, TRUE, NOW(), NOW()),
    ('demo-Kitchen', 'Kitchen', 'Kitchen.glb', 'planner/public/assets/models/Kitchen.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Kitchen', 'floor', '1F', 'position', JSON_ARRAY(1.5, 1.5, -7)), NULL, TRUE, NOW(), NOW()),
    ('demo-Living_room', 'Living room', 'Living_room.glb', 'planner/public/assets/models/Living_room.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Living_room', 'floor', '1F', 'position', JSON_ARRAY(8.5, 0, 1.5)), NULL, TRUE, NOW(), NOW()),
    ('demo-TV_room', 'TV room', 'TV_room.glb', 'planner/public/assets/models/TV_room.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'TV_room', 'floor', '1F', 'position', JSON_ARRAY(-10.5, 1, -1.5)), NULL, TRUE, NOW(), NOW()),
    ('demo-Bathroom_upstairs', 'Bathroom upstairs', 'Bathroom_upstairs.glb', 'planner/public/assets/models/Bathroom_upstairs.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Bathroom_upstairs', 'floor', '2F', 'position', JSON_ARRAY(-2, 3, 4)), NULL, TRUE, NOW(), NOW()),
    ('demo-Bedroom_girl', 'Bedroom girl', 'Bedroom_girl.glb', 'planner/public/assets/models/Bedroom_girl.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Bedroom_girl', 'floor', '2F', 'position', JSON_ARRAY(7, 3, 2)), NULL, TRUE, NOW(), NOW()),
    ('demo-Bedroom_master', 'Bedroom master', 'Bedroom_master.glb', 'planner/public/assets/models/Bedroom_master.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Bedroom_master', 'floor', '2F', 'position', JSON_ARRAY(-10.5, 3, 4.5)), NULL, TRUE, NOW(), NOW()),
    ('demo-Guest_room', 'Guest room', 'Guest_room.glb', 'planner/public/assets/models/Guest_room.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Guest_room', 'floor', '2F', 'position', JSON_ARRAY(7, 3, -4)), NULL, TRUE, NOW(), NOW()),
    ('demo-Guest_room_closet', 'Guest room closet', 'Guest_room_closet.glb', 'planner/public/assets/models/Guest_room_closet.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Guest_room_closet', 'floor', '2F', 'position', JSON_ARRAY(3, 3, -5.5)), NULL, TRUE, NOW(), NOW()),
    ('demo-Hallway_upstairs', 'Hallway upstairs', 'Hallway_upstairs.glb', 'planner/public/assets/models/Hallway_upstairs.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Hallway_upstairs', 'floor', '2F', 'position', JSON_ARRAY(-6, 3, 0.5)), NULL, TRUE, NOW(), NOW()),
    ('demo-Laundry_room', 'Laundry room', 'Laundry_room.glb', 'planner/public/assets/models/Laundry_room.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Laundry_room', 'floor', '2F', 'position', JSON_ARRAY(-2.5, 4, -5.5)), NULL, TRUE, NOW(), NOW()),
    ('demo-Office', 'Office', 'Office.glb', 'planner/public/assets/models/Office.glb', NULL, NULL, 'completed', JSON_OBJECT('demoId', 'Office', 'floor', '2F', 'position', JSON_ARRAY(-11, 3, -1)), NULL, TRUE, NOW(), NOW())
ON DUPLICATE KEY UPDATE
    name=VALUES(name),
    original_filename=VALUES(original_filename),
    file_path=VALUES(file_path),
    model_path=NULL,
    collision_path=NULL,
    status='completed',
    `metadata`=VALUES(`metadata`),
    user_id=NULL,
    is_system=TRUE,
    updated_at=NOW();
