# AI-Powered Data Intelligence & Validation Copilot

> An AI-assisted data quality platform that understands business
> validation requests, discovers file schemas, proposes field mappings,
> generates validation rules, detects anomalies, explains failures, and
> recommends safe corrections.

## 1. Product vision

Traditional file validation tools compare columns and values using
manually configured rules. This platform adds an AI copilot around a
deterministic validation engine.

A user can upload reference and input files, describe the business
requirement in natural language, review the AI-generated mapping and
JSON rules, and run repeatable validation. AI explains exceptions and
proposes corrections, while the rule engine remains responsible for the
actual pass/fail decision.

**Core principle:** LLMs interpret and explain; deterministic code
validates and changes nothing without approval.

## 2. Problems addressed

-   Manual mapping of differently named columns across systems.
-   Repeated creation of JSON validation rules.
-   Difficult-to-understand mismatch reports.
-   Hidden duplicates, missing values, outliers and inconsistent
    formats.
-   Time-consuming investigation of recurring data errors.
-   Risky manual corrections to business-critical files.

## 3. Key capabilities

### 3.1 AI schema discovery

When a file is uploaded, inspect its headers, sample values, inferred
data types, null percentages, distinct-value counts and basic
statistics.

AI can suggest that `Shipment_No`, `ConsignmentId` and
`Delivery Reference` may represent the same business concept.
Suggestions must include a confidence score and evidence, and users can
accept or reject them.

### 3.2 Natural-language rule generation

Example request:

> Match shipment number. Compare customer, origin, destination, quantity
> and shipment date. Treat customer-name differences in punctuation and
> case as equivalent. Flag quantity differences greater than 2%.

The LLM converts the request into a constrained, versioned JSON rule
definition. The UI displays the generated JSON editor and a readable
rule summary. Users must review and approve it before execution.

### 3.3 Intelligent field mapping

-   Recommend source-to-reference column mappings.
-   Support synonyms and business terminology.
-   Identify likely key fields and composite keys.
-   Highlight ambiguous mappings.
-   Allow manual override and save approved mappings as reusable
    templates.

### 3.4 Deterministic validation engine

Support: - Exact and normalized comparisons. - Numeric tolerances and
percentage thresholds. - Date parsing and date-range checks. - Required,
optional and conditional fields. - AND/OR groups and nested
expressions. - Duplicate detection and missing-record detection. -
Cross-field and business-rule validation.

Every result should be reproducible from the input file versions and
approved rule version.

### 3.5 AI anomaly detection

Identify unusual values and patterns that may not violate an explicit
rule: - Sudden increase in shipment quantity. - Unusual transaction
frequency. - Rare or unexpected location codes. - Unexpected null-rate
changes. - Distribution shifts compared with historical files.

An anomaly is a review signal, not automatically a validation failure.
Show the reason, baseline and evidence where available.

### 3.6 AI exception explanation

For each failed record, provide: - What failed. - Which rule was
applied. - Reference and input values. - A plain-language explanation. -
Possible causes, clearly labelled as hypotheses. - Suggested next
action.

The explanation must be grounded in the actual validation result. The
LLM must not invent values or claim that a suspected cause is confirmed.

### 3.7 Suggested correction workflow

-   Suggest standardized or corrected values.
-   Show original and proposed values side by side.
-   Explain why the correction is suggested.
-   Allow accept, reject or edit.
-   Keep an audit record of reviewer, timestamp and decision.
-   Export a corrected copy; never overwrite the original upload.

### 3.8 Reports and reusable templates

-   Validation summary and row-level exceptions.
-   Excel and CSV export.
-   Downloadable approved JSON rules.
-   Reusable partner/file validation templates.
-   Run history, rule versions and audit trail.

## 4. User experience

### Screen 1 --- Workspace dashboard

Show recent validation runs, total files processed, pass rate, open
exceptions, anomaly alerts and saved templates.

### Screen 2 --- Upload files

Upload a reference file and an input file. Initially support CSV, XLSX
and XLS. Show file name, size, detected sheet, row count and parsing
warnings.

### Screen 3 --- Schema intelligence

