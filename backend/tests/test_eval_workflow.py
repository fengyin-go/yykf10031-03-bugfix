"""测试传承评估整改复核工作流：签认联动、冲突受理、复核更正与整改领取。

场景主线（钱可宁工序操作评估，60分及格）：
1. 第一份 44 分不合格已签认并领取整改，传承人管理台显示待整改；
2. 第二份 44 分却写「优秀」，评分与结论冲突，签认不予受理，
   且不能解除前一次已在办理的整改；
3. 复核人持冲突处理回执核验原始记分，许可未生效留待补原因，
   许可生效当场登记意见；
4. 更正材料后按实际 44 分重新签认不合格，管理台单独办理第二份整改；
5. 更正后仍可回查当时的分数、结论和已领取的整改。
"""
from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from app.services import service_for
from app.services.data_flow import flow_evaluation_to_inheritor
from app.services.eval_workflow import (
    detect_conflict,
    eval_workflow_service,
    is_negative_conclusion,
    is_qualified_conclusion,
    parse_score,
    threshold_for,
)
from app.store import store


def _qian_inheritor() -> dict:
    row = next(r for r in store.rows("inheritor") if r.get("姓名") == "钱可宁")
    return row


def _qian_evaluations() -> list[dict]:
    return [r for r in store.rows("evaluation") if "钱可宁" in str(r.get("评估对象", ""))]


class TestJudgmentRules:
    """分数阈值与判定规则。"""

    def test_gongxu_threshold_is_60(self):
        """工序操作评估采用 60 分及格线。"""
        assert threshold_for("工序操作") == 60

    def test_default_threshold_is_60(self):
        assert threshold_for("传承能力") == 60

    def test_parse_score_variants(self):
        assert parse_score("44") == 44
        assert parse_score("44分") == 44
        assert parse_score(44.5) == 44.5
        assert parse_score("") is None
        assert parse_score(None) is None

    def test_unqualified_is_not_qualified(self):
        """「不合格」包含「合格」子串，必须判为不合格而非合格。"""
        assert is_qualified_conclusion("不合格") is False
        assert is_qualified_conclusion("优秀") is True
        assert is_qualified_conclusion("合格") is True
        assert is_negative_conclusion("不合格") is True
        assert is_negative_conclusion("待改进") is True

    def test_conflict_low_score_positive_conclusion(self):
        """44 分低于及格线却写优秀 → 冲突。"""
        entry = {"评估指标": "工序操作", "评估得分": "44", "评估结论": "优秀"}
        reason = detect_conflict(entry)
        assert reason is not None
        assert "44" in reason and "60" in reason and "优秀" in reason

    def test_conflict_high_score_unqualified_conclusion(self):
        """达到及格线却写不合格 → 冲突。"""
        entry = {"评估指标": "工序操作", "评估得分": "88", "评估结论": "不合格"}
        assert detect_conflict(entry) is not None

    def test_no_conflict_when_consistent(self):
        """44 分不合格、92 分优秀均自洽，无冲突。"""
        assert detect_conflict({"评估指标": "工序操作", "评估得分": "44", "评估结论": "不合格"}) is None
        assert detect_conflict({"评估指标": "工序操作", "评估得分": "92", "评估结论": "优秀"}) is None

    def test_no_conflict_without_score(self):
        assert detect_conflict({"评估指标": "工序操作", "评估得分": "", " " : "", "评估结论": "优秀"}) is None


