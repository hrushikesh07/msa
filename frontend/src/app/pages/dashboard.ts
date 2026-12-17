import { Component, OnInit, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { Api } from '../core/api.service';
import { Workflow } from '../core/workflow';
import { Icon, Outcome } from '../core/ui';

@Component({
  selector: 'app-dashboard',
  imports: [RouterLink, Icon, Outcome],
  template: `
    <section class="hero">
      <div class="copy">
        <h1>Check a partner file against your reference</h1>
        <p>Upload two files, confirm how their columns line up, describe your rules in plain language, and get a clear list of what doesn’t match and why.</p>
        <a class="btn primary" routerLink="/upload" (click)="wf.reset()"><app-icon name="upload" [size]="16" />Start a validation</a>
      </div>
      <div class="figures">
        <div><span>Files processed</span><b class="tnum">{{ d()?.filesProcessed ?? '–' }}</b></div>
        <div><span>Average pass rate</span><b class="tnum">{{ d()?.passRate != null ? d().passRate + '%' : '–' }}</b></div>
        <div><span>Exceptions found</span><b class="tnum">{{ d()?.openExceptions ?? '–' }}</b></div>
        <div><span>Anomaly alerts</span><b class="tnum">{{ d()?.anomalyAlerts ?? '–' }}</b></div>
      </div>
    </section>

    @if (offline()) {
      <div class="callout bad"><app-icon name="alert" />Can’t reach the server. Start the backend on port 8000, then refresh.</div>
    }
    <section class="panel">
      <div class="panel-head"><h2>Recent validations</h2>
        <span class="muted small">{{ d()?.savedRules ?? 0 }} saved rules · {{ d()?.savedTemplates ?? 0 }} mapping templates</span></div>
      @if (!d()) { <div class="skeleton" style="width:60%"></div> }
      @else if (!d().recentRuns.length) {
        <div class="empty"><h3>No validations yet</h3>Your first run will appear here with a breakdown of what matched.</div>
      } @else {
        <div class="scroll-x"><table class="t">
          <tr><th>Files</th><th>Rule</th><th>Outcome</th><th>Pass rate</th><th>Status</th><th></th></tr>
          @for (r of d().recentRuns; track r.id) {
            <tr>
              <td><b>{{ r.inputFile.name }}</b><div class="muted small">vs {{ r.referenceFile.name }}</div></td>
              <td>{{ r.ruleName }} <span class="muted">v{{ r.ruleVersion }}</span></td>
              <td><div class="mini"><app-outcome [summary]="r.summary" /></div></td>
              <td class="tnum">{{ r.summary ? r.summary.passRate + '%' : '–' }}</td>
              <td><span class="pill" [class.ok]="r.status === 'completed'" [class.bad]="r.status === 'failed'">{{ r.status }}</span></td>
              <td><a class="btn quiet sm" [href]="api.base + '/validation-runs/' + r.id + '/report?format=xlsx'">Report</a></td>
            </tr>
          }
        </table></div>
      }
    </section>
  `,
})
export class Dashboard implements OnInit {
  api = inject(Api); wf = inject(Workflow);
  d = signal<any>(null); offline = signal(false);
  async ngOnInit() {
    try { this.d.set(await this.api.dashboard()); } catch { this.offline.set(true); }
  }
}
