"""领苗交接单领域服务。

交接单既是通用资源模块（列表/详情/动作走统一资源路由），又承载领苗看板的
状态流转。所有业务规则集中在 ``app.services.seed_board``，这里只做模块适配：
- 通用 ``POST /api/seed_handover`` 等价于提交领苗请求（原子占苗）；
- 通用 ``POST /api/seed_handover/{id}/actions`` 把动作分派给看板工作流，
  签收会联动生成地块种植记录，而不是简单改状态。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services import seed_board


class SeedHandoverService(BaseModuleService):
    MODULE = "seed_handover"
    ENTITY = "领苗交接单"
    OPERATION_TERM = "领取苗种"
    LIST_FIELDS = [
        "交接单号", "领苗交接单号", "种源登记编号", "品种名称", "供应单位",
        "地块编号", "地块负责人", "种植户", "苗份编号", "领取份数", "领取时间",
        "接手人", "接手时间", "签收人", "签收时间",
        "确认产地", "确认产地依据编号", "确认依据版本",
        "种植记录编号", "播种登记编号", "播种时间", "失效原因", "备注说明",
    ]
    REQUIRED_FIELDS = ["种源登记编号", "地块编号"]
    STATUS_ORDER = ["待接手", "已接手", "已签收", "已失效"]
    ACTION_RULES = {
        "接手": "已接手",
        "签收": "已签收",
        "确认领取": "已签收",
        "失效": "已失效",
        "作废": "已失效",
    }
    NEGATIVE_ACTIONS = ["失效", "作废"]

    def create_entry(self, values: dict[str, Any]
                     ) -> tuple[dict[str, Any] | None, list[str]]:
        entry, error = seed_board.claim_seed(values)
        if entry is None:
            return None, [error or "领苗请求处理失败"]
        return entry, []

    def run_action(self, entry_id: int, action: str,
                   values: dict[str, Any] | None = None
                   ) -> tuple[dict[str, Any] | None, str]:
        return seed_board.apply_handover_action(entry_id, action, values or {})
