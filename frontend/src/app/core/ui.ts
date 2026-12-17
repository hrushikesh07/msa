import { Component, computed, input, output } from '@angular/core';

const ICONS: Record<string, string> = {
  check: 'M20 6 9 17l-5-5', x: 'M18 6 6 18M6 6l12 12', 'arrow-right': 'M5 12h14M12 5l7 7-7 7',
  download: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12',
  file: 'M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5L14.5 2zM14 2v6h6',
  alert: 'M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01',
  sparkles: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3zM19 17l.7 1.8L21.5 19.5l-1.8.7L19 22l-.7-1.8-1.8-.7 1.8-.7z',
  play: 'M6 4l14 8-14 8V4z', edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z',
  home: 'M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM9 22V12h6v10', lock: 'M5 11h14v10H5zM8 11V7a4 4 0 0 1 8 0v4',
  chevron: 'm6 9 6 6 6-6',
  key: 'M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4',
  info: 'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-4M12 8h.01',
};

@Component({
  selector: 'app-icon',
  template: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"
    stroke-linejoin="round" [attr.width]="size()" [attr.height]="size()" aria-hidden="true"><path [attr.d]="d()" /></svg>`,
  styles: ':host { display: inline-flex; line-height: 0; }',
})
export class Icon {
  name = input.required<string>();
  size = input(18);
  d = computed(() => ICONS[this.name()] ?? '');
}

/** Highlights only the part of the value that differs from the other side. */
@Component({
  selector: 'app-diff',
  template: `<span class="diff">@if (value() === null) {<span class="none">empty</span>} @else {{{ parts().pre }}<mark [class]="side()">{{ parts().mid }}</mark>{{ parts().post }}}</span>`,
})
export class DiffText {
  a = input<string | null>(null);   // reference value
  b = input<string | null>(null);   // input value
  side = input<'ref' | 'inp'>('ref');
  value = computed(() => (this.side() === 'ref' ? this.a() : this.b()));
  parts = computed(() => {
    const mine = this.value() ?? '', other = (this.side() === 'ref' ? this.b() : this.a()) ?? '';
    if (this.value() === null || this.a() === null || this.b() === null) return { pre: mine, mid: '', post: '' };
    let p = 0;
    while (p < mine.length && p < other.length && mine[p] === other[p]) p++;
    let s = 0;
    while (s < mine.length - p && s < other.length - p && mine[mine.length - 1 - s] === other[other.length - 1 - s]) s++;
    return { pre: mine.slice(0, p), mid: mine.slice(p, mine.length - s), post: mine.slice(mine.length - s) };
  });
}

export const TYPE_LABEL: Record<string, string> = {
  passed: 'Matched', MISMATCH: 'Value mismatch', MISSING_IN_INPUT: 'Missing from input',
  UNEXPECTED_IN_INPUT: 'Not in reference', DUPLICATE_INPUT: 'Duplicate in input',
  DUPLICATE_REFERENCE: 'Duplicate in reference', INVALID_KEY: 'Blank key',
};
const SUMMARY_KEY: Record<string, string> = {
  passed: 'passed', MISMATCH: 'mismatched', MISSING_IN_INPUT: 'missingInInput', UNEXPECTED_IN_INPUT: 'unexpectedInInput',
  DUPLICATE_INPUT: 'duplicateInput', DUPLICATE_REFERENCE: 'duplicateReference', INVALID_KEY: 'invalidKey',
};
export const OPERATOR_LABEL: Record<string, string> = {
  EQUALS: 'Exact match', NORMALIZED_EQUALS: 'Match ignoring case/punctuation', NUMERIC_EQUALS: 'Same number',
  ABS_DIFFERENCE_LTE: 'Within absolute tolerance', PERCENT_DIFFERENCE_LTE: 'Within percentage tolerance',
  DATE_EQUALS: 'Same date', DATE_DIFF_DAYS_LTE: 'Within days tolerance', REQUIRED: 'Required',
};

/** Stacked outcome bar; segments can be clicked to filter exceptions. */
@Component({
  selector: 'app-outcome',
  imports: [],
  template: `
    <div class="outcome" [class.big]="big()" role="img" [attr.aria-label]="label()">
      @for (s of segs(); track s.key) {
        @if (selectable() && s.key !== 'passed') {
          <button type="button" [class]="'c-' + s.key" [class.dim]="active() && active() !== s.key"
            [style.flex-grow]="s.n" [title]="s.label + ': ' + s.n" (click)="pick.emit(s.key)"></button>
        } @else { <span [class]="'c-' + s.key" [class.dim]="active() && active() !== s.key" [style.flex-grow]="s.n" [title]="s.label + ': ' + s.n"></span> }
      }
    </div>
    @if (legend()) {
      <div class="legend">
        @for (s of segs(); track s.key) {
          <button type="button" [class.on]="active() === s.key" [disabled]="!selectable() || s.key === 'passed'" (click)="pick.emit(s.key)">
            <i [class]="'c-' + s.key"></i>{{ s.label }} <b class="tnum">{{ s.n }}</b>
          </button>
        }
      </div>
    }
  `,
})
export class Outcome {
  summary = input<Record<string, number> | null>(null);
  big = input(false); legend = input(false); selectable = input(false); active = input('');
  pick = output<string>();
  segs = computed(() => {
    const s = this.summary();
    if (!s) return [];
    return Object.keys(SUMMARY_KEY).map(k => ({ key: k, label: TYPE_LABEL[k], n: s[SUMMARY_KEY[k]] ?? 0 })).filter(x => x.n > 0);
  });
  label = computed(() => this.segs().map(s => `${s.label} ${s.n}`).join(', '));
}
