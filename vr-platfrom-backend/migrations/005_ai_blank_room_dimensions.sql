-- Reference migration for persisted AI blank-room dimensions.
-- scripts/migrate.py applies the same changes with information_schema guards.
--
-- Only rooms created from the AI blank-room scene ever write these columns; an
-- AI layout may resize that room, and the new floor plan has to survive a
-- reload and reach every other client in the room. NULL keeps the historical
-- behaviour: the client's default dimensions apply.

ALTER TABLE rooms
    ADD COLUMN room_width DOUBLE NULL,
    ADD COLUMN room_depth DOUBLE NULL,
    ADD COLUMN room_height DOUBLE NULL;
