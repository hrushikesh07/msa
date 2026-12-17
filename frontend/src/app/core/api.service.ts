import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { Anomaly, Correction, ExceptionItem, Explanation, FileRecord, MappingRow, Run, RuleRecord, ValidationAIInsights } from './models';

const B = '/api/v1';

@Injectable({ providedIn: 'root' })
export class Api {
  private http = inject(HttpClient);
  base = B;

  dashboard = () => firstValueFrom(this.http.get<any>(`${B}/dashboard`));
  upload(file: File) {
    const fd = new FormData(); fd.append('file', file);
    return firstValueFrom(this.http.post<FileRecord>(`${B}/files/upload`, fd));
  }
  suggestMappings = (referenceFileId: string, inputFileId: string) =>
    firstValueFrom(this.http.post<{ mappings: MappingRow[]; keyCandidates: string[] }>(`${B}/mappings/suggest`, { referenceFileId, inputFileId }));
  saveTemplate = (name: string, mappings: any[], keyFields: string[]) =>
    firstValueFrom(this.http.post(`${B}/mapping-templates`, { name, mappings, keyFields }));
  generateRules = (body: unknown) =>
    firstValueFrom(this.http.post<{ ruleSet: unknown; source: string; summary: string[]; warnings: string[]; errors: string[] }>(`${B}/rules/generate`, body));
  validateRules = (ruleSet: unknown, referenceFileId: string, inputFileId: string) =>
    firstValueFrom(this.http.post<{ valid: boolean; errors: string[]; summary: string[] }>(`${B}/rules/validate`, { ruleSet, referenceFileId, inputFileId }));
  saveRule = (ruleSet: unknown, referenceFileId: string, inputFileId: string) =>
    firstValueFrom(this.http.post<RuleRecord>(`${B}/rules`, { ruleSet, referenceFileId, inputFileId }));
  startRun = (referenceFileId: string, inputFileId: string, ruleId: string) =>
    firstValueFrom(this.http.post<Run>(`${B}/validation-runs`, { referenceFileId, inputFileId, ruleId }));
  getRun = (id: string) => firstValueFrom(this.http.get<Run>(`${B}/validation-runs/${id}`));
  exceptions = (id: string, params: Record<string, string>) =>
    firstValueFrom(this.http.get<{ total: number; items: ExceptionItem[] }>(`${B}/validation-runs/${id}/exceptions`, { params }));
  anomalies = (id: string) => firstValueFrom(this.http.get<Anomaly[]>(`${B}/validation-runs/${id}/anomalies`));
  validationAIInsights = (id: string) => firstValueFrom(this.http.get<ValidationAIInsights>(`${B}/validation-runs/${id}/ai-insights`));
  corrections = (id: string) => firstValueFrom(this.http.get<Correction[]>(`${B}/validation-runs/${id}/corrections`));
  explain = (exId: string) => firstValueFrom(this.http.post<Explanation>(`${B}/exceptions/${exId}/explanation`, {}));
  review = (cid: string, decision: string, editedValue?: string) =>
    firstValueFrom(this.http.post<Correction>(`${B}/corrections/${cid}/review`, { decision, editedValue }));
  createTransformPlan = (fileId: string, prompt: string) =>
    firstValueFrom(this.http.post<any>(`${B}/transformations/plan`, { fileId, prompt }));
  executeTransform = (fileId: string, plan: unknown) =>
    firstValueFrom(this.http.post<any>(`${B}/transformations/execute`, { fileId, plan }));
  transformPreview = (id: string, page = 1, pageSize = 25) =>
    firstValueFrom(this.http.get<any>(`${B}/transformations/${id}/preview`, { params: { page, pageSize } }));
  downloadTransform = (id: string) =>
    firstValueFrom(this.http.get(`${B}/transformations/${id}/download`, { responseType: 'blob' }));
}
