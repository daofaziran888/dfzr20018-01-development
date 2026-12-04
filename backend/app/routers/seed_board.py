"""领苗看板专用接口。

主路径挂在 /api/seed-board 下；同时提供几组等价别名，方便按现有
「/api/{module}」资源约定或不同命名习惯调用。业务判断都在
app.services.seed_board，本层只做参数接收与回执包装。

领苗交接单也注册为通用模块 seed_handover：
- GET  /api/seed_handover                交接单列表（可按交接单号等过滤）
- GET  /api/seed_handover/{id}           交接单详情（数字 id）
- POST /api/seed_handover                提交领苗请求（等价于 claims）
- POST /api/seed_handover/{id}/actions   接手 / 签收 / 失效（values 或顶层字段）
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query

from app.schemas import ActionResult
from app.services import seed_board

router = APIRouter(prefix="/api", tags=["领苗看板"])


@router.get("/seed-board")
@router.get("/seed_source/board")
@router.get("/seed-source/board")
@router.get("/collection-board")
@router.get("/seed-collection-board")
@router.get("/seedling-board")
def get_board() -> dict[str, Any]:
    """领苗看板：剩余苗源（按种源编号逐行）、待种地块、已接手交接与更正记录。"""
    return seed_board.build_board()


@router.post("/seed-board/claims", response_model=ActionResult)
@router.post("/seed_source/claims", response_model=ActionResult)
@router.post("/seed_source/claim", response_model=ActionResult)
@router.post("/seed-source/claims", response_model=ActionResult)
@router.post("/seed-handover/claims", response_model=ActionResult)
def claim_seed(body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    """种植户选中苗源领取苗种，原子创建领苗交接单并占用苗份。"""
    handover, error = seed_board.claim_seed(body or {})
    if handover is None:
        return ActionResult(ok=False, message=error or "领苗请求失败")
    return ActionResult(
        ok=True,
        message=(f"领苗交接单 {handover['交接单号']} 已创建：苗份 {handover['苗份编号']} "
                 f"已分配给地块 {handover['地块编号']}，请按交接单完成接手与签收"),
        entry=handover,
    )


@router.get("/seed-board/handovers")
def list_board_handovers(
    status: str | None = Query(default=None),
    地块编号: str | None = Query(default=None),
    种源登记编号: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    """看板视角的交接单列表，附带是否允许播种的闸门状态。"""
    board = seed_board.build_board()
    items = board["handovers"]
    if status:
        items = [h for h in items if h.get("status") == status]
    if 地块编号:
        items = [h for h in items if str(h.get("地块编号", "")) == 地块编号]
    if 种源登记编号:
        items = [h for h in items
                 if str(h.get("种源登记编号", "")) == 种源登记编号]
    if keyword:
        kw = keyword.casefold()
        items = [h for h in items
                 if any(kw in str(v).casefold() for v in h.values() if v is not None)]
    return {"items": items, "total": len(items)}


@router.get("/seed-board/handovers/{key}")
@router.get("/seed-handovers/{key}")
@router.get("/seed_handover/by-no/{key}")
@router.get("/seed_handover/by_no/{key}")
def get_handover(key: str) -> dict[str, Any]:
    """按交接单号（或 id）打开原交接单：状态、持有人、时间线、依据核查一应俱全。"""
    detail = seed_board.handover_detail(key)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"领苗交接单 {key} 不存在")
    return detail


@router.get("/seed-board/verify/{key}")
@router.get("/seed-handovers/{key}/verify")
def verify_handover(key: str) -> dict[str, Any]:
    """播种登记前核查：苗在谁手里、产地更正是否适用于本次领用、能否播种。"""
    detail = seed_board.handover_detail(key)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"领苗交接单 {key} 不存在")
    return detail


@router.post("/seed-board/handovers/{key}/take-over", response_model=ActionResult)
@router.post("/seed-handovers/{key}/take-over", response_model=ActionResult)
def take_over(key: str, body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    handover, message = seed_board.take_over_handover(key, body or {})
    return ActionResult(ok=handover is not None, message=message, entry=handover)


@router.post("/seed-board/handovers/{key}/sign", response_model=ActionResult)
@router.post("/seed-handovers/{key}/sign", response_model=ActionResult)
def sign_handover(key: str, body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    """地块台账确认领取：签收并把种源编号、交接单、产地依据写入地块种植记录。"""
    handover, message = seed_board.sign_handover(key, body or {})
    return ActionResult(ok=handover is not None, message=message, entry=handover)


@router.post("/seed-board/handovers/{key}/void", response_model=ActionResult)
@router.post("/seed-handovers/{key}/void", response_model=ActionResult)
def void_handover(key: str, body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    handover, message = seed_board.void_handover(key, body or {})
    return ActionResult(ok=handover is not None, message=message, entry=handover)


@router.get("/seed-board/sources/{key}/origin-corrections")
@router.get("/seed_source/{key}/origin-corrections")
def list_origin_corrections(key: str) -> dict[str, Any]:
    """核对某个种源编号产地更正前后的值与版本链。"""
    source = seed_board.find_source(key)
    if source is None:
        raise HTTPException(status_code=404, detail=f"种源 {key} 不存在")
    corrections = source.get("产地更正记录") or []
    return {
        "source": {
            "id": source.get("id"),
            "登记编号": source.get("登记编号"),
            "品种名称": source.get("品种名称"),
            "供应单位": source.get("供应单位"),
            "当前种源产地": source.get("种源产地"),
            "当前产地依据编号": source.get("产地依据编号", ""),
            "当前产地依据名称": source.get("产地依据名称", ""),
            "当前版本": source.get("生效版本"),
        },
        "corrections": corrections,
        "total": len(corrections),
    }


@router.post("/seed-board/sources/{key}/origin-correction", response_model=ActionResult)
@router.post("/seed_source/{key}/origin-correction", response_model=ActionResult)
def submit_origin_correction(key: str,
                              body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    """供应员提交苗源产地更正（保留前后值，版本递增）。"""
    result, message = seed_board.correct_origin(key, body or {})
    if result is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=result["source"])


@router.get("/seed-board/origin-corrections")
def list_all_origin_corrections() -> dict[str, Any]:
    """全量产地更正记录，供供应员/核查人前后值核对。"""
    corrections = seed_board.list_corrections()
    return {"items": corrections, "total": len(corrections)}


@router.post("/seed-board/sowing", response_model=ActionResult)
@router.post("/sowing", response_model=ActionResult)
@router.post("/sowing-registration", response_model=ActionResult)
@router.post("/cultivation/sowing", response_model=ActionResult)
def register_sowing(body: dict[str, Any] = Body(default_factory=dict)) -> ActionResult:
    """明天登记播种：凭已签收且有效的交接单生成播种种植记录。"""
    record, message = seed_board.register_sowing(body or {})
    return ActionResult(ok=record is not None, message=message, entry=record)
