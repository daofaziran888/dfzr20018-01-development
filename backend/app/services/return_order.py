"""退货处理领域服务：校验发运单和订单存在，退货影响订单和发运状态。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ReturnOrderService(BaseModuleService):
    MODULE = "return_order"
    ENTITY = "退货单"
    OPERATION_TERM = "发起退货"
    LIST_FIELDS = ["退货原因", "退货数量", "申请日期", "处理结果", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["退货原因", "退货数量", "申请日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"发起退货": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    ACTION_HOLD = None

    def _validate_entry(self, values: dict[str, Any]) -> list[str]:
        errors = []
        shipment_id = values.get("关联发运单")
        if shipment_id:
            ship = store.find_by_field("shipment", "登记编号", shipment_id)
            if ship is None:
                errors.append(f"发运单 {shipment_id} 不存在")
        purchase_id = values.get("关联订单")
        if purchase_id:
            po = store.find_by_field("purchase", "登记编号", purchase_id)
            if po is None:
                errors.append(f"采购订单 {purchase_id} 不存在")
        return errors

    def _validate_action(self, entry: dict[str, Any], action: str) -> str | None:
        if action == "发起退货":
            shipment_id = entry.get("关联发运单")
            if shipment_id:
                ship = store.find_by_field("shipment", "登记编号", shipment_id)
                if ship is None:
                    return f"发运单 {shipment_id} 不存在，无法{action}"
            purchase_id = entry.get("关联订单")
            if purchase_id:
                po = store.find_by_field("purchase", "登记编号", purchase_id)
                if po is None:
                    return f"采购订单 {purchase_id} 不存在，无法{action}"
        return None