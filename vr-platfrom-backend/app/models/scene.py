"""scenes table model."""
from sqlalchemy import Boolean, Column, String, DateTime, Index, JSON, func
from app.database import Base


class Scene(Base):
    __tablename__ = "scenes"
    __table_args__ = (
        Index("idx_scenes_status", "status"),
        Index("idx_scenes_created", "created_at"),
        Index("idx_scenes_is_system", "is_system"),
    )

    id = Column(String(36), primary_key=True)
    name = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    model_path = Column(String(500), nullable=True)
    collision_path = Column(String(500), nullable=True)
    status = Column(String(32), nullable=False, default="uploaded")
    metadata_ = Column("metadata", JSON, nullable=True)
    user_id = Column(String(36), nullable=True)
    is_system = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
