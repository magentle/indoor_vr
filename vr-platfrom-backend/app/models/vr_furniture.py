"""vr_furniture table model."""
from sqlalchemy import Column, DateTime, Float, Index, Integer, String, Text, func
from app.database import Base


class VrFurniture(Base):
    __tablename__ = "vr_furniture"
    __table_args__ = (
        Index("idx_vr_furniture_room", "room_id"),
        Index("idx_vr_furniture_room_updated", "room_id", "updated_at"),
    )

    id = Column(Integer, autoincrement=True, primary_key=True)
    object_id = Column(String(255), unique=True, nullable=False)
    room_id = Column(String(36), nullable=False, default="default")
    created_by = Column(String(36), nullable=True)
    prefab_name = Column(String(255), nullable=False)
    pos_x = Column(Float, default=0)
    pos_y = Column(Float, default=0)
    pos_z = Column(Float, default=0)
    rot_x = Column(Float, default=0)
    rot_y = Column(Float, default=0)
    rot_z = Column(Float, default=0)
    rot_w = Column(Float, default=1)
    scale_x = Column(Float, default=1)
    scale_y = Column(Float, default=1)
    scale_z = Column(Float, default=1)
    extra_data = Column(Text, nullable=True)
    version = Column(Integer, default=1)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
