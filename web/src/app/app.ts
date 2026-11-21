import { DatePipe, DecimalPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { AnalysisView } from './analysis-view';
import { ApiService, describeError } from './api.service';
import {
  Analysis,
  Meta,
  OutputLanguage,
  SECTIONS,
  SectionKey,
  StreamEvent,
  TERMINAL,
  WorkerTiming,
} from './models';

@Component({
  selector: 'app-root',
  imports: [DatePipe, DecimalPipe, AnalysisView],
  templateUrl: './app.html',
  styleUrl: './app.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App {
  private readonly api = inject(ApiService);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly sections = SECTIONS;

  protected readonly meta = signal<Meta | null>(null);
  protected readonly apiOk = signal<boolean | null>(null);
  protected readonly history = signal<Analysis[]>([]);
  protected readonly current = signal<Analysis | null>(null);
  protected readonly events = signal<string[]>([]);
  /** Raw JSON text streamed so far per section (and 'profile'), cleared once each one completes. */
  protected readonly drafts = signal<Record<string, string>>({});
  /** When each worker started and finished (client clock), keyed by section or 'profile'. */
  protected readonly timings = signal<Record<string, WorkerTiming>>({});

  protected readonly mode = signal<'file' | 'text'>('file');
  protected readonly file = signal<File | null>(null);
  protected readonly text = signal('');
  protected readonly selected = signal<Set<SectionKey>>(new Set(SECTIONS.map((s) => s.key)));
  protected readonly language = signal<OutputLanguage>('auto');
  protected readonly submitting = signal(false);
  protected readonly formError = signal<string | null>(null);
  protected readonly confirmDelete = signal<string | null>(null);

  private readonly now = signal(Date.now());
  protected readonly elapsedMs = computed(() => {
    const a = this.current();
    if (!a) return 0;
    const start = new Date(a.started_at ?? a.created_at).getTime();
    const end = a.finished_at ? new Date(a.finished_at).getTime() : this.now();
    return Math.max(0, end - start);
  });

  private closeStream: (() => void) | null = null;
  private ticker: ReturnType<typeof setInterval> | null = null;

  constructor() {
    void this.boot();
    this.destroyRef.onDestroy(() => this.stopStream());
  }

  private async boot(): Promise<void> {
    this.apiOk.set(await this.api.ready());
    try {
      this.meta.set(await this.api.meta());
    } catch {
      this.apiOk.set(false);
    }
    await this.loadHistory();
  }

  // ------------------------------------------------------------------ form
  protected onFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.file.set(input.files?.[0] ?? null);
    this.formError.set(null);
  }

  protected onDrop(event: DragEvent): void {
    event.preventDefault();
    const dropped = event.dataTransfer?.files?.[0];
    if (dropped) {
      this.file.set(dropped);
      this.mode.set('file');
      this.formError.set(null);
    }
  }

  protected toggle(key: SectionKey): void {
    const next = new Set(this.selected());
    if (next.has(key)) next.delete(key);
    else next.add(key);
    this.selected.set(next);
  }

  protected selectAll(on: boolean): void {
    this.selected.set(new Set(on ? SECTIONS.map((s) => s.key) : []));
  }

  protected async start(): Promise<void> {
    const sections = SECTIONS.map((s) => s.key).filter((k) => this.selected().has(k));
    const file = this.file();
    const text = this.text().trim();
    if (sections.length === 0) return this.formError.set('Pick at least one section.');
    if (this.mode() === 'file' && !file) return this.formError.set('Choose a CV file first.');
    if (this.mode() === 'text' && !text) return this.formError.set('Paste the CV text first.');

    this.formError.set(null);
    this.submitting.set(true);
    try {
      const options = { sections, output_language: this.language() };
      const accepted =
        this.mode() === 'file' && file
          ? await this.api.analyzeFile(file, options)
          : await this.api.analyzeText(text, options);
      this.current.set(await this.api.get(accepted.analysis_id));
      this.watch(accepted.analysis_id);
      await this.loadHistory();
    } catch (err) {
      this.formError.set(describeError(err));
    } finally {
      this.submitting.set(false);
    }
  }

  // ------------------------------------------------------------------ history
  protected async loadHistory(): Promise<void> {
    try {
      this.history.set((await this.api.list()).items);
    } catch {
      /* the API may be down; the status dot already says so */
    }
  }

  protected async open(id: string): Promise<void> {
    this.confirmDelete.set(null);
    try {
      const row = await this.api.get(id);
      this.current.set(row);
      if (TERMINAL.has(row.status)) {
        this.stopStream();
        this.events.set([]);
        this.drafts.set({});
        this.timings.set({});
      } else {
        this.watch(id);
      }
    } catch (err) {
      this.formError.set(describeError(err));
    }
  }

  protected async remove(id: string): Promise<void> {
    this.confirmDelete.set(null);
    try {
      await this.api.delete(id);
      if (this.current()?.id === id) {
        this.stopStream();
        this.current.set(null);
      }
      await this.loadHistory();
    } catch (err) {
      this.formError.set(describeError(err));
    }
  }

  // ------------------------------------------------------------------ live progress
  private watch(id: string): void {
    this.stopStream();
    this.events.set([]);
    this.drafts.set({});
    this.timings.set({});
    this.ticker = setInterval(() => this.now.set(Date.now()), 1000);
    this.closeStream = this.api.stream(
      id,
      (evt) => void this.onEvent(id, evt),
      () => this.log('stream closed by server'),
    );
  }

  private stopStream(): void {
    this.closeStream?.();
    this.closeStream = null;
    if (this.ticker) clearInterval(this.ticker);
    this.ticker = null;
  }

  private log(line: string): void {
    const stamp = new Date().toLocaleTimeString();
    this.events.update((list) => [...list, `${stamp}  ${line}`]);
  }

  private patch(partial: Partial<Analysis>): void {
    const a = this.current();
    if (!a) return;
    const next = { ...a, ...partial };
    next.progress = {
      completed: next.sections_completed.length,
      failed: Object.keys(next.sections_failed).length,
      total: next.requested_sections.length,
    };
    this.current.set(next);
  }

  private markStart(key: string, worker: number | null): void {
    this.timings.update((all) =>
      key in all ? all : { ...all, [key]: { worker, startedAt: Date.now(), endedAt: null } },
    );
  }

  private markEnd(key: string, failed = false): void {
    this.timings.update((all) => {
      const t = all[key];
      if (!t || t.endedAt) return all;
      return { ...all, [key]: { ...t, endedAt: Date.now(), failed } };
    });
  }

  private dropDraft(key: string): void {
    this.drafts.update((all) => {
      if (!(key in all)) return all;
      const next = { ...all };
      delete next[key];
      return next;
    });
  }

  private async refresh(id: string): Promise<void> {
    const row = await this.api.get(id);
    if (this.current()?.id === id) this.current.set(row);
  }

  private async onEvent(id: string, evt: StreamEvent): Promise<void> {
    if (this.current()?.id !== id) return;
    const a = this.current()!;
    if (evt.type === 'section_delta' || evt.type === 'profile_delta') {
      const key = evt.type === 'profile_delta' ? 'profile' : evt.section;
      if (!key) return;
      if (!this.timings()[key]) {
        const idx = SECTIONS.findIndex((s) => s.key === key);
        this.markStart(key, idx >= 0 ? idx + 1 : null);
      }
      const d = evt.data ?? {};
      this.drafts.update((all) => ({
        ...all,
        [key]: (d['reset'] ? '' : (all[key] ?? '')) + (d['delta'] ?? ''),
      }));
      return;
    }
    const worker = evt.data?.['worker'];
    this.log(
      (evt.section ? `${evt.type} ${evt.section}` : evt.type) + (worker ? ` (worker ${worker})` : ''),
    );
    switch (evt.type) {
      case 'profile_started':
        this.markStart('profile', null);
        return;
      case 'section_started':
        if (evt.section) this.markStart(evt.section, typeof worker === 'number' ? worker : null);
        return;
      case 'snapshot': {
        const d = evt.data ?? {};
        this.patch({
          status: d['status'] ?? a.status,
          sections_completed: d['sections_completed'] ?? a.sections_completed,
          sections_failed: d['sections_failed'] ?? a.sections_failed,
        });
        return;
      }
      case 'started':
        this.patch({ status: 'running', started_at: a.started_at ?? new Date().toISOString() });
        return;
      case 'profile_ready':
        this.markEnd('profile');
        this.dropDraft('profile');
        await this.refresh(id);
        return;
      case 'section_completed':
        if (evt.section) {
          this.markEnd(evt.section);
          this.dropDraft(evt.section);
          this.patch({
            result: { ...a.result, [evt.section]: evt.data?.['payload'] ?? {} },
            sections_completed: [...new Set([...a.sections_completed, evt.section])],
          });
        }
        return;
      case 'section_failed':
        if (evt.section) {
          this.markEnd(evt.section, true);
          this.dropDraft(evt.section);
          this.patch({
            sections_failed: { ...a.sections_failed, [evt.section]: evt.data?.['code'] ?? 'error' },
          });
        }
        return;
      case 'completed':
      case 'partial':
      case 'failed':
        this.stopStream();
        this.drafts.set({});
        await this.refresh(id);
        await this.loadHistory();
        return;
    }
  }
}
