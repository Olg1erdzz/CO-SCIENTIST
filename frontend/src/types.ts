export type Language = "zh" | "en";

export type User = {
  id: string;
  email: string;
  display_name: string;
};

export type Settings = {
  provider: string;
  model: string;
  base_url: string | null;
  has_key: boolean;
  key_hint: string | null;
  providers?: string[];
  default_models?: Record<string, string>;
};

export type RunSummary = {
  id: string;
  status: string;
  research_goal: string;
  title: string | null;
  pinned: number;
  language: string;
  stage: string;
  provider: string | null;
  model: string | null;
  created_at: string;
  updated_at: string;
  n_hyps: number;
  top_elo: number | null;
  n_papers: number;
};

export type Citation = {
  id: string;
  title: string;
  url: string;
  year: number | null;
};

export type Hypothesis = {
  id: string;
  rank: number;
  title: string;
  statement: string;
  summary: string;
  elo: number;
  novelty: number;
  feasibility: number;
  grounding: number;
  mechanism: string;
  experiment: string;
  review: string;
  review_html: string;
  citations: Citation[];
  full_html: string;
};

export type Paper = {
  id: string;
  source: string;
  title: string;
  authors: string[];
  year: number | null;
  venue: string | null;
  citation_count: number | null;
  abstract: string | null;
  url: string;
  doi: string | null;
  arxiv_id: string | null;
  pmid: string | null;
  relevance_note: string | null;
};

export type Workspace = {
  id: string;
  title: string;
  goal: string;
  status: string;
  stage: string;
  language: string;
  pinned: boolean;
  provider: string | null;
  model: string | null;
  n_papers: number;
  n_hypotheses: number;
  top_elo: number | null;
  hypotheses: Hypothesis[];
  papers: Paper[];
  report_markdown: string | null;
  report_html: string;
};
