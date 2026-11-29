# How the data flows

Solid lines are built: scripted in the demo, runnable in `/agent`. Dashed lines are the next step and not built.

```mermaid
flowchart TD
    T[Tenant message] --> P

    subgraph P[Agent pipeline, /agent]
        direction TB
        S1[1. Safety check<br/>plain code] -->|not urgent| S2[2. Classify<br/>claude-haiku-5-5]
        S1 -->|urgent| A[Alert landlord now<br/>fixed safety reply]
        S2 --> S3[3. Draft from lease and ledger<br/>claude-sonnet-5-5]
        F[Money and dates<br/>calculated in code] --> S3
        S3 --> S4[4. Validate<br/>code checks + claude-haiku-5-5]
        S4 --> S5[5. Autonomy decision<br/>per topic level]
    end

    S5 --> L[Landlord: approve, edit, reject]
    P -->|full text, row level security| DB[(Supabase<br/>app data)]
    L --> DB
    P -->|masked text, tokens, cost, latency, scores| LF[Langfuse<br/>traces]
    L --> LF

    DB -.->|nightly export, no message text| DBX[(Databricks<br/>Delta tables)]
    LF -.->|daily cost export| DBX
    G[Golden set] -.-> ML[MLflow<br/>evals before release]
    P -.-> ML

    DBX -.-> D[Team dashboards]
    ML -.-> D
    DB --> AU[Autonomy view<br/>promote or demote per topic]
```

## What each store holds, and why

| Store | Holds | Personal data | Status |
|---|---|---|---|
| Supabase | Landlords, homes, tenants, conversations, messages, drafts (status, citations, validator result), landlord decisions (with edit distance), autonomy state per topic, audit log. | Yes. It's the system of record, protected by row level security. | Schema in `supabase/migrations/001_init.sql`. Optional in `/agent`; local JSON otherwise. |
| Langfuse | One trace per tenant message: each step's masked input and output, model, tokens, cost, latency, plus scores for validator pass and the landlord's decision. | No. Emails, phones and IBANs are masked before anything leaves. Names in the text are not masked. | Runnable in `/agent` with keys. Simulated in the demo. |
| Databricks | Copies of drafts, decisions and autonomy state as Delta tables; gold tables per product question. | No. Ids only, no message text. | Next step. Plan in `analytics/export_to_databricks.md`. |
| MLflow | One run per eval: prompt fingerprints, models, and scores on the golden set. | No. The golden set is invented. | Next step. `analytics/mlflow_eval.py` runs locally today; not wired into a release. |