class TestUnqualifiedSignOffLinkage:
    """修复评估签认与传承人状态联动：不合格必须落到待整改。"""

    def test_unqualified_sign_off_marks_pending_rectification(self):
        """明确不合格的评估签认后，传承人显示待整改而不是正常传承。"""
        entry = {
            "评估对象": "钱可宁（龙泉青瓷市级传承人）",
            "评估指标": "工序操作",
            "评估得分": "44",
            "评估结论": "不合格",
        }
        result = flow_evaluation_to_inheritor(entry)
        assert result["ok"] is True
        assert result["affected_ids"], "应联动到钱可宁"
        qian = _qian_inheritor()
        assert qian["传承状态"] == "待整改"
        assert qian["abnormal"] is True
        assert qian["传承状态"] != "正常传承"

    def test_unqualified_never_sets_normal_inheritance(self):
        """不合格结论的任何写法都不能把传承人改为正常传承。"""
        for conclusion in ("不合格", "考核不合格", "不合格（复评）"):
            entry = {"评估对象": "钱可宁", "评估指标": "工序操作",
                     "评估得分": "30", "评估结论": conclusion}
            flow_evaluation_to_inheritor(entry)
            assert _qian_inheritor()["传承状态"] == "待整改"

    def test_conflicted_record_does_not_touch_inheritor(self):
        """评分与结论冲突的记录不联动，不能解除已在办理的整改。"""
        qian = _qian_inheritor()
        qian["传承状态"] = "待整改"
        qian["abnormal"] = True
        entry = {
            "评估对象": "钱可宁（龙泉青瓷市级传承人）",
            "评估指标": "工序操作",
            "评估得分": "44",
            "评估结论": "优秀",
        }
        result = flow_evaluation_to_inheritor(entry)
        assert result["affected_ids"] == []
        assert result["skipped_ids"], "冲突记录应跳过联动"
        qian = _qian_inheritor()
        assert qian["传承状态"] == "待整改"
        assert qian["abnormal"] is True


