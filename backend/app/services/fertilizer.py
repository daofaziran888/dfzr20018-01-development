"""施肥管理领域服务：校验关联地块存在。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class FertilizerService(BaseModuleService):
    MODULE = "fertilizer"
    ENTITY = "施肥记录"
    OPERATION_TERM = "登记施肥"
    LIST_FIELDS = ["肥料名称", "施用量", "施用方式", "施用日期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["肥料名称", "施用量", "施用方式"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记施肥": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    ACTION_HOLD = None

    def _validate_entry(self, values: dict[str, Any]) -> list[str]:
        errors = []
        plot_id = values.get("关联地块")
        if plot_id:
            plot = store.find_by_field("plot", "登记编号", plot_id)
            if plot is None:
                errors.append(f"地块编号 {plot_id} 不存在")
        return errors