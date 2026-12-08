#!/usr/bin/env python3
"""TrialGuild 简历配图生成器：HTML/SVG -> headless Chromium -> PNG (2x)。"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "viz" / "out"
HTML = ROOT / "viz" / "html"
OUT.mkdir(parents=True, exist_ok=True)
HTML.mkdir(parents=True, exist_ok=True)

CHROME = Path.home() / ".cache/ms-playwright/chromium-1148/chrome-linux/chrome"

# --------------------------------------------------------------------------- 数据
D = json.loads((ROOT / "outputs/last_run.json").read_text(encoding="utf-8"))
VERSIONS = D["versions"]
PARETO = set(D["pareto_front"])
BEST = D["best_version"]

DIMS = [
    ("scientific_rigor", "科学性", "Scientific Rigor", "#22D3EE"),
    ("regulatory_compliance", "合规性", "Regulatory", "#A78BFA"),
    ("ethical_soundness", "伦理性", "Ethics", "#F472B6"),
    ("feasibility", "可行性", "Feasibility", "#34D399"),
    ("simplicity", "简洁性", "Simplicity", "#FBBF24"),
]
SC = {v["version"]: v["scores"] for v in VERSIONS}

# --------------------------------------------------------------------------- 主题
CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:%W%px;height:%H%px}
body{background:#05080F;color:#E9EFFA;font-family:'Microsoft YaHei','Segoe UI',sans-serif;
     overflow:hidden;position:relative;-webkit-font-smoothing:antialiased}
body::after{content:'';position:absolute;inset:0;pointer-events:none;background:
  radial-gradient(1000px 700px at 8% -5%, rgba(34,211,238,.16), transparent 60%),
  radial-gradient(900px 620px at 92% 2%, rgba(139,92,246,.18), transparent 62%),
  radial-gradient(900px 600px at 60% 108%, rgba(244,114,182,.10), transparent 60%)}
.grid{position:absolute;inset:0;pointer-events:none;opacity:.55;
  background-image:linear-gradient(rgba(255,255,255,.028) 1px,transparent 1px),
                   linear-gradient(90deg,rgba(255,255,255,.028) 1px,transparent 1px);
  background-size:46px 46px;
  -webkit-mask-image:radial-gradient(circle at 50% 42%,#000 25%,transparent 88%)}
.abs{position:absolute}
.card{position:absolute;background:linear-gradient(160deg,rgba(255,255,255,.055),rgba(255,255,255,.022));
  border:1px solid rgba(255,255,255,.10);border-radius:18px;
  box-shadow:0 18px 40px -22px rgba(0,0,0,.9), inset 0 1px 0 rgba(255,255,255,.06)}
.chip{display:inline-flex;align-items:center;gap:8px;padding:6px 12px;border-radius:999px;
  font-size:13px;color:#BFD0E6;background:rgba(255,255,255,.05);
  border:1px solid rgba(255,255,255,.10)}
.label{font-size:13px;letter-spacing:.16em;color:#7C8CA6;font-weight:700}
.title{font-size:46px;font-weight:700;letter-spacing:-.5px;
  background:linear-gradient(92deg,#EAF4FF 0%,#9FE8FF 42%,#C4B5FD 78%);
  -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{font-size:16px;color:#93A4BD;letter-spacing:.02em}
.mono{font-family:'DejaVu Sans Mono',monospace}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block}
.overlay{position:absolute;left:0;top:0;pointer-events:none}
"""


def esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def page(w: int, h: int, body: str, extra: str = "") -> str:
    css = CSS.replace("%W%", str(w)).replace("%H%", str(h))
    return (
        "<!doctype html><html><head><meta charset='utf-8'><style>"
        + css
        + extra
        + "</style></head><body><div class='grid'></div>"
        + body
        + "</body></html>"
    )


def render(name: str, w: int, h: int, body: str, extra: str = "", scale: int = 2) -> Path:
    src = HTML / f"{name}.html"
    src.write_text(page(w, h, body, extra), encoding="utf-8")
    dst = OUT / f"{name}.png"
    profile = tempfile.mkdtemp(prefix="cr-")
    try:
        subprocess.run(
            [
                str(CHROME), "--headless=new", "--no-sandbox", "--disable-gpu",
                "--hide-scrollbars", "--force-color-profile=srgb",
                f"--force-device-scale-factor={scale}",
                f"--user-data-dir={profile}",
                # headless=new 的视口 = window-size 减去约 86px 的窗口装饰，故多要一点再裁
                f"--window-size={w},{h + 150}",
                f"--screenshot={dst}",
                src.as_uri(),
            ],
            check=True, capture_output=True, timeout=180,
        )
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    from PIL import Image

    im = Image.open(dst)
    im.crop((0, 0, w * scale, h * scale)).save(dst)
    print(f"  ✓ {dst.name}  {w}x{h}@{scale}x  {dst.stat().st_size/1024:.0f}KB")
    return dst


# --------------------------------------------------------------------------- 通用部件
def arrow_defs(colors: dict[str, str]) -> str:
    defs = []
    for k, c in colors.items():
        defs.append(
            f"<marker id='ar-{k}' viewBox='0 0 10 10' refX='8.5' refY='5' "
            f"markerWidth='7' markerHeight='7' orient='auto-start-reverse'>"
            f"<path d='M0,0 L10,5 L0,10 z' fill='{c}'/></marker>"
        )
    return "<defs>" + "".join(defs) + "</defs>"


def path(d: str, color: str, k: str, dashed: bool = False, width: float = 1.8,
         opacity: float = .95) -> str:
    dash = "stroke-dasharray='6 6'" if dashed else ""
    return (
        f"<path d='{d}' fill='none' stroke='{color}' stroke-width='{width}' "
        f"stroke-opacity='{opacity}' {dash} marker-end='url(#ar-{k})' "
        f"stroke-linecap='round' stroke-linejoin='round'/>"
    )



