"""全局配置：路径、模型映射、LLM 工厂。

对应公众号文章《构建自改进的 Agent RAG 系统》的 llm_config 段，
但把文章里的 70B/8B/7B 大模型统一适配到本机可用的小模型：
- chat 角色   -> qwen2.5:3b（唯一聊天模型，JSON 输出稳定）
- embedding   -> bge-m3（本机已拉取，替代文章里的 nomic-embed-text）
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama, OllamaEmbeddings

from llm_client import DeepSeekChat

# ---------------------------------------------------------------------------
# 环境 / 路径
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
for sub in ["pubmed_abstracts", "fda_guidelines", "ethical_guidelines", "mimic_iii"]:
    (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)

# matplotlib 默认缓存目录在 ~/.config（沙箱只读），改到工作区
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mpl_cache"))

load_dotenv(ROOT / ".env")  # 不存在也不报错（dotenv 静默）

# NCBI 要求带 email；LangSmith 可选
ENTREZ_EMAIL = os.getenv("ENTREZ_EMAIL", "researcher@example.com")

# ---------------------------------------------------------------------------
# 模型映射（适配后的本机模型）
# ---------------------------------------------------------------------------
CHAT_MODEL = os.getenv("GUILD_CHAT_MODEL", "qwen2.5:3b")
EMBED_MODEL = os.getenv("GUILD_EMBED_MODEL", "bge-m3")

# LLM 后端开关：deepseek（云端 deepseek-flash，测通用）/ local（本机 qwen2.5:3b）
LLM_BACKEND = os.getenv("GUILD_LLM_BACKEND", "deepseek")

# 文章里 synthesizer_model 有两个候选；本机统一落到同一个 chat 模型
SYNTHESIZER_MODEL_CHOICES = ["qwen2.5:3b", "qwen2.5:1.5b"]
SYNTHESIZER_MODEL_DEFAULT = "qwen2.5:3b"

# 进化目标患者数（feasibility 归一化基准）
IDEAL_COUNT = 150.0

# 昂贵检查项（simplicity 评估用）
EXPENSIVE_TESTS = ["mri", "genetic sequencing", "pet scan",
                   "biopsy", "echocardiogram", "endoscopy"]

# 检索 k 值默认
DEFAULT_RETRIEVER_K = 3


def make_chat_model(model: str = None, temperature: float = 0.0,
                    format_json: bool = False, num_predict: int = None):
    """统一构造 LLM，避免各节点重复写连接参数。

    GUILD_LLM_BACKEND=deepseek -> 云端 deepseek-flash（测通用）；
    GUILD_LLM_BACKEND=local    -> 本机 qwen2.5:3b（ChatOllama）。

    两个后端都实现 .invoke(str|[messages]) 与 .with_structured_output(schema)，
    上层节点代码无需改动。
    """
    if LLM_BACKEND == "local":
        kwargs = dict(model=model or CHAT_MODEL, temperature=temperature,
                      client_kwargs={"timeout": 300.0})
        if format_json:
            kwargs["format"] = "json"
        if num_predict is not None:
            kwargs["num_predict"] = num_predict
        return ChatOllama(**kwargs)
    # 云端后端：model 参数（如 synthesizer_model 的 Literal 值）在这里不适用，
    # 统一落到 deepseek-flash
    return DeepSeekChat(temperature=temperature, format_json=format_json,
                        num_predict=num_predict)


def structured_output(model: ChatOllama, schema):
    """结构化输出统一入口：json_schema 方法对 qwen2.5:3b 最稳（实测通过）。"""
    return model.with_structured_output(schema, method="json_schema")


def make_embedding() -> OllamaEmbeddings:
    return OllamaEmbeddings(model=EMBED_MODEL)


def llm_config() -> dict:
    """文章风格的 llm_config；director/planner/drafter 全部落到本机 chat 模型。"""
    return {
        "planner": make_chat_model(format_json=True),       # 计划编排
        "drafter": make_chat_model(),                       # 检索专家/合成器默认
        "sql_coder": make_chat_model(),                     # text-to-SQL 专家
        "director": make_chat_model(format_json=True),      # 评判官 / 总监 / 架构师
        "embedding": make_embedding(),
    }
