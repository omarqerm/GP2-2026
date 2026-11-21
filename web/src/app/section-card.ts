import { DecimalPipe, JsonPipe, PercentPipe, TitleCasePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { Json } from './models';

const DIMENSIONS: [string, string, string][] = [
  ['analytical_vs_intuitive', 'Analytical', 'Intuitive'],
  ['structured_vs_exploratory', 'Structured', 'Exploratory'],
  ['detail_vs_big_picture', 'Detail', 'Big picture'],
  ['independent_vs_collaborative', 'Independent', 'Collaborative'],
  ['execution_vs_strategy', 'Execution', 'Strategy'],
];

/** Renders one of the eight analysis sections from its JSON payload. */
@Component({
  selector: 'app-section-card',
  imports: [DecimalPipe, JsonPipe, PercentPipe, TitleCasePipe],
  templateUrl: './section-card.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SectionCard {
  readonly name = input.required<string>();
  readonly label = input.required<string>();
  readonly payload = input.required<Json>();
  /** True while the payload is a partial document still being streamed by the agent. */
  readonly streaming = input(false);
  readonly worker = input<number | null>(null);
  readonly chars = input(0);
  protected readonly dimensions = DIMENSIONS;

  /** Maps a -100..100 score to a 0..100 marker position. */
  protected pos(score: number): number {
    return Math.round((score + 100) / 2);
  }
}
