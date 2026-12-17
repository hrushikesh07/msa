import { Component, OnInit, inject, signal } from '@angular/core';
import { Api } from '../core/api.service';
import { Workflow } from '../core/workflow';
import { Toast } from '../core/toast';
import { Icon } from '../core/ui';
import { Correction } from '../core/models';

@Component({
  selector: 'app-review',
  imports: [Icon],
  template: `
    <header class="page-head"><h1>Review and export</h1>
      <p class="lede">These are suggestions, not changes. Accepted values go into a separate corrected copy. The file you uploaded is never touched.</p></header>

    @if (!wf.runId()) {
      <div class="empty panel"><h3>No validation run yet</h3>Run a validation to see suggested corrections.</div>
    } @else {
      <section class="panel">
        <div class="panel-head"><h2>Suggested corrections</h2>
          <span class="muted small tnum">{{ reviewed() }} of {{ items().length }} reviewed</span></div>
        @if (items().length) {
          <div class="progress" aria-hidden="true"><i class="c-passed" [style.width.%]="pct(accepted())"></i><i class="c-MISMATCH" [style.width.%]="pct(rejected())"></i></div>
        }
        @for (c of items(); track c.id) {
          <div class="corr">
            <div>
              <div class="row"><b>Row {{ c.rowNumber }}</b><span class="muted">{{ c.inputField }}</span>
                <span class="pill" [class.ok]="c.status === 'approved' || c.status === 'edited'" [class.bad]="c.status === 'rejected'" [class.warn]="c.status === 'pending' && c.confidence === 'low'">
                  {{ c.status === 'pending' ? (c.confidence + ' confidence') : c.status === 'approved' ? 'Accepted' : c.status === 'edited' ? 'Accepted with edit' : 'Rejected' }}</span></div>
              <div class="change"><span class="from">{{ c.originalValue ?? 'empty' }}</span><app-icon name="arrow-right" [size]="16" />
                @if (editing() === c.id) { <input type="text" [value]="c.finalValue ?? c.proposedValue" (input)="draft = $any($event.target).value" [attr.aria-label]="'New value for row ' + c.rowNumber"> }
                @else { <span class="to">{{ c.finalValue ?? c.proposedValue }}</span> }</div>
              <p class="muted small">{{ c.rationale }}@if (c.reviewer) { <span> Reviewed by {{ c.reviewer }}.</span> }</p>
            </div>
            <div class="row">
              @if (editing() === c.id) {
                <button class="btn primary sm" (click)="decide(c, 'edit', draft)">Save value</button>
                <button class="btn quiet sm" (click)="editing.set(null)">Cancel</button>
              } @else {
                <button class="btn primary sm" (click)="decide(c, 'approve')" [disabled]="c.status === 'approved'"><app-icon name="check" [size]="14" />Accept</button>
                <button class="btn secondary sm" (click)="startEdit(c)"><app-icon name="edit" [size]="14" />Edit</button>
                <button class="btn danger sm" (click)="decide(c, 'reject')" [disabled]="c.status === 'rejected'">Reject</button>
              }
            </div>
          </div>
        } @empty { <div class="empty"><h3>No corrections suggested</h3>Every exception needs a manual decision, or the file matched.</div> }
      </section>

      <div class="actionbar">
        <span class="grow muted small">Export</span>
        <a class="btn secondary" [href]="api.base + '/validation-runs/' + wf.runId() + '/report?format=csv'"><app-icon name="download" [size]="16" />Exceptions CSV</a>
        @if (wf.rule(); as r) { <a class="btn secondary" [href]="api.base + '/rules/' + r.id + '/download'"><app-icon name="download" [size]="16" />Rules JSON</a> }
        <a class="btn secondary" [class.disabled]="!accepted()" [attr.aria-disabled]="!accepted()" [href]="accepted() ? api.base + '/validation-runs/' + wf.runId() + '/corrected-copy' : null"><app-icon name="download" [size]="16" />Corrected copy ({{ accepted() }})</a>
        <a class="btn primary" [href]="api.base + '/validation-runs/' + wf.runId() + '/report?format=xlsx'"><app-icon name="download" [size]="16" />Excel report</a>
      </div>
    }
  `,
  styles: '.disabled { opacity: .45; pointer-events: none; }',
})
export class Review implements OnInit {
  wf = inject(Workflow); api = inject(Api); private toast = inject(Toast);
  items = signal<Correction[]>([]); editing = signal<string | null>(null); draft = '';
  accepted = () => this.items().filter(c => c.status === 'approved' || c.status === 'edited').length;
  rejected = () => this.items().filter(c => c.status === 'rejected').length;
  reviewed = () => this.accepted() + this.rejected();
  pct = (n: number) => (this.items().length ? (n / this.items().length) * 100 : 0);

  async ngOnInit() { if (this.wf.runId()) this.items.set(await this.api.corrections(this.wf.runId()!)); }
  startEdit(c: Correction) { this.draft = c.finalValue ?? c.proposedValue; this.editing.set(c.id); }
  async decide(c: Correction, decision: string, value?: string) {
    if (decision === 'edit' && !value?.trim()) { this.toast.show('Enter a value first', 'bad'); return; }
    try {
      const upd = await this.api.review(c.id, decision, value);
      this.items.update(l => l.map(x => (x.id === c.id ? upd : x))); this.editing.set(null);
      this.toast.show(decision === 'reject' ? 'Correction rejected' : 'Correction accepted');
    } catch { this.toast.show('Could not save your decision', 'bad'); }
  }
}
