"""Load-model request schema."""
from typing import Literal
from pydantic import BaseModel


class LoadModelRequest(BaseModel):
    id: str
    type: Literal["model", "collision", "mtl"]
