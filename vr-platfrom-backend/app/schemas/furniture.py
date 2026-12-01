"""Furniture catalog response schemas.

NOTE: These use snake_case field names (model_id, server_url, page_size,
super_category) to match the existing Node.js API exactly.
Do NOT convert these to camelCase — the Unity client expects snake_case here.
"""
from typing import Optional
from pydantic import BaseModel


class FurnitureCategory(BaseModel):
    category: str = "用户模型"
    material: str = ""
    model_id: str
    style: str = ""
    super_category: str = "用户上传"
    theme: str = ""


class FurnitureItem(BaseModel):
    model_id: str
    image: str = ""
    server_url: str
    category: FurnitureCategory


class FurnitureListResponse(BaseModel):
    data: list[FurnitureItem]
    total: int
    page: int
    page_size: int


class FurnitureDetailResponse(BaseModel):
    model_id: str
    name: str
    original_filename: str
    image: str = ""
    category: FurnitureCategory
