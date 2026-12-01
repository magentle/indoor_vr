"""Scene request/response schemas.

JSON field names use camelCase to match the existing Node.js API contract.
ORMs use snake_case column names — validation_alias maps ORM fields in;
serialization_alias maps camelCase out (FastAPI defaults to by_alias=True).

NOTE: The "metadata" field is named "meta" internally to avoid collision
with SQLAlchemy Base.metadata (the MetaData class attribute shadows the
ORM column). serialization_alias restores "metadata" in JSON output.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class SceneResponse(BaseModel):
    id: str
    name: str
    originalFilename: str = Field(
        validation_alias="original_filename",
        serialization_alias="originalFilename",
    )
    filePath: str = Field(
        validation_alias="file_path",
        serialization_alias="filePath",
    )
    modelPath: Optional[str] = Field(
        default=None,
        validation_alias="model_path",
        serialization_alias="modelPath",
    )
    collisionPath: Optional[str] = Field(
        default=None,
        validation_alias="collision_path",
        serialization_alias="collisionPath",
    )
    status: str
    meta: Optional[dict] = Field(
        default=None,
        validation_alias="metadata_",
        serialization_alias="metadata",
    )
    userId: Optional[str] = Field(
        default=None,
        validation_alias="user_id",
        serialization_alias="userId",
    )
    isSystem: bool = Field(
        default=False,
        validation_alias="is_system",
        serialization_alias="isSystem",
    )
    createdAt: datetime = Field(
        validation_alias="created_at",
        serialization_alias="createdAt",
    )
    updatedAt: datetime = Field(
        validation_alias="updated_at",
        serialization_alias="updatedAt",
    )

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class SceneStatusResponse(BaseModel):
    id: str
    status: str
    updatedAt: datetime = Field(
        validation_alias="updated_at",
        serialization_alias="updatedAt",
    )

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class DeleteSceneResponse(BaseModel):
    ok: bool = True
    id: str
