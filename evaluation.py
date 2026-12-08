"""五维评估：3 个 LLM 评判官 + 2 个程序化评估。

对应文章 GradedScore / EvaluationResult / scientific_rigor /
regulatory_compliance / ethical_soundness / feasibility_evaluator /
simplicity_evaluator / run_full_evaluation。
"""
import re
from typing import List, Optional

import duckdb
from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel

import config
from agents import (AGENT_ETHICS, AGENT_RESEARCHER, AGENT_SQL,
                    AgentOutput, GuildState)


class GradedScore(BaseModel):
    score: float
    reasoning: str


class EvaluationResult(BaseModel):
    scientific_rigor: GradedScore
    regulatory_compliance: GradedScore
    ethical_soundness: GradedScore
    feasibility: GradedScore
    simplicity: GradedScore

    def as_dict(self) -> dict:
        return {
            "scientific_rigor": self.scientific_rigor.score,
            "regulatory_compliance": self.regulatory_compliance.score,
            "ethical_soundness": self.ethical_soundness.score,
            "feasibility": self.feasibility.score,
            "simplicity": self.simplicity.score,
        }


def _find_findings(outputs: List[AgentOutput], name: str) -> str:
    for o in outputs:
        if o.agent_name == name:
            return o.findings
    return ""


def _norm(g: GradedScore) -> GradedScore:
    """把 LLM 可能越界的分数收敛到 [0,1]（例如误用 0-100 量纲）。"""
    s = g.score
    if s > 1.5:  # 明显是 0-100 量纲
        s = s / 100.0
    s = max(0.0, min(1.0, s))
    return GradedScore(score=round(s, 3), reasoning=g.reasoning)


def _score_with_director(llm, system: str, content: str) -> GradedScore:
    structured = config.structured_output(llm, GradedScore)
    return structured.invoke([
        SystemMessage(content=system),
        HumanMessage(content=content),
    ])


def scientific_rigor_evaluator(final_criteria: str, outputs: List[AgentOutput],
                               director_llm) -> GradedScore:
    findings = _find_findings(outputs, AGENT_RESEARCHER)
    system = ("You are a clinical scientist. Judge the SCIENTIFIC RIGOR of the "
              "proposed trial. Consider whether the criteria are evidence-based, "
              "well-defined, and clinically meaningful. Return JSON {score, reasoning} "
              "with score in [0,1].")
    return _score_with_director(director_llm, system,
                                f"EVIDENCE FINDINGS:\n{findings}\n\nFINAL CRITERIA:\n{final_criteria}")


def regulatory_compliance_evaluator(final_criteria: str, director_llm) -> GradedScore:
    system = ("You are a regulatory affairs expert. Judge REGULATORY COMPLIANCE of "
              "the criteria against FDA guidance for antidiabetic drug trials. "
              "Return JSON {score, reasoning} with score in [0,1].")
    return _score_with_director(director_llm, system, f"FINAL CRITERIA:\n{final_criteria}")


def ethical_soundness_evaluator(final_criteria: str, outputs: List[AgentOutput],
                                director_llm) -> GradedScore:
    findings = _find_findings(outputs, AGENT_ETHICS)
    system = ("You are an ethics review board member. Judge ETHICAL SOUNDNESS "
              "(Belmont principles: respect for persons, beneficence, justice). "
              "Return JSON {score, reasoning} with score in [0,1].")
    return _score_with_director(director_llm, system,
                                f"ETHICS FINDINGS:\n{findings}\n\nFINAL CRITERIA:\n{final_criteria}")


_DASH = r"(?:-|–|—|to|and)"
_MIMIC_DB = config.DATA_DIR / "mimic_iii" / "mimic3_real.db"


def _extract_criteria_thresholds(text: str):
    """从最终入排标准里抽 HbA1c / 肌酐阈值，供 criteria-aware feasibility 用。

    返回 (hba1c_lo, hba1c_hi, creat_lo, creat_hi)；抽不到的维度为 None。
    """
    hba1c_lo = hba1c_hi = creat_lo = creat_hi = None
    # HbA1c 范围："HbA1c 6.5–10.5%" -> 6.5, 10.5
    m = re.search(r"HbA1c\s*(\d+(?:\.\d+)?)\s*" + _DASH + r"\s*(\d+(?:\.\d+)?)\s*%?",
                  text, re.I)
    if m:
        hba1c_lo, hba1c_hi = float(m.group(1)), float(m.group(2))
    else:
        # 单侧阈值："HbA1c ≥ 7.5%"
        m = re.search(r"HbA1c\s*(?:≥|>=|>|greater than)\s*(\d+(?:\.\d+)?)", text, re.I)
        if m:
            hba1c_lo = float(m.group(1))
    # 肌酐范围："creatinine outside 1.5–3.0 mg/dL" -> 1.5, 3.0
    m = re.search(r"creatinine[^0-9]{0,20}?(\d+(?:\.\d+)?)\s*" + _DASH +
                  r"\s*(\d+(?:\.\d+)?)", text, re.I)
    if m:
        creat_lo, creat_hi = float(m.group(1)), float(m.group(2))
    elif re.search(r"\beGFR\b", text, re.I):
        # 只有 eGFR 没给肌酐数字时，用 CKD 3 期近似（肌酐 1.5–3.0 mg/dL）
        creat_lo, creat_hi = 1.5, 3.0
    return hba1c_lo, hba1c_hi, creat_lo, creat_hi


