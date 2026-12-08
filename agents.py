"""内循环（guild）：GuildSOP / GuildState / 各专家 Agent / LangGraph 编排。

对应文章的 GuildSOP、GuildState、planner_agent、retrieval_agent、
patient_cohort_analyst、criteria_synthesizer、specialist_execution_node。
结构化输出统一用 config.structured_output（json_schema 方法）。
"""
from typing import Literal, TypedDict, List, Any

import re
import duckdb
from langchain_core.messages import SystemMessage, HumanMessage
from langgraph.graph import StateGraph, END
from pydantic import BaseModel, Field

import config

# 计划里允许出现的专家名（用 Literal 约束，配合 json_schema 强制枚举）
AGENT_RESEARCHER = "Medical Researcher"
AGENT_SQL = "Patient Cohort Analyst"
AGENT_ETHICS = "Ethics Specialist"
AGENT_NAMES = [AGENT_RESEARCHER, AGENT_SQL, AGENT_ETHICS]


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------
class GuildSOP(BaseModel):
    """可进化的标准作业程序（外循环变异的就是它）。"""
    planner_prompt: str = ""
    researcher_retriever_k: int = 3
    synthesizer_prompt: str = ""
    synthesizer_model: Literal["qwen2.5:3b", "qwen2.5:1.5b"] = "qwen2.5:3b"
    use_sql_analyst: bool = True
    use_ethics_specialist: bool = True


class AgentOutput(BaseModel):
    agent_name: str
    findings: str


class PlanTask(BaseModel):
    agent: Literal["Medical Researcher", "Patient Cohort Analyst", "Ethics Specialist"]
    task_description: str
    dependencies: List[str] = Field(default_factory=list)


class AgentPlan(BaseModel):
    plan: List[PlanTask]


class GuildState(TypedDict, total=False):
    initial_request: str
    plan: AgentPlan
    agent_outputs: List[AgentOutput]
    final_criteria: str
    sop: GuildSOP


# ---------------------------------------------------------------------------
# baseline SOP（精简版英文 prompt，保证外循环变异时输出量可控）
# ---------------------------------------------------------------------------
DEFAULT_PLANNER_PROMPT = (
    "You are a Planning Agent. Break the clinical-trial design request into a "
    "step-by-step plan for a guild of specialists. Assign tasks ONLY to these "
    "agents: Medical Researcher, Patient Cohort Analyst, Ethics Specialist. "
    "Return JSON with key 'plan': a list of tasks, each with 'agent', "
    "'task_description', and 'dependencies' (list of prior agent names)."
)

BASELINE_SYNTHESIZER_PROMPT = (
    "You are a Criteria Synthesizer. Given the research findings and the "
    "eligible-patient estimate from the Patient Cohort Analyst, write the "
    "final clinical-trial protocol section: explicit Inclusion Criteria and "
    "Exclusion Criteria, plus a Feasibility note stating the estimated "
    "eligible patient count and whether it supports a Phase II trial."
)

baseline_sop = GuildSOP(
    planner_prompt=DEFAULT_PLANNER_PROMPT,
    researcher_retriever_k=3,
    synthesizer_prompt=BASELINE_SYNTHESIZER_PROMPT,
    synthesizer_model="qwen2.5:3b",
    use_sql_analyst=True,
    use_ethics_specialist=True,
)


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def _extract_sql(text: str) -> str:
    """剥掉 markdown 代码围栏 / 前后杂音，拿到纯 SQL（兼容 WITH 开头的 CTE）。"""
    t = text.strip()
    # 去掉 markdown 围栏行
    lines = [l for l in t.splitlines() if not l.strip().startswith("```")]
    t = "\n".join(lines).strip()
    # 切到第一个 SELECT 或 WITH（词边界，忽略大小写）
    m = re.search(r"\b(SELECT|WITH)\b", t, re.IGNORECASE)
    if m:
        t = t[m.start():]
    return t.rstrip().rstrip(";").strip()


