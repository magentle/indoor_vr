from sqlalchemy import Column, String, DateTime, Index, JSON, Text, func
from app.database import Base


class Layout(Base):
    __tablename__ = "layouts"
    __table_args__ = (
        Index("idx_layouts_room", "room_id"),
        Index("idx_layouts_created_by", "created_by"),
    )

    id = Column(String(36), primary_key=True)
    room_id = Column(String(36), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    furniture_data = Column(JSON, nullable=False)
    created_by = Column(String(36), nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