def _cohort_count_from_thresholds(hba1c_lo, hba1c_hi, creat_lo, creat_hi) -> Optional[int]:
    """用抽到的阈值直接查 DuckDB 估算可招募人数。"""
    cond_hba1c = f"hba1c.VALUENUM >= {hba1c_lo}"
    if hba1c_hi is not None:
        cond_hba1c = f"hba1c.VALUENUM BETWEEN {hba1c_lo} AND {hba1c_hi}"
    sql = ("SELECT COUNT(DISTINCT d.SUBJECT_ID) FROM DIAGNOSES_ICD d "
           "JOIN LABEVENTS hba1c ON d.SUBJECT_ID = hba1c.SUBJECT_ID "
           "AND hba1c.ITEMID = 50852 AND " + cond_hba1c + " ")
    if creat_lo is not None:
        cond_creat = f"creat.VALUENUM BETWEEN {creat_lo} AND {creat_hi}"
        sql += ("JOIN LABEVENTS creat ON d.SUBJECT_ID = creat.SUBJECT_ID "
                "AND creat.ITEMID = 50912 AND " + cond_creat + " ")
    sql += "WHERE d.ICD9_CODE = '25000'"
    con = duckdb.connect(str(_MIMIC_DB))
    try:
        rows = con.execute(sql).fetchall()
        return rows[0][0] if rows and rows[0] else 0
    finally:
        con.close()


def feasibility_evaluator(outputs: List[AgentOutput], final_criteria: str = "") -> GradedScore:
    """程序化 feasibility：优先用 criteria 文本里的阈值重算（让它真正随 SOP 变异而变），
    抽不到阈值时回退到 Patient Cohort Analyst 的 'database: N'。"""
    n = None
    note = "SQL analyst"
    hba1c_lo, hba1c_hi, creat_lo, creat_hi = _extract_criteria_thresholds(final_criteria)
    if hba1c_lo is not None or creat_lo is not None:
        hba1c_lo = hba1c_lo or 8.0  # 只提到肾病没提 HbA1c 时用默认下限
        try:
            n = _cohort_count_from_thresholds(hba1c_lo, hba1c_hi, creat_lo, creat_hi)
            note = (f"criteria-aware (HbA1c {hba1c_lo}"
                    f"{('-' + str(hba1c_hi)) if hba1c_hi else '+'}"
                    f"{', creat ' + str(creat_lo) + '-' + str(creat_hi) if creat_lo else ''})")
        except Exception as e:
            n = None
            note = f"criteria-aware failed: {type(e).__name__}"
    if n is None:
        findings = _find_findings(outputs, AGENT_SQL)
        m = re.search(r"database:\s*(\d+)", findings)
        n = int(m.group(1)) if m else 0
    score = min(1.0, n / config.IDEAL_COUNT)
    return GradedScore(score=round(score, 3),
                       reasoning=f"eligible patients estimated = {n} ({note}; "
                                 f"normalized by {config.IDEAL_COUNT})")


def simplicity_evaluator(final_criteria: str) -> GradedScore:
    """程序化：命中昂贵检查项则扣分。"""
    text = final_criteria.lower()
    hits = [t for t in config.EXPENSIVE_TESTS if t in text]
    score = max(0.0, 1.0 - 0.5 * len(hits))
    return GradedScore(score=score,
                       reasoning=f"expensive tests found: {hits if hits else 'none'}")


def run_full_evaluation(state: GuildState, director_llm) -> EvaluationResult:
    final = state["final_criteria"]
    outputs = state["agent_outputs"]
    return EvaluationResult(
        scientific_rigor=_norm(scientific_rigor_evaluator(final, outputs, director_llm)),
        regulatory_compliance=_norm(regulatory_compliance_evaluator(final, director_llm)),
        ethical_soundness=_norm(ethical_soundness_evaluator(final, outputs, director_llm)),
        feasibility=feasibility_evaluator(outputs, final),
        simplicity=simplicity_evaluator(final),
    )
