import { DecimalPipe, PercentPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { Analysis, Json, SECTIONS, TERMINAL } from './models';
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
}
