"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class ReviewPayload(BaseModel):
    """复核意见提交：许可未生效时只留待补原因。"""
    复核人: str = ""
    复核意见: str = ""
    许可已生效: bool = False


class CorrectPayload(BaseModel):
    """冲突评估更正材料。"""
    values: dict[str, Any] = Field(default_factory=dict)
    更正人: str = ""


class ClaimPayload(BaseModel):
    """整改领取：按传承人 + 评估记录单独办理。"""
    inheritor_id: int
    evaluation_id: int
