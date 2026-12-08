"""流水线编排：构建知识库 -> 内循环(多专家 guild) -> 五维评估 ->
外循环(诊断+架构师变异) -> 帕累托前沿 -> 可视化。

与 CLI / Web API 共用：CLI（main.py）直接调用 run_pipeline()，
Web 后端在后台线程里调用并把 stdout 逐行转发成 SSE 进度事件。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import config
import knowledge
import agents
import evaluation
import evolution
import pareto

TEST_REQUEST = (
    "Draft inclusion/exclusion criteria for a Phase II trial of 'Sotagliflozin', "
    "a novel SGLT2 inhibitor, for adults with uncontrolled Type 2 Diabetes "
    "(HbA1c > 8.0%) and moderate chronic kidney disease (CKD Stage 3)."
)


def build_knowledge_base() -> None:
    print("== [1/6] 构建知识库 ==")
    n = knowledge.fetch_pubmed_abstracts(
        "(SGLT2 inhibitor) AND (type 2 diabetes) AND (renal impairment)", retmax=20)
    print(f"  PubMed 摘要: {n} 篇")
    knowledge.fetch_fda_guidelines("https://www.fda.gov/media/71185/download")
    print("  FDA 指南: 已就绪")
    knowledge.write_belmont_summary()
    print("  Belmont 伦理文本: 已就绪")
    knowledge.build_synthetic_mimic_data()
    knowledge.load_mimic_to_duckdb(config.DATA_DIR / "mimic_iii" / "mimic3_real.db")
    print("  合成 MIMIC-III -> DuckDB: 已就绪")


def run_pipeline(cycles: int = 2, request: str = TEST_REQUEST) -> dict[str, Any]:
    """跑完整流水线，返回结构化结果（供 CLI 打印 / Web 展示）。

    返回 dict：
      versions       每代 SOP 的 {version,parent,scores,sop}
      pareto_front   帕累托前沿的版本名列表
      best_version   最佳版本名（五维求和最大）
      best_scores    最佳版本五维
      final_criteria 最佳版本最终入排标准（markdown）
      images         {pareto_frontier, evolution_gantt, radar} 相对 outputs 的文件名
    """
    build_knowledge_base()

    print("\n== [2/6] 构建向量库 ==")
    retrievers = knowledge.create_retrievers()

    print("\n== [3/6] 构建 LLM 配置与 guild 图 ==")
    llms = config.llm_config()
    guild_graph = agents.build_guild_graph(llms, retrievers)

    print("\n== [4/6] 基线内循环（baseline SOP）==")
    state = guild_graph.invoke({
        "initial_request": request,
        "sop": agents.baseline_sop,
    })
    eval_result = evaluation.run_full_evaluation(state, llms["director"])
    print("  基线五维得分:", eval_result.as_dict())

    pool = evolution.SOPGenePool()
    pool.add(agents.baseline_sop, eval_result, parent=None,
             final_criteria=state["final_criteria"])

    print("\n== [5/6] 外循环进化 ==")
    for cycle in range(1, cycles + 1):
        print(f"\n----- Evolution cycle {cycle}/{cycles} -----")
        evolution.run_evolution_cycle(pool, guild_graph, request,
                                      llms, llms["director"])

    print("\n== [6/6] 帕累托前沿 + 可视化 ==")
    entries = pool.entries
    front = pareto.identify_pareto_front(entries)
    print(f"  基因池共 {len(entries)} 个 SOP；帕累托前沿: "
          f"{[entries[i]['version'] for i in front]}")

    print("\n  版本        rigor  regula  ethics  feasib  simpl")
    for e in entries:
        s = e["evaluation"].as_dict()
        print(f"  {e['version']:<10} {s['scientific_rigor']:.2f}   "
              f"{s['regulatory_compliance']:.2f}   {s['ethical_soundness']:.2f}   "
              f"{s['feasibility']:.2f}   {s['simplicity']:.2f}")

    best = max(entries, key=lambda e: sum(e["evaluation"].as_dict().values()))
    (pareto.OUT_DIR / "final_criteria.txt").write_text(
        best["final_criteria"] or "", encoding="utf-8")
    summary = {
        "versions": [
            {"version": e["version"], "parent": e["parent"],
             "scores": e["evaluation"].as_dict(),
             "sop": e["sop"].model_dump()}
            for e in entries
        ],
        "pareto_front": [entries[i]["version"] for i in front],
        "best_version": best["version"],
    }
    (pareto.OUT_DIR / "results.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    img_frontier = pareto.visualize_frontier(entries, front)
    img_gantt = pareto.plot_gantt_chart(entries)
    img_radar = pareto.plot_radar_chart(best)

    print("\n== 产物 ==")
    print(f"  最佳版本: {best['version']}")
    print(f"  最终入排标准: {pareto.OUT_DIR / 'final_criteria.txt'}")
    print(f"  结果 JSON: {pareto.OUT_DIR / 'results.json'}")

    result = {
        "versions": summary["versions"],
        "pareto_front": summary["pareto_front"],
        "best_version": best["version"],
        "best_scores": best["evaluation"].as_dict(),
        "final_criteria": best["final_criteria"] or "",
        "images": {
            "pareto_frontier": Path(img_frontier).name,
            "evolution_gantt": Path(img_gantt).name,
            "radar": Path(img_radar).name,
        },
    }
    # 供 Web「页面刷新后回看上一次结果」：把完整结果也落盘
    (pareto.OUT_DIR / "last_run.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result
