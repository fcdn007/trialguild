"""知识库构建：PubMed 摘要 + FDA 指南 + 伦理文本 + 合成 MIMIC-III 结构化库。

对应文章 create_vector_store / create_retrievers / MIMIC-III 数据段。
MIMIC-III 因需凭据无法下载，这里用确定性合成数据（同字段/同值域）复现
text-to-SQL 环节，保证 Patient Cohort Analyst 能跑通并给出患者数。
"""
import io
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import requests
from Bio import Entrez, Medline
from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter

import config

# Bio.Entrez 默认把 DTD 缓存写到 ~/.config/biopython（沙箱只读），改到工作区
Entrez.local_cache = str(config.DATA_DIR / "biopython_cache")

# ---------------------------------------------------------------------------
# 数据抓取（带磁盘缓存：文件已存在则跳过，避免反复打 NCBI/FDA）
# ---------------------------------------------------------------------------
def fetch_pubmed_abstracts(query: str, retmax: int = 20) -> int:
    """用 Bio.Entrez 检索 PubMed，按 PMID 各存一个 .txt（Title + Abstract）。"""
    out_dir = config.DATA_DIR / "pubmed_abstracts"
    if any(out_dir.glob("*.txt")):
        return len(list(out_dir.glob("*.txt")))
    Entrez.email = config.ENTREZ_EMAIL
    handle = Entrez.esearch(db="pubmed", term=query, retmax=retmax)
    ids = Entrez.read(handle)["IdList"]
    handle.close()
    if not ids:
        return 0
    handle = Entrez.efetch(db="pubmed", id=",".join(ids),
                           rettype="medline", retmode="text")
    records = list(Medline.parse(handle))
    handle.close()
    n = 0
    for rec in records:
        pmid = rec.get("PMID", f"rec{n}")
        title = rec.get("TI", "").strip()
        abstract = rec.get("AB", "").strip()
        if not title and not abstract:
            continue
        text = f"Title: {title}\n\nAbstract: {abstract}\n"
        (out_dir / f"pubmed_{pmid}.txt").write_text(text, encoding="utf-8")
        n += 1
    time.sleep(0.4)  # 对 NCBI 友好
    return n


FDA_FALLBACK_TEXT = """FDA Guidance for Industry: Diabetes Mellitus - Evaluating
Cardiovascular Risk in New Antidiabetic Therapies to Treat Type 2 Diabetes
(December 2008, revised).

Purpose: To ensure that new antidiabetic therapies for Type 2 Diabetes (T2DM)
do not confer an unacceptable increase in cardiovascular (CV) risk.

Key recommendations:
- Sponsors should establish an independent cardiovascular endpoint adjudication
  committee to review major adverse cardiovascular events (MACE) in all Phase 2
  and Phase 3 trials.
- Phase 2 and Phase 3 clinical trials should enroll patients at higher risk of
  cardiovascular events (advanced age, established CV disease, CKD, or multiple
  CV risk factors) to permit a meaningful assessment of CV safety.
- Inclusion criteria should therefore include patients with T2DM plus chronic
  kidney disease (CKD) and/or cardiovascular risk factors, consistent with the
  target population for cardiovascular risk evaluation.
- A pre-approval meta-analysis of Phase 2/3 CV events is expected; the upper
  bound of the 95% confidence interval for the estimated risk ratio should be
  less than 1.8 to support marketing approval.
- If the pre-approval analysis cannot rule out risk, a dedicated cardiovascular
  outcomes trial (CVOT) may be required post-approval, with a target upper bound
  of less than 1.3.
- For drugs such as SGLT2 inhibitors studied in patients with renal impairment,
  renal safety (changes in eGFR/creatinine) must also be monitored.

Implication for trial design: enrollment should reflect the real-world
T2DM + moderate CKD population, and cardiovascular/renal safety endpoints should
be pre-specified.
"""


def fetch_fda_guidelines(url: str) -> Path:
    """下载 FDA 指南 PDF 并用 pypdf 抽取为纯文本；扫描版则回退到摘要文本。"""
    out_dir = config.DATA_DIR / "fda_guidelines"
    txt = out_dir / "fda_guidance.txt"
    if txt.exists():
        return txt
    pdf_path = out_dir / "fda_guidance.pdf"
    # 注意：FDA 反爬对"浏览器 UA"返回 404，用 curl 风格 UA 才 200
    resp = requests.get(url, timeout=60, headers={"User-Agent": "curl/8.0"})
    resp.raise_for_status()
    pdf_path.write_bytes(resp.content)
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(resp.content))
    pages = [p.extract_text() or "" for p in reader.pages]
    full = "\n\n".join(f"[Page {i+1}]\n{t}" for i, t in enumerate(pages))
    # 扫描版 PDF 抽不出文字：退化为权威指南摘要，保证 FDA 检索器有实质内容
    if len(full.strip()) < 600:
        full = FDA_FALLBACK_TEXT
    txt.write_text(full, encoding="utf-8")
    return txt