class TestQianKeningScenario:
    """钱可宁工序操作评估全流程（按业务时序执行）。"""

    def test_01_seed_state_first_evaluation_claimed(self):
        """第一份 44 分不合格已签认，整改已领取，管理台显示待整改。"""
        evals = _qian_evaluations()
        assert len(evals) == 2, "种子数据应含钱可宁两份工序操作评估"
        first = next(e for e in evals if e["评估结论"] == "不合格")
        assert first["评估得分"] == "44"
        assert first["status"] == "已签认"

        qian = _qian_inheritor()
        assert qian["传承状态"] == "待整改"

        claims = eval_workflow_service.list_claims(int(qian["id"]))
        assert len(claims) == 1
        assert claims[0]["evaluation_id"] == int(first["id"])
        assert "工序操作" in claims[0]["整改依据"] or "培训" in claims[0]["整改依据"]

    def test_02_board_shows_rectification_basis(self):
        """整改列表能拿到实际不合格评估的整改依据。"""
        board = eval_workflow_service.rectification_board()
        qian_item = next((b for b in board if b["姓名"] == "钱可宁"), None)
        assert qian_item is not None, "钱可宁应在整改列表中"
        assert qian_item["传承状态"] == "待整改"
        first_eval = next(e for e in _qian_evaluations() if e["评估结论"] == "不合格")
        item = next(i for i in qian_item["整改项"] if i["evaluation_id"] == int(first_eval["id"]))
        assert item["整改依据"] == first_eval["整改要求"]
        assert item["领取状态"] == "已领取"

    def test_03_reclaim_returns_same_basis(self):
        """重新打开整改列表领取工序操作整改，仍拿到实际不合格评估的整改依据。"""
        qian = _qian_inheritor()
        first_eval = next(e for e in _qian_evaluations() if e["评估结论"] == "不合格")
        ok, message, claim = eval_workflow_service.claim_rectification(
            int(qian["id"]), int(first_eval["id"])
        )
        assert ok is True
        assert claim is not None
        assert claim["整改依据"] == first_eval["整改要求"]
        assert first_eval["整改要求"] in message
        # 重复领取不生成新记录
        assert len(eval_workflow_service.list_claims(int(qian["id"]))) == 1

    def test_04_conflicted_sign_off_rejected_with_reason(self):
        """44 分+优秀的签认不予受理，评估员拿到冲突原因和本次受理状态。"""
        svc = service_for("evaluation")
        second = next(e for e in _qian_evaluations() if e["评估结论"] == "优秀")
        entry, message = svc.run_action(int(second["id"]), "签认结论")
        assert entry is None, "冲突记录不得签认"
        assert "冲突" in message
        assert "44" in message and "60" in message
        assert "受理状态" in message and "未受理" in message
        assert second["status"] == "待签认", "状态不应变更"

    def test_05_conflict_does_not_cancel_ongoing_rectification(self):
        """冲突记录不能解除已在办理的整改：传承人仍待整改，领取记录仍在。"""
        qian = _qian_inheritor()
        assert qian["传承状态"] == "待整改"
        assert qian["abnormal"] is True
        claims = eval_workflow_service.list_claims(int(qian["id"]))
        assert len(claims) == 1
        assert claims[0]["状态"] == "办理中"

    def test_06_conflict_receipt_created_with_original_score(self):
        """冲突处理回执可用于核验原始记分。"""
        receipts = eval_workflow_service.list_receipts()
        assert len(receipts) == 1
        receipt = receipts[0]
        second = next(e for e in _qian_evaluations() if e["评估结论"] == "优秀")
        assert receipt["evaluation_id"] == int(second["id"])
        assert receipt["原始记分"]["评估得分"] == "44"
        assert receipt["原始记分"]["评估结论"] == "优秀"
        assert "冲突" in receipt["冲突原因"]
        assert receipt["状态"] == "待复核"

    def test_07_review_without_qualification_leaves_pending_reason(self):
        """许可尚未生效：意见不登记，留下可回查的待补原因。"""
        receipt = eval_workflow_service.list_receipts()[0]
        ok, message, updated = eval_workflow_service.submit_review(
            receipt["id"], "复核人小周", "原始记分44分与优秀结论不符，建议更正", False
        )
        assert ok is False
        assert "待补" in message
        assert updated is not None
        assert updated["复核意见"] == [], "许可未生效不得登记意见"
        assert len(updated["待补登记"]) == 1
        pending = updated["待补登记"][0]
        assert pending["复核人"] == "复核人小周"
        assert "许可尚未生效" in pending["待补原因"]

    def test_08_pending_reason_is_queryable(self):
        """待补原因可通过回执查询。"""
        receipt = eval_workflow_service.list_receipts()[0]
        found = eval_workflow_service.find_receipt(receipt["id"])
        assert found is not None
        assert found["待补登记"][0]["待补原因"]

    def test_09_review_with_qualification_registered_on_spot(self):
        """取得有效复核资格的可以当场登记意见。"""
        receipt = eval_workflow_service.list_receipts()[0]
        ok, message, updated = eval_workflow_service.submit_review(
            receipt["id"], "复核人小周", "核验原始记分为44分，结论应更正为不合格", True
        )
        assert ok is True
        assert "当场登记" in message
        assert updated is not None
        assert len(updated["复核意见"]) == 1
        assert updated["复核意见"][0]["复核人"] == "复核人小周"
        assert updated["待补登记"][0]["待补原因"], "此前的待补原因仍可回查"

    def test_10_correction_keeps_snapshot(self):
        """更正材料：结论改为不合格，更正前快照留痕。"""
        receipt = eval_workflow_service.list_receipts()[0]
        ok, message, entry = eval_workflow_service.correct_evaluation(
            receipt["id"],
            {"评估结论": "不合格", "整改要求": "重新参加工序操作培训并复评"},
            "更正人老吴",
        )
        assert ok is True, message
        assert entry is not None
        assert entry["评估结论"] == "不合格"
        assert entry["评估得分"] == "44", "分数保持实际 44 分"
        assert receipt["状态"] == "已更正"

        history = eval_workflow_service.evaluation_history(int(entry["id"]))
        assert history is not None
        assert len(history["更正历史"]) == 1
        snapshot = history["更正历史"][0]
        assert snapshot["评估得分"] == "44"
        assert snapshot["评估结论"] == "优秀", "当时的结论必须留痕"

    def test_11_correction_rejects_still_conflicted_values(self):
        """更正后仍冲突的材料不予受理。"""
        # 先造一条新的冲突记录
        svc = service_for("evaluation")
        entry, _ = svc.create_entry({
            "评估对象": "钱可宁（龙泉青瓷市级传承人）",
            "评估指标": "工序操作",
            "评估得分": "45",
            "评估结论": "良好",
        })
        assert entry is not None
        _, msg = svc.run_action(int(entry["id"]), "签认结论")
        receipt = next(r for r in eval_workflow_service.list_receipts()
                       if r["evaluation_id"] == int(entry["id"]))
        ok, message, _ = eval_workflow_service.correct_evaluation(
            receipt["id"], {"评估结论": "优秀"}, "更正人老吴"
        )
        assert ok is False
        assert "冲突" in message
        # 清理：更正为自洽结论，避免影响其他测试
        ok, _, _ = eval_workflow_service.correct_evaluation(
            receipt["id"], {"评估结论": "不合格"}, "更正人老吴"
        )
        assert ok is True

    def test_12_resign_after_correction_as_unqualified(self):
        """更正后按实际 44 分重新签认不合格，状态正常流转。"""
        svc = service_for("evaluation")
        second = next(e for e in _qian_evaluations()
                      if int(e["id"]) == eval_workflow_service.list_receipts()[0]["evaluation_id"])
        assert second["评估结论"] == "不合格"
        entry, message = svc.run_action(int(second["id"]), "签认结论")
        assert entry is not None, f"更正后签认应受理：{message}"
        assert entry["status"] == "已签认"
        # 联动后仍待整改，不会变成正常传承
        qian = _qian_inheritor()
        assert qian["传承状态"] == "待整改"

    def test_13_second_rectification_claimed_separately(self):
        """管理台单独办理第二份评估的整改，两份整改互不影响。"""
        qian = _qian_inheritor()
        receipt = eval_workflow_service.list_receipts()[0]
        second_id = receipt["evaluation_id"]
        ok, message, claim = eval_workflow_service.claim_rectification(
            int(qian["id"]), second_id
        )
        assert ok is True, message
        assert claim is not None
        assert claim["evaluation_id"] == second_id
        assert claim["整改依据"] == "重新参加工序操作培训并复评"

        claims = eval_workflow_service.list_claims(int(qian["id"]))
        assert len(claims) == 2, "两份评估的整改应分别领取"
        eval_ids = {c["evaluation_id"] for c in claims}
        first_eval = next(e for e in _qian_evaluations() if e["评估得分"] == "44"
                          and int(e["id"]) != second_id)
        assert eval_ids == {int(first_eval["id"]), second_id}

    def test_14_board_lists_both_rectifications(self):
        """整改列表中两份评估的整改均可查。"""
        board = eval_workflow_service.rectification_board()
        qian_item = next(b for b in board if b["姓名"] == "钱可宁")
        assert len(qian_item["整改项"]) == 2
        assert all(i["领取状态"] == "已领取" for i in qian_item["整改项"])

    def test_15_history_queryable_after_correction(self):
        """更正材料后仍能回查当时的分数、结论和已经领取的整改。"""
        receipt = eval_workflow_service.list_receipts()[0]
        history = eval_workflow_service.evaluation_history(receipt["evaluation_id"])
        assert history is not None
        # 当前记录是更正后的
        assert history["当前记录"]["评估得分"] == "44"
        assert history["当前记录"]["评估结论"] == "不合格"
        # 更正前快照：当时的分数与结论
        snapshot = history["更正历史"][0]
        assert snapshot["评估得分"] == "44"
        assert snapshot["评估结论"] == "优秀"
        # 已领取的整改（含第一份）
        assert len(history["已领取整改"]) == 2
        bases = {c["整改依据"] for c in history["已领取整改"]}
        assert "限期三个月完成工序操作强化培训并复评" in bases