# =========================================================================== 01 架构图
def fig_architecture() -> Path:
    W, H = 1800, 1120
    C = {"cy": "#22D3EE", "vi": "#A78BFA", "pk": "#F472B6", "gr": "#34D399",
         "am": "#FBBF24", "dim": "#5A6B85"}

    def box(x, y, w, h, inner, extra="", op="1"):
        return (f"<div class='card' style='left:{x}px;top:{y}px;width:{w}px;height:{h}px;"
                f"opacity:{op};{extra}'>{inner}</div>")

    def sec(x, y, text, color):
        return (f"<div class='abs label' style='left:{x}px;top:{y}px;color:{color}'>"
                f"{text}</div>")

    body = []
    # ---- 头部
    body.append("<div class='abs title' style='left:72px;top:52px'>TrialGuild</div>")
    body.append("<div class='abs sub' style='left:74px;top:116px'>"
                "自改进多专家 Agent RAG · 临床试验方案（入排标准）生成与进化系统</div>")
    body.append(
        "<div class='abs' style='left:1180px;top:64px;display:flex;gap:10px'>"
        + "".join(f"<span class='chip mono'>{t}</span>" for t in
                  ["LangGraph", "FAISS", "DuckDB", "FastAPI", "Next.js 15"])
        + "</div>"
    )
    body.append("<div class='abs' style='left:72px;top:150px;width:1656px;height:1px;"
                "background:linear-gradient(90deg,rgba(255,255,255,0),rgba(255,255,255,.18),rgba(255,255,255,0))'></div>")

    # ---- ① 需求输入
    body.append(box(72, 190, 330, 470,
        "<div class='label' style='color:#22D3EE'>① 需求输入</div>"
        "<div style='height:16px'></div>"
        "<div style='font-size:19px;font-weight:700;color:#EAF4FF'>一句话试验需求</div>"
        "<div style='height:10px'></div>"
        "<div style='font-size:13.5px;line-height:1.75;color:#8FA3BE'>"
        "药物 · 适应症 · 目标人群 · 关键入排条件<br>"
        "自然语言输入，无需结构化字段</div>"
        "<div style='height:18px'></div>"
        "<div style='background:rgba(34,211,238,.07);border:1px solid rgba(34,211,238,.25);"
        "border-radius:12px;padding:14px;font-size:13px;line-height:1.7;color:#BFE9F8'>"
        "「T2DM 合并 CKD 患者，评估 GLP-1 RA<br>二期试验的入排标准」</div>"
        "<div style='height:16px'></div>"
        "<div style='display:flex;gap:8px;flex-wrap:wrap'>"
        "<span class='chip' style='font-size:12px'>CLI</span>"
        "<span class='chip' style='font-size:12px'>Web 表单</span>"
        "<span class='chip' style='font-size:12px'>SKILL 模板</span></div>"
        "<div style='height:30px'></div>"
        "<div class='label' style='color:#55677F;font-size:10.5px'>解析槽位 · SLOTS</div>"
        "<div style='height:8px'></div>"
        + "".join(
            f"<div style='display:flex;justify-content:space-between;align-items:center;"
            f"font-size:12px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.06)'>"
            f"<span style='color:#66788F'>{k}</span>"
            f"<span style='color:#C2D4E8;font-size:12.5px'>{v}</span></div>"
            for k, v in [("药物", "GLP-1 RA"), ("适应症", "T2DM"), ("目标人群", "合并 CKD 成人"),
                         ("期别", "Phase II"), ("风险偏好", "严谨优先")]),
        "border-left:3px solid rgba(34,211,238,.65)"))

    # ---- ② 证据检索
    body.append(box(442, 190, 380, 470, "", "border-left:3px solid rgba(167,139,250,.65)"))
    body.append(sec(466, 212, "② 证据检索", "#A78BFA"))
    sources = [
        ("PubMed 摘要", "Bio.Entrez · 按 PMID 存储", "#22D3EE"),
        ("FDA 指南 PDF", "pypdf 抽取 · 扫描版回退", "#A78BFA"),
        ("Belmont 伦理报告", "伦理三原则知识源", "#F472B6"),
        ("合成 MIMIC-III", "确定性种子 · 字段对齐真实表", "#34D399"),
    ]
    for i, (t, s, col) in enumerate(sources):
        y = 240 + i * 74
        body.append(
            f"<div class='abs' style='left:462px;top:{y}px;width:340px;height:60px;"
            f"background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.09);"
            f"border-radius:12px;padding:11px 14px;display:flex;gap:11px;align-items:center'>"
            f"<span class='dot' style='background:{col};box-shadow:0 0 10px {col}'></span>"
            f"<div><div style='font-size:14.5px;font-weight:700;color:#E6EEFA'>{t}</div>"
            f"<div style='font-size:11.5px;color:#8496AF;margin-top:3px'>{s}</div></div></div>"
        )
    body.append(
        "<div class='abs' style='left:462px;top:546px;width:340px;height:88px;"
        "background:linear-gradient(135deg,rgba(167,139,250,.16),rgba(34,211,238,.10));"
        "border:1px solid rgba(167,139,250,.35);border-radius:14px;padding:14px 16px'>"
        "<div style='font-size:14.5px;font-weight:700;color:#F0E9FF'>FAISS 向量库 · DuckDB</div>"
        "<div style='font-size:11.5px;color:#B7A9D6;margin-top:6px;line-height:1.6'>"
        "bge-m3 向量化 · 按需定制 top-k<br>结构化病历库供 Text-to-SQL 直查</div></div>"
    )

    # ---- ③ 内循环
    body.append(box(862, 190, 620, 470, "", "border-left:3px solid rgba(34,211,238,.55)"))
    body.append(sec(886, 212, "③ 内循环 · 多专家 Guild", "#22D3EE"))
    body.append(
        "<div class='abs' style='left:882px;top:238px;width:580px;height:60px;"
        "background:rgba(34,211,238,.08);border:1px solid rgba(34,211,238,.30);"
        "border-radius:13px;padding:12px 16px;display:flex;justify-content:space-between;align-items:center'>"
        "<div><div style='font-size:14.5px;font-weight:700;color:#DDF6FF'>Planner · 任务拆解</div>"
        "<div style='font-size:11.5px;color:#8FB4C4;margin-top:3px'>结构化输出 PlanTask 列表 + 依赖关系</div></div>"
        "<div class='mono' style='font-size:11px;color:#22D3EE;border:1px solid rgba(34,211,238,.35);"
        "padding:4px 8px;border-radius:8px'>LangGraph</div></div>"
    )
    specs = [
        ("Medical Researcher", "医学研究员", "文献证据检索\n引用可溯源", "#22D3EE"),
        ("Patient Cohort Analyst", "队列分析师", "Text-to-SQL\n直查病历库", "#34D399"),
        ("Ethics Specialist", "伦理专家", "风险受益比\n知情同意", "#F472B6"),
    ]
    for i, (en, cn, s, col) in enumerate(specs):
        x = 882 + i * 199
        body.append(
            f"<div class='abs' style='left:{x}px;top:318px;width:182px;height:124px;"
            f"background:linear-gradient(165deg,rgba(255,255,255,.06),rgba(255,255,255,.022));"
            f"border:1px solid rgba(255,255,255,.10);border-top:2px solid {col};"
            f"border-radius:14px;padding:14px;text-align:left'>"
            f"<div class='mono' style='font-size:10.5px;color:{col};opacity:.85'>{en}</div>"
            f"<div style='font-size:15px;font-weight:700;color:#EAF2FB;margin-top:6px'>{cn}</div>"
            f"<div style='font-size:11.5px;color:#8698B2;margin-top:7px;line-height:1.65;"
            f"white-space:pre-line'>{s}</div></div>"
        )
    body.append(
        "<div class='abs' style='left:882px;top:462px;width:580px;height:60px;"
        "background:rgba(167,139,250,.09);border:1px solid rgba(167,139,250,.32);"
        "border-radius:13px;padding:12px 16px;display:flex;justify-content:space-between;align-items:center'>"
        "<div><div style='font-size:14.5px;font-weight:700;color:#EFE8FF'>Synthesizer · 合成入排标准</div>"
        "<div style='font-size:11.5px;color:#A99BC7;margin-top:3px'>Inclusion / Exclusion + 可行性说明</div></div>"
        "<div class='mono' style='font-size:11px;color:#A78BFA;border:1px solid rgba(167,139,250,.35);"
        "padding:4px 8px;border-radius:8px'>JSON Schema</div></div>"
    )
    body.append(
        "<div class='abs' style='left:882px;top:540px;width:580px;height:100px;"
        "background:rgba(251,191,36,.055);border:1px dashed rgba(251,191,36,.32);"
        "border-radius:13px;padding:13px 16px'>"
        "<div style='font-size:11px;letter-spacing:.14em;color:#FBBF24;font-weight:700'>可进化 SOP · 6 个可调字段</div>"
        "<div style='font-size:12px;color:#C3B48E;margin-top:7px;line-height:1.75'>"
        "planner_prompt · synthesizer_prompt · retriever_k<br>"
        "synthesizer_model · use_sql_analyst · use_ethics_specialist</div></div>"
    )

    # ---- 输出
    body.append(box(1522, 190, 206, 470,
        "<div class='label' style='color:#94A3B8'>输出</div>"
        "<div style='height:14px'></div>"
        "<div style='font-size:16px;font-weight:700;color:#EAF2FB'>入排标准草案</div>"
        "<div style='height:14px'></div>"
        + "".join(
            f"<div style='height:3px;width:{[92,78,86,64,88,72,90,58,80,70][i]}%;"
            f"background:rgba(148,163,184,{0.30 if i%3 else 0.55});border-radius:2px;margin-bottom:9px'></div>"
            for i in range(10))
        + "<div style='height:10px'></div>"
        "<div style='font-size:12px;color:#7F91AA;line-height:1.7'>"
        "Inclusion · Exclusion<br>可招募人数估算<br>伦理与合规声明</div>",
        "border-left:3px solid rgba(148,163,184,.45)"))

    # ---- ⑤ 评估
    body.append(box(72, 700, 470, 360, "", "border-left:3px solid rgba(52,211,153,.65)"))
    body.append(sec(96, 722, "④ 五维评估", "#34D399"))
    evals = [
        ("科学性", "LLM 评判官 · 引用与剂量依据", "LLM", "#22D3EE"),
        ("合规性", "LLM 评判官 · 法规与指南对齐", "LLM", "#A78BFA"),
        ("伦理性", "LLM 评判官 · 风险受益与知情同意", "LLM", "#F472B6"),
        ("可行性", "抽取阈值实时 SQL 重算可招募人数", "SQL", "#34D399"),
        ("简洁性", "昂贵检查项扣分（MRI / 基因测序）", "RULE", "#FBBF24"),
    ]
    for i, (t, s, tag, col) in enumerate(evals):
        y = 744 + i * 57
        body.append(
            f"<div class='abs' style='left:96px;top:{y}px;width:422px;height:52px;"
            f"background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.08);"
            f"border-radius:11px;padding:8px 13px;display:flex;justify-content:space-between;align-items:center'>"
            f"<div><div style='font-size:14px;font-weight:700;color:#E7EEF9'>{t}</div>"
            f"<div style='font-size:11px;color:#8496AF;margin-top:2px'>{s}</div></div>"
            f"<span class='mono' style='font-size:10px;color:{col};border:1px solid {col}55;"
            f"padding:2px 7px;border-radius:6px'>{tag}</span></div>"
        )

    # ---- ⑥ 外循环
    body.append(box(582, 700, 540, 360, "", "border-left:3px solid rgba(251,191,36,.65)"))
    body.append(sec(606, 722, "⑤ 外循环 · 自我进化", "#FBBF24"))
    loop = [
        ("Performance Diagnostician", "诊断官", "定位五维中最弱项 · 归因到标准原文", 748),
        ("SOP Architect", "架构师", "对单个字段做最小增量变异 · 产出 2 个变体", 836),
        ("SOP Gene Pool", "基因池", "记录版本谱系 parent · 帕累托存档", 924),
    ]
    for en, cn, s, y in loop:
        body.append(
            f"<div class='abs' style='left:606px;top:{y}px;width:492px;height:74px;"
            f"background:rgba(255,255,255,.04);border:1px solid rgba(255,255,255,.09);"
            f"border-radius:13px;padding:11px 14px'>"
            f"<div class='mono' style='font-size:10px;color:#C8A24A;opacity:.9'>{en}</div>"
            f"<div style='font-size:14.5px;font-weight:700;color:#F3EDE0;margin-top:3px'>{cn}</div>"
            f"<div style='font-size:11px;color:#9C8F73;margin-top:2px'>{s}</div></div>"
        )

    body.append(
        "<div class='abs' style='left:606px;top:1012px;width:492px;font-size:11px;"
        "color:#8A7B5C;line-height:1.7;border-top:1px dashed rgba(251,191,36,.22);padding-top:10px'>"
        "每一代都记录 parent 与五维快照 · 任意一次退步都可回溯归因</div>"
    )

    # ---- ⑦ 交付
    body.append(box(1162, 700, 566, 360, "", "border-left:3px solid rgba(244,114,182,.6)"))
    body.append(sec(1186, 722, "⑥ 帕累托前沿 · 可视化 · Web", "#F472B6"))
    body.append(
        "<div class='abs' style='left:1186px;top:748px;width:518px;height:86px;"
        "background:rgba(244,114,182,.06);border:1px solid rgba(244,114,182,.24);"
        "border-radius:13px;padding:13px 16px'>"
        "<div style='font-size:14.5px;font-weight:700;color:#FFE4F0'>非支配排序 · Pareto Front</div>"
        "<div style='font-size:11.5px;color:#C79AAF;margin-top:5px;line-height:1.6'>"
        "5 个版本 5 维评分 → 非支配集 · 输出「严谨性 ↔ 可招募性」权衡曲线</div></div>"
    )
    charts = [("散点", "Frontier"), ("雷达", "Radar"), ("甘特", "Gantt")]
    for i, (cn, en) in enumerate(charts):
        body.append(
            f"<div class='abs' style='left:{1186 + i*176}px;top:848px;width:166px;height:66px;"
            f"background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.09);"
            f"border-radius:11px;display:flex;flex-direction:column;justify-content:center;"
            f"align-items:center;gap:3px'>"
            f"<div style='font-size:13px;color:#D9C6D2'>{cn}</div>"
            f"<div class='mono' style='font-size:9.5px;color:#7C6B75;letter-spacing:.1em'>{en}</div></div>"
        )
    body.append(
        "<div class='abs' style='left:1186px;top:928px;width:518px;height:76px;"
        "background:rgba(34,211,238,.06);border:1px solid rgba(34,211,238,.22);"
        "border-radius:13px;padding:12px 16px;display:flex;justify-content:space-between;align-items:center'>"
        "<div><div style='font-size:14px;font-weight:700;color:#DDF6FF'>FastAPI SSE · Next.js 15</div>"
        "<div style='font-size:11px;color:#7FA5B5;margin-top:3px'>5 类事件流 · 产物回看 · 前缀挂载</div></div>"
        "<span class='mono' style='font-size:10px;color:#22D3EE;border:1px solid rgba(34,211,238,.35);"
        "padding:3px 8px;border-radius:7px'>/run/stream</span></div>"
    )

    # ---- 连线
    overlay = [arrow_defs({k: v for k, v in C.items()})]
    overlay.append(path("M402,420 L440,420", C["dim"], "dim"))
    overlay.append(path("M822,424 L856,424", C["vi"], "vi"))
    overlay.append(path("M1482,400 L1518,400", C["dim"], "dim"))
    overlay.append(path("M542,880 L578,880", C["gr"], "gr"))
    overlay.append(path("M1122,880 L1158,880", C["am"], "am"))
    overlay.append(path("M900,700 L900,676 L1186,676 L1186,662", C["am"], "am", dashed=True))
    overlay.append(
        "<div style='position:absolute;left:930px;top:650px;font-size:11.5px;color:#C8A24A;"
        "background:#05080F;padding:2px 8px;border-radius:6px'>变异 → 重跑 → 重评</div>"
    )
    body.append(f"<svg class='overlay' width='{W}' height='{H}'>" + "".join(overlay) + "</svg>")

    # ---- 底部说明
    body.append(
        "<div class='abs' style='left:72px;top:1082px;font-size:11.5px;color:#5E6E86'>"
        "内循环：LangGraph 线性状态图 ｜ 外循环：诊断 → 变异 → 重评 → 帕累托 ｜ "
        "工程：~1.7k 行 Python + 0.55k 行 TypeScript</div>"
    )
    return render("01-architecture", W, H, "".join(body))


