"""农事记录领域服务：校验关联地块存在。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class CultivationService(BaseModuleService):
    MODULE = "cultivation"
    ENTITY = "农事台账"
    OPERATION_TERM = "登记农事"
    LIST_FIELDS = ["操作类型", "操作日期", "使用农资", "操作人员", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["操作类型", "操作日期", "使用农资"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记农事": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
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