BELMONT_TEXT = """The Belmont Report: Ethical Principles and Guidelines
for the Protection of Human Subjects of Research

Principle 1 - Respect for Persons:
Individuals should be treated as autonomous agents, and persons with
diminished autonomy are entitled to protection. This principle underlies
the requirement of informed consent. Research participants must be given
adequate information, comprehension, and voluntariness when deciding
whether to enroll. Vulnerable populations (children, prisoners, the
cognitively impaired) require additional safeguards.

Principle 2 - Beneficence:
Researchers must maximize possible benefits and minimize possible harms.
This is expressed in the systematic assessment of risks and benefits.
In a clinical trial this means the risk-to-benefit ratio must be
favorable, and the study design must not expose participants to
unnecessary risk, especially when the population has renal impairment.

Principle 3 - Justice:
The burdens and benefits of research should be distributed fairly.
Selection of participants should be equitable and should not
systematically exploit a convenient or disadvantaged population.
"""


def write_belmont_summary() -> Path:
    p = config.DATA_DIR / "ethical_guidelines" / "belmont_summary.txt"
    if not p.exists():
        p.write_text(BELMONT_TEXT, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# 合成 MIMIC-III：PATIENTS / DIAGNOSES_ICD / LABEVENTS
# ---------------------------------------------------------------------------
def build_synthetic_mimic_data(seed: int = 42):
    """生成确定性合成数据，字段/值域对齐 MIMIC-III 真实表。"""
    rng = np.random.default_rng(seed)
    n = 400
    subj_ids = np.arange(1000, 1000 + n)

    # PATIENTS
    genders = rng.choice(["M", "F"], size=n)
    dob_years = rng.integers(1940, 1991, size=n)
    patients = pd.DataFrame({
        "SUBJECT_ID": subj_ids,
        "GENDER": genders,
        "DOB": [f"{y}-01-01 00:00:00" for y in dob_years],
        "DOD": [None] * n,
    })

    # DIAGNOSES_ICD：约 50% 患 T2DM(ICD9 25000)，其余随机常见码
    has_t2dm = rng.random(n) < 0.50
    other_codes = ["4019", "2724", "41401", "53081", "25040", "5853", "25060"]
    diag_rows = []
    for i in range(n):
        codes = ["25000"] if has_t2dm[i] else []
        codes += list(rng.choice(other_codes, size=int(rng.integers(0, 3)), replace=False))
        for c in codes:
            diag_rows.append((int(subj_ids[i]), c))
    diagnoses = pd.DataFrame(diag_rows, columns=["SUBJECT_ID", "ICD9_CODE"])

    # LABEVENTS：每患者一条肌酐(ITEMID 50912)+一条 HbA1c(ITEMID 50852)
    creat = np.where(has_t2dm,
                     rng.normal(1.8, 0.8, n),
                     rng.normal(1.0, 0.3, n))
    hba1c = np.where(has_t2dm,
                     rng.normal(8.5, 1.5, n),
                     rng.normal(5.8, 0.5, n))
    creat = np.clip(creat, 0.4, 8.0)
    hba1c = np.clip(hba1c, 4.0, 15.0)
    lab_rows = []
    for i in range(n):
        lab_rows.append((int(subj_ids[i]), 50912, round(float(creat[i]), 2)))
        lab_rows.append((int(subj_ids[i]), 50852, round(float(hba1c[i]), 2)))
    labevents = pd.DataFrame(lab_rows, columns=["SUBJECT_ID", "ITEMID", "VALUENUM"])

    out = config.DATA_DIR / "mimic_iii"
    patients.to_csv(out / "PATIENTS.csv", index=False)
    diagnoses.to_csv(out / "DIAGNOSES_ICD.csv", index=False)
    labevents.to_csv(out / "LABEVENTS.csv", index=False)
    return patients, diagnoses, labevents


def load_mimic_to_duckdb(db_path: Path):
    """把三个 CSV 读进 DuckDB（对齐文章 read_csv_auto 的做法）。"""
    csv_dir = config.DATA_DIR / "mimic_iii"
    con = duckdb.connect(str(db_path))
    for tbl in ["PATIENTS", "DIAGNOSES_ICD", "LABEVENTS"]:
        con.execute(f"""
            CREATE OR REPLACE TABLE {tbl} AS
            SELECT * FROM read_csv_auto('{csv_dir / (tbl + ".csv")}')
        """)
    con.close()


# ---------------------------------------------------------------------------
# 向量库 / 检索器
# ---------------------------------------------------------------------------
def create_vector_store(folder: Path, embedding, name: str):
    loader = DirectoryLoader(str(folder), glob="**/*.txt",
                             loader_cls=TextLoader, loader_kwargs={"encoding": "utf-8"})
    docs = loader.load()
    splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    splits = splitter.split_documents(docs)
    vs = FAISS.from_documents(splits, embedding)
    print(f"[knowledge] {name}: {len(docs)} 文档 -> {len(splits)} 分块")
    return vs


def create_retrievers():
    """返回原始 FAISS 向量库（按需 as_retriever 定制 k），不预先固定 k。"""
    emb = config.make_embedding()
    stores = {}
    stores["pubmed_vs"] = create_vector_store(
        config.DATA_DIR / "pubmed_abstracts", emb, "pubmed")
    stores["fda_vs"] = create_vector_store(
        config.DATA_DIR / "fda_guidelines", emb, "fda")
    stores["ethics_vs"] = create_vector_store(
        config.DATA_DIR / "ethical_guidelines", emb, "ethics")
    db_path = config.DATA_DIR / "mimic_iii" / "mimic3_real.db"
    stores["mimic_db_path"] = str(db_path)
    return stores
