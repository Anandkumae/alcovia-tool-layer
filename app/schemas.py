from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Caller(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caller_id: str = Field(min_length=1)
    role: Literal["teen", "parent", "coach"]


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caller_id: str = Field(min_length=1)
    role: Literal["teen", "parent", "coach"]
    args: dict[str, Any] = Field(default_factory=dict)


class ToolData(BaseModel):
    model_config = ConfigDict(extra="allow")


class ToolResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    ok: bool
    data: Optional[dict[str, Any]] = None
    error: Optional[dict[str, str]] = None

