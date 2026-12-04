"""种源管理领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

领苗看板上线后，种源档案额外持有按「登记编号」独立计量的苗源库存与产地
依据版本；供应员的产地更正走 ``seed_board.correct_origin``，保留前后值历史。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import seed_board


_STOCK_TOTAL_KEYS = ["苗源数量", "苗源总数", "苗源份数", "种苗数量", "种苗总数",
                     "库存数量", "库存份数", "数量"]
_STOCK_REMAIN_KEYS = ["剩余苗量", "剩余份数", "剩余数量", "剩余苗数"]


class SeedSourceService(BaseModuleService):
    MODULE = "seed_source"
    ENTITY = "种源档案"
    OPERATION_TERM = "登记种源"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "品种名称", "种源产地", "供应单位", "引种日期", "登记编号", "负责人",
        "生效版本", "苗源数量", "剩余苗量", "苗量单位",
        "产地依据编号", "产地依据名称", "备注说明",
    ]
    REQUIRED_FIELDS = ["品种名称", "种源产地", "供应单位"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记种源": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]
                      ) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is None:
            return entry, missing

        # 库存按种源登记编号独立初始化：同一供应单位的甲号/乙号互不影响
        total = seed_board.int_value(seed_board.first_present(values, _STOCK_TOTAL_KEYS))
        remaining = seed_board.int_value(seed_board.first_present(values, _STOCK_REMAIN_KEYS))
        if total is not None:
            entry["苗源数量"] = total
            if remaining is None:
                entry["剩余苗量"] = total
        elif remaining is not None:
            entry["剩余苗量"] = remaining
            entry["苗源数量"] = remaining
        entry.setdefault("苗量单位", str(values.get("苗量单位") or "份"))
        if not str(entry.get("苗量单位") or "").strip():
            entry["苗量单位"] = "份"
        entry.setdefault("已领苗量", 0)
        entry.setdefault("产地更正记录", [])
        if not str(entry.get("生效版本") or "").strip():
            entry["生效版本"] = "V1.0"
        if values.get("产地依据编号") not in (None, ""):
            entry["产地依据编号"] = values["产地依据编号"]
        if values.get("产地依据名称") not in (None, ""):
            entry["产地依据名称"] = values["产地依据名称"]
        if not entry.get("登记编号"):
            entry["登记编号"] = f"SS-{entry['id']:03d}"
        return entry, missing

    def run_action(self, entry_id: int, action: str,
                   values: dict[str, Any] | None = None
                   ) -> tuple[dict[str, Any] | None, str]:
        if str(action).strip() in ("产地更正", "更正产地", "产地变更", "origin_correction"):
            result, message = seed_board.correct_origin(entry_id, values or {})
            if result is None:
                return None, message
            return result["source"], message
        return super().run_action(entry_id, action, values)
