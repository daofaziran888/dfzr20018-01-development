"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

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
    # 允许调用方把接手人/签收人/产地更正值等业务参数直接放在动作体顶层，
    # 也可以统一放在 values 里；路由层会合并后透传给领域服务。
    model_config = ConfigDict(extra="allow")

    action: str
    remark: str | None = None
    # 动作附带的业务参数（如接手人、签收人、产地更正前后值），通用动作路由透传给领域服务
    values: dict[str, Any] = Field(default_factory=dict)
