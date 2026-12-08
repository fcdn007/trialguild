"""外循环（进化）：SOPGenePool / Diagnosis / EvolvedSOPs /
performance_diagnostician / sop_architect / run_evolution_cycle。

对应文章同名组件；结构化输出用 json_schema，架构师 num_predict 调大防截断。
"""
from typing import List, Literal

from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel

import config
from agents import GuildSOP
from evaluation import EvaluationResult, run_full_evaluation


class Diagnosis(BaseModel):
    primary_weakness: Literal["rigor", "compliance", "ethics", "feasibility", "simplicity"]
    root_cause_analysis: str
    recommendation: str


class EvolvedSOPs(BaseModel):
    mutations: List[GuildSOP]


class SOPGenePool:
    def __init__(self):
        self.entries = []
        self.version_counter = 0

    def add(self, sop: GuildSOP, evaluation: EvaluationResult, parent: str = None,
            final_criteria: str = None) -> dict:
        self.version_counter += 1
        entry = {
            "version": f"v{self.version_counter}",
            "sop": sop,
            "evaluation": evaluation,
            "parent": parent,
            "final_criteria": final_criteria,
        }
        self.entries.append(entry)
        return entry

    def get_latest_entry(self) -> dict:
        return self.entries[-1]


def performance_diagnostician(director_llm, eval_result: EvaluationResult,
                              final_criteria: str = "") -> Diagnosis:
    structured = config.structured_output(director_llm, Diagnosis)
    scores = eval_result.as_dict()
    system = (
        "You are a Performance Diagnostician for a self-improving clinical-trial "
        "design guild. Given the five evaluation scores and the current trial "
        "criteria, identify the PRIMARY weakness (the dimension with the lowest "
        "score), diagnose the root cause grounded in the ACTUAL criteria text, "
        "and recommend ONE concrete, minimal SOP change (e.g. relax or tighten a "
        "specific numeric threshold, or add a specific quality constraint). "
        "Return JSON {primary_weakness, root_cause_analysis, recommendation}."
    )
    content = (
        "Evaluation scores (0=worst, 1=best):\n"
        + "\n".join(f"- {k}: {v}" for k, v in scores.items())
        + "\n\nCURRENT CRITERIA:\n"
        + (final_criteria[:2000] if final_criteria else "(none)")
    )
    return structured.invoke([SystemMessage(content=system), HumanMessage(content=content)])


def sop_architect(director_llm, diagnosis: Diagnosis, parent_sop: GuildSOP) -> EvolvedSOPs:
    # 架构师输出长 JSON（2 个完整 GuildSOP），num_predict 调大；
    # 云端推理模型会把推理 token 也计入 max_tokens，给足余量
    arch_llm = config.make_chat_model(format_json=True, num_predict=8192)
    structured = config.structured_output(arch_llm, EvolvedSOPs)
    schema = GuildSOP.model_json_schema()
    parent_json = parent_sop.model_dump_json()
    system = (
        "You are an SOP Architect. The guild has been diagnosed with a specific "
        "weakness. Design EXACTLY TWO improved SOP variants. For EACH variant, "
        "make ONE minimal, ADDITIVE change to exactly ONE field: either append "
        "ONE concrete sentence to planner_prompt OR to synthesizer_prompt (the "
        "sentence must directly address the diagnosis — e.g. relax or tighten a "
        "specific numeric threshold, or add a specific quality constraint). "
        "Keep EVERY OTHER field byte-identical to the current SOP. Do NOT "
        "rewrite, shorten, or delete existing prompt text; only append. You may "
        "optionally adjust researcher_retriever_k by ±1. Return JSON with key "
        "'mutations': a list of exactly two GuildSOP objects. Each must match "
        f"the given JSON schema exactly.\n\nGUILD_SOP_SCHEMA:\n{schema}"
    )
    content = (
        f"DIAGNOSIS:\n{diagnosis.model_dump_json()}\n\n"
        f"CURRENT SOP:\n{parent_json}"
    )
    resp = structured.invoke([SystemMessage(content=system), HumanMessage(content=content)])
    # 兜底：若模型没给出有效变异，做一个确定性变异
    if not resp.mutations:
        resp = EvolvedSOPs(mutations=[_deterministic_mutation(parent_sop)])
    return resp


def _deterministic_mutation(sop: GuildSOP) -> GuildSOP:
    """结构化输出失败时的确定性兜底变异：加大检索 k + 强化可行性约束。"""
    data = sop.model_dump()
    data["researcher_retriever_k"] = min(8, sop.researcher_retriever_k + 2)
    data["synthesizer_prompt"] = (
        "You are a Criteria Synthesizer. Balance scientific rigor with "
        "feasibility: prefer broader, pragmatic inclusion criteria (for example "
        "creatinine up to 3.0 mg/dL, HbA1c > 8.0%) so the eligible cohort is "
        "large enough for a Phase II trial, and keep the protocol simple "
        "(avoid expensive, unnecessary testing)."
    )
    return GuildSOP(**data)


def run_evolution_cycle(gene_pool: SOPGenePool, guild_graph, initial_request: str,
                        llms: dict, director_llm) -> List[dict]:
    """一轮外循环：取最新 SOP -> 诊断 -> 变异 -> 逐个重跑 + 重评估。"""
    latest = gene_pool.get_latest_entry()
    parent_sop: GuildSOP = latest["sop"]

    print(f"\n[evolution] diagnosing {latest['version']} ...", flush=True)
    try:
        diagnosis = performance_diagnostician(
            director_llm, latest["evaluation"], latest.get("final_criteria", ""))
    except Exception as e:
        print(f"  [warn] diagnostician failed ({type(e).__name__}: {str(e)[:120]}); "
              f"using fallback", flush=True)
        diagnosis = Diagnosis(
            primary_weakness="feasibility",
            root_cause_analysis=f"diagnostician unavailable: {type(e).__name__}",
            recommendation="broaden inclusion criteria to raise eligible count",
        )
    print(f"  primary_weakness={diagnosis.primary_weakness}", flush=True)
    print(f"  recommendation={diagnosis.recommendation[:120]}", flush=True)

    print("[evolution] architect designing mutations ...", flush=True)
    try:
        candidates = sop_architect(director_llm, diagnosis, parent_sop)
    except Exception as e:
        print(f"  [warn] architect failed ({type(e).__name__}: {str(e)[:120]}); "
              f"using deterministic mutation", flush=True)
        candidates = EvolvedSOPs(mutations=[_deterministic_mutation(parent_sop)])
    print(f"  got {len(candidates.mutations)} candidate(s)", flush=True)

    new_entries = []
    for idx, cand in enumerate(candidates.mutations, 1):
        # 防呆：确保模型没把 use_sql_analyst 之类字段漏掉
        cand = GuildSOP(**cand.model_dump())
        print(f"  [candidate {idx}/{len(candidates.mutations)}] running guild ...",
              flush=True)
        try:
            state = guild_graph.invoke({
                "initial_request": initial_request,
                "sop": cand,
            })
            print(f"  [candidate {idx}] evaluating ...", flush=True)
            eval_result = run_full_evaluation(state, director_llm)
        except Exception as e:
            print(f"  [warn] candidate run failed: {type(e).__name__}: {str(e)[:200]}",
                  flush=True)
            continue
        entry = gene_pool.add(cand, eval_result, parent=latest["version"],
                              final_criteria=state["final_criteria"])
        new_entries.append(entry)
        print(f"  -> {entry['version']} scores: {eval_result.as_dict()}")
    return new_entries
