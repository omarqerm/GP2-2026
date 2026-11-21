import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { Accepted, Analysis, AnalysisList, AnalysisOptions, Meta, StreamEvent } from './models';

/** Every named SSE event the API emits; EventSource only delivers names that have a listener. */
const EVENT_TYPES = [
  'snapshot',
  'started',
  'profile_started',
  'profile_delta',
  'profile_ready',
  'section_started',
  'section_delta',
  'section_completed',
  'section_failed',
  'completed',
  'partial',
  'failed',
];

/** Talks to the CV Intelligence API through the dev-server proxy (/api -> API, key injected). */
@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);
  private readonly base = '/api/v1';

  meta(): Promise<Meta> {
    return firstValueFrom(this.http.get<Meta>(`${this.base}/meta`));
  }

  async ready(): Promise<boolean> {
    try {
      await firstValueFrom(this.http.get('/api/readyz'));
      return true;
    } catch {
      return false;
    }
  }

  list(limit = 15): Promise<AnalysisList> {
    return firstValueFrom(
      this.http.get<AnalysisList>(`${this.base}/analyses`, { params: { limit } }),
    );
  }

  get(id: string): Promise<Analysis> {
    return firstValueFrom(this.http.get<Analysis>(`${this.base}/analyses/${id}`));
  }

  delete(id: string): Promise<void> {
    return firstValueFrom(this.http.delete<void>(`${this.base}/analyses/${id}`));
  }

  analyzeFile(file: File, options: AnalysisOptions): Promise<Accepted> {
    const form = new FormData();
    form.append('file', file, file.name);
    form.append('sections', options.sections.join(','));
    form.append('output_language', options.output_language);
    return firstValueFrom(this.http.post<Accepted>(`${this.base}/analyses`, form));
  }

  analyzeText(text: string, options: AnalysisOptions): Promise<Accepted> {
    return firstValueFrom(
      this.http.post<Accepted>(`${this.base}/analyses/text`, { text, ...options }),
    );
  }

  /** Subscribes to the SSE progress stream; returns a function that closes it. */
  stream(id: string, onEvent: (e: StreamEvent) => void, onClosed: () => void): () => void {
    const source = new EventSource(`${this.base}/analyses/${id}/stream`);
    for (const type of EVENT_TYPES) {
      source.addEventListener(type, (m) => onEvent(JSON.parse((m as MessageEvent).data)));
    }
    source.onerror = () => {
      if (source.readyState === EventSource.CLOSED) onClosed();
    };
    return () => source.close();
  }
}

export function describeError(err: unknown): string {
  if (err instanceof HttpErrorResponse) {
    const message = err.error?.error?.message;
    if (message) return `${message} (${err.status})`;
    if (err.status === 0) return 'API unreachable. Is the server running on port 8000?';
    return `${err.statusText || 'Request failed'} (${err.status})`;
  }
  return err instanceof Error ? err.message : String(err);
}
