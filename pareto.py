"""帕累托前沿识别 + 可视化（2D 散点 / 平行坐标 / 雷达 / 进化甘特图）。

对应文章 identify_pareto_front / visualize_frontier / plot_gantt_chart /
plot_radar_chart。全部输出到 outputs/ 目录。
"""
from pathlib import Path

import numpy as np

import config

OUT_DIR = config.ROOT / "outputs"
OUT_DIR.mkdir(exist_ok=True)

DIMS = ["scientific_rigor", "regulatory_compliance",
        "ethical_soundness", "feasibility", "simplicity"]


def _score_vector(entry: dict) -> np.ndarray:
    d = entry["evaluation"].as_dict()
    return np.array([d[k] for k in DIMS], dtype=float)


def identify_pareto_front(entries) -> list:
    """非支配排序：被任何其它解严格支配的点不在前沿。"""
    vecs = np.array([_score_vector(e) for e in entries])
    n = len(entries)
    dominated = np.zeros(n, dtype=bool)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            if np.all(vecs[j] >= vecs[i]) and np.any(vecs[j] > vecs[i]):
                dominated[i] = True
                break
    return [i for i in range(n) if not dominated[i]]


def visualize_frontier(entries, front_indices=None) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    front_indices = front_indices or identify_pareto_front(entries)
    vecs = np.array([_score_vector(e) for e in entries])
    labels = [e["version"] for e in entries]
    front_set = set(front_indices)

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))

    # (a) 2D 散点：scientific_rigor vs feasibility
    ax = axes[0]
    ri, fi = DIMS.index("scientific_rigor"), DIMS.index("feasibility")
    ax.scatter(vecs[:, ri], vecs[:, fi], s=80, c=["tab:blue" if i not in front_set
              else "tab:orange" for i in range(len(entries))])
    for i, lab in enumerate(labels):
        ax.annotate(lab, (vecs[i, ri], vecs[i, fi]), textcoords="offset points",
                    xytext=(6, 6), fontsize=9)
    ax.set_xlabel("scientific_rigor")
    ax.set_ylabel("feasibility")
    ax.set_xlim(-0.05, 1.1)
    ax.set_ylim(-0.05, 1.1)
    ax.set_title("Pareto Frontier (rigor vs feasibility)")

    # (b) 平行坐标（5 维，0-1）
    ax = axes[1]
    xs = np.arange(len(DIMS))
    for i in range(len(entries)):
        color = "tab:orange" if i in front_set else "tab:blue"
        ax.plot(xs, vecs[i], "-o", color=color, alpha=0.8,
                label=labels[i] if i in front_set else None)
    ax.set_xticks(xs)
    ax.set_xticklabels(DIMS, rotation=25, ha="right")
    ax.set_ylim(0, 1.05)
    ax.set_title("Parallel Coordinates")
    ax.legend(loc="lower left", fontsize=8)

    fig.tight_layout()
    path = OUT_DIR / "pareto_frontier.png"
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


def plot_radar_chart(entry) -> Path:
    """单条 SOP 的五维雷达图。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    scores = _score_vector(entry)
    angles = np.linspace(0, 2 * np.pi, len(DIMS), endpoint=False).tolist()
    values = scores.tolist()
    values += values[:1]
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(5, 5), subplot_kw=dict(polar=True))
    ax.plot(angles, values, "o-", linewidth=2)
    ax.fill(angles, values, alpha=0.25)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(DIMS, fontsize=8)
    ax.set_ylim(0, 1)
    ax.set_title(f"Radar - {entry['version']}")
    path = OUT_DIR / f"radar_{entry['version']}.png"
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


def plot_gantt_chart(entries) -> Path:
    """进化甘特图：每条 SOP 的分数随版本迭代的变化（left=版本顺序, barh=宽度）。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, max(3, 0.8 * len(entries))))
    for i, e in enumerate(entries):
        feas = e["evaluation"].as_dict()["feasibility"]
        ax.barh(i, feas, left=i * 0.15, height=0.5, color="tab:green", alpha=0.7)
        ax.text(i * 0.15 + feas + 0.02, i, f"{e['version']} (feas={feas:.2f})",
                va="center", fontsize=9)
    ax.set_yticks(range(len(entries)))
    ax.set_yticklabels([e["version"] for e in entries])
    ax.set_xlabel("iteration -> (left offset) / feasibility (bar width)")
    ax.set_title("Evolution Gantt")
    ax.set_xlim(0, (len(entries) - 1) * 0.15 + 1.2)
    path = OUT_DIR / "evolution_gantt.png"
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path
