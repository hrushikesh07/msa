import { Injectable, signal } from '@angular/core';
import { FileRecord, MappingRow, RuleRecord } from './models';

/** Shared wizard state across the pages (kept in memory). */
@Injectable({ providedIn: 'root' })
export class Workflow {
  reference = signal<FileRecord | null>(null);
  input = signal<FileRecord | null>(null);
  mappings = signal<MappingRow[]>([]);
  keyFields = signal<string[]>([]);
  ruleSet = signal<unknown>(null);
  rule = signal<RuleRecord | null>(null);
  runId = signal<string | null>(null);
  runDone = signal(false);

  reset() {
    this.reference.set(null); this.input.set(null); this.mappings.set([]); this.keyFields.set([]);
    this.ruleSet.set(null); this.rule.set(null); this.runId.set(null); this.runDone.set(false);
  }
}
