import { Component, computed, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { Workflow } from './core/workflow';
import { Toast } from './core/toast';
import { Icon } from './core/ui';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, Icon],
  template: `
    <div class="shell">
      <aside class="rail">
        <a class="brand" routerLink="/">
          <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
            <rect x="2" y="6" width="16" height="20" rx="4" fill="#5fd6cb"/>
            <rect x="14" y="6" width="16" height="20" rx="4" fill="none" stroke="#fff" stroke-width="2.2"/>
          </svg>
          Validation Copilot
        </a>
        <nav aria-label="Validation steps">
          <a class="step home" routerLink="/" routerLinkActive="active" [routerLinkActiveOptions]="{ exact: true }">
            <span class="dot"><app-icon name="home" [size]="13" /></span><span>Dashboard</span>
          </a>
          <a class="step" routerLink="/transform" routerLinkActive="active">
            <span class="dot"><app-icon name="sparkles" [size]="13" /></span><span>AI File Transformation<small>Prompt-based changes</small></span>
          </a>
          @for (s of steps(); track s.path; let i = $index) {
            @if (s.enabled) {
              <a class="step" [class.done]="s.done" [routerLink]="s.path" routerLinkActive="active">
                <span class="dot">@if (s.done) { <app-icon name="check" [size]="13" /> } @else { {{ i + 1 }} }</span>
                <span>{{ s.label }}<small>{{ s.hint }}</small></span>
              </a>
            } @else {
              <span class="step locked" aria-disabled="true">
                <span class="dot"><app-icon name="lock" [size]="11" /></span><span>{{ s.label }}<small>{{ s.hint }}</small></span>
              </span>
            }
          }
        </nav>
        @if (wf.reference() || wf.input()) {
          <div class="session">
            @if (wf.reference(); as f) { <div><span>Reference</span><b>{{ f.name }}</b></div> }
            @if (wf.input(); as f) { <div><span>Input</span><b>{{ f.name }}</b></div> }
            @if (wf.rule(); as r) { <div><span>Approved rule</span><b>{{ r.ruleName }} v{{ r.version }}</b></div> }
          </div>
        }
      </aside>
      <main class="main"><router-outlet /></main>
    </div>
    <div class="toasts" aria-live="polite">
      @for (t of toast.items(); track t.id) { <div class="toast" [class.bad]="t.kind === 'bad'"><app-icon [name]="t.kind === 'ok' ? 'check' : 'alert'" [size]="16" />{{ t.text }}</div> }
    </div>
  `,
})
export class App {
  wf = inject(Workflow); toast = inject(Toast);
  steps = computed(() => {
    const w = this.wf;
    const upload = !!w.reference() && !!w.input();
    const schema = upload && w.mappings().some(m => m.accepted) && w.keyFields().length > 0;
    const rules = !!w.rule();
    return [
      { path: '/upload', label: 'Upload files', hint: 'Reference and input', done: upload, enabled: true },
      { path: '/schema', label: 'Match columns', hint: 'Review suggested mappings', done: schema, enabled: upload },
      { path: '/rules', label: 'Write rules', hint: 'Describe, review, approve', done: rules, enabled: schema },
      { path: '/run', label: 'Validate', hint: 'Run and investigate', done: w.runDone(), enabled: rules },
      { path: '/review', label: 'Review & export', hint: 'Corrections and reports', done: false, enabled: !!w.runId() && w.runDone() },
    ];
  });
}