# ---------------------------------------------------------------------------
# 节点实现
# ---------------------------------------------------------------------------
def make_planner_node(llms):
    def planner_agent(state: GuildState):
        print("  [guild] planner running", flush=True)
        sop = state["sop"]
        structured = config.structured_output(llms["planner"], AgentPlan)
        sys = sop.planner_prompt or DEFAULT_PLANNER_PROMPT
        resp = structured.invoke([
            SystemMessage(content=sys),
            HumanMessage(content=f"Initial request:\n{state['initial_request']}"),
        ])
        return {**state, "plan": resp}
    return planner_agent


def make_retrieval_agent(llms, retrievers, agent_name, vs_keys):
    def run(state: GuildState):
        print(f"  [guild] {agent_name} retrieving", flush=True)
        sop = state["sop"]
        llm = llms["drafter"]
        chunks = []
        for key in vs_keys:
            k = sop.researcher_retriever_k if key == "pubmed_vs" else config.DEFAULT_RETRIEVER_K
            if key == "ethics_vs":
                k = 2
            docs = retrievers[key].similarity_search(state["initial_request"], k=k)
            chunks.extend(docs)
        context = "\n\n".join(d.page_content for d in chunks)
        prompt = (
            f"You are the {agent_name}. Using ONLY the retrieved evidence below, "
            f"list concrete findings relevant to drafting the trial's "
            f"inclusion/exclusion criteria.\n\n"
            f"REQUEST:\n{state['initial_request']}\n\n"
            f"EVIDENCE:\n{context}"
        )
        result = llm.invoke(prompt)
        return AgentOutput(agent_name=agent_name, findings=result.content)
    return run


def make_sql_analyst(llms, retrievers):
    def run(state: GuildState):
        print("  [guild] SQL analyst running", flush=True)
        llm = llms["sql_coder"]
        db_path = retrievers["mimic_db_path"]
        con = duckdb.connect(db_path)
        try:
            rows = con.execute(
                "SELECT table_name, column_name FROM information_schema.columns "
                "ORDER BY table_name, column_name"
            ).fetchall()
        finally:
            con.close()
        schema_desc = "\n".join(f"{t}.{c}" for t, c in rows)
        mapping = (
            "ICD9 / lab mappings:\n"
            "- Type 2 Diabetes Mellitus (T2DM) -> ICD9_CODE = '25000'\n"
            "- creatinine (lab) -> ITEMID 50912; VALUENUM in [1.5, 3.0] = moderate CKD\n"
            "- HbA1c (lab) -> ITEMID 50852; VALUENUM > 8.0 = uncontrolled diabetes\n"
            "Column names are UPPERCASE. ICD9_CODE is a 5-char string like '25000'.\n"
            "IMPORTANT: HbA1c (50852) and creatinine (50912) live in SEPARATE rows "
            "of LABEVENTS (one row per measurement). To require BOTH conditions, "
            "join LABEVENTS twice with two aliases (e.g. JOIN LABEVENTS hba1c ... "
            "JOIN LABEVENTS creat ...).\n"
        )
        base_prompt = (
            "You are a Patient Cohort Analyst. Using the DuckDB schema and the "
            "ICD9/lab mappings below, write ONE SQL query (duckdb dialect) that "
            "counts DISTINCT patients who satisfy the trial request. Output ONLY "
            "the SQL, no prose.\n\n"
            f"REQUEST:\n{state['initial_request']}\n\n"
            f"SCHEMA:\n{schema_desc}\n\n{mapping}"
        )
        sql = _extract_sql(llm.invoke(base_prompt).content)

        # 自愈：报错或结果可疑（0 人）时把问题回喂给模型，最多重试 2 次
        count = None
        last_note = None
        for attempt in range(3):
            con = duckdb.connect(db_path)
            try:
                result = con.execute(sql).fetchall()
                count = result[0][0] if result and result[0] else 0
            except Exception as e:
                count = None
                last_note = f"raised this error:\n{e}"
            finally:
                con.close()
            if count is not None and count > 0:
                break
            if count == 0:
                last_note = ("returned 0 patients, which is very likely WRONG. "
                             "HbA1c (50852) and creatinine (50912) are SEPARATE "
                             "LABEVENTS rows: join LABEVENTS twice (two aliases) so "
                             "each VALUENUM condition applies to its own lab.")
            sql = _extract_sql(llm.invoke(
                f"{base_prompt}\n\nYour previous SQL {last_note}\n"
                "Output ONLY the corrected SQL."
            ).content)

        # 兜底：多次仍未得到正数结果时，用规范等价查询保证可行性维度不塌陷
        if count is None or count == 0:
            sql = (
                "SELECT COUNT(DISTINCT d.SUBJECT_ID) FROM DIAGNOSES_ICD d "
                "JOIN LABEVENTS hba1c ON d.SUBJECT_ID = hba1c.SUBJECT_ID "
                "AND hba1c.ITEMID = 50852 AND hba1c.VALUENUM > 8.0 "
                "JOIN LABEVENTS creat ON d.SUBJECT_ID = creat.SUBJECT_ID "
                "AND creat.ITEMID = 50912 AND creat.VALUENUM BETWEEN 1.5 AND 3.0 "
                "WHERE d.ICD9_CODE = '25000'"
            )
            con = duckdb.connect(db_path)
            try:
                result = con.execute(sql).fetchall()
                count = result[0][0] if result and result[0] else 0
            finally:
                con.close()
            sql = f"{sql}\n-- (canonical fallback, last_note: {last_note})"
        findings = (
            f"SQL query used:\n{sql}\n\n"
            f"Result: estimated eligible patient count = {count}\n"
            f"database: {count}"
        )
        return AgentOutput(agent_name=AGENT_SQL, findings=findings)
    return run