# =========================================================================== 02 雷达
def fig_radar() -> Path:
    W, H = 1500, 920
    cx, cy, R = 390, 372, 272
    v1, v5 = SC["v1"], SC["v5"]

    def pts(scores, r=R):
        out = []
        for i, (key, *_rest) in enumerate(DIMS):
            a = math.radians(-90 + i * 72)
            out.append((cx + r * scores[key] * math.cos(a),
                        cy + r * scores[key] * math.sin(a)))
        return out

    def poly(ps):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in ps)

    svg = [f"<svg width='780' height='740' viewBox='0 0 780 740'>"]
    svg.append("<defs>"
               "<radialGradient id='glow' cx='50%' cy='50%' r='50%'>"
               "<stop offset='0%' stop-color='#22D3EE' stop-opacity='.22'/>"
               "<stop offset='100%' stop-color='#22D3EE' stop-opacity='0'/></radialGradient>"
               "<linearGradient id='g5' x1='0' y1='0' x2='1' y2='1'>"
               "<stop offset='0%' stop-color='#22D3EE' stop-opacity='.38'/>"
               "<stop offset='100%' stop-color='#A78BFA' stop-opacity='.30'/></linearGradient>"
               "</defs>")
    svg.append(f"<circle cx='{cx}' cy='{cy}' r='{R*0.92}' fill='url(#glow)'/>")
    # 网格环
    for t in (0.2, 0.4, 0.6, 0.8, 1.0):
        ring = []
        for i in range(5):
            a = math.radians(-90 + i * 72)
            ring.append(f"{cx + R*t*math.cos(a):.1f},{cy + R*t*math.sin(a):.1f}")
        op = .32 if t == 1.0 else .13
        svg.append("<polygon points='" + " ".join(ring) + f"' fill='none' stroke='#8FA3BE' "
                   f"stroke-opacity='{op}' stroke-width='1'/>")

    # 轴线 + 标签
    for i, (key, cn, en, col) in enumerate(DIMS):
        a = math.radians(-90 + i * 72)
        x2, y2 = cx + R * math.cos(a), cy + R * math.sin(a)
        svg.append(f"<line x1='{cx}' y1='{cy}' x2='{x2:.1f}' y2='{y2:.1f}' "
                   f"stroke='#8FA3BE' stroke-opacity='.20' stroke-width='1'/>")
        lx, ly = cx + (R + 56) * math.cos(a), cy + (R + 50) * math.sin(a)
        anchor = "middle"
        if math.cos(a) > 0.25:
            anchor = "start"
        elif math.cos(a) < -0.25:
            anchor = "end"
        svg.append(f"<text x='{lx:.1f}' y='{ly:.1f}' fill='{col}' font-size='16' "
                   f"font-weight='700' text-anchor='{anchor}' "
                   f"font-family='Microsoft YaHei'>{cn}</text>")
        svg.append(f"<text x='{lx:.1f}' y='{ly+17:.1f}' fill='#6F8199' font-size='10.5' "
                   f"text-anchor='{anchor}' font-family='DejaVu Sans Mono'>{en}</text>")
    # v1 / v5
    svg.append(f"<polygon points='{poly(pts(v1))}' fill='#64748B' fill-opacity='.13' "
               f"stroke='#94A3B8' stroke-width='1.6' stroke-dasharray='6 5'/>")
    svg.append(f"<polygon points='{poly(pts(v5))}' fill='url(#g5)' stroke='#67E8F9' "
               f"stroke-width='2.4'/>")
    for x, y in pts(v5):
        svg.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='5' fill='#04121A' stroke='#67E8F9' "
                   f"stroke-width='2.2'/>")
    for x, y in pts(v1):
        svg.append(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='3.4' fill='#94A3B8'/>")
    svg.append("</svg>")

    body = ["<div class='abs title' style='left:72px;top:52px'>五维评估 · 版本进化</div>",
            "<div class='abs sub' style='left:74px;top:116px'>"
            "同一需求下 5 个 SOP 版本的评分对比 —— 基线 v1 与最佳 v5</div>"]
    body.append(f"<div class='abs' style='left:40px;top:128px'>{''.join(svg)}</div>")

    # 图例
    body.append("<div class='abs' style='left:120px;top:852px;display:flex;gap:26px;font-size:13px;color:#9FB0C7'>"
                "<span><span class='dot' style='background:#94A3B8;margin-right:8px'></span>v1 · 基线 SOP</span>"
                "<span><span class='dot' style='background:#67E8F9;margin-right:8px;box-shadow:0 0 10px #67E8F9'></span>"
                "v5 · 最佳版本</span></div>")

    # 右侧：条形对比
    body.append("<div class='abs label' style='left:900px;top:158px;color:#7C8CA6'>维度对比 · 0 – 1</div>")
    for i, (key, cn, en, col) in enumerate(DIMS):
        y = 196 + i * 126
        a, b = v1[key], v5[key]
        d = b - a
        sign = "▲" if d > 0 else ("▼" if d < 0 else "—")
        dcol = "#34D399" if d > 0.005 else ("#F87171" if d < -0.005 else "#64748B")
        body.append(
            f"<div class='abs' style='left:900px;top:{y}px;width:528px'>"
            f"<div style='display:flex;justify-content:space-between;align-items:baseline'>"
            f"<div><span style='font-size:15.5px;font-weight:700;color:#E8F0FA'>{cn}</span>"
            f"<span class='mono' style='font-size:10px;color:#65758C;margin-left:8px'>{en}</span></div>"
            f"<div class='mono' style='font-size:12px;color:{dcol}'>{sign} {abs(d):.2f}</div></div>"
            # v1 轨道
            f"<div style='height:9px;background:rgba(255,255,255,.055);border-radius:6px;margin-top:9px;position:relative'>"
            f"<div style='position:absolute;left:0;top:0;height:9px;width:{a*100:.1f}%;"
            f"background:#3E4C63;border-radius:6px'></div>"
            f"<span class='mono' style='position:absolute;left:calc({a*100:.1f}% + 9px);top:-3px;"
            f"font-size:10.5px;color:#7E8FA6'>{a:.2f}</span></div>"
            # v5 轨道
            f"<div style='height:9px;background:rgba(255,255,255,.055);border-radius:6px;margin-top:8px;position:relative'>"
            f"<div style='position:absolute;left:0;top:0;height:9px;width:{b*100:.1f}%;"
            f"background:linear-gradient(90deg,{col}99,{col});border-radius:6px;"
            f"box-shadow:0 0 12px {col}55'></div>"
            f"<span class='mono' style='position:absolute;left:calc({b*100:.1f}% + 9px);top:-3px;"
            f"font-size:10.5px;color:{col}'>{b:.2f}</span></div></div>"
        )
    # 顶部统计
    stats = [("科学性", "+0.15", "#22D3EE"), ("合规性", "+0.23", "#A78BFA"),
             ("可行性", "−0.17", "#F87171")]
    body.append("<div class='abs' style='left:900px;top:790px;display:flex;gap:12px'>" + "".join(
        f"<div style='padding:10px 16px;border-radius:12px;background:rgba(255,255,255,.035);"
        f"border:1px solid rgba(255,255,255,.09);min-width:130px'>"
        f"<div style='font-size:11px;color:#7C8CA6'>{k}</div>"
        f"<div class='mono' style='font-size:19px;font-weight:700;color:{c};margin-top:2px'>{v}</div>"
        f"</div>" for k, v, c in stats) + "</div>")
    return render("02-radar", W, H, "".join(body))


# =========================================================================== 03 帕累托 + 热力图
def fig_pareto() -> Path:
    W, H = 1600, 856
    PW, PH = 800, 610
    SV, SH = 700, 470          # 绘图内区
    OX, OY = 70, 40            # 内区偏移

    xd = (0.42, 0.80)
    yd = (0.48, 0.92)

    def mx(v):
        return OX + (v - xd[0]) / (xd[1] - xd[0]) * SV

    def my(v):
        return OY + (1 - (v - yd[0]) / (yd[1] - yd[0])) * SH

    pts = {v["version"]: (v["scores"]["scientific_rigor"], v["scores"]["feasibility"])
           for v in VERSIONS}
    front = [("v4", 0.55, 0.867), ("v5", 0.60, 0.693), ("v3", 0.70, 0.527), ("v2", 0.75, 0.527)]

    s = [f"<svg width='{PW}' height='{PH}' viewBox='0 0 {PW} {PH}'>"]
    s.append("<defs><linearGradient id='fade' x1='0' y1='1' x2='1' y2='0'>"
             "<stop offset='0%' stop-color='#34D399' stop-opacity='.10'/>"
             "<stop offset='100%' stop-color='#22D3EE' stop-opacity='.02'/></linearGradient>"
             "<filter id='glow'><feGaussianBlur stdDeviation='4' result='b'/>"
             "<feMerge><feMergeNode in='b'/><feMergeNode in='SourceGraphic'/></feMerge></filter></defs>")
    # 象限底色
    s.append(f"<rect x='{mx(0.60)}' y='{my(0.95)}' width='{mx(0.80)-mx(0.60):.0f}' "
             f"height='{my(0.55)-my(0.95):.0f}' fill='url(#fade)'/>")
    # 网格
    for gv in (0.50, 0.60, 0.70, 0.80, 0.90):
        y = my(gv)
        s.append(f"<line x1='{OX}' y1='{y:.0f}' x2='{OX+SV}' y2='{y:.0f}' stroke='#8FA3BE' "
                 f"stroke-opacity='.12' stroke-width='1'/>")
        s.append(f"<text x='{OX-14}' y='{y+4:.0f}' fill='#5F7089' font-size='11' "
                 f"text-anchor='end' font-family='DejaVu Sans Mono'>{gv:.2f}</text>")
    for gv in (0.45, 0.55, 0.65, 0.75):
        x = mx(gv)
        s.append(f"<line x1='{x:.0f}' y1='{OY}' x2='{x:.0f}' y2='{OY+SH}' stroke='#8FA3BE' "
                 f"stroke-opacity='.12' stroke-width='1'/>")
        s.append(f"<text x='{x:.0f}' y='{OY+SH+24}' fill='#5F7089' font-size='11' "
                 f"text-anchor='middle' font-family='DejaVu Sans Mono'>{gv:.2f}</text>")
    s.append(f"<text x='{OX+SV/2}' y='{OY+SH+56}' fill='#8CA0BA' font-size='13' "
             f"text-anchor='middle' font-family='Microsoft YaHei'>科学性 Scientific Rigor →</text>")
    s.append(f"<text x='18' y='{OY+SH/2}' fill='#8CA0BA' font-size='13' text-anchor='middle' "
             f"font-family='Microsoft YaHei' transform='rotate(-90,18,{OY+SH/2})'>可行性 Feasibility →</text>")
    # 象限注释
    s.append(f"<text x='{mx(0.795):.0f}' y='{my(0.935):.0f}' fill='#3FBFA0' font-size='11' "
             f"text-anchor='end' font-family='Microsoft YaHei'>理想区</text>")
    s.append(f"<text x='{mx(0.405):.0f}' y='{my(0.47):.0f}' fill='#6B7C94' font-size='11' "
             f"font-family='Microsoft YaHei'>低分区</text>")
    # 帕累托阶梯线
    path_pts = []
    for i, (v, r, f) in enumerate(front):
        path_pts.append((mx(r), my(f)))
    d = f"M{path_pts[0][0]:.0f},{path_pts[0][1]:.0f}"
    for px, py in path_pts[1:]:
        d += f" L{px:.0f},{py:.0f}"
    s.append(f"<path d='{d}' fill='none' stroke='#67E8F9' stroke-opacity='.55' "
             f"stroke-width='1.6' stroke-dasharray='7 6'/>")
    # 点
    for name, (r, f) in pts.items():
        x, y = mx(r), my(f)
        if name in PARETO:
            s.append(f"<circle cx='{x:.0f}' cy='{y:.0f}' r='16' fill='#22D3EE' fill-opacity='.10'/>")
            s.append(f"<circle cx='{x:.0f}' cy='{y:.0f}' r='6' fill='#0B1622' stroke='#67E8F9' "
                     f"stroke-width='2.4' filter='url(#glow)'/>")
            col = "#67E8F9"
        else:
            s.append(f"<circle cx='{x:.0f}' cy='{y:.0f}' r='5' fill='#54647C'/>")
            col = "#75879F"
        dx, dy, anc = {"v1": (16, 3, "start"), "v2": (18, 3, "start"),
                       "v3": (-16, 4, "end"), "v4": (18, -3, "start"),
                       "v5": (22, -13, "start")}[name]
        s.append(f"<text x='{x+dx:.0f}' y='{y+dy:.0f}' fill='{col}' font-size='13' "
                 f"text-anchor='{anc}' font-weight='700' font-family='DejaVu Sans Mono'>{name}</text>")
        s.append(f"<text x='{x+dx:.0f}' y='{y+dy+15:.0f}' fill='#5E7089' font-size='9.5' "
                 f"text-anchor='{anc}' font-family='DejaVu Sans Mono'>{r:.2f} / {f:.2f}</text>")
    s.append("</svg>")

    body = ["<div class='abs title' style='left:72px;top:52px'>帕累托前沿 · 权衡可视化</div>",
            "<div class='abs sub' style='left:74px;top:116px'>"
            "5 个 SOP 版本在「科学性 × 可行性」上的非支配关系</div>"]
    body.append(f"<div class='abs' style='left:60px;top:186px'>{''.join(s)}</div>")

    # ---- 热力图
    cols = DIMS
    x0, y0 = 1120, 286
    cw, chh = 92, 58
    body.append("<div class='abs label' style='left:1000px;top:178px;color:#7C8CA6'>"
                "五维得分矩阵 · 深色为低分</div>")
    for j, (key, cn, en, col) in enumerate(cols):
        body.append(f"<div class='abs' style='left:{x0 + j*cw}px;top:{y0-36}px;width:{cw}px;"
                    f"text-align:center;font-size:11.5px;color:{col};font-weight:700'>{cn}</div>")
    for i, v in enumerate(VERSIONS):
        name = v["version"]
        y = y0 + i * chh
        badge = ("<span class='mono' style='font-size:9px;color:#67E8F9;border:1px solid #67E8F955;"
                 "padding:1px 5px;border-radius:5px'>PARETO</span>") if name in PARETO else ""
        body.append(f"<div class='abs' style='left:1000px;top:{y}px;width:106px;"
                    f"display:flex;align-items:center;gap:8px;height:{chh}px'>"
                    f"<span class='mono' style='font-size:13px;color:#D7E2F0;font-weight:700'>{name}</span>"
                    f"{badge}</div>")
        for j, (key, cn, en, col) in enumerate(cols):
            val = v["scores"][key]
            alpha = 0.08 + 0.62 * val
            body.append(
                f"<div class='abs mono' style='left:{x0 + j*cw + 3}px;top:{y+4}px;"
                f"width:{cw-6}px;height:{chh-8}px;border-radius:9px;"
                f"background:{col}{(int(alpha*255)):02x};display:flex;align-items:center;"
                f"justify-content:center;font-size:12.5px;color:{'#04121A' if val > 0.72 else '#DCE9F7'};"
                f"border:1px solid {col}33'>{val:.2f}</div>")
    body.append(f"<div class='abs' style='left:1000px;top:{y0+5*chh+26}px;width:560px;"
                "font-size:11.5px;color:#6C7E96;line-height:1.8'>"
                "P = 帕累托前沿成员（4/5）· 前沿成员之间不再互相支配<br>"
                "v1 被 v2 / v4 支配 · 进化并未单调改进，而是在权衡面上移动</div>")

    # 右下结论
    body.append(
        f"<div class='abs' style='left:1000px;top:{y0+5*chh+104}px;width:540px;"
        "background:rgba(34,211,238,.06);border:1px solid rgba(34,211,238,.22);"
        "border-radius:14px;padding:16px 18px'>"
        "<div style='font-size:12px;letter-spacing:.14em;color:#22D3EE;font-weight:700'>"
        "WHY IT MATTERS</div>"
        "<div style='font-size:13px;color:#A9C3D2;margin-top:8px;line-height:1.8'>"
        "v2 用 eGFR / UACR 客观化换来了科学性 +0.30，代价是可行性 0.87→0.53；<br>"
        "v5 改用放宽的肾脏主门，把可行性拉回 0.69 —— 系统学会的不是「涨分」，<br>"
        "而是把「严谨 ↔ 可招募」的取舍显式呈现给医学决策者。</div></div>"
    )
    return render("03-pareto", W, H, "".join(body))


# =========================================================================== 04 进化链
MUT = {
    "v1": ("initial", "初始 SOP：肾门只要求 SCr 1.5–3.0 mg/dL"),
    "v2": ("synthesizer_prompt", "肾门改为 eGFR 30–59 AND UACR≥30 mg/g（两次、间隔≥3 月）"),
    "v3": ("planner_prompt", "规划层强制核验同一组 CKD 客观指标，附分期记录"),
    "v4": ("planner_prompt", "HbA1c >8.0% → ≥7.5%；肾门收敛为单一 eGFR 25–89"),
    "v5": ("synthesizer_prompt", "同一组放宽落到条件 4，退役独立 SCr 段"),
}
PARENT = {"v1": None, "v2": "v1", "v3": "v1", "v4": "v3", "v5": "v3"}


def fig_evolution() -> Path:
    W, H = 1660, 1140
    NW, NH = 320, 250
    pos = {"v1": (670, 148), "v2": (104, 500), "v3": (670, 500),
           "v4": (368, 812), "v5": (1030, 812)}
    ACC = {"v1": "#94A3B8", "v2": "#22D3EE", "v3": "#A78BFA", "v4": "#34D399", "v5": "#F472B6"}

    def deltas(name):
        par = PARENT[name]
        if not par:
            return []
        out = []
        for key, cn, en, col in DIMS:
            d = SC[name][key] - SC[par][key]
            if abs(d) > 0.02:
                out.append((abs(d), d, cn, col))
        out.sort(reverse=True)
        return out[:2]

    # ---- 连线
    svg = [f"<svg width='{W}' height='{H}' viewBox='0 0 {W} {H}' class='overlay'>"]
    lx = pos["v1"][0] + NW // 2
    edges = [("v1", "v2", "#67E8F9"), ("v1", "v3", "#A78BFA"),
             ("v3", "v4", "#34D399"), ("v3", "v5", "#F472B6")]
    for src, dst, col in edges:
        sx = pos[src][0] + NW // 2
        sy = pos[src][1] + NH
        dx = pos[dst][0] + NW // 2
        dy = pos[dst][1]
        mid = sy + (dy - sy) * 0.5
        d = f"M{sx},{sy} L{sx},{mid:.0f} L{dx},{mid:.0f} L{dx},{dy-4}"
        svg.append(f"<path d='{d}' fill='none' stroke='{col}' stroke-opacity='.40' "
                   f"stroke-width='1.7' stroke-dasharray='5 5'/>")
        svg.append(f"<circle cx='{sx}' cy='{sy}' r='3.5' fill='{col}' fill-opacity='.75'/>")
        svg.append(f"<path d='M{dx-4.5},{dy-12} L{dx},{dy-2} L{dx+4.5},{dy-12} z' "
                   f"fill='{col}' fill-opacity='.9'/>")
    svg.append("</svg>")

    body = ["<div class='abs title' style='left:72px;top:46px'>两轮进化 · 版本谱系</div>",
            "<div class='abs sub' style='left:74px;top:108px'>"
            "诊断者打分 → 定位短板 → 架构师只改写一个 SOP 字段 → 重新评测（parent 指向被改进版本）</div>"]
    body.append("".join(svg))

    for name, (mx, my) in pos.items():
        v = next(x for x in VERSIONS if x["version"] == name)
        acc = ACC[name]
        field, txt = MUT[name]
        mean = sum(v["scores"].values()) / 5
        is_best = name == BEST
        glow = f"box-shadow:0 0 0 1px {acc}66, 0 0 46px -10px {acc}88;" if is_best else ""

        chips = []
        for _, d, cn, col in deltas(name):
            fg = "#34D399" if d > 0 else "#F87171"
            mark = "▲" if d > 0 else "▼"
            chips.append(
                f"<span style='font-size:10.5px;color:{fg};background:{fg}14;"
                f"border:1px solid {fg}33;border-radius:6px;padding:3px 7px;"
                f"font-family:DejaVu Sans Mono'>{mark} {abs(d):.2f} {cn}</span>")

        bars = []
        for key, cn, en, col in DIMS:
            val = v["scores"][key]
            h = 6 + val * 30
            bars.append(
                f"<div style='display:flex;flex-direction:column;align-items:center;gap:5px'>"
                f"<div style='position:relative;width:15px;height:36px;"
                f"background:rgba(255,255,255,.05);border-radius:4px'>"
                f"<div style='position:absolute;left:0;bottom:0;width:15px;height:{h:.0f}px;"
                f"border-radius:4px;background:{col};opacity:{0.35 + 0.65*val:.2f}'></div></div>"
                f"<span class='mono' style='font-size:9px;color:{col}bb'>{val:.2f}</span></div>")

        inner = (
            f"<div style='display:flex;align-items:baseline;justify-content:space-between'>"
            f"<div style='display:flex;align-items:baseline;gap:9px'>"
            f"<span class='mono' style='font-size:26px;font-weight:700;color:{acc}'>{name}</span>"
            f"<span style='font-size:11px;color:#6C7E96'>parent · {PARENT[name] or '—'}</span></div>"
            f"<span class='mono' style='font-size:12px;color:#8FA3BE'>均分 {mean:.3f}</span></div>"
            f"<div style='margin-top:9px'>"
            f"<span style='padding:3px 9px;border-radius:6px;background:{acc}1a;"
            f"border:1px solid {acc}33;font-size:10.5px;color:{acc};"
            f"font-family:DejaVu Sans Mono'>{field}</span></div>"
            f"<div style='margin-top:8px;font-size:12px;color:#A9BDD2;line-height:1.6;"
            f"height:44px'>{txt}</div>"
            f"<div style='display:flex;gap:6px;height:24px;align-items:center'>"
            + "".join(chips) + "</div>"
            f"<div style='display:flex;justify-content:space-between;margin-top:6px'>"
            + "".join(bars) + "</div>"
        )
        body.append(
            f"<div class='card' style='left:{mx}px;top:{my}px;width:{NW}px;height:{NH}px;"
            f"padding:16px 18px;border-color:{acc}44;{glow}'>" + inner + "</div>")

    body.append("<div class='abs' style='left:104px;top:1086px;display:flex;gap:30px;"
                "font-size:11.5px;color:#7E90A8'>"
                "<span>竖条：科学性 / 合规性 / 伦理性 / 可行性 / 简洁性</span>"
                "<span>▲▼：相对 parent 的变化</span>"
                "<span style='color:#F472B6'>v5 = 系统自行选出的最佳版本</span></div>")
    return render("04-evolution", W, H, "".join(body))


# =========================================================================== 00 封面条
def fig_cover() -> Path:
    W, H = 1600, 520
    body = [
        "<div class='abs label' style='left:76px;top:74px;color:#22D3EE'>SELF-IMPROVING MULTI-AGENT RAG</div>",
        "<div class='abs' style='left:74px;top:106px;font-size:64px;font-weight:700;letter-spacing:-2px;"
        "background:linear-gradient(96deg,#FFFFFF,#A5F3FC 46%,#C4B5FD);-webkit-background-clip:text;"
        "background-clip:text;color:transparent'>TrialGuild</div>",
        "<div class='abs' style='left:78px;top:206px;font-size:19px;color:#A9BBD1;letter-spacing:.02em'>"
        "临床试验入排标准设计 · 多专家 Agent 协同 · 五维评估驱动的 SOP 自进化</div>",
    ]
    stats = [("5", "SOP 版本", "#67E8F9"), ("2", "轮进化", "#A78BFA"),
             ("4/5", "帕累托前沿", "#34D399"), ("1.7k", "行 Python", "#FBBF24")]
    for i, (num, label, col) in enumerate(stats):
        x = 78 + i * 190
        body.append(
            f"<div class='abs' style='left:{x}px;top:288px;width:168px;padding:16px 18px;"
            f"border-radius:14px;background:linear-gradient(160deg,rgba(255,255,255,.07),rgba(255,255,255,.02));"
            f"border:1px solid rgba(255,255,255,.10)'>"
            f"<div class='mono' style='font-size:31px;font-weight:700;color:{col};line-height:1'>{num}</div>"
            f"<div style='font-size:12px;color:#8CA0BA;margin-top:7px'>{label}</div></div>")
    chips = ["Planner / Synthesizer / Ethics / SQL 四专家 guild", "PubMed · FDA · Belmont · MIMIC-III",
             "内循环生成 + 外循环进化"]
    body.append("<div class='abs' style='left:900px;top:296px;display:flex;flex-direction:column;"
                "gap:12px;align-items:flex-start'>" + "".join(
        f"<div class='chip'>{c}</div>" for c in chips) + "</div>")
    body.append(
        "<div class='abs' style='right:76px;bottom:56px;font-size:12px;color:#5C6E86;"
        "font-family:DejaVu Sans Mono'>scientific_rigor 0.45 → 0.60 · compliance 0.62 → 0.85</div>")
    return render("00-cover", W, H, "".join(body))


# =========================================================================== main
if __name__ == "__main__":
    print("rendering TrialGuild visuals ...")
    fig_cover()
    fig_architecture()
    fig_radar()
    fig_pareto()
    fig_evolution()
    print("done ->", OUT)
