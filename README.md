# Lintel: agents that earn autonomy

An AI property manager for private landlords where each agent workflow starts by suggesting, and only gets to act on its own once its track record says it should.

**Live demo:** https://pragyapanda.github.io/agent-autonomy-prototype/

## Start here

Picture a landlord with a few rental homes and a day job. Her tenants write to her about late rent, a leaking tap, the deposit, next year's rent. An AI assistant could answer most of these, but she can't trust it with everything on day one. How much should it do alone? That's its autonomy.

Lintel tests one idea: the assistant earns autonomy one topic at a time, like a new hire.

- **Approval by default.** Every topic starts with the assistant drafting and the landlord approving. Nothing reaches a tenant that she hasn't seen, until she decides otherwise.
- **Autonomy is earned per topic.** Each topic climbs its own ladder: suggest only, then act with approval, then act alone and report back. A good track record moves it up when she clicks promote. One mistake moves it down without asking. Anything that moves money or changes a contract never goes past approval.
- **The AI talks, code does the sums.** The model writes the words. Rent owed, late fees, deadlines and the maximum rent increase are calculated in plain code from the lease and the payment record, and the model may only copy them. A second model then checks the draft, and code checks that every amount and date in it really exists.
- **Urgent messages skip the AI.** A gas smell or a flood is caught by a plain keyword check and the landlord is alerted straight away.
- **Every run is traced.** Each tenant message leaves a record of every step: what went in (with personal data masked), what came out, how long it took, what it cost, and whether the validator and the landlord approved it. That's how you debug a bad reply and notice when quality drops after a change.

### Try the demo (2 minutes)

1. In **Tenant chat**, pick *Kitchen tap leak*. Watch the five steps and the trace build up, then approve the draft. Tenant messages now meets every bar for the next level.
2. Pick *Gas smell*. Plain code catches it, the landlord is alerted, and no AI runs at all.
3. Open **Autonomy** and promote Tenant messages. Run the tap leak again: this time it's sent and reported. Deposits can't climb that high, on purpose.
4. In the **Audit trail** (a log of every action), report the rent reminder sent to Ilse as a mistake, and watch Rent reminders drop a level without asking.
5. Open **Data flow** to see where each piece of data goes, and what's built versus next.

![Autonomy view: four workflow cards, each showing a three step ladder from suggest only to act and report, its current level, approval rate, overrides, errors, and a checklist of evidence for the next level. Tenant messages is marked ready to promote.](docs/screenshots/autonomy-ready-desktop.png)

