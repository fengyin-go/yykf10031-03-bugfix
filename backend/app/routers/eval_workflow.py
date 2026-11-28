"""传承评估整改复核工作流接口：判定规则、冲突回执、复核、更正与整改领取。

路由前缀 /api/eval-workflow，必须先于通用资源路由注册，
避免被 /api/{module} 动态路径抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ClaimPayload, CorrectPayload, ReviewPayload
from app.services.eval_workflow import eval_workflow_service, judgment_rules

router = APIRouter(prefix="/api/eval-workflow", tags=["评估整改复核"])


@router.get("/rules")
def list_judgment_rules() -> dict[str, Any]:
    """评估判定规则：各指标及格线及分数-结论一致性要求。"""
    return {"rules": judgment_rules()}


@router.get("/conflicts")
def list_conflict_receipts() -> dict[str, Any]:
    """冲突处理回执列表。"""
    items = eval_workflow_service.list_receipts()
    return {"items": items, "total": len(items)}


@router.get("/conflicts/{receipt_id}")
def get_conflict_receipt(receipt_id: str) -> dict[str, Any]:
    """回执详情：含原始记分快照、复核意见与待补登记原因。"""
    receipt = eval_workflow_service.find_receipt(receipt_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"冲突处理回执 {receipt_id} 不存在")
    return receipt


@router.post("/conflicts/{receipt_id}/review")
def submit_review(receipt_id: str, payload: ReviewPayload) -> dict[str, Any]:
    """提交复核意见：许可未生效留下可回查的待补原因，生效则当场登记。"""
    ok, message, receipt = eval_workflow_service.submit_review(
        receipt_id, payload.复核人, payload.复核意见, payload.许可已生效
    )
    if receipt is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": ok, "message": message, "receipt": receipt}


@router.post("/conflicts/{receipt_id}/correct")
def correct_evaluation(receipt_id: str, payload: CorrectPayload) -> dict[str, Any]:
    """更正冲突评估材料，更正前快照留痕供回查。"""
    ok, message, entry = eval_workflow_service.correct_evaluation(
        receipt_id, payload.values, payload.更正人
    )
    if not ok and entry is None:
        raise HTTPException(status_code=404, detail=message)
    return {"ok": ok, "message": message, "entry": entry}


@router.get("/evaluations/{evaluation_id}/history")
def evaluation_history(evaluation_id: int) -> dict[str, Any]:
    """回查评估记录：当前内容、更正前快照（当时的分数、结论）、已领取整改。"""
    history = eval_workflow_service.evaluation_history(evaluation_id)
    if history is None:
        raise HTTPException(status_code=404, detail=f"评估记录 {evaluation_id} 不存在或已归档")
    return history


@router.get("/rectifications")
def rectification_board() -> dict[str, Any]:
    """管理台整改列表：待整改传承人及其实际不合格评估的整改依据。"""
    items = eval_workflow_service.rectification_board()
    return {"items": items, "total": len(items)}


@router.post("/rectifications/claim")
def claim_rectification(payload: ClaimPayload) -> dict[str, Any]:
    """领取整改：按评估记录单独办理，返回实际不合格评估的整改依据。"""
    ok, message, claim = eval_workflow_service.claim_rectification(
        payload.inheritor_id, payload.evaluation_id
    )
    return {"ok": ok, "message": message, "claim": claim}


@router.get("/rectifications/claims")
def list_claims(inheritor_id: int | None = Query(default=None)) -> dict[str, Any]:
    """已领取整改回查，可按传承人过滤。"""
    items = eval_workflow_service.list_claims(inheritor_id)
    return {"items": items, "total": len(items)}
