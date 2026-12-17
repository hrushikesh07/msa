import { Component, OnInit, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Api } from '../core/api.service';
import { Workflow } from '../core/workflow';
import { Toast } from '../core/toast';
import { Icon } from '../core/ui';
import { MappingRow } from '../core/models';

@Component({
  selector: 'app-schema',
  imports: [Icon],
  template: `
    <header class="page-head"><h1>Match the columns</h1>
      <p class="lede">We compared names, data types and sample values to suggest which input column corresponds to each reference column. Confirm what looks right, fix what doesn’t, and mark the column that identifies a record.</p></header>

    @if (!wf.reference() || !wf.input()) {
      <div class="empty panel"><h3>No files yet</h3>Upload a reference and an input file first.</div>
    } @else {
      <section class="panel">
        <div class="panel-head"><h2>Column mapping</h2>
          <span class="muted small">{{ acceptedCount() }} of {{ wf.mappings().length }} columns matched</span></div>
        @if (loading()) { <div class="stack"><div class="skeleton"></div><div class="skeleton" style="width:80%"></div><div class="skeleton" style="width:90%"></div></div> }
        @for (m of wf.mappings(); track m.referenceField; let i = $index) {
          <div class="map-row" [class.off]="!m.accepted">
            <input class="check" type="checkbox" [checked]="m.accepted" [disabled]="!m.inputField" (change)="patch(i, { accepted: !m.accepted })" [attr.aria-label]="'Use mapping for ' + m.referenceField">
            <div><div class="ref">{{ m.referenceField }}</div><div class="muted small">{{ typeOf(wf.reference()!, m.referenceField) }}</div></div>
            <app-icon name="arrow-right" [size]="16" />
            <select [value]="m.inputField ?? ''" (change)="setInput(i, $any($event.target).value)" [attr.aria-label]="'Input column for ' + m.referenceField">
              <option value="">No matching column</option>
              @for (c of wf.input()!.profile.columns; track c.name) { <option [value]="c.name" [selected]="c.name === m.inputField">{{ c.name }}</option> }
            </select>
            <div>
              @if (m.inputField) {
                <span class="meter" [class.low]="m.confidence < .6"><i [style.width.%]="m.confidence * 100"></i></span>
                <span class="small tnum"> {{ (m.confidence * 100).toFixed(0) }}%</span>
                @if (m.ambiguous) { <div class="pill warn" style="margin-top:4px">Please confirm</div> }
                @if (m.source === 'llm') { <div class="pill brand" style="margin-top:4px">AI suggested</div> }
              }
            </div>
            <button type="button" class="keybtn" [class.on]="wf.keyFields().includes(m.referenceField)" [disabled]="!m.accepted"
              (click)="toggleKey(m.referenceField)" title="Use this column to pair records between the files"><app-icon name="key" [size]="14" />Key</button>
            @if (m.evidence.length) { <div class="ev">{{ m.evidence.join(', ') }}</div> }
          </div>
        }
      </section>

      <section class="cols-2" style="margin-top:20px">
        @for (f of [wf.reference()!, wf.input()!]; track f.id; let first = $first) {
          <details class="panel profile">
            <summary><div><h2>{{ first ? 'Reference' : 'Input' }} columns</h2><span class="muted small">{{ f.name }}</span></div><app-icon name="chevron" /></summary>
            <div style="margin-top:12px">
              <div class="col-row muted small" style="border:0"><span>Column</span><span>Type</span><span>Empty</span><span>Examples</span></div>
              @for (c of f.profile.columns; track c.name) {
                <div class="col-row"><span class="name">{{ c.name }}</span><span><span class="pill">{{ c.inferredType }}</span></span>
                  <span class="nullbar" [title]="c.nullPct + '% empty'"><i [style.width.%]="c.nullPct"></i></span>
                  <span class="muted small">{{ c.samples.slice(0, 3).join(', ') }}</span></div>
              }
            </div>
          </details>
        }
      </section>
    }

    <div class="actionbar">
      <input #tpl placeholder="Template name" style="width:190px" aria-label="Template name">
      <button class="btn secondary" [disabled]="!tpl.value || !acceptedCount()" (click)="saveTemplate(tpl.value); tpl.value = ''">Save as template</button>
      <span class="grow muted small">{{ hint() }}</span>
      <button class="btn primary" [disabled]="!canContinue()" (click)="router.navigateByUrl('/rules')">Write rules<app-icon name="arrow-right" [size]="16" /></button>
    </div>
  `,
})
export class Schema implements OnInit {
  wf = inject(Workflow); router = inject(Router); private api = inject(Api); private toast = inject(Toast);
  loading = signal(false);
  acceptedCount = () => this.wf.mappings().filter(m => m.accepted).length;
  canContinue = () => this.acceptedCount() > 0 && this.wf.keyFields().length > 0;
  hint = () => (!this.acceptedCount() ? 'Accept at least one column match.' : !this.wf.keyFields().length ? 'Mark a Key column so records can be paired.' : 'Ready for rules.');
  typeOf = (f: { profile: { columns: { name: string; inferredType: string }[] } }, n: string) => f.profile.columns.find(c => c.name === n)?.inferredType ?? '';

  async ngOnInit() {
    const r = this.wf.reference(), i = this.wf.input();
    if (!r || !i || this.wf.mappings().length) return;
    this.loading.set(true);
    try {
      const s = await this.api.suggestMappings(r.id, i.id);
      // ambiguous or weak suggestions start unchecked: a person must confirm them
      this.wf.mappings.set(s.mappings.map(m => ({ ...m, accepted: !!m.inputField && !m.ambiguous && m.confidence >= 0.6 })));
      this.wf.keyFields.set(s.keyCandidates.slice(0, 1));
    } catch { this.toast.show('Could not suggest mappings', 'bad'); }
    finally { this.loading.set(false); }
  }
  patch(i: number, p: Partial<MappingRow>) { this.wf.mappings.update(l => l.map((m, j) => (j === i ? { ...m, ...p } : m))); }
  setInput(i: number, v: string) {
    this.patch(i, { inputField: v || null, accepted: !!v, ambiguous: false, source: 'manual' });
    if (!v) this.wf.keyFields.update(k => k.filter(x => x !== this.wf.mappings()[i].referenceField));
  }
  toggleKey(f: string) { this.wf.keyFields.update(k => (k.includes(f) ? k.filter(x => x !== f) : [...k, f])); }
  async saveTemplate(name: string) {
    const used = this.wf.mappings().filter(m => m.accepted);
    await this.api.saveTemplate(name, used.map(m => ({ referenceField: m.referenceField, inputField: m.inputField })), this.wf.keyFields());
    this.toast.show(`Template “${name}” saved`);
  }
}
