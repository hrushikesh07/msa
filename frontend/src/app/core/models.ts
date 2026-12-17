export interface ColumnProfile {
  name: string; inferredType: string; nullPct: number; distinctCount: number;
  samples: string[]; semantic: string; stats: { min: number; max: number; mean: number } | null;
}
export interface FileRecord {
  id: string; name: string; size: number; rowCount: number; sheet: string | null;
  warnings: string[]; checksum: string; profile: { rowCount: number; columns: ColumnProfile[] };
}
export interface MappingRow {
  referenceField: string; inputField: string | null; confidence: number; evidence: string[];
  ambiguous: boolean; alternatives: { inputField: string; confidence: number }[]; source: string;
  accepted: boolean;
}
export interface Failure {
  operator: string; referenceField: string | null; inputField: string; referenceValue: string | null;
  inputValue: string | null; detail: string;
}

export interface Explanation {
  explanation: string;
  hypotheses: string[];
  suggestedAction: string;
  hypothesesNote: string;
  source: string;
  groundingCheck?: string;
  aiError?: string; // Added
}
export interface ExceptionItem {
  id: string; type: string; severity: string; key: string; referenceRow: number | null;
  inputRow: number | null; failures: Failure[]; message: string; explanation?: Explanation;
}
export interface Correction {
  id: string; exceptionId: string; rowNumber: number; inputField: string; originalValue: string | null;
  proposedValue: string; rationale: string; confidence: string; status: string; finalValue: string | null;
  reviewer: string | null;
}
export interface Anomaly {
  id: string; type: string; field: string; score: number; reason: string; note: string;
}
export interface Run {
  id: string; status: string; error?: string; ruleName: string; ruleVersion: number;
  referenceFile: { name: string }; inputFile: { name: string }; createdAt: string;
  summary: Record<string, number> | null;
}
export interface RuleRecord { id: string; ruleName: string; version: number; ruleSet: unknown; summary: string[] }

export interface ValidationAIInsights {
  source: string; status: string; overview: string; topIssues: string[]; recommendations: string[]; error?: string;
}
