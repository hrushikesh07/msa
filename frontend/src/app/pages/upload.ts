import { Component, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { Router } from '@angular/router';
import { Api } from '../core/api.service';
import { Workflow } from '../core/workflow';
import { Toast } from '../core/toast';
import { Icon } from '../core/ui';
import { FileRecord } from '../core/models';

@Component({
  selector: 'app-upload',
  imports: [Icon, DecimalPipe],
  template: `
    <header class="page-head"><h1>Upload your two files</h1>
      <p class="lede">The reference file is your source of truth. The input file is the one you want to check. CSV, XLSX and XLS are supported; your originals are never changed.</p></header>

    <div class="cols-2">
      @for (s of slots; track s.key) {
        <div class="drop" [class.over]="over() === s.key" [class.filled]="!!file(s.key)"
             (dragover)="$event.preventDefault(); over.set(s.key)" (dragleave)="over.set(null)" (drop)="drop(s.key, $event)">
          @if (busy() === s.key) {
            <div style="width:100%"><h3>Reading {{ s.label.toLowerCase() }}…</h3><p class="muted small" style="margin:6px 0 14px">Checking columns and sample values</p><div class="indeterminate"></div></div>
          } @else if (file(s.key); as f) {
            <div class="row" style="justify-content:space-between"><h2>{{ s.label }}</h2>
              <label class="btn quiet sm" [attr.for]="'f-' + s.key">Replace</label></div>
            <div class="row"><app-icon name="file" /><b>{{ f.name }}</b></div>
            <div class="facts">
              <div><b class="tnum">{{ f.rowCount | number }}</b><span>rows</span></div>
              <div><b class="tnum">{{ f.profile.columns.length }}</b><span>columns</span></div>
              <div><b class="tnum">{{ kb(f.size) }}</b><span>size</span></div>
            </div>
            @if (f.sheet) { <p class="muted small">Using sheet “{{ f.sheet }}”</p> }
            @for (w of f.warnings; track w) { <div class="callout"><app-icon name="alert" [size]="16" />{{ w }}</div> }
            <p class="muted small" style="margin-top:auto">Fingerprint {{ f.checksum.slice(0, 12) }}</p>
          } @else {
            <div class="icon"><app-icon name="upload" [size]="22" /></div>
            <h2>{{ s.label }}</h2>
            <p class="muted">{{ s.hint }}</p>
            <label class="btn secondary" [attr.for]="'f-' + s.key">Choose a file</label>
            <span class="muted small">or drop it here</span>
          }
          <input class="visually-hidden" type="file" [id]="'f-' + s.key" accept=".csv,.xlsx,.xls" (change)="pick(s.key, $any($event.target).files?.[0])">
        </div>
      }
    </div>
    @if (error()) { <div class="callout bad" style="margin-top:16px"><app-icon name="alert" />{{ error() }}</div> }

    <div class="actionbar">
      <span class="muted grow">{{ ready() ? 'Both files are ready.' : 'Add both files to continue.' }}</span>
      <button class="btn primary" [disabled]="!ready()" (click)="router.navigateByUrl('/schema')">Match columns<app-icon name="arrow-right" [size]="16" /></button>
    </div>
  `,
})
export class Upload {
  wf = inject(Workflow); router = inject(Router); private api = inject(Api); private toast = inject(Toast);
  slots = [
    { key: 'ref', label: 'Reference file', hint: 'Your trusted data, for example the internal shipment list.' },
    { key: 'in', label: 'Input file', hint: 'The file to check, for example what a partner sent you.' },
  ];
  busy = signal<string | null>(null); over = signal<string | null>(null); error = signal('');
  file = (k: string) => (k === 'ref' ? this.wf.reference() : this.wf.input());
  ready = () => !!this.wf.reference() && !!this.wf.input();
  kb = (n: number) => (n > 1048576 ? (n / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB');
  drop(k: string, e: DragEvent) { e.preventDefault(); this.over.set(null); this.pick(k, e.dataTransfer?.files?.[0]); }
  async pick(key: string, file?: File) {
    if (!file) return;
    this.busy.set(key); this.error.set('');
    try {
      const rec: FileRecord = await this.api.upload(file);
      (key === 'ref' ? this.wf.reference : this.wf.input).set(rec);
      this.wf.mappings.set([]); this.wf.rule.set(null); this.wf.runDone.set(false);
      this.toast.show(`${rec.name} uploaded`);
    } catch (e: any) {
      this.error.set(e?.error?.detail ?? 'Upload failed. Check that the file is a valid CSV or Excel file.');
    } finally { this.busy.set(null); }
  }
}
