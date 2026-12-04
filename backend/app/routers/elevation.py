"""剖面高程确认单领域接口。

通用资源路由仍提供列表/登记/导出/通用动作；本路由承载基准更正、点位签认、
分段复核、重开、复算与验收回执等需要结构化入参的领域动作。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas import ActionResult, SheetActionPayload
from app.services import service_for

router = APIRouter(prefix="/api/elevation-sheets", tags=["剖面高程确认单"])


def _service():
    service = service_for("elevation_confirmation")
    if service is None:  # pragma: no cover - 注册失败属于装配错误
        raise HTTPException(status_code=500, detail="剖面高程确认单服务未注册")
    return service


@router.post("", response_model=ActionResult)
def open_sheet(payload: SheetActionPayload) -> ActionResult:
    """编制确认单，可同时登记整组复核起点。"""
    service = _service()
    entry, missing = service.open_sheet(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="剖面高程确认单已编制", entry=entry)


@router.get("/{sheet_id}")
def sheet_detail(sheet_id: int) -> dict[str, Any]:
    """确认单全貌：基准版本、测点复算高程、分段复算层厚。"""
    result = _service().sheet_detail(sheet_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "确认单不存在"))
    return result


@router.post("/{sheet_id}/points", response_model=ActionResult)
def sign_point(sheet_id: int, payload: SheetActionPayload) -> ActionResult:
    """点位签认；跨探方同名控制点在此拒收。"""
    entry, message = _service().sign_point(sheet_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{sheet_id}/segments", response_model=ActionResult)
def add_segment(sheet_id: int, payload: SheetActionPayload) -> ActionResult:
    """登记复核分段及其上下界测点。"""
    entry, message = _service().add_segment(sheet_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{sheet_id}/segments/verify", response_model=ActionResult)
def verify_segment(sheet_id: int, payload: SheetActionPayload) -> ActionResult:
    """分段层厚复核；已复核段保留原签名与原始读数，补正不得静默重签。"""
    entry, message = _service().verify_segment(sheet_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{sheet_id}/corrections", response_model=ActionResult)
def submit_correction(sheet_id: int, payload: SheetActionPayload) -> ActionResult:
    """补报新高程：追加基准版本并更正共同零点，冻结历史读数与签名。"""
    entry, message = _service().submit_correction(sheet_id, payload.values)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/{sheet_id}/reopen", response_model=ActionResult)
def reopen_sheet(sheet_id: int) -> ActionResult:
    """换基准后重新打开原单，查看未结段可沿用的已确认测点与待复测原点。"""
    entry, message = _service().reopen_sheet(sheet_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/{sheet_id}/recompute")
def recompute(sheet_id: int) -> dict[str, Any]:
    """从同一份测点记录复算整组起点与各段在全部基准版本下的高程。"""
    result = _service().recompute_elevations(sheet_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "确认单不存在"))
    return result


@router.get("/{sheet_id}/acceptance")
def acceptance_receipt(sheet_id: int) -> dict[str, Any]:
    """验收回执：第二段能否按整组旧测点继续复核、能否现场使用、哪方重新签测。"""
    result = _service().acceptance_receipt(sheet_id)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "确认单不存在"))
    return result


@router.post("/{sheet_id}/accept", response_model=ActionResult)
def accept_sheet(sheet_id: int) -> ActionResult:
    """验收结案；仍有分段不满足现场使用条件时拒绝结案。"""
    entry, message = _service().accept_sheet(sheet_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/tasks/resurvey")
def resurvey_tasks() -> dict[str, Any]:
    """测绘人员领取待复测原点清单。"""
    return _service().resurvey_tasks()
