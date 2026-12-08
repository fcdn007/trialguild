export type Scores = {
  scientific_rigor: number;
  regulatory_compliance: number;
  ethical_soundness: number;
  feasibility: number;
  simplicity: number;
};

export type VersionEntry = {
  version: string;
  parent: string | null;
  scores: Scores;
  sop: Record<string, unknown>;
};

export type RunResult = {
  available?: boolean;
  versions: VersionEntry[];
  pareto_front: string[];
  best_version: string;
  best_scores: Scores;
  final_criteria: string;
  images: { pareto_frontier: string; evolution_gantt: string; radar: string };
};

export type RunRequest = { cycles: number; request: string };

export type RunError = { code: string; message: string };
