"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { streamRun } from "../lib/sse";
import type { RunResult, Scores } from "../lib/types";

const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";

const SCORE_DIMS: { key: keyof Scores; label: string }[] = [
  { key: "scientific_rigor", label: "科学性" },
  { key: "regulatory_compliance", label: "合规性" },
  { key: "ethical_soundness", label: "伦理性" },
  { key: "feasibility", label: "可行性" },
  { key: "simplicity", label: "简洁性" },
];

const fmt = (v: number) => v.toFixed(2);
const scoreColor = (v: number) =>
  v >= 0.7 ? "text-emerald-300" : v >= 0.4 ? "text-amber-300" : "text-rose-300";

export default function Page() {
  const [cycles, setCycles] = useState(2);
  const [request, setRequest] = useState("");
  const [running, setRunning] = useState(false);
  const [logs, setLogs] = useState<string[]>([]);
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch(`${BASE_PATH}/api/v1/results`)
      .then((r) => r.json())
      .then((d) => {
        if (d.available) setResult(d as RunResult);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [logs]);

  const run = useCallback(async () => {
    setRunning(true);
    setError(null);
    setLogs([]);
    setResult(null);
    try {
      await streamRun(
        { cycles, request },
        {
          onLog: (msg) => setLogs((prev) => [...prev, msg]),
          onDone: (r) => setResult(r),
          onError: (e) => setError(`${e.code}: ${e.message}`),
        },
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  }, [cycles, request]);

  return (
    <div className="mx-auto max-w-6xl px-6 py-10">
      {/* 头部 */}
      <header className="mb-8">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">
            <span className="accent-text">TrialGuild</span>
            <span className="text-[#8b98a9]"> · 自改进 Agent RAG · 临床试验方案生成</span>
          </h1>
          {running && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-xs text-[#9df0e4]">
              <span className="dot-pulse h-1.5 w-1.5 rounded-full bg-[#5eead4]" />
              运行中
            </span>
          )}
        </div>
        <p className="mt-2 text-sm text-[#8b98a9]">
          知识库（PubMed / FDA / Belmont / 合成 MIMIC-III）→ 多专家 guild 内循环 →
          五维评估 → 诊断 + 架构师外循环进化 → 帕累托前沿
        </p>
      </header>

      {/* 配置卡片 */}
      <section className="surface rounded-2xl p-5">
        <div className="grid gap-4 md:grid-cols-[140px_1fr_auto]">
          <label className="flex flex-col gap-1.5">
            <span className="text-xs text-[#8b98a9]">进化轮数</span>
            <input
              type="number"
              min={1}
              max={10}
              value={cycles}
              onChange={(e) => setCycles(Math.max(1, Math.min(10, Number(e.target.value) || 1)))}
              className="rounded-lg border border-[var(--line)] bg-[#0b0f14] px-3 py-2 text-sm outline-none focus:border-[#5eead4]"
            />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-xs text-[#8b98a9]">
              试验需求（留空用内置 T2DM + CKD 案例）
            </span>
            <textarea
              value={request}
              onChange={(e) => setRequest(e.target.value)}
              rows={1}
              placeholder="Draft inclusion/exclusion criteria for a Phase II trial…"
              className="resize-none rounded-lg border border-[var(--line)] bg-[#0b0f14] px-3 py-2 text-sm outline-none focus:border-[#5eead4]"
            />
          </label>
          <div className="flex items-end">
            <button
              onClick={run}
              disabled={running}
              className="accent-btn w-full rounded-lg px-6 py-2.5 text-sm font-semibold transition"
            >
              {running ? "运行中…" : "运行流水线"}
            </button>
          </div>
        </div>
        <p className="mt-3 text-xs text-[#5c6879]">
          单次运行约 2–5 分钟（cloud deepseek-flash 推理）。结果会实时流式显示在下方。
        </p>
      </section>

      {/* 错误 */}
      {error && (
        <section className="mt-6 rounded-2xl border border-[rgba(251,113,133,0.35)] bg-[rgba(251,113,133,0.08)] p-4 text-sm text-[#fda4af]">
          <span className="font-semibold">运行失败：</span>
          {error}
        </section>
      )}

      {/* 实时日志 */}
      {(running || logs.length > 0) && (
        <section className="mt-6">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-medium text-[#cfe0ee]">运行日志</h2>
            {running && <span className="text-xs text-[#5c6879]">流式输出中…</span>}
          </div>
          <div
            ref={logRef}
            className="surface max-h-64 overflow-y-auto rounded-2xl p-4 font-mono text-xs leading-relaxed text-[#8b98a9]"
          >
            {logs.map((line, i) => (
              <div key={i} className="whitespace-pre-wrap">{line}</div>
            ))}
            {running && <span className="caret" />}
          </div>
        </section>
      )}

      {/* 结果 */}
      {result && !running && (
        <Results result={result} />
      )}
    </div>
  );
}

function Results({ result }: { result: RunResult }) {
  return (
    <div className="rise mt-8 space-y-6">
      {/* 概览 */}
      <section className="surface rounded-2xl p-5">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <div>
            <div className="text-xs text-[#8b98a9]">最佳版本</div>
            <div className="mt-0.5 text-xl font-semibold accent-text">{result.best_version}</div>
          </div>
          <div>
            <div className="text-xs text-[#8b98a9]">帕累托前沿</div>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {result.pareto_front.map((v) => (
                <span
                  key={v}
                  className="rounded-full border border-[rgba(94,234,212,0.25)] bg-[rgba(94,234,212,0.08)] px-2 py-0.5 text-xs text-[#9df0e4]"
                >
                  {v}
                </span>
              ))}
            </div>
          </div>
        </div>

        {/* 五维得分表 */}
        <table className="mt-5 w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-[var(--line)] text-left text-xs text-[#8b98a9]">
              <th className="py-2 pr-4 font-medium">版本</th>
              {SCORE_DIMS.map((d) => (
                <th key={d.key} className="py-2 pr-4 font-medium">{d.label}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.versions.map((v) => (
              <tr key={v.version} className="border-b border-[var(--line-soft)]">
                <td className="py-2 pr-4">
                  <span className="font-mono text-[#e8eef5]">{v.version}</span>
                  {v.version === result.best_version && (
                    <span className="ml-2 rounded bg-[rgba(94,234,212,0.14)] px-1.5 py-0.5 text-[10px] text-[#5eead4]">
                      最佳
                    </span>
                  )}
                  {v.parent && (
                    <span className="ml-1 text-[10px] text-[#5c6879]">← {v.parent}</span>
                  )}
                </td>
                {SCORE_DIMS.map((d) => (
                  <td key={d.key} className={`py-2 pr-4 font-mono ${scoreColor(v.scores[d.key])}`}>
                    {fmt(v.scores[d.key])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {/* 图表 */}
      <section className="grid gap-4 lg:grid-cols-3">
        <ChartCard title="帕累托前沿" src={result.images.pareto_frontier} />
        <ChartCard title="进化甘特图" src={result.images.evolution_gantt} />
        <ChartCard title="最佳版本雷达图" src={result.images.radar} />
      </section>

      {/* 最终入排标准 */}
      <section className="surface rounded-2xl p-6">
        <h2 className="mb-4 text-sm font-medium text-[#cfe0ee]">
          最终入排标准 <span className="text-[#5c6879]">（最佳版本 {result.best_version}）</span>
        </h2>
        <div className="prose-fin">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>
            {result.final_criteria}
          </ReactMarkdown>
        </div>
      </section>
    </div>
  );
}

function ChartCard({ title, src }: { title: string; src: string }) {
  return (
    <figure className="surface overflow-hidden rounded-2xl">
      <figcaption className="border-b border-[var(--line-soft)] px-4 py-2.5 text-xs text-[#8b98a9]">
        {title}
      </figcaption>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={`${BASE_PATH}/api/v1/artifacts/${src}`} alt={title} className="w-full bg-[#0b0f14]" />
    </figure>
  );
}
