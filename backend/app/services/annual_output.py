"""产量年报领域服务：校验采收批次和地块存在，年报数据聚合采收和农事信息。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class AnnualOutputService(BaseModuleService):
    MODULE = "annual_output"
    ENTITY = "年报统计"
    OPERATION_TERM = "生成年报"
    LIST_FIELDS = ["统计年度", "总产量公斤", "平均亩产", "主要品种", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["统计年度", "总产量公斤", "平均亩产"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"生成年报": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
    ACTION_HOLD = None

    def _validate_entry(self, values: dict[str, Any]) -> list[str]:
        errors = []
        harvest_id = values.get("关联采收批次")
        if harvest_id:
            harvest = store.find_by_field("harvest", "登记编号", harvest_id)
            if harvest is None:
                errors.append(f"采收批次 {harvest_id} 不存在")
        plot_id = values.get("关联地块")
        if plot_id:
            plot = store.find_by_field("plot", "登记编号", plot_id)
            if plot is None:
                errors.append(f"地块 {plot_id} 不存在")
        return errors

    def compute_summary(self, year: str) -> dict[str, Any]:
        """聚合采收和地块数据生成年度产量摘要。"""
        harvest_rows = store.rows("harvest")
        year_harvests = [r for r in harvest_rows if "2026" in str(r.get("采收日期", ""))]
        total_weight = sum(int(r.get("鲜重公斤", 0)) for r in year_harvests)
        plot_rows = store.rows("plot")
        # Sum area from confirmed plots
        total_area = sum(
            float(r.get("面积亩数", 0)) for r in plot_rows
            if r.get("status") == "已确认"
        )
        avg_yield = total_weight / total_area if total_area > 0 else 0
        varieties = list(set(r.get("品种名称", "") for r in store.rows("seed_source")
                              if r.get("品种名称")))
        return {
            "统计年度": year,
            "总产量公斤": str(total_weight),
            "平均亩产": f"{avg_yield:.1f}kg/亩",
            "主要品种": "、".join(varieties[:3]) if varieties else "未指定",
        }