"""农事记录领域服务：校验关联地块存在；播种类记录必须凭已签收的领苗交接单。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import seed_board
from app.store import store


class CultivationService(BaseModuleService):
    MODULE = "cultivation"
    ENTITY = "农事台账"
    OPERATION_TERM = "登记农事"
    LIST_FIELDS = [
        "操作类型", "操作日期", "使用农资", "操作人员", "登记编号", "负责人",
        "生效版本", "种源编号", "种源登记编号", "关联领苗交接单", "领苗交接单号",
        "苗份编号", "产地", "产地依据编号", "产地依据名称", "产地依据版本",
        "记录来源", "备注说明",
    ]
    REQUIRED_FIELDS = ["操作类型", "操作日期", "使用农资"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记农事": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    ACTION_HOLD = None

    def _validate_entry(self, values: dict[str, Any]) -> list[str]:
        errors = []
        plot_id = values.get("关联地块") or values.get("地块编号")
        if plot_id:
            plot = (store.find_by_field("plot", "登记编号", str(plot_id))
                    or store.find_by_field("plot", "地块编号", str(plot_id)))
            if plot is None:
                errors.append(f"地块编号 {plot_id} 不存在")

        # 凡农事记录引用了领苗交接单（典型为登记播种），必须满足：
        # 交接单存在、已签收、未失效、且属于同一地块。
        handover_key = (values.get("关联领苗交接单")
                        or values.get("领苗交接单号")
                        or values.get("交接单号"))
        if handover_key not in (None, ""):
            _, gate_error = seed_board.check_sowing_handover(handover_key, plot_id)
            if gate_error:
                errors.append(gate_error)
        return errors
