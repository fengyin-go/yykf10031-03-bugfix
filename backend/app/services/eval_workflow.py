"""传承评估整改复核工作流：分数判定规则、评分结论冲突、整改领取与复核更正。

承载的业务规则：
- 工序操作等评估指标采用 60 分及格线，分数与结论必须一致；
- 评分和结论互相冲突的记录不予签认受理，不能解除已在办理的整改；
- 冲突记录生成冲突处理回执，复核人核验原始记分后提交复核意见；
  许可未生效的留下可回查的待补原因，许可生效的当场登记意见；
- 更正材料保留更正前快照，当时的分数、结论和已领取的整改均可回查；
- 整改按评估记录单独领取，整改依据取自实际不合格评估的整改要求。
"""
from __future__ import annotations

import datetime
import re
from typing import Any

from app.store import store

# ── 判定规则：分数阈值 ──────────────────────────────────────────

DEFAULT_PASS_SCORE = 60
# 各评估指标的及格线；未列出的指标使用默认及格线
INDICATOR_PASS_SCORES: dict[str, int] = {
    "工序操作": 60,
}

POSITIVE_TERMS = ("优秀", "良好", "合格")
NEGATIVE_TERMS = ("不合格", "待改进", "不通过")


def parse_score(value: Any) -> float | None:
    """从评估得分中解析数值，兼容「44」「44分」「44.5」等写法。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        match = re.search(r"\d+(?:\.\d+)?", text)
        return float(match.group()) if match else None


def threshold_for(indicator: Any) -> int:
    """按评估指标取及格线，默认 60 分及格。"""
    text = str(indicator or "")
    for key, score in INDICATOR_PASS_SCORES.items():
        if key in text:
            return score
    return DEFAULT_PASS_SCORE


def is_qualified_conclusion(conclusion: Any) -> bool:
    """结论是否为合格类。注意「不合格」包含「合格」子串，必须先排除。"""
    text = str(conclusion or "").strip()
    if not text:
        return False
    if any(term in text for term in ("不合格", "不通过")):
        return False
    return any(term in text for term in POSITIVE_TERMS)


def is_negative_conclusion(conclusion: Any) -> bool:
    """结论是否为否定类（不合格/待改进等），需要整改。"""
    text = str(conclusion or "").strip()
    if not text:
        return False
    if is_qualified_conclusion(text):
        return False
    return any(term in text for term in NEGATIVE_TERMS)


def detect_conflict(entry: dict[str, Any]) -> str | None:
    """检测评估得分与评估结论是否互相冲突，返回冲突原因或 None。"""
    score = parse_score(entry.get("评估得分"))
    if score is None:
        return None
    conclusion = str(entry.get("评估结论", "")).strip()
    if not conclusion:
        return None
    threshold = threshold_for(entry.get("评估指标", ""))
    if score < threshold and is_qualified_conclusion(conclusion):
        return (
            f"评估得分{score:g}分低于{threshold}分及格线，"
            f"评估结论却为「{conclusion}」，评分与结论互相冲突"
        )
    if score >= threshold and "不合格" in conclusion:
        return (
            f"评估得分{score:g}分已达到{threshold}分及格线，"
            f"评估结论却为「{conclusion}」，评分与结论互相冲突"
        )
    return None


def judgment_rules() -> list[dict[str, Any]]:
    """对外展示用的判定规则清单。"""
    rules = [
        {
            "评估指标": indicator,
            "及格线": score,
            "判定规则": f"评估得分≥{score}分为合格，低于{score}分为不合格；结论须与分数一致",
        }
        for indicator, score in INDICATOR_PASS_SCORES.items()
    ]
    rules.append({
        "评估指标": "其他指标",
        "及格线": DEFAULT_PASS_SCORE,
        "判定规则": f"评估得分≥{DEFAULT_PASS_SCORE}分为合格，低于{DEFAULT_PASS_SCORE}分为不合格；结论须与分数一致",
    })
    return rules


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


# ── 工作流服务 ──────────────────────────────────────────────────

class EvalWorkflowService:
    """评估冲突、复核、更正与整改领取的统一登记处。"""

    def __init__(self) -> None:
        self._receipts: list[dict[str, Any]] = []
        self._claims: list[dict[str, Any]] = []
        self._history: dict[int, list[dict[str, Any]]] = {}
        self._receipt_seq = 0
        self._claim_seq = 0

    # ── 冲突处理回执 ────────────────────────────────────────────

    def register_conflict(self, entry: dict[str, Any], reason: str) -> dict[str, Any]:
        """为评分与结论冲突的评估记录生成（或复用）冲突处理回执。"""
        evaluation_id = int(entry.get("id", 0))
        for receipt in self._receipts:
            if receipt["evaluation_id"] == evaluation_id and receipt["状态"] != "已更正":
                receipt["受理状态"] = "未受理（待复核）"
                receipt["最近受理时间"] = _now()
                return receipt
        self._receipt_seq += 1
        receipt = {
            "id": f"CF-{self._receipt_seq:04d}",
            "evaluation_id": evaluation_id,
            "评估对象": entry.get("评估对象", ""),
            "评估指标": entry.get("评估指标", ""),
            "原始记分": {
                "评估得分": entry.get("评估得分", ""),
                "评估结论": entry.get("评估结论", ""),
            },
            "冲突原因": reason,
            "受理状态": "未受理（待复核）",
            "状态": "待复核",
            "复核意见": [],
            "待补登记": [],
            "创建时间": _now(),
            "最近受理时间": _now(),
        }
        self._receipts.append(receipt)
        return receipt

    def list_receipts(self) -> list[dict[str, Any]]:
        return list(self._receipts)

    def find_receipt(self, receipt_id: str) -> dict[str, Any] | None:
        for receipt in self._receipts:
            if receipt["id"] == receipt_id:
                return receipt
        return None

    # ── 复核意见 ────────────────────────────────────────────────

    def submit_review(
        self,
        receipt_id: str,
        reviewer: str,
        opinion: str,
        qualification_effective: bool,
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """提交复核意见：许可未生效只留待补原因，许可生效当场登记。"""
        receipt = self.find_receipt(receipt_id)
        if receipt is None:
            return False, f"冲突处理回执 {receipt_id} 不存在", None
        if receipt["状态"] == "已更正":
            return False, f"冲突处理回执 {receipt_id} 已更正办结，无需再复核", receipt
        reviewer = reviewer.strip()
        opinion = opinion.strip()
        if not reviewer or not opinion:
            return False, "复核人和复核意见均不能为空", receipt
        if not qualification_effective:
            pending_reason = "复核许可尚未生效，复核意见待补登记"
            receipt["待补登记"].append({
                "复核人": reviewer,
                "复核意见": opinion,
                "待补原因": pending_reason,
                "提交时间": _now(),
            })
            return False, f"复核意见未登记：{pending_reason}，已留存可回查", receipt
        receipt["复核意见"].append({
            "复核人": reviewer,
            "复核意见": opinion,
            "登记时间": _now(),
        })
        return True, f"复核意见已当场登记（回执 {receipt_id}）", receipt

    # ── 更正材料 ────────────────────────────────────────────────

    def correct_evaluation(
        self,
        receipt_id: str,
        values: dict[str, Any],
        corrector: str = "",
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """更正冲突评估材料，保留更正前快照供回查。"""
        receipt = self.find_receipt(receipt_id)
        if receipt is None:
            return False, f"冲突处理回执 {receipt_id} 不存在", None
        if receipt["状态"] == "已更正":
            return False, f"冲突处理回执 {receipt_id} 已更正，不能重复更正", receipt
        entry = store.find("evaluation", receipt["evaluation_id"])
        if entry is None:
            return False, f"评估记录 {receipt['evaluation_id']} 不存在或已归档", receipt

        allowed = {"评估得分", "评估结论", "整改要求", "评估指标", "备注说明"}
        updates = {k: v for k, v in values.items() if k in allowed and str(v).strip()}
        if not updates:
            return False, "更正内容为空，未提交任何可更正字段", receipt

        candidate = {**entry, **updates}
        conflict = detect_conflict(candidate)
        if conflict:
            return False, f"更正后评分与结论仍然冲突：{conflict}", receipt

        snapshot = {
            "评估得分": entry.get("评估得分", ""),
            "评估结论": entry.get("评估结论", ""),
            "整改要求": entry.get("整改要求", ""),
            "评估指标": entry.get("评估指标", ""),
            "快照说明": "更正前原始记录",
            "快照时间": _now(),
        }
        self._history.setdefault(int(entry["id"]), []).append(snapshot)

        entry.update(updates)
        receipt["状态"] = "已更正"
        receipt["受理状态"] = "已更正，待重新签认"
        receipt["更正记录"] = {
            "更正人": corrector.strip() or "未署名",
            "更正内容": updates,
            "更正时间": _now(),
        }
        return True, f"评估记录 {entry['id']} 已更正，原始记分已留痕，可重新签认", entry

    # ── 历史回查 ────────────────────────────────────────────────

    def evaluation_history(self, evaluation_id: int) -> dict[str, Any] | None:
        """回查评估记录：当前内容、更正前快照、相关整改领取记录。"""
        entry = store.find("evaluation", evaluation_id)
        if entry is None:
            return None
        target = str(entry.get("评估对象", ""))
        inheritor = next(
            (row for row in store.rows("inheritor")
             if row.get("姓名") and str(row["姓名"]) in target),
            None,
        )
        inheritor_id = int(inheritor["id"]) if inheritor else None
        claims = [
            claim for claim in self._claims
            if claim["evaluation_id"] == evaluation_id
            or (inheritor_id is not None and claim["inheritor_id"] == inheritor_id)
        ]
        return {
            "evaluation_id": evaluation_id,
            "当前记录": {
                "评估对象": entry.get("评估对象", ""),
                "评估指标": entry.get("评估指标", ""),
                "评估得分": entry.get("评估得分", ""),
                "评估结论": entry.get("评估结论", ""),
                "整改要求": entry.get("整改要求", ""),
                "status": entry.get("status", ""),
            },
            "更正历史": list(self._history.get(evaluation_id, [])),
            "已领取整改": claims,
        }

    # ── 整改领取 ────────────────────────────────────────────────

    def _rectifiable(self, entry: dict[str, Any]) -> str | None:
        """评估记录是否可作为整改依据；返回 None 表示可领取，否则为拒绝原因。"""
        if detect_conflict(entry):
            return "评分与结论互相冲突，须先完成更正"
        if entry.get("status") != "已签认":
            return "评估尚未签认，不能领取整改"
        if not is_negative_conclusion(entry.get("评估结论", "")):
            return "评估结论非不合格，无需整改"
        return None

    def rectification_board(self) -> list[dict[str, Any]]:
        """管理台整改列表：待整改传承人及其不合格评估的整改依据。"""
        board: list[dict[str, Any]] = []
        for inheritor in store.rows("inheritor"):
            name = str(inheritor.get("姓名", ""))
            if not name:
                continue
            if str(inheritor.get("传承状态", "")) != "待整改" and not inheritor.get("abnormal"):
                continue
            items = []
            for entry in store.rows("evaluation"):
                if name not in str(entry.get("评估对象", "")):
                    continue
                if entry.get("status") != "已签认":
                    continue
                if detect_conflict(entry) or not is_negative_conclusion(entry.get("评估结论", "")):
                    continue
                claim = self.find_claim(int(inheritor["id"]), int(entry["id"]))
                items.append({
                    "evaluation_id": int(entry["id"]),
                    "评估指标": entry.get("评估指标", ""),
                    "评估得分": entry.get("评估得分", ""),
                    "评估结论": entry.get("评估结论", ""),
                    "评估日期": entry.get("评估日期", ""),
                    "整改依据": entry.get("整改要求", ""),
                    "签认状态": entry.get("status", ""),
                    "领取状态": "已领取" if claim else "待领取",
                    "claim_id": claim["id"] if claim else None,
                })
            if items:
                board.append({
                    "inheritor_id": int(inheritor["id"]),
                    "姓名": name,
                    "传承项目": inheritor.get("传承项目", ""),
                    "传承状态": inheritor.get("传承状态", ""),
                    "整改项": items,
                })
        return board

    def find_claim(self, inheritor_id: int, evaluation_id: int) -> dict[str, Any] | None:
        for claim in self._claims:
            if claim["inheritor_id"] == inheritor_id and claim["evaluation_id"] == evaluation_id:
                return claim
        return None

    def list_claims(self, inheritor_id: int | None = None) -> list[dict[str, Any]]:
        if inheritor_id is None:
            return list(self._claims)
        return [c for c in self._claims if c["inheritor_id"] == inheritor_id]

    def claim_rectification(
        self, inheritor_id: int, evaluation_id: int
    ) -> tuple[bool, str, dict[str, Any] | None]:
        """领取整改：按评估记录单独办理，整改依据取自实际不合格评估。"""
        inheritor = store.find("inheritor", inheritor_id)
        if inheritor is None:
            return False, f"传承人 {inheritor_id} 不存在或已归档", None
        entry = store.find("evaluation", evaluation_id)
        if entry is None:
            return False, f"评估记录 {evaluation_id} 不存在或已归档", None
        name = str(inheritor.get("姓名", ""))
        if not name or name not in str(entry.get("评估对象", "")):
            return False, f"评估记录 {evaluation_id} 的评估对象与传承人「{name}」不符", None
        reject = self._rectifiable(entry)
        if reject:
            return False, f"不能领取整改：{reject}", None

        existing = self.find_claim(inheritor_id, evaluation_id)
        if existing is not None:
            return True, (
                f"评估记录 {evaluation_id} 的整改此前已领取，"
                f"整改依据：{existing['整改依据']}"
            ), existing

        self._claim_seq += 1
        claim = {
            "id": f"RC-{self._claim_seq:04d}",
            "inheritor_id": inheritor_id,
            "evaluation_id": evaluation_id,
            "姓名": name,
            "评估指标": entry.get("评估指标", ""),
            "整改依据": entry.get("整改要求", ""),
            "状态": "办理中",
            "领取时间": _now(),
        }
        self._claims.append(claim)
        inheritor["传承状态"] = "待整改"
        inheritor["abnormal"] = True
        inheritor["pending"] = True
        return True, (
            f"已领取评估记录 {evaluation_id} 的整改，"
            f"整改依据：{claim['整改依据']}"
        ), claim

    # ── 种子状态 ────────────────────────────────────────────────

    def ensure_seed_state(self) -> None:
        """把种子数据里「已签认不合格」的评估登记为已领取整改（幂等）。"""
        for entry in store.rows("evaluation"):
            if entry.get("status") != "已签认":
                continue
            if not is_negative_conclusion(entry.get("评估结论", "")):
                continue
            if detect_conflict(entry):
                continue
            target = str(entry.get("评估对象", ""))
            inheritor = next(
                (row for row in store.rows("inheritor")
                 if row.get("姓名") and str(row["姓名"]) in target),
                None,
            )
            if inheritor is None:
                continue
            if str(inheritor.get("传承状态", "")) != "待整改":
                continue
            if self.find_claim(int(inheritor["id"]), int(entry["id"])) is not None:
                continue
            self._claim_seq += 1
            self._claims.append({
                "id": f"RC-{self._claim_seq:04d}",
                "inheritor_id": int(inheritor["id"]),
                "evaluation_id": int(entry["id"]),
                "姓名": str(inheritor["姓名"]),
                "评估指标": entry.get("评估指标", ""),
                "整改依据": entry.get("整改要求", ""),
                "状态": "办理中",
                "领取时间": str(entry.get("评估日期", "")) or _now(),
            })


eval_workflow_service = EvalWorkflowService()
eval_workflow_service.ensure_seed_state()