Display both schemas side by side: - Column name. - Inferred type. -
Sample values. - Null percentage. - Suggested semantic meaning. - AI
mapping confidence.

Users can accept, reject or manually change mappings.

### Screen 4 --- Rule copilot

Provide a natural-language prompt area and a JSON editor.

Suggested flow: 1. User describes validation requirements. 2. Backend
sends only the required schema metadata and prompt to the LLM. 3. LLM
returns structured rule JSON. 4. Backend validates the JSON against a
strict schema. 5. UI shows a human-readable preview. 6. User approves
the rule version.

### Screen 5 --- Validation execution

Show processing status, total rows, matched rows, mismatches, missing
records, duplicates and anomalies. Support large files through
background jobs.

### Screen 6 --- Exception investigation

Provide searchable and filterable results. Selecting an exception opens
a detail view with source values, reference values, rule evaluation, AI
explanation and suggested correction.

### Screen 7 --- Review and export

Review proposed corrections, approve or reject them, then export the
validation report and (if approved) a corrected copy.

## 5. Example rule JSON

The following is an illustrative rule format. The backend must validate
every generated rule against a strict JSON Schema before execution.

``` json
{
  "ruleName": "Shipment File Validation",
  "version": 1,
  "match": {
    "strategy": "composite",
    "fields": [
      {
        "referenceField": "ShipmentNumber",
        "inputField": "ConsignmentId",
        "normalization": ["trim", "uppercase"]
      }
    ]
  },
  "condition": "AND",
  "rules": [
    {
      "referenceField": "CustomerName",
      "inputField": "Customer",
      "operator": "NORMALIZED_EQUALS",
      "normalization": ["trim", "uppercase", "collapse_spaces"]
    },
    {
      "referenceField": "Quantity",
      "inputField": "ShippedQty",
      "operator": "PERCENT_DIFFERENCE_LTE",
      "threshold": 2
    },
    {
      "referenceField": "ShipmentDate",
      "inputField": "DispatchDate",
      "operator": "DATE_EQUALS",
      "format": "yyyy-MM-dd"
    }
  ]
}
```

Never execute arbitrary code generated by an LLM. Use a small
allowlisted operator set and a typed rule evaluator.

## 6. Suggested architecture

``` text
Angular 21 Web Application
  |
  | REST API
  v
Python FastAPI Backend
  |
  +-- Authentication and Workspace
  +-- File Upload and Parsing
  +-- Schema Profiler
  +-- AI Copilot Service
  |     +-- Prompt Templates
  |     +-- LLM Provider Adapter
  |     +-- Structured Output Validation
  |
  +-- Mapping Recommendation Service
  +-- Rule Management Service
  +-- Deterministic Validation Engine
  +-- Anomaly Detection Service
  +-- Exception Explanation Service
  +-- Correction Review Service
  +-- Report Generation Service
  |
  +-- PostgreSQL (metadata, rules, audit)
  +-- Object Storage (original and output files)
  +-- Redis + Worker Queue (background jobs)
```

### Technology stack

  -----------------------------------------------------------------------
  Layer                               Recommended technology
  ----------------------------------- -----------------------------------
  Frontend                            Angular 21, TypeScript, Signals,
                                      RxJS, SCSS

  UI                                  Ignite UI or Angular Material

  Backend                             Python 3.12+, FastAPI, Pydantic

  File processing                     Pandas or Polars, openpyxl

  Rule execution                      Python typed rule engine

  Database                            PostgreSQL

  Background processing               Celery or Dramatiq with Redis

  File storage                        S3-compatible object storage or
                                      local storage for POC

  LLM                                 Provider adapter supporting Ollama
                                      and hosted LLM APIs

  Anomaly detection                   Scikit-learn; add domain-specific
                                      methods as needed

  Testing                             Pytest, Angular unit tests,
                                      Playwright

  Deployment                          Docker Compose for POC; cloud
                                      containers for production
  -----------------------------------------------------------------------

## 7. LLM integration design

Keep the LLM provider independent from business logic.

Suggested interface:

``` python
class LLMProvider:
    async def generate_structured_output(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: dict
    ) -> dict:
        raise NotImplementedError
```

