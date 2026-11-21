export const SECTIONS = [
  { key: 'professional_summary', label: 'Professional summary' },
  { key: 'career_fields', label: 'Career field suggestions' },
  { key: 'improvement_tips', label: 'Improvement tips' },
  { key: 'career_trajectory', label: 'Career trajectory' },
  { key: 'skill_half_life', label: 'Skill half-life' },
  { key: 'interview_questions', label: 'Interview questions' },
  { key: 'automation_risk', label: 'AI automation risk' },
  { key: 'cognitive_style', label: 'Cognitive style' },
] as const;

export type SectionKey = (typeof SECTIONS)[number]['key'];
export type OutputLanguage = 'auto' | 'en' | 'ar';
export const TERMINAL = new Set(['completed', 'partial', 'failed']);

export interface Meta {
  service: string;
  version: string;
  pipeline_version: string;
  prompt_version: string;
  provider: string;
  model: string;
  output_language: string;
  sections: string[];
  max_upload_mb: number;
  accepted_types: string[];
}

export interface AnalysisOptions {
  sections: SectionKey[];
  output_language: OutputLanguage;
}

export interface Accepted {
  analysis_id: string;
  cv_id: string;
  status: string;
  poll_url: string;
  stream_url: string;
  cv_deduplicated: boolean | null;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Json = Record<string, any>;

export interface Analysis {
  id: string;
  cv_id: string;
  status: string;
  requested_sections: string[];
  sections_completed: string[];
  sections_failed: Record<string, string>;
  provider: string;
  model: string;
  output_language: string;
  pipeline_version: string;
  prompt_version: string;
  profile: Json | null;
  result: Record<string, Json>;
  token_usage: Json;
  duration_ms: number | null;
  error: string | null;
  attempts: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  progress: { completed: number; failed: number; total: number };
}

export interface AnalysisList {
  items: Analysis[];
  next_cursor: string | null;
}

export interface StreamEvent {
  analysis_id: string;
  type: string;
  section?: string;
  data?: Json;
}

/** Client-side timing of one worker (a section, or 'profile'), from the SSE lifecycle events. */
export interface WorkerTiming {
  worker: number | null;
  startedAt: number;
  endedAt: number | null;
  failed?: boolean;
}
