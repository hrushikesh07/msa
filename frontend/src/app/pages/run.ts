import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Api } from '../core/api.service';
import { Workflow } from '../core/workflow';
import { Toast } from '../core/toast';
import { DiffText, Icon, OPERATOR_LABEL, Outcome, TYPE_LABEL } from '../core/ui';
import { Anomaly, ExceptionItem, Run as RunModel, ValidationAIInsights } from '../core/models';

@Component({
  selector: 'app-run',
  imports: [Icon, Outcome, DiffText],
  template: `
    <header class="page-head"><h1>Validate and investigate</h1>
      <p class="lede">Run the approved rules, then open any exception to see exactly what differs and why it might have happened.</p></header>

    @if (!wf.rule()) {
      <div class="empty panel"><h3>No approved rules yet</h3>Approve a rule version first, then come back to run it.</div>
    } @else {
      <section class="panel">
        <div class="panel-head">
          <div><h2>{{ wf.rule()!.ruleName }} <span class="muted">v{{ wf.rule()!.version }}</span></h2>
            <span class="muted small">{{ wf.input()?.name }} checked against {{ wf.reference()?.name }}</span></div>
          <button class="btn primary" (click)="start()" [disabled]="busy()"><app-icon name="play" [size]="14" />{{ run() ? 'Run again' : 'Start validation' }}</button>
        </div>
        @if (busy()) { <div class="indeterminate"></div><p class="muted small" style="margin-top:8px">Validating records…</p> }
        @if (run()?.status === 'failed') { <div class="callout bad"><app-icon name="alert" />The run failed: {{ run()!.error }}</div> }
        @if (run()?.summary; as s) {
          <div class="summary">
            <div><div class="score tnum">{{ s['passRate'] }}<small>%</small></div><div class="muted small" style="margin-top:6px">of reference records matched and passed</div></div>
            <div><app-outcome [summary]="s" [big]="true" [legend]="true" [selectable]="true" [active]="type()" (pick)="setType($event)" /></div>
          </div>
        }
      </section>

      @if (anomalies().length) {
        <details class="panel" style="margin-top:20px">
          <summary class="panel-head" style="cursor:pointer;margin:0"><h2>{{ anomalies().length }} unusual pattern{{ anomalies().length > 1 ? 's' : '' }} to look at</h2>
            <span class="muted small">Signals to review, not failures</span></summary>
          <div style="margin-top:12px">
            @for (a of anomalies(); track a.id) { <div class="anom"><span class="pill warn">{{ a.field }}</span><span>{{ a.reason }}</span></div> }
          </div>
        </details>
      }

      @if (run()?.status === 'completed') {
        @if (aiInsights(); as ai) {
          <section class="panel" style="margin-top:20px">
            <div class="panel-head"><h2><app-icon name="sparkles" [size]="17" /> AI validation analysis</h2>
              <span class="pill" [class.ok]="ai.status === 'completed'" [class.warn]="ai.status !== 'completed'">{{ ai.status === 'completed' ? 'Ollama · Llama 3.1' : ai.status }}</span></div>
            <p>{{ ai.overview }}</p>
            @if (ai.topIssues.length) { <h3 style="margin-top:14px">Key patterns identified</h3><ul>@for (issue of ai.topIssues; track issue) { <li>{{ issue }}</li> }</ul> }
            @if (ai.recommendations.length) { <h3 style="margin-top:14px">Recommended investigation</h3><ul>@for (item of ai.recommendations; track item) { <li>{{ item }}</li> }</ul> }
            <p class="muted small" style="margin-top:10px">AI interprets the validation evidence. Pass/fail decisions and row-level comparisons remain deterministic and are not changed by the model.</p>
          </section>
        }
        <div class="exc-grid" style="margin-top:20px">
          <section class="panel" style="padding-bottom:6px">
            <div class="panel-head">
              <h2>Exceptions <span class="muted tnum">{{ total() }}</span></h2>
              <div class="row">
                @if (type()) { <button class="btn quiet sm" (click)="setType('')"><app-icon name="x" [size]="14" />{{ label(type()) }}</button> }
                <input type="text" placeholder="Search key or value" aria-label="Search exceptions" (input)="setSearch($any($event.target).value)" style="width:180px">
              </div>
            </div>
            @for (e of items(); track e.id) {
              <button class="exc" [class.sel]="sel()?.id === e.id" (click)="sel.set(e)">
                <span class="bar" [class]="'c-' + e.type"></span>
                <span><div class="k">{{ e.key }}</div><div class="m">{{ label(e.type) }}@if (e.failures.length) { · {{ e.failures.length }} {{ e.failures.length > 1 ? 'fields differ' : 'field differs' }} }</div></span>
                <span class="muted small tnum">row {{ e.inputRow ?? e.referenceRow }}</span>
              </button>
            } @empty { <div class="empty"><h3>Nothing to show</h3>No exceptions match this filter.</div> }
          </section>

          <section class="panel sticky">
            @if (sel(); as e) {
              <div class="row" style="justify-content:space-between"><div><h2>{{ e.key }}</h2><span class="muted small">{{ label(e.type) }}</span></div>
                <span class="pill" [class.warn]="e.severity === 'warning'" [class.bad]="e.severity === 'error'">{{ e.severity }}</span></div>
              @if (!e.failures.length) { <p style="margin-top:12px">{{ e.message }}</p> }
              @else {
                <div class="ledger">
                  <div class="lh"><div>Reference says</div><div>Input says</div></div>
                  @for (f of e.failures; track $index) {
                    <div class="lr" style="display:contents">
                      <div class="field"><b>{{ f.inputField }}</b><span>{{ opLabel(f.operator) }}</span></div>
                      <div class="lr"><div><app-diff [a]="f.referenceValue" [b]="f.inputValue" side="ref" /></div><div><app-diff [a]="f.referenceValue" [b]="f.inputValue" side="inp" /></div></div>
                      @if (f.detail) { <div class="why">{{ f.detail }}</div> }
                    </div>
                  }
                </div>
              }
              <div class="row" style="margin-top:14px">
                <button class="btn secondary sm" (click)="explain(e)" [disabled]="explaining()"><app-icon name="sparkles" [size]="14" />{{ e.explanation ? 'Ask Ollama again' : 'Explain with Ollama' }}</button>
              </div>
              @if (explaining()) { <div class="indeterminate" style="margin-top:12px"></div> }
              @if (e.explanation; as x) {
                <div class="explain">
                  <p>{{ x.explanation }}</p>
                  <div><h3>Possible causes</h3><span class="muted small">Hypotheses only. None of these are confirmed.</span>
                    <ul>@for (h of x.hypotheses; track h) { <li>{{ h }}</li> }</ul></div>
                  <div><h3>Suggested next step</h3><p class="muted">{{ x.suggestedAction }}</p></div>
                  <span class="muted small">{{ x?.source === 'llm' ? 'Explained by Ollama · Llama 3.1' : (x?.aiError || x?.source === 'deterministic_fallback' ? 'AI unavailable · deterministic explanation shown' : 'Deterministic explanation') }}</span>
                </div>
              }
            } @else { <div class="empty"><h3>Select an exception</h3>You’ll see the two values side by side, with the difference highlighted.</div> }
          </section>
        </div>
        <div class="actionbar"><span class="grow muted small">Done investigating?</span>
          <button class="btn primary" (click)="go()">Review corrections<app-icon name="arrow-right" [size]="16" /></button></div>
      }
    }
  `,
})
export class Run implements OnInit, OnDestroy {
  wf = inject(Workflow); private api = inject(Api); private toast = inject(Toast);
  run = signal<RunModel | null>(null); items = signal<ExceptionItem[]>([]); total = signal(0);
  anomalies = signal<Anomaly[]>([]); aiInsights = signal<ValidationAIInsights | null>(null); sel = signal<ExceptionItem | null>(null);
  type = signal(''); busy = signal(false); explaining = signal(false);
  private search = ''; private timer: any; private router = inject(Router);
  label = (t: string) => TYPE_LABEL[t] ?? t; opLabel = (o: string) => OPERATOR_LABEL[o] ?? o;

