"""领苗看板领域逻辑。

把「种源管理 → 领苗看板 → 领苗交接单 → 地块确认 → 播种登记」串成一条
可核查、可回查的业务链。核心不变量：

1. 苗源库存按「种源登记编号」独立计量。供应单位相同的两个编号各自一行，
   领取甲号只扣甲号库存，绝不消耗乙号的苗。
2. 同一份苗（苗份 / 最后一份剩余）只能交给一块地。领取在
   ``store.edit_multi`` 的 ``BEGIN IMMEDIATE`` 写事务内做检查-占用，
   SQLite 写锁把并发请求串行化，两块地同时提交也只有一块成功。
3. 交接单状态机：待接手 → 已接手 → 已签收；待接手/已接手可失效并释放苗份；
   已签收不可失效。接手动作持久化在原交接单上，页面断开后按交接单号重开
   即可查明是否已经领到。
4. 产地更正保留更正前后的完整值与版本历史；签收（地块确认领取）时把
   「当时有效产地依据」冻结进交接单和地块种植记录，此后的更正不改写
   这次确认的回查依据。
5. 播种登记只接受已签收且有效的交接单；未签收、已失效或地块不匹配的
   交接单一律拒绝，另一块地不能凭同一份苗登记。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.store import store

HANDOVER_MODULE = "seed_handover"
SOURCE_MODULE = "seed_source"
PLOT_MODULE = "plot"
CULTIVATION_MODULE = "cultivation"

# 交接单状态
ST_PENDING_TAKE = "待接手"
ST_TAKEN = "已接手"
ST_SIGNED = "已签收"
ST_VOID = "已失效"
ACTIVE_ALLOCATION_STATUSES = (ST_PENDING_TAKE, ST_TAKEN, ST_SIGNED)
TERMINAL_STATUSES = (ST_SIGNED, ST_VOID)

# 库存数量可能出现的字段名（兼容不同登记习惯）
STOCK_TOTAL_KEYS = ["苗源数量", "苗源总数", "苗源份数", "种苗数量", "种苗总数",
                    "库存数量", "库存份数", "数量"]
STOCK_REMAIN_KEYS = ["剩余苗量", "剩余份数", "剩余数量", "剩余苗数"]

SOURCE_NO_FIELDS = ("登记编号", "种源登记编号", "种源编号")
PLOT_NO_FIELDS = ("登记编号", "地块编号", "地块登记编号")
HANDOVER_NO_FIELDS = ("交接单号", "领苗交接单号", "交接单编号", "登记编号")


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_text() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def int_value(value: Any, default: int | None = None) -> int | None:
    """把 '1'、'1份'、'3.0'、3 这类值解析成整数；无法解析返回 default。"""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value))
    if not match:
        return default
    try:
        return int(float(match.group(0)))
    except ValueError:
        return default


def parse_qty(value: Any, default: int = 1) -> int:
    qty = int_value(value, default)
    return max(qty or default, 1)


def pick(values: dict[str, Any], keys: list[str]) -> Any:
    """按候选字段名取第一个非空值。"""
    for key in keys:
        if key in values:
            value = values.get(key)
            if value is not None and str(value).strip() != "":
                return value
    return None


def first_present(row: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        if key in row and row.get(key) not in (None, ""):
            return row.get(key)
    return None


def bump_version(version: str | None) -> str:
    """V1.0 -> V1.1；V1 -> V1.1；缺省 -> V1.1。"""
    text = str(version or "V1.0").strip()
    match = re.match(r"^[Vv]?(\d+)(?:\.(\d+))?$", text)
    if not match:
        return "V1.1"
    major = int(match.group(1))
    minor = int(match.group(2) or 0)
    return f"V{major}.{minor + 1}"


def locate(rows: list[dict[str, Any]], key: Any, *,
           id_fields: tuple[str, ...] = ("id",),
           no_fields: tuple[str, ...] = ()) -> dict[str, Any] | None:
    """在记录列表里按整数 id 或编号字段定位一条记录。"""
    if key is None:
        return None
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        target_id = int(key)
        for field in id_fields:
            row = next((r for r in rows if int(r.get(field, 0) or 0) == target_id), None)
            if row is not None:
                return row
    text_key = str(key)
    for field in no_fields:
        row = next((r for r in rows if str(r.get(field, "") or "") == text_key), None)
        if row is not None:
            return row
    # 最后兜底：任一编号类字段包含该值
    for row in rows:
        for field in no_fields:
            if text_key in str(row.get(field, "") or ""):
                return row
    return None


def find_source(key: Any) -> dict[str, Any] | None:
    if key is None:
        return None
    if isinstance(key, int) or (isinstance(key, str) and str(key).isdigit()):
        row = store.find(SOURCE_MODULE, int(key))
        if row is not None:
            return row
    text = str(key)
    return (store.find_by_field(SOURCE_MODULE, "登记编号", text)
            or store.find_by_field(SOURCE_MODULE, "种源登记编号", text))


def find_plot(key: Any) -> dict[str, Any] | None:
    if key is None:
        return None
    if isinstance(key, int) or (isinstance(key, str) and str(key).isdigit()):
        row = store.find(PLOT_MODULE, int(key))
        if row is not None:
            return row
    text = str(key)
    return (store.find_by_field(PLOT_MODULE, "登记编号", text)
            or store.find_by_field(PLOT_MODULE, "地块编号", text))


def find_handover(key: Any) -> dict[str, Any] | None:
    if key is None:
        return None
    if isinstance(key, int) or (isinstance(key, str) and str(key).isdigit()):
        row = store.find(HANDOVER_MODULE, int(key))
        if row is not None:
            return row
    text = str(key)
    for field in HANDOVER_NO_FIELDS:
        row = store.find_by_field(HANDOVER_MODULE, field, text)
        if row is not None:
            return row
    return None


def current_basis(source: dict[str, Any]) -> dict[str, str]:
    """取种源当前生效的产地依据（产地更正历史的最后一条即最新版本）。"""
    history = source.get("产地更正记录") or []
    latest = history[-1] if history else {}
    origin = source.get("种源产地") or latest.get("更正后产地") or ""
    code = (source.get("产地依据编号") or latest.get("更正后依据编号") or "")
    name = (source.get("产地依据名称") or latest.get("更正后依据名称") or "")
    version = source.get("生效版本") or latest.get("更正后版本") or "V1.0"
    basis_text = " ".join(part for part in [str(code), str(name)] if part) or str(origin)
    return {
        "产地": str(origin or ""),
        "依据编号": str(code or ""),
        "依据名称": str(name or ""),
        "依据": basis_text,
        "版本": str(version or "V1.0"),
    }


def handover_qty(handover: dict[str, Any]) -> int:
    return parse_qty(handover.get("领取份数", 1), 1)


def sowing_gate(handover: dict[str, Any] | None, plot_key: Any = None) -> str | None:
    """播种登记的统一闸门：返回错误信息；None 表示放行。"""
    if handover is None:
        return "领苗交接单不存在"
    no = handover.get("交接单号") or handover.get("登记编号")
    status = handover.get("status")
    if status == ST_VOID:
        return f"领苗交接单 {no} 已失效，不能登记播种"
    if status != ST_SIGNED:
        return (f"领苗交接单 {no} 尚未签收（当前状态：{status}），"
                f"未签收的交接单不能登记播种")
    if plot_key not in (None, ""):
        plot_no = str(handover.get("地块编号") or handover.get("地块登记编号") or "")
        if str(plot_key) != plot_no:
            return (f"领苗交接单 {no} 属于地块 {plot_no}，"
                    f"另一块地不能凭同一份苗登记播种")
    return None


def check_sowing_handover(key: Any, plot_key: Any = None) -> tuple[dict[str, Any] | None, str | None]:
    """只读版播种核验，供通用农事登记的校验钩子复用。"""
    handover = find_handover(key)
    error = sowing_gate(handover, plot_key)
    return handover, error


def brief_handover(h: dict[str, Any]) -> dict[str, Any]:
    fields = ["id", "交接单号", "领苗交接单号", "种源登记编号", "种源编号",
              "品种名称", "供应单位", "地块编号", "地块负责人", "种植户",
              "苗份编号", "领取份数", "status", "领取时间", "接手人", "接手时间",
              "签收人", "签收时间", "确认产地", "确认依据版本",
              "播种登记编号", "种植记录编号", "失效原因"]
    return {field: h.get(field, "") for field in fields}


# --------------------------------------------------------------------------- #
# 1) 领苗请求：选择苗源 + 待种地块，原子分配同一份苗
# --------------------------------------------------------------------------- #
def claim_seed(values: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """种植户选中苗源领取苗种，生成领苗交接单并占用苗份。

    成功返回 (交接单, None)；业务冲突返回 (None, 原因)。
    """
    values = values or {}
    source_key = pick(values, ["种源登记编号", "种源编号", "苗源编号", "source_no",
                              "source_id", "种源id", "苗源id"])
    plot_key = pick(values, ["地块编号", "地块登记编号", "plot_no", "plot_id",
                             "地块id", "关联地块"])
    if source_key in (None, ""):
        return None, "缺少种源登记编号：请在领苗看板选择要领取的苗源"
    if plot_key in (None, ""):
        return None, "缺少地块编号：请选择本次领苗对应的待种地块"

    qty = parse_qty(pick(values, ["领取份数", "份数", "领取数量", "数量"]), 1)
    if qty < 1:
        return None, "领取份数必须至少为 1 份"
    applicant = pick(values, ["种植户", "申请人", "领取人", "负责人", "操作人"]) or ""
    remark = pick(values, ["备注说明", "备注", "remark"]) or ""

    with store.edit_multi([HANDOVER_MODULE, SOURCE_MODULE, PLOT_MODULE]) as tables:
        handovers = tables[HANDOVER_MODULE]
        sources = tables[SOURCE_MODULE]
        plots = tables[PLOT_MODULE]

        source = locate(sources, source_key, no_fields=SOURCE_NO_FIELDS)
        if source is None:
            return None, f"苗源 {source_key} 不存在，请先在种源管理登记种源档案"
        plot = locate(plots, plot_key, no_fields=PLOT_NO_FIELDS)
        if plot is None:
            return None, f"地块 {plot_key} 不存在，请先在地块台账登记地块"
        if source.get("status") == "已撤回":
            return None, f"种源 {source.get('登记编号')} 已撤回，不能领取苗种"
        if plot.get("status") == "已撤回":
            return None, f"地块 {plot.get('地块编号')} 已撤回，不能安排领苗"

        src_no = str(source.get("登记编号") or source.get("种源登记编号") or source.get("id"))
        plot_no = str(plot.get("登记编号") or plot.get("地块编号") or plot.get("id"))
        source["登记编号"] = src_no
        plot["登记编号"] = plot_no

        # 该编号下已被占用（未失效）的交接单
        existing = [h for h in handovers
                    if str(h.get("种源登记编号") or h.get("种源编号") or "") == src_no]
        active = [h for h in existing if h.get("status") in ACTIVE_ALLOCATION_STATUSES]
        allocated = sum(handover_qty(h) for h in active)

        total = int_value(first_present(source, STOCK_TOTAL_KEYS))
        explicit_remaining = int_value(first_present(source, STOCK_REMAIN_KEYS))
        if explicit_remaining is not None:
            remaining: int | None = explicit_remaining
        elif total is not None:
            remaining = max(total - allocated, 0)
        else:
            remaining = None  # 未登记库存数量的苗源：不做份数上限计量

        if remaining is not None and remaining < qty:
            holder = next((h for h in active if h.get("status") in (ST_PENDING_TAKE, ST_TAKEN)),
                          active[-1] if active else None)
            if holder is not None:
                holder_plot = holder.get("地块编号") or holder.get("地块登记编号")
                holder_no = holder.get("交接单号") or holder.get("登记编号")
                return None, (
                    f"苗源 {src_no} 的最后一份苗已由地块 {holder_plot} 的领苗交接单 "
                    f"{holder_no} 领取（状态：{holder.get('status')}）；"
                    f"同一份苗只能交给一块地，本次领取被拒绝"
                )
            return None, f"苗源 {src_no} 剩余苗量不足：剩余 {remaining} 份，申请 {qty} 份"

        next_id = max((int(h.get("id", 0) or 0) for h in handovers), default=0) + 1
        handover_no = f"JJ-{next_id:04d}"
        portion_no = f"{src_no}-F{len(existing) + 1:03d}"
        now = now_text()
        basis = current_basis(source)
        plot_owner = str(plot.get("负责人") or "")

        handover = {
            "id": next_id,
            "status": ST_PENDING_TAKE,
            "pending": True,
            "abnormal": False,
            # 交接单编号的多种别名，保证按单号回查/跨模块引用都能命中
            "交接单号": handover_no,
            "领苗交接单号": handover_no,
            "交接单编号": handover_no,
            "登记编号": handover_no,
            # 本次领用关联的种源登记编号（甲号/乙号各自独立）
            "种源登记编号": src_no,
            "种源编号": src_no,
            "种源id": source.get("id"),
            "品种名称": source.get("品种名称", ""),
            "供应单位": source.get("供应单位", ""),
            # 对应待种地块
            "地块编号": plot_no,
            "地块登记编号": plot_no,
            "地块id": plot.get("id"),
            "地块负责人": plot_owner,
            "负责人": plot_owner or str(applicant or ""),
            "种植户": str(applicant or plot_owner),
            "申请人": str(applicant or plot_owner),
            # 苗份身份：同一份苗对应唯一苗份编号
            "领取份数": qty,
            "领取数量": f"{qty}份",
            "苗份编号": portion_no,
            "领取时间": now,
            # 领用当时的有效产地依据快照（更正前的值仍可在此核对）
            "领用产地": basis["产地"],
            "领用产地依据": basis["依据"],
            "领用产地依据编号": basis["依据编号"],
            "领用产地依据名称": basis["依据名称"],
            "领用依据版本": basis["版本"],
            "领用依据时间": now,
            # 接手环节（页面断开重开后据此查明是否已领到）
            "接手人": "",
            "接手时间": "",
            # 地块签收确认时冻结的有效依据
            "签收人": "",
            "签收时间": "",
            "确认产地": "",
            "确认产地依据": "",
            "确认产地依据编号": "",
            "确认产地依据名称": "",
            "确认依据版本": "",
            "确认依据时间": "",
            "确认适用更正单号": "",
            # 下游记录
            "种植记录编号": "",
            "播种登记编号": "",
            "播种时间": "",
            "播种人": "",
            # 失效
            "失效原因": "",
            "失效时间": "",
            "失效人": "",
            # 审计时间线
            "状态流转记录": [
                {"action": "领取", "at": now,
                 "by": str(applicant or plot_owner),
                 "detail": f"选中苗源 {src_no}（苗份 {portion_no}），"
                           f"为地块 {plot_no} 提交领苗请求 {qty} 份"}
            ],
            "生效版本": source.get("生效版本", "V1.0"),
            "备注说明": remark,
        }
        handovers.append(handover)

        # 扣减该编号自己的库存计数（绝不按供应单位合并）
        if remaining is not None:
            source["剩余苗量"] = remaining - qty
        source["已领苗量"] = (int_value(source.get("已领苗量"), 0) or 0) + qty
        source.setdefault("苗量单位", "份")
        source["最近交接单号"] = handover_no
        source["最近领取时间"] = now
        plot["最近交接单号"] = handover_no
        plot["领苗状态"] = ST_PENDING_TAKE
        return handover, None


# --------------------------------------------------------------------------- #
# 2) 交接单状态动作：接手 / 签收确认 / 失效
# --------------------------------------------------------------------------- #
ACTION_MAP = {
    "接手": "take_over",
    "确认接手": "take_over",
    "接手确认": "take_over",
    "签收": "sign",
    "签收确认": "sign",
    "确认领取": "sign",
    "地块确认": "sign",
    "sign": "sign",
    "失效": "void",
    "作废": "void",
    "撤销": "void",
    "交接失效": "void",
    "void": "void",
}


def apply_handover_action(key: Any, action: str,
                          values: dict[str, Any] | None = None
                          ) -> tuple[dict[str, Any] | None, str]:
    """通用动作入口：资源路由与看板专用路由都走这里。"""
    values = values or {}
    kind = ACTION_MAP.get(str(action).strip())
    if kind is None:
        return None, f"动作「{action}」不属于领苗交接单可执行范围"
    if kind == "take_over":
        return take_over_handover(key, values)
    if kind == "sign":
        return sign_handover(key, values)
    return void_handover(key, values)


def take_over_handover(key: Any, values: dict[str, Any]
                        ) -> tuple[dict[str, Any] | None, str]:
    """地块负责人接手苗种。重复接手幂等：重开原单仍能查到已接手状态。"""
    values = values or {}
    with store.edit(HANDOVER_MODULE) as handovers:
        h = locate(handovers, key, no_fields=HANDOVER_NO_FIELDS)
        if h is None:
            return None, f"领苗交接单 {key} 不存在或已归档"
        no = h.get("交接单号") or h.get("登记编号")
        if h.get("status") == ST_VOID:
            return None, f"交接单 {no} 已失效，不能接手"

        now = now_text()
        person = str(pick(values, ["接手人", "负责人", "种植户", "经手人", "操作人"])
                     or h.get("地块负责人") or h.get("种植户") or "")

        if h.get("status") == ST_TAKEN:
            return h, (f"交接单 {no} 已由 {h.get('接手人') or person} 于 "
                       f"{h.get('接手时间')} 接手；重新打开原交接单即可核对，无需重复接手")
        if h.get("status") == ST_SIGNED:
            return h, f"交接单 {no} 已签收（签收人：{h.get('签收人')}），苗种已完成地块确认"

        h["status"] = ST_TAKEN
        h["pending"] = True
        h["abnormal"] = False
        h["接手人"] = person
        h["接手时间"] = now
        h.setdefault("状态流转记录", []).append(
            {"action": "接手", "at": now, "by": person,
             "detail": "地块负责人确认已接手苗种，尚未签收"})
        return h, f"交接单 {no} 已接手，接手人：{person or '未填写'}"


def sign_handover(key: Any, values: dict[str, Any]
                  ) -> tuple[dict[str, Any] | None, str]:
    """地块台账确认领取（签收）：冻结当时产地依据，写入地块种植记录。"""
    values = values or {}
    with store.edit_multi([HANDOVER_MODULE, SOURCE_MODULE, CULTIVATION_MODULE,
                           PLOT_MODULE]) as tables:
        handovers = tables[HANDOVER_MODULE]
        sources = tables[SOURCE_MODULE]
        cultivations = tables[CULTIVATION_MODULE]
        plots = tables[PLOT_MODULE]

        h = locate(handovers, key, no_fields=HANDOVER_NO_FIELDS)
        if h is None:
            return None, f"领苗交接单 {key} 不存在或已归档"
        no = h.get("交接单号") or h.get("登记编号")
        if h.get("status") == ST_VOID:
            return None, f"交接单 {no} 已失效，不能签收确认"

        now = now_text()
        signer = str(pick(values, ["签收人", "确认人", "负责人", "操作人"])
                     or h.get("地块负责人") or h.get("接手人") or "")

        if h.get("status") == ST_SIGNED:
            cult_no = h.get("种植记录编号") or ""
            return h, f"交接单 {no} 已签收，种植记录 {cult_no} 已关联种源、交接单与产地依据"

        source = locate(sources, h.get("种源登记编号"), no_fields=SOURCE_NO_FIELDS)
        plot = locate(plots, h.get("地块编号"), no_fields=PLOT_NO_FIELDS)
        basis = current_basis(source) if source is not None else {
            "产地": h.get("领用产地", ""), "依据编号": h.get("领用产地依据编号", ""),
            "依据名称": h.get("领用产地依据名称", ""),
            "依据": h.get("领用产地依据", ""), "版本": h.get("领用依据版本", "V1.0"),
        }
        corrections = (source or {}).get("产地更正记录") or []
        latest_correction = corrections[-1] if corrections else None

        # 冻结「这次确认当时的有效依据」——之后再更正也不改写本快照
        h["status"] = ST_SIGNED
        h["pending"] = False
        h["abnormal"] = False
        h["签收人"] = signer
        h["签收时间"] = now
        if h.get("status") != ST_SIGNED and not h.get("接手时间"):
            h["接手人"] = h.get("接手人") or signer
            h["接手时间"] = now
        h["确认产地"] = basis["产地"]
        h["确认产地依据"] = basis["依据"]
        h["确认产地依据编号"] = basis["依据编号"]
        h["确认产地依据名称"] = basis["依据名称"]
        h["确认依据版本"] = basis["版本"]
        h["确认依据时间"] = now
        if latest_correction:
            h["确认适用更正单号"] = latest_correction.get("更正单号", "")
        if signer:
            h["负责人"] = signer

        # 写到地块的种植记录（农事台账），三要素 + 产地依据全部关联
        cult_no = h.get("种植记录编号")
        cult = next((c for c in cultivations if c.get("登记编号") == cult_no), None) if cult_no else None
        if cult is None:
            cult_id = max((int(c.get("id", 0) or 0) for c in cultivations), default=0) + 1
            cult_no = f"CULT-LM-{cult_id:04d}"
            cult = {
                "id": cult_id,
                "status": "已确认",
                "pending": False,
                "abnormal": False,
                "操作类型": "领苗确认",
                "操作日期": today_text(),
                "使用农资": f"{h.get('品种名称', '')}种苗 {h.get('苗份编号', '')}"
                           f"（{h.get('领取份数', 1)}份）",
                "操作人员": signer or h.get("地块负责人", ""),
                "登记编号": cult_no,
                "负责人": h.get("地块负责人") or signer,
                "生效版本": basis["版本"],
                "备注说明": (
                    f"地块台账凭领苗交接单 {no} 确认实际批次 {h.get('苗份编号', '')}；"
                    f"关联种源登记编号 {h.get('种源登记编号', '')}；"
                    f"产地依据：{basis['依据'] or basis['产地']}（{basis['版本']}）；"
                    f"领用当时产地：{h.get('领用产地', '')}"
                ),
                "关联地块": h.get("地块编号"),
                "种源编号": h.get("种源登记编号"),
                "种源登记编号": h.get("种源登记编号"),
                "关联领苗交接单": no,
                "领苗交接单号": no,
                "苗份编号": h.get("苗份编号", ""),
                "产地": basis["产地"],
                "确认产地": basis["产地"],
                "领用产地": h.get("领用产地", ""),
                "产地依据": basis["依据"],
                "产地依据编号": basis["依据编号"],
                "产地依据名称": basis["依据名称"],
                "产地依据版本": basis["版本"],
                "确认适用更正单号": h["确认适用更正单号"],
                "交接单状态": ST_SIGNED,
                "记录来源": "领苗签收自动生成",
            }
            cultivations.append(cult)
            h["种植记录编号"] = cult_no

        h.setdefault("状态流转记录", []).append(
            {"action": "签收/确认领取", "at": now, "by": signer,
             "detail": f"地块确认实际批次，按本次确认冻结有效产地依据 "
                       f"{basis['版本']}：{basis['产地']}"})
        if plot is not None:
            plot["领苗状态"] = "已签收待播种"
            plot["最近交接单号"] = no
        return h, (f"地块 {h.get('地块编号')} 已确认领取交接单 {no}；"
                   f"种植记录 {cult_no} 已关联种源登记编号 {h.get('种源登记编号')}、"
                   f"领苗交接单 {no} 与产地依据（{basis['版本']}）")


def void_handover(key: Any, values: dict[str, Any]
                  ) -> tuple[dict[str, Any] | None, str]:
    """失效交接单：未签收的交接单失效后释放苗份，且永远不能登记播种。"""
    values = values or {}
    with store.edit_multi([HANDOVER_MODULE, SOURCE_MODULE]) as tables:
        handovers = tables[HANDOVER_MODULE]
        sources = tables[SOURCE_MODULE]
        h = locate(handovers, key, no_fields=HANDOVER_NO_FIELDS)
        if h is None:
            return None, f"领苗交接单 {key} 不存在或已归档"
        no = h.get("交接单号") or h.get("登记编号")
        if h.get("status") == ST_SIGNED:
            return None, f"交接单 {no} 已签收并写入种植记录，不能失效；苗种异常请走核查或退货流程"
        if h.get("status") == ST_VOID:
            return h, f"交接单 {no} 已是失效状态，不能登记播种"

        now = now_text()
        reason = str(pick(values, ["失效原因", "原因", "备注说明", "备注"]) or "交接单失效")
        operator = str(pick(values, ["失效人", "操作人", "供应员", "负责人"]) or "")
        h["status"] = ST_VOID
        h["pending"] = False
        h["abnormal"] = True
        h["失效原因"] = reason
        h["失效时间"] = now
        h["失效人"] = operator
        h.setdefault("状态流转记录", []).append(
            {"action": "失效", "at": now, "by": operator, "detail": reason})

        # 释放该苗份，使最后一份可重新被其他地块领取
        source = locate(sources, h.get("种源登记编号"), no_fields=SOURCE_NO_FIELDS)
        if source is not None:
            qty = handover_qty(h)
            if isinstance(source.get("剩余苗量"), int):
                source["剩余苗量"] = int(source["剩余苗量"]) + qty
            source["已领苗量"] = max((int_value(source.get("已领苗量"), 0) or 0) - qty, 0)
        return h, f"交接单 {no} 已失效（原因：{reason}），对应苗源份额已释放；失效交接单不能登记播种"


# --------------------------------------------------------------------------- #
# 3) 苗源产地更正：前后值留痕、版本递增、当前值更新
# --------------------------------------------------------------------------- #
def correct_origin(source_key: Any, values: dict[str, Any]
                   ) -> tuple[dict[str, Any] | None, str]:
    """供应员提交苗源产地更正。返回 ({"source":..., "correction":...}, 消息)。"""
    values = values or {}
    new_origin = pick(values, ["更正后产地", "新产地", "产地", "种源产地", "new_origin", "origin"])
    new_code = pick(values, ["更正后依据编号", "新依据编号", "产地依据编号", "依据编号", "basis_code"])
    new_name = pick(values, ["更正后依据名称", "新依据名称", "产地依据名称", "依据名称", "basis_name"])
    operator = str(pick(values, ["供应员", "提交人", "更正人", "操作人"]) or "供应员")
    reason = str(pick(values, ["更正原因", "原因", "备注说明", "备注", "reason"]) or "苗源产地信息更正")

    if not any(v not in (None, "") for v in (new_origin, new_code, new_name)):
        return None, "请至少填写更正后的产地或产地依据（编号/名称）"

    with store.edit(SOURCE_MODULE) as sources:
        source = locate(sources, source_key, no_fields=SOURCE_NO_FIELDS)
        if source is None:
            return None, f"种源 {source_key} 不存在，无法提交产地更正"

        src_no = source.get("登记编号") or source.get("种源登记编号")
        old_origin = source.get("种源产地", "")
        old_code = source.get("产地依据编号", "")
        old_name = source.get("产地依据名称", "")
        old_version = source.get("生效版本") or "V1.0"

        final_origin = str(new_origin) if new_origin not in (None, "") else str(old_origin or "")
        final_code = str(new_code) if new_code not in (None, "") else str(old_code or "")
        final_name = str(new_name) if new_name not in (None, "") else str(old_name or "")
        if (final_origin == str(old_origin or "") and final_code == str(old_code or "")
                and final_name == str(old_name or "")):
            return None, "更正后的值与当前值完全相同，无需提交产地更正"

        history = source.setdefault("产地更正记录", [])
        correction = {
            "id": max((int(c.get("id", 0) or 0) for c in history), default=0) + 1,
            "更正单号": f"GC-{src_no}-{len(history) + 1:02d}",
            "种源登记编号": src_no,
            "品种名称": source.get("品种名称", ""),
            "供应单位": source.get("供应单位", ""),
            "更正前产地": old_origin,
            "更正后产地": final_origin,
            "更正前依据编号": old_code,
            "更正后依据编号": final_code,
            "更正前依据名称": old_name,
            "更正后依据名称": final_name,
            "更正前版本": old_version,
            "更正后版本": bump_version(old_version),
            "供应员": operator,
            "更正时间": now_text(),
            "更正原因": reason,
            "状态": "已生效",
        }
        history.append(correction)
        source["种源产地"] = final_origin
        source["产地依据编号"] = final_code
        source["产地依据名称"] = final_name
        source["生效版本"] = correction["更正后版本"]
        source["最近更正单号"] = correction["更正单号"]
        source["最近更正时间"] = correction["更正时间"]
        return ({"source": source, "correction": correction},
                f"种源 {src_no} 产地更正已提交：{old_origin or '（空）'} → {final_origin}，"
                f"版本 {old_version} → {correction['更正后版本']}；更正前后值均可在更正记录中核对")


def list_corrections(source_key: Any = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for source in store.rows(SOURCE_MODULE):
        if source_key is not None:
            matched = (str(source.get("登记编号") or "") == str(source_key)
                       or str(source.get("id")) == str(source_key))
            if not matched:
                continue
        for correction in source.get("产地更正记录") or []:
            rows.append(correction)
    return rows


# --------------------------------------------------------------------------- #
# 4) 播种登记：凭已签收交接单生成播种农事记录，冻结产地依据
# --------------------------------------------------------------------------- #
def register_sowing(values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    values = values or {}
    handover_key = pick(values, ["领苗交接单号", "交接单号", "领苗交接单编号",
                                 "handover_no", "handover_id", "交接单id"])
    if handover_key in (None, ""):
        return None, "请提供领苗交接单号"
    sowing_date = str(pick(values, ["播种日期", "操作日期", "日期"]) or today_text())
    operator = str(pick(values, ["操作人员", "播种人", "登记人", "操作人"]) or "")
    plot_key = pick(values, ["地块编号", "关联地块", "plot_no"])

    with store.edit_multi([HANDOVER_MODULE, CULTIVATION_MODULE]) as tables:
        handovers = tables[HANDOVER_MODULE]
        cultivations = tables[CULTIVATION_MODULE]

        h = locate(handovers, handover_key, no_fields=HANDOVER_NO_FIELDS)
        error = sowing_gate(h, plot_key)
        if error:
            return None, error

        no = h.get("交接单号")
        existing = next((c for c in cultivations
                         if str(c.get("关联领苗交接单") or c.get("领苗交接单号") or "") == str(no)
                         and c.get("记录来源") == "播种登记"), None)
        if existing is not None:
            h["播种登记编号"] = existing.get("登记编号", "")
            h["播种时间"] = existing.get("操作日期", h.get("播种时间", ""))
            return existing, f"交接单 {no} 已登记播种（记录 {existing.get('登记编号')}），请勿重复登记"

        cult_id = max((int(c.get("id", 0) or 0) for c in cultivations), default=0) + 1
        sow_no = f"SOW-{cult_id:04d}"
        basis_origin = h.get("确认产地") or h.get("领用产地") or ""
        basis_code = h.get("确认产地依据编号") or h.get("领用产地依据编号") or ""
        basis_name = h.get("确认产地依据名称") or h.get("领用产地依据名称") or ""
        basis_text = h.get("确认产地依据") or h.get("领用产地依据") or ""
        basis_version = h.get("确认依据版本") or h.get("领用依据版本") or "V1.0"
        record = {
            "id": cult_id,
            "status": "已确认",
            "pending": False,
            "abnormal": False,
            "操作类型": "播种",
            "操作日期": sowing_date,
            "使用农资": str(pick(values, ["使用农资", "农资", "种苗"])
                           or f"{h.get('品种名称', '')}种苗 {h.get('苗份编号', '')}"),
            "操作人员": operator or h.get("签收人") or h.get("地块负责人", ""),
            "登记编号": sow_no,
            "负责人": h.get("地块负责人", ""),
            "生效版本": basis_version,
            "备注说明": (f"凭已签收领苗交接单 {no} 登记播种；产地依据按签收确认回查："
                        f"{basis_text or basis_origin}（{basis_version}）"),
            "关联地块": h.get("地块编号"),
            "种源编号": h.get("种源登记编号"),
            "种源登记编号": h.get("种源登记编号"),
            "关联领苗交接单": no,
            "领苗交接单号": no,
            "苗份编号": h.get("苗份编号", ""),
            "产地": basis_origin,
            "产地依据": basis_text,
            "产地依据编号": basis_code,
            "产地依据名称": basis_name,
            "产地依据版本": basis_version,
            "记录来源": "播种登记",
            "交接单状态": ST_SIGNED,
        }
        cultivations.append(record)
        h["播种登记编号"] = sow_no
        h["播种时间"] = now_text()
        h["播种人"] = record["操作人员"]
        h.setdefault("状态流转记录", []).append(
            {"action": "登记播种", "at": now_text(), "by": record["操作人员"],
             "detail": f"播种记录 {sow_no}，依据签收冻结产地 {basis_origin}（{basis_version}）"})
        return record, f"已凭交接单 {no} 登记播种，种植记录 {sow_no} 已关联种源、交接单与签收时产地依据"


# --------------------------------------------------------------------------- #
# 5) 核查与看板聚合
# --------------------------------------------------------------------------- #
def handover_detail(key: Any) -> dict[str, Any] | None:
    """交接单详情 + 持有人核查 + 产地更正适用性 + 播种闸门状态。"""
    h = find_handover(key)
    if h is None:
        return None
    no = h.get("交接单号") or h.get("登记编号")
    source = find_source(h.get("种源登记编号"))
    plot = find_plot(h.get("地块编号"))
    planting_records = [
        c for c in store.rows(CULTIVATION_MODULE)
        if str(c.get("关联领苗交接单") or c.get("领苗交接单号") or "") == str(no)
    ]
    corrections = list((source or {}).get("产地更正记录") or [])
    sign_time = h.get("签收时间") or ""
    latest = corrections[-1] if corrections else None

    if h.get("status") == ST_SIGNED:
        applied_before_sign = [c for c in corrections
                              if c.get("更正时间", "") and sign_time
                              and c["更正时间"] <= sign_time]
        applies = bool(applied_before_sign) or bool(h.get("确认适用更正单号"))
        if applies:
            verdict = ("产地更正提交于签收确认之前，签收时冻结的有效依据已包含该次更正；"
                        "可按本次确认回查当时依据")
        else:
            verdict = ("产地更正发生在签收确认之后，本次领用按签收时冻结的有效依据回查，"
                       "后续更正不改写本次确认")
    elif h.get("status") == ST_VOID:
        applies = False
        verdict = "交接单已失效，苗份已释放，不能用于播种登记"
    else:
        applies = None
        verdict = "交接单尚未签收：苗种已在接手人手中，但产地更正是否适用于本次领用，" \
                  "以签收确认时冻结的有效依据为准"

    gate_error = sowing_gate(h)
    if source is not None:
        source_basis = current_basis(source)
    else:
        source_basis = {
            "产地": h.get("领用产地", ""),
            "依据编号": h.get("领用产地依据编号", ""),
            "依据名称": h.get("领用产地依据名称", ""),
            "依据": h.get("领用产地依据", ""),
            "版本": h.get("领用依据版本", "V1.0"),
        }
    return {
        "handover": h,
        "holder": {
            "地块编号": h.get("地块编号", ""),
            "地块负责人": h.get("地块负责人", ""),
            "种植户": h.get("种植户", ""),
            "接手人": h.get("接手人", ""),
            "接手时间": h.get("接手时间", ""),
            "签收人": h.get("签收人", ""),
            "签收时间": h.get("签收时间", ""),
            "当前持有状态": h.get("status", ""),
            "苗份编号": h.get("苗份编号", ""),
        },
        "source": {
            "登记编号": (source or {}).get("登记编号", h.get("种源登记编号", "")),
            "品种名称": (source or {}).get("品种名称", h.get("品种名称", "")),
            "供应单位": (source or {}).get("供应单位", h.get("供应单位", "")),
            **source_basis,
        },
        "plot": plot,
        "corrections": corrections,
        "timeline": h.get("状态流转记录", []),
        "origin_check": {
            "领用当时依据": {
                "产地": h.get("领用产地", ""),
                "产地依据编号": h.get("领用产地依据编号", ""),
                "产地依据名称": h.get("领用产地依据名称", ""),
                "版本": h.get("领用依据版本", ""),
                "时间": h.get("领用依据时间", ""),
            },
            "签收确认依据": {
                "产地": h.get("确认产地", ""),
                "产地依据编号": h.get("确认产地依据编号", ""),
                "产地依据名称": h.get("确认产地依据名称", ""),
                "版本": h.get("确认依据版本", ""),
                "时间": h.get("确认依据时间", ""),
                "适用更正单号": h.get("确认适用更正单号", ""),
            } if h.get("status") == ST_SIGNED else None,
            "最新产地更正": latest,
            "更正适用于本次领用": applies,
            "核查结论": verdict,
        },
        "planting_records": planting_records,
        "sowing": {
            "允许登记播种": gate_error is None,
            "拦截原因": gate_error,
            "已登记播种编号": h.get("播种登记编号", ""),
        },
    }


def build_board() -> dict[str, Any]:
    """领苗看板：按待种地块呈现剩余苗源与已接手的交接。"""
    sources = store.rows(SOURCE_MODULE)
    handovers = store.rows(HANDOVER_MODULE)
    plots = store.rows(PLOT_MODULE)
    cultivations = store.rows(CULTIVATION_MODULE)

    source_rows: list[dict[str, Any]] = []
    supplier_groups: dict[str, list[str]] = {}
    for source in sources:
        src_no = str(source.get("登记编号") or source.get("id"))
        hs = [h for h in handovers
              if str(h.get("种源登记编号") or h.get("种源编号") or "") == src_no]
        active = [h for h in hs if h.get("status") in ACTIVE_ALLOCATION_STATUSES]
        allocated = sum(handover_qty(h) for h in active)
        total = int_value(first_present(source, STOCK_TOTAL_KEYS))
        explicit_remaining = int_value(first_present(source, STOCK_REMAIN_KEYS))
        if explicit_remaining is not None:
            remaining: int | None = explicit_remaining
        elif total is not None:
            remaining = max(total - allocated, 0)
        else:
            remaining = None
        basis = current_basis(source)
        supplier = str(source.get("供应单位") or "未填写供应单位")
        supplier_groups.setdefault(supplier, []).append(src_no)
        source_rows.append({
            **source,
            "登记编号": src_no,
            "苗源总数": total if total is not None else source.get("苗源数量", ""),
            "已领苗量": allocated,
            "剩余苗量": remaining if remaining is not None else "未计量",
            "库存可领": source.get("status") != "已撤回" and (remaining is None or remaining > 0),
            "产地依据": basis["依据"] or basis["产地"],
            "产地依据版本": basis["版本"],
            "进行中交接": [brief_handover(h) for h in active
                          if h.get("status") in (ST_PENDING_TAKE, ST_TAKEN)],
            "已签收交接": [brief_handover(h) for h in active if h.get("status") == ST_SIGNED],
            "最近更正": (source.get("产地更正记录") or [None])[-1],
        })

    plot_rows: list[dict[str, Any]] = []
    for plot in plots:
        pno = str(plot.get("登记编号") or plot.get("地块编号") or plot.get("id"))
        ph = [h for h in handovers
              if str(h.get("地块编号") or h.get("地块登记编号") or "") == pno]
        pc = [c for c in cultivations if str(c.get("关联地块") or "") == pno]
        sown = any(c.get("操作类型") == "播种"
                   and (c.get("记录来源") == "播种登记"
                        or str(c.get("登记编号", "")).startswith("SOW-"))
                   for c in pc)
        signed = [h for h in ph if h.get("status") == ST_SIGNED]
        in_flight = [h for h in ph if h.get("status") in (ST_PENDING_TAKE, ST_TAKEN)]
        if sown:
            stage = "已播种"
        elif signed:
            stage = "已签收待播种"
        elif in_flight:
            stage = "领苗交接中"
        else:
            stage = "待领苗"
        plot_rows.append({
            **plot,
            "地块编号": plot.get("地块编号") or pno,
            "登记编号": pno,
            "种植阶段": stage,
            "待种": stage != "已播种",
            "交接单": [brief_handover(h) for h in sorted(ph, key=lambda x: int(x.get("id", 0) or 0))],
        })

    corrections = list_corrections()
    ordered_handovers = sorted(handovers, key=lambda h: int(h.get("id", 0) or 0))
    remaining_sum = sum(r["剩余苗量"] for r in source_rows if isinstance(r.get("剩余苗量"), int))
    board = {
        "generated_at": now_text(),
        "stats": {
            "种源编号行数": len(source_rows),
            "同供应单位组数": len(supplier_groups),
            "待种地块数": sum(1 for p in plot_rows if p["待种"]),
            "交接单总数": len(ordered_handovers),
            ST_PENDING_TAKE: sum(1 for h in handovers if h.get("status") == ST_PENDING_TAKE),
            ST_TAKEN: sum(1 for h in handovers if h.get("status") == ST_TAKEN),
            ST_SIGNED: sum(1 for h in handovers if h.get("status") == ST_SIGNED),
            ST_VOID: sum(1 for h in handovers if h.get("status") == ST_VOID),
            "产地更正次数": len(corrections),
            "剩余可领份数": remaining_sum,
        },
        # 同一供应单位下的不同种源编号始终分行列示，互不扣减
        "supplier_groups": [
            {"供应单位": supplier, "种源登记编号": nos, "行数": len(nos)}
            for supplier, nos in supplier_groups.items()
        ],
        "seed_sources": source_rows,
        "plots": plot_rows,
        "handovers": [brief_handover(h) for h in ordered_handovers],
        "origin_corrections": corrections,
    }
    return board
