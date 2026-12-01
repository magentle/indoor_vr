from sqlalchemy import Boolean, Column, DateTime, Double, Index, String, func, text
from app.database import Base


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        Index("idx_rooms_active", "is_active"),
        Index("idx_rooms_created_by", "created_by"),
    )

    id = Column(String(36), primary_key=True)
    name = Column(String(255), nullable=False)
    scene_id = Column(String(36), nullable=True)
    created_by = Column(String(36), nullable=True)
    is_active = Column(Boolean, default=True)
    is_system = Column(Boolean, default=False, nullable=False)
    # Legacy rooms keep their original baked furniture until explicitly
    # migrated; new demo rooms have detachable, synchronized furniture.
    # The server default matters: create_all emits "NOT NULL" without it, and
    # migration 001 inserts the legacy room with raw SQL that omits this column.
    # Without a DB-side default MySQL strict mode rejects that INSERT (1364), so
    # a fresh deployment could never finish its first startup.
    demo_furniture_initialized = Column(
        Boolean, default=False, nullable=False, server_default=text("0")
    )
    # Persisted floor plan for procedurally drawn rooms. Only the AI blank room
    # writes these (an AI layout may change its size); scanned rooms keep their
    # geometry in the model. NULL means the room was never resized and clients
    # fall back to their own defaults.
    room_width = Column(Double, nullable=True)
    room_depth = Column(Double, nullable=True)
    room_height = Column(Double, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