  async ngOnInit() {  // resume the previous run when navigating back
    const id = this.wf.runId();
    if (id && this.wf.runDone()) { this.run.set(await this.api.getRun(id)); await this.finish(id); }
  }
  async start() {
    this.busy.set(true); this.sel.set(null); this.items.set([]); this.type.set(''); this.wf.runDone.set(false);
    try {
      const r = await this.api.startRun(this.wf.reference()!.id, this.wf.input()!.id, this.wf.rule()!.id);
      this.wf.runId.set(r.id); this.run.set(r); this.poll(r.id);
    } catch { this.busy.set(false); this.toast.show('Could not start the run', 'bad'); }
  }
  private poll(id: string) {
    clearInterval(this.timer);
    this.timer = setInterval(async () => {
      const r = await this.api.getRun(id); this.run.set(r);
      if (r.status === 'completed' || r.status === 'failed') {
        clearInterval(this.timer); this.busy.set(false);
        if (r.status === 'completed') await this.finish(id);
      }
    }, 700);
  }
  private async finish(id: string) {
    this.wf.runDone.set(true);
    const [anomalies, insights] = await Promise.all([this.api.anomalies(id), this.api.validationAIInsights(id)]);
    this.anomalies.set(anomalies); this.aiInsights.set(insights); await this.load();
  }
  async load() {
    const out = await this.api.exceptions(this.run()!.id, { type: this.type(), search: this.search, pageSize: '100' });
    this.items.set(out.items); this.total.set(out.total);
    if (this.sel() && !out.items.some(i => i.id === this.sel()!.id)) this.sel.set(null);
  }
  setType(t: string) { this.type.set(this.type() === t ? '' : t); this.load(); }
  setSearch(s: string) { this.search = s; this.load(); }
  async explain(e: ExceptionItem) {
    this.explaining.set(true);
    try {
      const upd = { ...e, explanation: await this.api.explain(e.id) };
      this.sel.set(upd); this.items.update(l => l.map(i => (i.id === e.id ? upd : i)));
    } catch { this.toast.show('Could not generate an explanation', 'bad'); }
    finally { this.explaining.set(false); }
  }
  go() { this.router.navigateByUrl('/review'); }
  ngOnDestroy() { clearInterval(this.timer); }
}