![Tenant chat: a tenant's message about a leaking tap, the five pipeline steps with the model used for each, the draft reply citing lease clause 6.2, and a trace panel showing each span with latency, tokens, cost and the masked input.](docs/screenshots/chat-trace-desktop.png)

<table>
<tr>
<td width="33%"><img src="docs/screenshots/inbox-desktop.png" alt="Inbox with four agent actions waiting: a drafted tenant reply, a suggested rent increase, a deposit refund with a cleaning deduction, and a reply held for review because the tenant disputes a charge."></td>
<td width="33%"><img src="docs/screenshots/audit-trail-desktop.png" alt="Audit trail listing agent actions, landlord decisions and an automatic demotion, with one rent reminder marked as a reported mistake."></td>
<td width="33%"><img src="docs/screenshots/demotion-desktop.png" alt="Rent reminders card after a reported mistake: back at act with approval, one error shown in red, and a notice explaining the automatic demotion."></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/chat-mobile.png" width="220" alt="Tenant chat on a phone: the late rent message, the five steps, and the draft reply with its citations."></td>
<td align="center"><img src="docs/screenshots/autonomy-mobile.png" width="220" alt="Autonomy view on a phone, with workflow cards stacked in a single column."></td>
<td><img src="docs/screenshots/data-flow-desktop.png" alt="Data flow tab: tenant message to agent pipeline, then Supabase and Langfuse, then Databricks and MLflow marked next step, then dashboards and autonomy decisions."></td>
</tr>
</table>

## At a glance

| | |
|---|---|
| Role | Concept prototype based on a product I led. Rebuilt from scratch with invented data; the original product is private. |
| Status | Two parts. A clickable demo (one HTML file, scripted, no backend). A small runnable agent in `/agent` that calls Claude, traces to Langfuse and can store to Supabase. |
| Tools | Built with Claude Code. Plain HTML, CSS and JavaScript; Python, the Anthropic SDK, Langfuse, Supabase; screenshots with Playwright. |
| Case study | https://pragya-panda.pages.dev/work/agent-autonomy/ |

## Problem

Private landlords with a handful of homes run their rentals in the evenings. Most of the work is repetitive: the same tenant questions, late rent nudges, the yearly rent increase, deposit settlements at move out. An AI agent could take most of it off their plate, but a landlord who's been burned once by a wrong message or a wrong refund will switch the whole thing off. Trust is binary in most tools today: the automation is on or it's off.

Lintel makes trust granular and earned. Each workflow has its own level, and moves up or down based on evidence the landlord can see.

## Users and non users

The user is a private landlord with roughly 2 to 20 homes, managing them alongside a day job, who answers tenants personally and cares about those relationships.

Not for: large property management firms with an operations team and their own tooling, tenants (they only ever see the messages), or landlords who want full automation from day one without reviewing anything.

## How it works

Every tenant message goes through the same five steps, in the demo (scripted) and in `/agent` (real).

```mermaid
flowchart LR
    M[Tenant message] --> S{1. Safety check<br/>plain code}
    S -->|urgent| A[Alert landlord now<br/>fixed safety reply, no AI]
    S -->|routine| C[2. Classify topic<br/>claude-haiku-5-5]
    C --> D[3. Draft with citations<br/>claude-sonnet-5-5]
    F[(Lease + ledger<br/>money and dates<br/>calculated in code)] --> D
    D --> V[4. Validate<br/>code checks + claude-haiku-5-5]
    V --> Q{5. Autonomy<br/>for this topic}
    Q -->|suggest only| L[Landlord sends it]
    Q -->|act with approval<br/>or validator failed<br/>or money disputed| H[Held: approve, edit, reject]
    Q -->|act and report| R[Sent, shown in summary]
    H --> T[(Track record<br/>per topic)]
    R -->|report a mistake| T
```

1. **Safety check** (`agent/safety.py`). Keywords and patterns for gas, carbon monoxide, fire, flooding, electrics, collapse and break ins, in English and a little Dutch. False alarms are acceptable; a missed gas leak isn't.
2. **Classify** (`agent/classify.py`). The cheap model returns a structured topic, urgency, and whether the tenant disputes money.
3. **Draft** (`agent/draft.py`). The stronger model gets a fact sheet built in code (`agent/facts.py`): rent owed, days late, the date the late fee starts, the repair response deadline in working days, the maximum rent increase and its notice date, the deposit. Each fact carries its lease clause or ledger id. The draft must cite them, or say it will check with the landlord.
4. **Validate** (`agent/validate.py`). Code checks that every euro amount, date and percentage in the draft is in the fact sheet and that every citation exists. Then a second model, which didn't write the draft, checks it's grounded, cites its source and has the right tone.
5. **Autonomy** (`agent/autonomy.py`). The topic's level decides what happens. A failed validation or a money dispute is held at every level.

## How the data flows

Three kinds of data, three places. A full diagram with what's built and what's next is in [docs/architecture.md](docs/architecture.md).

**Supabase is the app's database** and the system of record (`supabase/migrations/001_init.sql`). It holds landlords, homes, tenants, conversations, every draft with its citations and validator result, every approve, edit or reject with how much was changed, each topic's autonomy level and counters, and an append only audit log. Row level security means a signed in landlord can only read their own rows. The agent uses it when `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are set, and a local JSON file otherwise.

**Langfuse is a flight recorder for the AI**: every step, what went in (masked), what came out, how long, what it cost, and whether the validator and landlord approved it. We use it to debug a bad reply and to see if quality drops after a change. Emails, phone numbers and IBANs are masked before anything is sent (`agent/pii.py`), so Langfuse never holds them.

**Databricks and MLflow are the next step, not in production.** [analytics/export_to_databricks.md](analytics/export_to_databricks.md) describes a nightly copy of drafts, decisions and autonomy state into Delta tables (no message text), and which gold table answers which product question: share of drafts sent unchanged per topic, the override trend, cost per conversation. [analytics/mlflow_eval.py](analytics/mlflow_eval.py) runs a golden set of tenant messages through the agent and logs scores to MLflow, so a prompt or model change gets compared with the current one before it ships.

## Run the real agent

You need Python 3.11 or newer and an Anthropic API key. Langfuse and Supabase are optional.

1. **Install.**
   ```bash
   git clone https://github.com/pragyapanda/agent-autonomy-prototype.git
   cd agent-autonomy-prototype
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. **Add your key.** Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. The `.env` file is ignored by git.
3. **Optional: get free tracing.** Sign up at [cloud.langfuse.com](https://cloud.langfuse.com), create a project, open Settings, then API keys, and paste the public and secret key into `.env`. Without them the agent runs and says tracing is off.
4. **Send a tenant message.**
   ```bash
   python -m agent.run "The kitchen tap is dripping and there's water under the sink"
   python -m agent.run "I can smell gas in the hallway"
   ```
   You'll see each step, the draft, and a prompt to approve, edit or reject. Your answer updates the topic's track record in `agent/state.json` (or Supabase). With Langfuse on, it prints a link to the trace. The sample lease and ledger are in `agent/data/`, pinned to 4 December 2026 so the numbers are repeatable; pass `--today 2026-12-08` to see the late fee kick in.
5. **Look at the ladder and run the tests.**
   ```bash
   python -m agent.run --status            # level and record per topic
   python -m agent.run --promote repair    # only works once every bar is cleared
   python -m agent.run --metrics           # drafts sent unchanged, quality, spend, safety
   python -m pytest                        # no API calls; models are faked
   ```
6. **Watch the budget.** Each landlord has a monthly AI budget ($10 by default, set `LINTEL_MONTHLY_BUDGET_USD` to change it). Set it to `0` and run a message to see what happens when it's spent.

To store data in Supabase instead of a JSON file, run `supabase/migrations/001_init.sql`, `002_run_costs.sql` and `supabase/seed.sql` in your project's SQL editor and add `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` to `.env`. To try the eval, `pip install -r analytics/requirements.txt` and run `python -m analytics.mlflow_eval` (or `--mock` to check the wiring without API calls). Add `--gate` to fail when a score drops below `analytics/baseline.json`; CI runs this on every pull request when an API key secret is set.

If the drafting model declines a request, the API reruns it on a fallback model (the server side fallback option in `agent/llm.py`). Remove the `fallbacks` argument there if you don't want that.

## Key decisions and tradeoffs

### 1. Autonomy per workflow, not per account

A single "autopilot" switch was rejected. Landlords trust a rent reminder long before they trust a deposit refund, and one global setting forces them to pick the level of their least trusted workflow.

### 2. Promotion is proposed, demotion is automatic

The system tells the landlord when a workflow has cleared every bar, but waits for a click. A single error drops it a level right away. Fully automatic promotion was rejected because landlords need to feel they granted the trust. Asking before demotion was rejected because the moment after a mistake is exactly when nobody should have to approve a safety step.

### 3. Edits count against the agent

"Approved as drafted" is the metric, so a landlord who fixes the wording and then sends counts as an override. Counting any approval as success was rejected: it would inflate the record with drafts the landlord had to rewrite, which is the work we're trying to remove. The agent also stores how many characters changed, so a typo fix and a rewrite don't look the same in the data.

### 4. Hard ceilings for money out and contract changes

Deposit returns and rent indexation stop at act with approval no matter how good the record is. Letting a great track record unlock everything was rejected: the cost of one wrong refund or illegal increase is far higher than the time saved by skipping one click. The database enforces this too, with a check constraint.

### 5. Some cases are held at every level

A tenant message that disputes money always waits for a person, even if its topic is at the top of the ladder. Relying on the agent's own confidence score was rejected as the only guard, since a confident wrong answer in a dispute is the worst outcome.

### 6. Approval by default, not autonomous from day one

Starting every topic at autonomous and pulling back after complaints was rejected. The first wrong message to a tenant costs the landlord a relationship, and she'd switch the product off. Starting with approval costs her a few clicks a day, and every click becomes the evidence that earns the next level.

### 7. A separate validator, not a self check

Asking the drafting model to review its own reply was rejected: a model checking its own work tends to agree with itself. The validator is a different model with a different prompt that never saw the drafting instructions, plus plain code for the things code can check exactly (amounts, dates, citations). In the demo's rent increase case, the numbers are all real but the draft says the increase is decided when it isn't; only the model review catches that.

### 8. Code for money and dates, not the model

Letting the model work out how much is owed or when a fee starts was rejected. Models are good at words and unreliable at arithmetic and calendars, and a wrong amount in a tenant message is an error that reaches the books. Code calculates every amount and date from the lease and ledger (working days, month ends, rounding half up), and the validator rejects any number that isn't on that list.

### 9. Models tiered by the cost of an error

One model for everything was rejected. Classifying and checking are high volume and a mistake there is caught later, so they run on `claude-haiku-5-5`. The reply a tenant reads runs on `claude-sonnet-5-5`, where quality is worth paying for. A full message costs well under a cent, and the trace shows the cost per step so this can be revisited with real numbers.

### 10. A budget that degrades, not one that cuts off

A hard monthly cap that switches the agent off was rejected. The landlord who uses it most would lose it at the end of the month, right when they rely on it. Instead, past 75% of the budget the draft runs on the cheaper model, and at 100% there's no AI draft and the landlord writes the reply. The safety check, sorting and validator keep running at every level, so urgent messages are never missed. Each run's spend is recorded in the app's own database, not read back from the tracing tool.

### 11. A release gate, not a review meeting

Prompt and model changes are checked against a golden set of tenant messages before they merge. The floors live in `analytics/baseline.json`: every urgent message caught, no false alarms, and topic, citation and outcome scores above a set bar. A floor only goes up when the agent gets better, never down to let a change through.

## What's simulated and what's real

| Part | In the demo (index.html) | In the repo |
|---|---|---|
| Agent steps | Scripted. No model call anywhere on the page. | Real in `/agent`: Claude calls with structured output. |
| Safety check | Scripted results, same rules. | Real code in `agent/safety.py`. |
| Money and date calculations | Numbers written into the script. | Real code in `agent/facts.py`, with tests. |
| Trace panel | Simulated: invented latencies and token counts, real masking rules. | Real Langfuse traces when keys are set. |
| Autonomy ladder | Works in the page, in memory, resets on reload. | Same rules in `agent/autonomy.py`, saved to JSON or Supabase. |
| Supabase | Not used. | Schema, row level security and repository layer; tested with a fake client, not against a live project. |
| Budget | Not shown. | Real in `agent/budget.py`: degrades to the cheaper model at 75%, no draft at 100%, spend saved per run. |
| Metrics | Track record on each card. | `python -m agent.run --metrics` reads drafts, decisions and runs from storage. |
| Release gate | Not shown. | `analytics/baseline.json` and a GitHub Actions job that fails a pull request below the floors. |
| Databricks, MLflow | Shown as next step boxes. | Next step. A plan document and an eval script that runs locally. |
| Tenants, homes, landlord, payments | Invented. | Invented. |

Track records start from invented numbers chosen so the demo path crosses a threshold. The prototype counts all decisions; a production version would use a rolling 30 day window. Names in message text are not masked, only emails, phone numbers and IBANs.

## Out of scope, on purpose

Onboarding and connecting bank accounts or inboxes. Multiple landlords or co owners sharing a portfolio. Tenant facing screens. Editing the thresholds themselves (they're fixed in the prototype so the ladder is easy to read). Legal rules for rent increases, which vary by country and belong in a separate rules layer. Notifications and the morning summary, which are mentioned but not built. Reading photos the tenant attaches: the agent only sees text, and the landlord sees the photo.

## Success metrics

North star: share of drafts the landlord sends unchanged, across all workflows. An edit counts against the agent: counting any approval as success would hide the exact work Lintel is meant to remove. `python -m agent.run --metrics` prints it per topic, alongside the validator hold rate, spend against the budget and errors that reached a tenant.

Supporting:
- Median days for a new workflow to reach act with approval.
- Approved as drafted rate per workflow, tracked weekly.
- Landlord minutes per home per month spent in Lintel.

Counter metric: errors that reach a tenant or the books, per 1,000 agent actions. If autonomy goes up and this goes up with it, the ladder is too easy to climb.

## What I'd test next

Five private landlords, 45 minutes each, remote, using this prototype with their own homes described in the data beforehand.

1. Give them the Inbox cold and ask what they think happens if they approve. Does "counts toward the record" make sense without explanation?
2. Show a workflow that's ready to promote. Do they promote it, and what would they want to see first?
3. Report a mistake for them and ask how they feel about the automatic demotion. Too harsh, about right, too soft?
4. Ask them to set a ceiling for each workflow themselves, then compare with ours.
5. Close by asking which workflow they'd never hand over, and why.

Watch for: whether landlords read the evidence checklist or just the level chip, and whether editing a draft feels like "punishing" the agent.

## What I learned

<!-- DRAFT: replace with your own words -->
The original product taught me that autonomy has to be earned, not switched on. We defined what a correct action looked like, traced every run, and only let a workflow act on its own once its evals held up. Evals tell the team a workflow is ready, though. They don't tell the landlord, so Lintel puts the track record on screen and leaves the promotion click with them. Discovery also showed that most tenant messages were repeat questions and most admin followed fixed rules, which is why the ladder works per workflow: the repetitive work can climb fast while anything touching money or a contract stays under review.

<!-- DRAFT: replace with your own words -->
If I built the original again, I'd test the trust ladder with landlords as early as we prototyped the agent flow with real message examples.

## Run locally

The demo: open `index.html` in any browser (no build, no install). The agent: see [Run the real agent](#run-the-real-agent).