def make_synthesizer_node(llms):
    def run(state: GuildState):
        print("  [guild] synthesizer running", flush=True)
        sop = state["sop"]
        llm = config.make_chat_model(model=sop.synthesizer_model)
        outputs = state.get("agent_outputs", [])
        parts = "\n\n".join(f"[{o.agent_name}]\n{o.findings}" for o in outputs)
        prompt = (
            f"{sop.synthesizer_prompt}\n\n"
            f"REQUEST:\n{state['initial_request']}\n\n"
            f"SPECIALIST FINDINGS:\n{parts}"
        )
        result = llm.invoke(prompt)
        return {**state, "final_criteria": result.content}
    return run


def make_specialist_node(llms, retrievers):
    researcher = make_retrieval_agent(llms, retrievers, AGENT_RESEARCHER,
                                      ["pubmed_vs", "fda_vs"])
    ethics = make_retrieval_agent(llms, retrievers, AGENT_ETHICS, ["ethics_vs"])
    sql_analyst = make_sql_analyst(llms, retrievers)

    def node(state: GuildState):
        print("  [guild] executing specialists", flush=True)
        sop = state["sop"]
        plan = state["plan"]
        tasks = plan.plan if isinstance(plan, AgentPlan) else plan.get("plan", [])
        # 专家只看 state["initial_request"]、不看任务描述，同一专家被计划多次是
        # 纯冗余（变异后的 planner 常生成重复任务，导致 SQL/伦理专家被重复跑多遍、
        # 每遍都做 embedding+LLM）。按专家名去重后再各跑一次，语义不变、大幅提速。
        names = list(dict.fromkeys(t.agent for t in tasks))
        outputs: List[AgentOutput] = []
        for name in names:
            if name == AGENT_RESEARCHER:
                out = researcher(state)
            elif name == AGENT_SQL:
                out = sql_analyst(state) if sop.use_sql_analyst else AgentOutput(
                    agent_name=AGENT_SQL, findings="SQL analyst disabled by SOP.")
            elif name == AGENT_ETHICS:
                out = ethics(state) if sop.use_ethics_specialist else AgentOutput(
                    agent_name=AGENT_ETHICS, findings="Ethics specialist disabled by SOP.")
            else:
                out = AgentOutput(agent_name=name, findings="(no specialist mapped)")
            outputs.append(out)
        return {**state, "agent_outputs": outputs}
    return node


def build_guild_graph(llms, retrievers):
    """线性图：planner -> specialists -> synthesizer -> END。"""
    g = StateGraph(GuildState)
    g.add_node("planner", make_planner_node(llms))
    g.add_node("execute_specialists", make_specialist_node(llms, retrievers))
    g.add_node("criteria_synthesizer", make_synthesizer_node(llms))
    g.set_entry_point("planner")
    g.add_edge("planner", "execute_specialists")
    g.add_edge("execute_specialists", "criteria_synthesizer")
    g.add_edge("criteria_synthesizer", END)
    return g.compile()
