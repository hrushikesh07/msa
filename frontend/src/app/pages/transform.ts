import { Component, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { Api } from '../core/api.service';
import { Toast } from '../core/toast';
import { Icon } from '../core/ui';
import { FileRecord } from '../core/models';

@Component({
  selector: 'app-transform',
  imports: [Icon, DecimalPipe],
  template: `
    <header class="page-head">
      <div class="eyebrow">AI WORKSPACE · FILE TRANSFORMATION</div>
      <h1>Transform files with natural language</h1>
      <p class="lede">Upload one file, describe multiple changes in one prompt, review the AI-generated plan, then generate a separate output file. Your original is never modified.</p>
    </header>

    <section class="panel" style="padding:22px;margin-bottom:18px">
      <div class="section-head"><div><h2>1. Upload source file</h2><p class="muted">CSV, XLSX or XLS · Maximum size follows your server configuration</p></div>
        @if (source(); as f) { <span class="status good">File analyzed</span> }
      </div>
      <div class="transform-upload" [class.has-file]="!!source()">
        @if (source(); as f) {
          <app-icon name="file" [size]="25" />
          <div class="grow"><b>{{ f.name }}</b><div class="muted small">{{ f.rowCount | number }} rows · {{ f.profile.columns.length }} columns</div></div>
          <button class="btn quiet sm" (click)="clearSource()">Replace file</button>
        } @else {
          <app-icon name="upload" [size]="24" />
          <div><b>Choose a source file</b><div class="muted small">Select a single file to transform</div></div>
          <label class="btn secondary" for="transform-file">Browse files</label>
        }
        <input id="transform-file" class="visually-hidden" type="file" accept=".csv,.xlsx,.xls" (change)="pick($any($event.target).files?.[0])">
      </div>
    </section>

    <section class="panel" style="padding:22px;margin-bottom:18px">
      <div class="section-head"><div><h2>2. Describe multiple modifications</h2><p class="muted">Use one prompt for several transformations. Be specific about columns and expected results.</p></div><span class="ai-tag"><app-icon name="sparkles" [size]="13"/> AI assisted</span></div>
      <textarea class="transform-prompt" rows="5" [value]="prompt()" (input)="prompt.set($any($event.target).value)" placeholder="Example: Remove duplicate Shipment ID records. Convert ShipmentDate to DD-MM-YYYY. Make Country uppercase. Add a new column named ShipmentStatus with default value Pending. Replace status NEW with CREATED."></textarea>
      <div class="prompt-examples"><span>Try:</span>
        <button class="chip" (click)="useExample('Remove duplicate records based on Shipment ID and trim whitespace from all values in the Partner Name column.')">Remove duplicates + trim</button>
        <button class="chip" (click)="useExample('Convert InvoiceDate to YYYY-MM-DD format, make Country uppercase, and add a ProcessStatus column with default value Pending.')">Format + add column</button>
        <button class="chip" (click)="useExample('Replace status NEW with CREATED and status ERR with REVIEW in the Status column.')">Replace values</button>
      </div>
      <div class="actionbar" style="padding:14px 0 0;border:0"><span class="muted small">AI creates a proposed plan; no data is changed yet.</span>
        <button class="btn primary" [disabled]="!source() || prompt().trim().length < 3 || busy()" (click)="generatePlan()"><app-icon name="sparkles" [size]="16"/> {{ busy() ? 'Generating plan…' : 'Generate AI plan' }}</button>
      </div>
      @if (error()) { <div class="callout bad"><app-icon name="alert"/>{{ error() }}</div> }
    </section>

    @if (plan(); as p) {
      <section class="panel" style="padding:22px;margin-bottom:18px">
        <div class="section-head"><div><h2>3. Review transformation plan</h2><p class="muted">Review every proposed operation before execution.</p></div><span class="status warn">Approval required</span></div>
        <div class="plan-summary"><app-icon name="sparkles"/>{{ p.plan.summary }}</div>
        @for (op of p.plan.operations; track $index) {
          <div class="operation-row"><span class="operation-index">{{ $index + 1 }}</span><div class="grow"><b>{{ op.action.replace('_', ' ') }}</b><div class="muted small">{{ op.reason || operationDescription(op) }}</div></div><code>{{ op.column || (op.subset?.join(', ') || 'All columns') }}</code></div>
        }
        @for (warning of p.plan.warnings; track warning) { <div class="callout"><app-icon name="alert"/>{{ warning }}</div> }
        <div class="actionbar"><span class="muted small">The source file will remain unchanged. A new XLSX output will be generated.</span>
          <button class="btn primary" [disabled]="busy()" (click)="execute()"><app-icon name="check" [size]="16"/> Approve & generate file</button>
        </div>
      </section>
    }

    @if (output(); as o) {
      <section class="panel" style="padding:22px;margin-bottom:18px">
        <div class="section-head"><div><h2>4. Generated file</h2><p class="muted">{{ o.summary }}</p></div><span class="status good">Completed</span></div>
        <div class="generated-file"><app-icon name="file" [size]="28"/><div class="grow"><b>{{ o.name }}</b><div class="muted small">{{ o.rowCount | number }} rows · {{ o.columnCount }} columns</div></div><button class="btn primary" (click)="download()"><app-icon name="download" [size]="16"/> Download XLSX</button></div>
        <div class="metrics-row"><div><b>{{ o.rowCount | number }}</b><span>Output rows</span></div><div><b>{{ o.columnCount }}</b><span>Output columns</span></div><div><b>{{ o.changes.length }}</b><span>Operations applied</span></div></div>
        <h3 style="margin-top:22px">Transformation results</h3>
        @for (c of o.changes; track $index) { <div class="operation-row"><app-icon name="check" color="var(--ok)"/><div class="grow"><b>{{ c.action.replace('_', ' ') }}</b><div class="muted small">{{ c.column || 'Rows' }} · {{ c.affected | number }} affected</div></div><span class="muted small">{{ c.rowsBefore | number }} → {{ c.rowsAfter | number }} rows</span></div> }
      </section>
      @if (preview(); as pv) {
        <section class="panel" style="padding:22px">
          <div class="section-head"><div><h2>5. Preview generated records</h2><p class="muted">Showing {{ pv.items.length }} of {{ pv.total | number }} records</p></div><div class="pager"><button class="btn quiet sm" [disabled]="page() <= 1" (click)="loadPreview(page()-1)">Previous</button><span class="muted small">Page {{ page() }}</span><button class="btn quiet sm" [disabled]="page()*25 >= pv.total" (click)="loadPreview(page()+1)">Next</button></div></div>
          <div class="scroll-x"><table class="t transform-table"><thead><tr>@for (col of pv.columns; track col) { <th>{{ col }}</th> }</tr></thead><tbody>
            @for (row of pv.items; track $index) { <tr>@for (col of pv.columns; track col) { <td>{{ row[col] }}</td> }</tr> }
          </tbody></table></div>
        </section>
      }
    }
  `,
})
export class Transform {
  private api = inject(Api); private toast = inject(Toast);
  source = signal<FileRecord | null>(null); prompt = signal(''); plan = signal<any>(null); output = signal<any>(null); preview = signal<any>(null);
  busy = signal(false); error = signal(''); page = signal(1);
  async pick(file?: File) {
    if (!file) return;
    this.busy.set(true); this.error.set(''); this.plan.set(null); this.output.set(null); this.preview.set(null);
    try { this.source.set(await this.api.upload(file)); this.toast.show('Source file uploaded and profiled'); }
    catch (e: any) { this.error.set(e?.error?.detail || 'Could not upload this file.'); }
    finally { this.busy.set(false); }
  }
  clearSource() { this.source.set(null); this.plan.set(null); this.output.set(null); this.preview.set(null); }
  useExample(value: string) { this.prompt.set(value); }
  async generatePlan() {
    const f = this.source(); if (!f) return;
    this.busy.set(true); this.error.set(''); this.output.set(null); this.preview.set(null);
    try { this.plan.set(await this.api.createTransformPlan(f.id, this.prompt())); this.toast.show('AI transformation plan generated'); }
    catch (e: any) { this.error.set(e?.error?.detail || 'Could not generate a transformation plan. Check the LLM configuration.'); }
    finally { this.busy.set(false); }
  }
  async execute() {
    const f = this.source(), p = this.plan(); if (!f || !p) return;
    this.busy.set(true); this.error.set('');
    try { const result = await this.api.executeTransform(f.id, p.plan); this.output.set(result); this.page.set(1); await this.loadPreview(1); this.toast.show('New transformed file generated'); }
    catch (e: any) { this.error.set(e?.error?.detail || 'Transformation failed. The original file was not changed.'); }
    finally { this.busy.set(false); }
  }
  async loadPreview(page: number) {
    const o = this.output(); if (!o) return;
    try { this.preview.set(await this.api.transformPreview(o.id, page, 25)); this.page.set(page); }
    catch (e: any) { this.error.set(e?.error?.detail || 'Could not load output preview.'); }
  }
  async download() {
    const o = this.output(); if (!o) return;
    try { const blob = await this.api.downloadTransform(o.id); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = o.name; a.click(); URL.revokeObjectURL(url); }
    catch { this.error.set('Download failed. Please retry.'); }
  }
  operationDescription(op: any) {
    if (op.action === 'add_column') return `Add ${op.column} with default value ${op.value ?? ''}`;
    if (op.action === 'rename_column') return `Rename ${op.column} to ${op.newName}`;
    if (op.action === 'replace_value') return `Replace ${op.oldValue} with ${op.newValue}`;
    if (op.action === 'remove_duplicates') return 'Remove duplicate rows';
    if (op.action === 'date_format') return `Format as ${op.dateFormat}`;
    return op.reason || 'Apply requested operation';
  }
}