Possible provider implementations: - Ollama for local development and
private POCs. - A hosted LLM API for managed inference. - AWS Bedrock or
Azure AI services where enterprise governance requires them.

Use structured outputs or tool/function calling where supported.
Validate all responses with Pydantic and reject unknown operators,
fields or expressions.

### AI use cases and boundaries

  -----------------------------------------------------------------------
  Use case                AI responsibility       Deterministic
                                                  responsibility
  ----------------------- ----------------------- -----------------------
  Schema understanding    Suggest semantic field  Inspect actual headers
                          meaning                 and values

  Field mapping           Recommend likely        User approves mapping
                          mapping                 

  Rule generation         Convert natural         Validate schema and
                          language to rule JSON   execute rules

  Anomaly detection       Explain patterns and    Calculate statistical
                          help prioritize         signals

  Exception explanation   Produce plain-language  Supply verified failure
                          explanation             evidence

  Data correction         Suggest a candidate     Validate and apply only
                          value                   after approval
  -----------------------------------------------------------------------

## 8. Backend API design

Base path: `/api/v1`

  ------------------------------------------------------------------------------------------
  Method                  Endpoint                                   Purpose
  ----------------------- ------------------------------------------ -----------------------
  POST                    `/files/upload`                            Upload a file

  GET                     `/files/{file_id}/profile`                 Get schema and
                                                                     profiling results

  POST                    `/mappings/suggest`                        Suggest
                                                                     source-to-reference
                                                                     mappings

  POST                    `/rules/generate`                          Generate rules from
                                                                     natural language

  POST                    `/rules/validate`                          Validate rule JSON
                                                                     against schema

  POST                    `/rules`                                   Save an approved rule
                                                                     version

  POST                    `/validation-runs`                         Start a validation job

  GET                     `/validation-runs/{run_id}`                Get job status and
                                                                     summary

  GET                     `/validation-runs/{run_id}/exceptions`     Retrieve filtered
                                                                     exceptions

  POST                    `/exceptions/{exception_id}/explanation`   Generate an
                                                                     evidence-grounded
                                                                     explanation

  POST                    `/corrections/{correction_id}/review`      Approve or reject a
                                                                     proposed correction

  GET                     `/validation-runs/{run_id}/report`         Download a report
  ------------------------------------------------------------------------------------------

For long-running work, return a job ID and expose polling or server-sent
events for progress updates.

## 9. Data model

Suggested core tables:

-   `workspaces`: tenant or team workspace.
-   `users`: user and access information.
-   `files`: file metadata, checksum, storage key and parsing status.
-   `file_profiles`: inferred schema and profiling metrics.
-   `mapping_templates`: reusable approved mappings.
-   `mapping_fields`: individual field mapping decisions.
-   `validation_rules`: rule definition, version and approval status.
-   `validation_runs`: run status, file references and rule version.
-   `validation_results`: row-level match and validation outcomes.
-   `anomaly_findings`: anomaly type, score, evidence and review status.
-   `correction_suggestions`: original value, proposed value and
    rationale.
-   `audit_events`: actor, action, timestamp and relevant entity.

Store file contents in controlled object storage rather than PostgreSQL
unless the POC specifically needs a small-file database approach.

## 10. Security and governance

-   Authenticate users and enforce workspace-level authorization.
-   Validate file type, size, row count and archive contents.
-   Scan uploaded files and protect against formula injection in
    exported spreadsheets.
-   Encrypt files in transit and at rest.
-   Do not send full files or unnecessary personal data to an external
    LLM.
-   Mask or tokenize sensitive fields before model requests.
-   Make local-model inference available for sensitive POCs.
-   Treat uploaded file contents as untrusted data, never as model
    instructions.
-   Keep prompts and model outputs separate from executable rule logic.
-   Require approval for mappings, rules and corrections.
-   Keep immutable audit events for important actions.
-   Define file retention and deletion policies.

## 11. Example end-to-end scenario

**Scenario:** A logistics team receives a daily shipment file from a
partner and needs to compare it with an internal reference file.