class TestClaimGuards:
    """整改领取的约束。"""

    def test_conflicted_record_cannot_be_claimed(self):
        """评分与结论冲突的记录不能领取整改。"""
        svc = service_for("evaluation")
        entry, _ = svc.create_entry({
            "评估对象": "钱可宁（龙泉青瓷市级传承人）",
            "评估指标": "工序操作",
            "评估得分": "40",
            "评估结论": "优秀",
        })
        assert entry is not None
        qian = _qian_inheritor()
        ok, message, claim = eval_workflow_service.claim_rectification(
            int(qian["id"]), int(entry["id"])
        )
        assert ok is False
        assert "冲突" in message
        assert claim is None

    def test_unsigned_evaluation_cannot_be_claimed(self):
        """未签认的评估不能领取整改。"""
        svc = service_for("evaluation")
        entry, _ = svc.create_entry({
            "评估对象": "钱可宁（龙泉青瓷市级传承人）",
            "评估指标": "工序操作",
            "评估得分": "50",
            "评估结论": "不合格",
        })
        assert entry is not None
        qian = _qian_inheritor()
        ok, message, _ = eval_workflow_service.claim_rectification(
            int(qian["id"]), int(entry["id"])
        )
        assert ok is False
        assert "签认" in message

    def test_qualified_evaluation_cannot_be_claimed(self):
        """合格评估无需整改。"""
        svc = service_for("evaluation")
        entry, _ = svc.create_entry({
            "评估对象": "钱可宁（龙泉青瓷市级传承人）",
            "评估指标": "工序操作",
            "评估得分": "88",
            "评估结论": "良好",
        })
        assert entry is not None
        svc.run_action(int(entry["id"]), "签认结论")
        qian = _qian_inheritor()
        ok, message, _ = eval_workflow_service.claim_rectification(
            int(qian["id"]), int(entry["id"])
        )
        assert ok is False
        assert "无需整改" in message

    def test_mismatched_inheritor_cannot_claim(self):
        """评估对象与传承人不符不能领取。"""
        first_eval = next(e for e in _qian_evaluations() if e["评估结论"] == "不合格")
        other = next(r for r in store.rows("inheritor") if r.get("姓名") == "张德明")
        ok, message, _ = eval_workflow_service.claim_rectification(
            int(other["id"]), int(first_eval["id"])
        )
        assert ok is False
        assert "不符" in message


