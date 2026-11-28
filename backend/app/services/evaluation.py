"""evaluation领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

签认结论前先做评分与结论一致性校验：互相冲突的记录不予受理，
生成冲突处理回执，且不触碰传承人已在办理的整改。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.eval_workflow import detect_conflict, eval_workflow_service
from app.store import store


class EvaluationService(BaseModuleService):
    MODULE = "evaluation"
    ENTITY = "评估记录"
    OPERATION_TERM = "签认结论"
    LIST_FIELDS = ["评估对象", "评估指标", "评估得分", "评估结论", "评估日期", "评估人员", "整改要求", "备注说明"]
    REQUIRED_FIELDS = ["评估对象", "评估指标", "评估得分"]
    STATUS_ORDER = ["草稿", "待签认", "已签认", "已整改"]
    ACTION_RULES = {"签认结论": "已签认", "申诉反馈": "待签认", "提交整改": "已整改"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "签认结论":
            entry = store.find(self.MODULE, entry_id)
            if entry is not None:
                conflict = detect_conflict(entry)
                if conflict:
                    receipt = eval_workflow_service.register_conflict(entry, conflict)
                    return None, (
                        f"签认未受理：{conflict}；"
                        f"本次受理状态：{receipt['受理状态']}；"
                        f"已生成冲突处理回执 {receipt['id']}，"
                        f"更正材料前不影响已在办理的整改"
                    )
        return super().run_action(entry_id, action)
