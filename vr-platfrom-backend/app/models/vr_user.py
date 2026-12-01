"""vr_users table model."""
from sqlalchemy import Column, String, DateTime, func
from app.database import Base


class VrUser(Base):
    __tablename__ = "vr_users"

    id = Column(String(36), primary_key=True)
    account_id = Column(String(36), nullable=True)
    username = Column(String(50), nullable=True)
    client_type = Column(String(16), nullable=False, default="web")
    room_id = Column(String(36), nullable=False, default="default")
    ip = Column(String(64))
    connected_at = Column(DateTime, server_default=func.now())
    last_heartbeat = Column(DateTime, server_default=func.now())
