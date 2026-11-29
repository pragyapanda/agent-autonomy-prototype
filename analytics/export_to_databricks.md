# Next step, not in production: Supabase to Databricks

Nothing in this file runs today. It's the plan for when there are enough landlords that the product questions stop fitting in one Postgres query.

Supabase stays the system of record for the app. Databricks gets a copy for analytics, so heavy queries never slow down the app and analysts never need write access to production.

## Two ways to get the data across

**Option A: nightly export into Delta tables (start here).** A scheduled Databricks job reads yesterday's rows from Supabase over the Postgres connection (JDBC, read only role, no service role key) and appends them to bronze Delta tables. Simple, cheap, and the copy is a stable snapshot you can rerun.

**Option B: Lakehouse Federation.** Register the Supabase Postgres as a foreign catalog in Unity Catalog and query it in place. No copy and no lag, but every query hits production Postgres, so it suits small lookups and exploration, not the nightly gold builds.

Use A for the gold tables and B for ad hoc questions.

## Layers

| Layer | Tables | What happens |
|---|---|---|
| Bronze | `drafts`, `landlord_decisions`, `autonomy_state` (daily snapshot), `audit_log`, `messages` (metadata only) | Raw copies. Message bodies stay in Supabase; bronze keeps ids, topic, status, lengths and trace ids. |
| Silver | `draft_outcomes` | One row per draft joined to its decision: topic, level at the time, validator result, decision, edit distance, cost, Langfuse trace id. |
| Silver | `langfuse_costs` | Daily export from Langfuse (masked traces only): tokens, cost and latency per step, joined on trace id. |
| Gold | see below | Small tables that answer one product question each. |

## Gold tables and the question each one answers

| Gold table | Product question |
|---|---|
| `gold_sent_unchanged_by_topic` | What share of drafts goes out without the landlord changing a word, per topic, per week? This is the north star. |
| `gold_override_trend` | Are overrides (edits plus rejections) going down as topics climb the ladder, or does a promotion make quality slip? |
| `gold_edit_size` | When landlords edit, is it a typo or a rewrite? Median edit distance per topic tells us which prompts need work. |
| `gold_cost_per_conversation` | What does one tenant conversation cost in model calls, and which step drives it? |
| `gold_validator_vs_landlord` | When the validator passes a draft, how often does the landlord still reject it? A high number means the validator is too lenient. |
| `gold_time_to_promotion` | How many days does a new landlord's topic take to reach act with approval? |
| `gold_safety_alerts` | How many urgent alerts per 1,000 messages, and how many were false alarms the landlord dismissed? |

## Privacy

No message text, names, emails, phones or IBANs go to Databricks. Joins use ids. The Langfuse side is already masked before it leaves the agent.

## Where MLflow fits

`analytics/mlflow_eval.py` runs the golden set before a prompt or model change ships and logs the scores. With `DATABRICKS_HOST` set, those runs land in Databricks managed MLflow next to the gold tables, so "did the new prompt pass the golden set" and "did sent unchanged go up after release" sit in one place.
