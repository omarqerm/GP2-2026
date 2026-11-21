import { DecimalPipe, PercentPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { Analysis, Json, SECTIONS, TERMINAL, WorkerTiming } from './models';
import { parsePartialJson } from './partial-json';
import { SectionCard } from './section-card';

@Component({
  selector: 'app-analysis-view',
  imports: [DecimalPipe, PercentPipe, SectionCard],
  templateUrl: './analysis-view.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AnalysisView {
  readonly analysis = input.required<Analysis>();
  readonly events = input<string[]>([]);
  /** Raw streamed JSON per section key (and 'profile') for parts still being written. */
  readonly drafts = input<Record<string, string>>({});
  readonly timings = input<Record<string, WorkerTiming>>({});
  readonly elapsedMs = input(0);

  protected readonly a = this.analysis;
  protected readonly rtl = computed(() => this.a().output_language === 'ar');
  protected readonly isRunning = computed(() => !TERMINAL.has(this.a().status));
  protected readonly pct = computed(() => {
    const p = this.a().progress;
    return p.total ? Math.round(((p.completed + p.failed) / p.total) * 100) : 0;
  });
  protected readonly ordered = computed(() =>
    SECTIONS.filter((s) => this.a().requested_sections.includes(s.key)),
  );
  protected readonly tokens = computed<number | null>(
    () => this.a().token_usage?.['totals']?.['total_tokens'] ?? null,
  );
  protected readonly timing = computed(() => {
    const ms = this.a().duration_ms ?? this.elapsedMs();
    const s = Math.round(ms / 1000);
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${s % 60}s`;
  });

  /** Partial objects parsed from the drafts; a key is present once anything is renderable. */
  protected readonly parsed = computed(() => {
    const out: Record<string, Json> = {};
    for (const [key, text] of Object.entries(this.drafts())) {
      const value = parsePartialJson(text);
      if (value && typeof value === 'object' && !Array.isArray(value)) out[key] = value as Json;
    }
    return out;
  });
  protected readonly streamedChars = computed(() =>
    Object.values(this.drafts()).reduce((n, t) => n + t.length, 0),
  );
  protected readonly profile = computed<Json | null>(
    () => this.a().profile ?? this.parsed()['profile'] ?? null,
  );
  protected readonly profileStreaming = computed(() => !this.a().profile && !!this.drafts()['profile']);
  protected readonly topSkills = computed(() => (this.profile()?.['skills'] ?? []).slice(0, 18));

  /** Rows for the workers timeline: start/end as a percentage of the observed run window. */
  protected readonly lanes = computed(() => {
    this.elapsedMs(); // re-evaluate every tick so live bars grow
    const t = this.timings();
    const keys = ['profile', ...this.ordered().map((s) => s.key)].filter((k) => k in t);
    if (keys.length === 0) return [];
    const now = Date.now();
    const start = Math.min(...keys.map((k) => t[k].startedAt));
    const end = Math.max(now, ...keys.map((k) => t[k].endedAt ?? now));
    const span = Math.max(1, end - start);
    return keys.map((k) => {
      const w = t[k];
      const stop = w.endedAt ?? now;
      return {
        key: k,
        label: k === 'profile' ? 'profile' : (SECTIONS.find((s) => s.key === k)?.label ?? k),
        worker: w.worker,
        left: ((w.startedAt - start) / span) * 100,
        width: Math.max(0.5, ((stop - w.startedAt) / span) * 100),
        seconds: Math.round((stop - w.startedAt) / 100) / 10,
        live: !w.endedAt,
        failed: !!w.failed,
      };
    });
  });
  protected readonly overlap = computed(() => {
    const rows = this.lanes().filter((l) => l.key !== 'profile');
    if (rows.length < 2) return null;
    const sum = rows.reduce((n, l) => n + l.seconds, 0);
    const t = this.timings();
    const starts = rows.map((l) => t[l.key].startedAt);
    const ends = rows.map((l) => t[l.key].endedAt ?? Date.now());
    const wall = (Math.max(...ends) - Math.min(...starts)) / 1000;
    const spread = Math.max(...starts) - Math.min(...starts);
    return { sum: Math.round(sum * 10) / 10, wall: Math.round(wall * 10) / 10, spread, n: rows.length };
  });
  protected lane(key: string): WorkerTiming | undefined {
    return this.timings()[key];
  }
  protected sinceStart(key: string): number {
    this.elapsedMs();
    const t = this.timings()[key];
    return t ? Math.round((Date.now() - t.startedAt) / 1000) : 0;
  }
}
