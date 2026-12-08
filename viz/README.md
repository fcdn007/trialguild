# TrialGuild 配图

五张可直接放进简历 / 项目 README / 汇报 PPT 的配图，全部由 `viz/gen.py` 从
`outputs/last_run.json` 的真实评分生成（不是手绘示意）。

| 文件 | 尺寸 | 用途 |
| --- | --- | --- |
| `out/00-cover.png` | 1600×520 @2x | 简历项目条目头图 / README banner |
| `out/01-architecture.png` | 1800×1120 @2x | 系统架构：需求 → 证据 → 内循环 → 评估 → 外循环 → 交付 |
| `out/02-radar.png` | 1500×920 @2x | 五维雷达（v1 基线 vs v5 最佳）+ 分维度条对比 |
| `out/03-pareto.png` | 1600×856 @2x | 帕累托前沿散点 + 5×5 得分矩阵热力图 |
| `out/04-evolution.png` | 1660×1140 @2x | 两轮进化的版本谱系（parent 关系 + 相对变化） |
| `out/05-contact-sheet.png` | 2342×2537 | 以上五张的总览图 |

## 重新生成

```bash
python3 viz/gen.py
```

只依赖 Python3 + Pillow + 本地 Playwright 的 chromium（已存在，无需安装）：

```
~/.cache/ms-playwright/chromium-1148/chrome-linux/chrome
```

链路：`viz/gen.py` 生成 HTML（暗色主题 + 内联 SVG）→ headless Chromium 截图
（`--force-device-scale-factor=2`，输出 2 倍图）→ Pillow 裁掉浏览器窗口装饰多出的
底部区域。中间 HTML 落在 `viz/html/`，可直接用浏览器打开微调。

## 数据来源

- 五维定义：`scientific_rigor / regulatory_compliance / ethical_soundness / feasibility / simplicity`
- 版本评分与 parent：`outputs/last_run.json`（v1 0.743 → v5 0.809，帕累托前沿 4/5）
- 变异说明：`viz/gen.py` 里 `MUT` 字典的中文摘要（译自 `last_run.json` 各版本 `mutation` 英文原文）

改数据后重跑 `python3 viz/gen.py` 即可，图会跟着变。