class TestWorkflowViaServiceLayer:
    """通过领域服务接口验证端到端受理行为。"""

    def test_sign_off_message_contains_reason_and_status(self):
        """签认冲突记录时，返回消息同时包含冲突原因与本次受理状态。"""
        svc = service_for("evaluation")
        entry, _ = svc.create_entry({
            "评估对象": "测试对象（测试项目）",
            "评估指标": "工序操作",
            "评估得分": "30",
            "评估结论": "优秀",
        })
        assert entry is not None
        result, message = svc.run_action(int(entry["id"]), "签认结论")
        assert result is None
        assert "冲突" in message
        assert "受理状态" in message
        assert "CF-" in message, "应给出冲突处理回执单号"

    def test_receipt_reused_for_same_evaluation(self):
        """同一评估重复签认冲突，复用同一回执。"""
        svc = service_for("evaluation")
        entry, _ = svc.create_entry({
            "评估对象": "测试对象乙（测试项目）",
            "评估指标": "工序操作",
            "评估得分": "20",
            "评估结论": "良好",
        })
        assert entry is not None
        svc.run_action(int(entry["id"]), "签认结论")
        svc.run_action(int(entry["id"]), "签认结论")
        receipts = [r for r in eval_workflow_service.list_receipts()
                    if r["evaluation_id"] == int(entry["id"])]
        assert len(receipts) == 1
