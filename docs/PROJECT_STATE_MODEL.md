# Project state model

EvoLens uses `LabProjectRecord` as the durable root of a scientific workflow. The
`GET /lab/projects/{project_id}/aggregate` response resolves the active project plus all
immutable evidence versions. Browser storage remembers only the active project and display
mode; it is not scientific persistence.

## Aggregate contract

The aggregate contains the scientific goal, task, active dataset, warnings, stage, next
action, active selection identifiers, selected artifacts, version lists, legacy-unlinked
records, recent activity, and durable jobs. Selection identifiers are written only by
dedicated selection/completion endpoints. A general project PATCH cannot forge them.

```mermaid
flowchart LR
  P["Project"] --> D["Dataset / import version"]
  D --> S["Sensor-design versions"]
  S --> M["Model versions"]
  M --> V["Verification versions"]
  M --> I["Inference versions"]
  V --> E["Export versions"]
  I --> E
  P --> G["GPT proposals"]
  P --> J["Jobs + activity"]
```

Changing the dataset or task clears downstream selections without deleting old records.
Choosing another K selects a different design version and invalidates model, verification,
inference, and export selections. Duplicate projects copy the goal and dataset context but
not scientific results.

## Stage and next action

The API derives the stage from stored evidence: define question, prepare data, configure
constraints, discover sensor, compare models, verify evidence, apply to new data, or export.
Verification warnings can direct a new design/model iteration. The sequence is guidance,
not a one-way state machine.

## Rehydration and recovery

Every laboratory reads the aggregate or a typed artifact endpoint. Completed results survive
browser refresh, project switching, and service restarts. Jobs left `running` or `cancelling`
at API startup become failed/interrupted with `retry_required`; they are never promoted to
complete. Retries create new immutable artifacts.