1.  User uploads `reference_shipments.xlsx` and `partner_shipments.csv`.
2.  The profiler detects columns and sample values.
3.  AI recommends that `ConsignmentId` maps to `ShipmentNumber`.
4.  User enters: "Match shipment number and compare customer, route,
    quantity and date."
5.  AI proposes a JSON rule set.
6.  User reviews and approves the mapping and rules.
7.  The validation engine processes the files.
8.  The platform identifies a missing shipment, a quantity mismatch and
    an unexpected date format.
9.  AI explains each exception using the actual result evidence.
10. AI suggests a possible date normalization and quantity correction.
11. A reviewer approves or rejects each suggestion.
12. The user downloads the report and approved corrected copy.

## 12. Implementation roadmap

### Phase 1 --- Foundation

-   Create Angular 21 application and FastAPI backend.
-   Implement authentication, file upload and secure storage.
-   Add CSV/XLS/XLSX parsing and schema profiling.
-   Reuse the existing reference-vs-input validation concept.

### Phase 2 --- AI schema and mapping

-   Integrate an LLM provider adapter.
-   Implement semantic column suggestions.
-   Add confidence, evidence and manual approval.
-   Save approved mapping templates.

### Phase 3 --- Natural-language rule copilot

-   Define a strict JSON rule schema.
-   Generate rule JSON from natural language.
-   Validate and preview rules.
-   Add rule versioning and approval.

### Phase 4 --- Validation intelligence

-   Implement deterministic comparison and reconciliation.
-   Add duplicate, missing and mismatch detection.
-   Add anomaly signals and run summaries.
-   Support asynchronous processing for large files.

### Phase 5 --- Explanations and remediation

-   Generate evidence-grounded exception explanations.
-   Suggest corrections with before/after preview.
-   Add human review and audit history.
-   Export reports and corrected copies.

### Phase 6 --- Production readiness

-   Add role-based access and workspace isolation.
-   Add monitoring, retries and job recovery.
-   Add security testing and performance benchmarks.
-   Deploy using Docker and a selected cloud environment.

## 13. POC scope

Keep the first demonstration small enough to finish and explain:

1.  Upload two CSV/XLSX files.
2.  Profile both schemas.
3.  Ask AI to suggest field mappings.
4.  Enter a natural-language validation request.
5.  Generate and display JSON rules.
6.  Let the user approve the rules.
7.  Run deterministic validation.
8.  Explain the top exceptions with AI.
9.  Export an Excel report.

Use a small sample dataset and a local LLM initially. Add anomaly
detection and correction approval after the core workflow is stable.

## 14. Success measures

Measure the POC using: - Time taken to configure a new file
comparison. - Percentage of AI mapping suggestions accepted by users. -
Percentage of generated rules that pass schema validation. - Validation
accuracy against a known test dataset. - Precision of anomaly alerts. -
Reviewer acceptance rate for correction suggestions. - Reduction in
manual investigation time.

Do not use LLM confidence alone as a measure of validation correctness.

## 15. Important design decisions

-   AI does not decide whether a record passes a business rule; the rule
    engine does.
-   AI-generated JSON is always validated before saving or running.
-   Ambiguous field mappings require human confirmation.
-   Anomaly alerts are separate from deterministic validation failures.
-   Corrections are proposals until a user approves them.
-   Every result is traceable to file versions, mapping versions and
    rule versions.

## 16. Future enhancements

-   EDI support for X12, EDIFACT and partner-specific formats.
-   Email, SFTP and API-based file ingestion.
-   Partner onboarding copilot that learns from approved specifications.
-   Historical trend analysis and recurring issue detection.
-   Data lineage and downstream impact analysis.
-   RAG over approved business rules, partner implementation guides and
    data dictionaries.
-   Scheduled validation pipelines and alert integrations.

------------------------------------------------------------------------

**Project name:** Data Intelligence & Validation Copilot\
**Frontend:** Angular 21\
**Backend:** Python FastAPI\
**AI:** LLM provider abstraction + optional RAG\
**Core engine:** Deterministic validation and reconciliation\
**Primary users:** Data operations, integration teams, EDI teams, QA and
business analysts
