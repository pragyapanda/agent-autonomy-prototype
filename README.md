# Lintel: agents that earn autonomy

An AI property manager for private landlords where each agent workflow starts by suggesting, and only gets to act on its own once its track record says it should.

**Live demo:** https://pragyapanda.github.io/agent-autonomy-prototype/

## Start here

Picture a landlord with a few rental homes and a day job. An AI assistant could answer tenants and chase late rent, but she can't trust it with everything on day one. How much should it do alone? That's its autonomy.

Lintel tests one idea: the assistant earns autonomy one task at a time, like a new hire. Each task type starts at suggest only, then acts with approval, then acts alone and reports back. A good track record moves it up. One mistake moves it down.

### What to look for in 2 minutes

1. In the Inbox, approve the reply to Jonas as written. It counts toward the track record.
2. Open Autonomy and promote Tenant messages, which has now cleared every bar. Deposits can't climb that high, on purpose.
3. In the Audit trail (a log of every action), report the rent reminder sent to Ilse as a mistake, and watch Rent reminders drop a level without asking.

![Autonomy view: four workflow cards, each showing a three step ladder from suggest only to act and report, its current level, approval rate, overrides, errors, and a checklist of evidence for the next level. Tenant messages is marked ready to promote.](docs/screenshots/autonomy-ready-desktop.png)

<table>
<tr>
<td width="33%"><img src="docs/screenshots/inbox-desktop.png" alt="Inbox with four agent actions waiting: a drafted tenant reply, a suggested rent increase, a deposit refund with a cleaning deduction, and a reply held for review because the tenant disputes a charge."></td>
<td width="33%"><img src="docs/screenshots/audit-trail-desktop.png" alt="Audit trail listing agent actions, landlord decisions and an automatic demotion, with one rent reminder marked as a reported mistake."></td>
<td width="33%"><img src="docs/screenshots/demotion-desktop.png" alt="Rent reminders card after a reported mistake: back at act with approval, one error shown in red, and a notice explaining the automatic demotion."></td>
</tr>
<tr>
<td colspan="3" align="center"><img src="docs/screenshots/autonomy-mobile.png" width="260" alt="Autonomy view on a phone, with workflow cards stacked in a single column."></td>
</tr>
</table>

## At a glance

| | |
|---|---|
| Role | Concept prototype based on a product I led. Rebuilt from scratch with invented data; the original product is private. |
| Status | Clickable concept. One HTML file, no backend, scripted agent behaviour. |
| Tools | Built with Claude Code. Plain HTML, CSS and JavaScript, screenshots with Playwright. |
| Case study | https://pragya-panda.pages.dev/work/agent-autonomy/ |

## Problem

Private landlords with a handful of homes run their rentals in the evenings. Most of the work is repetitive: the same tenant questions, late rent nudges, the yearly rent increase, deposit settlements at move out. An AI agent could take most of it off their plate, but a landlord who's been burned once by a wrong message or a wrong refund will switch the whole thing off. Trust is binary in most tools today: the automation is on or it's off.

Lintel makes trust granular and earned. Each workflow has its own level, and moves up or down based on evidence the landlord can see.

## Users and non users

The user is a private landlord with roughly 2 to 20 homes, managing them alongside a day job, who answers tenants personally and cares about those relationships.

Not for: large property management firms with an operations team and their own tooling, tenants (they only ever see the messages), or landlords who want full automation from day one without reviewing anything.

## Key decisions and tradeoffs

### 1. Autonomy per workflow, not per account

A single "autopilot" switch was rejected. Landlords trust a rent reminder long before they trust a deposit refund, and one global setting forces them to pick the level of their least trusted workflow.

### 2. Promotion is proposed, demotion is automatic

The system tells the landlord when a workflow has cleared every bar, but waits for a click. A single error drops it a level right away. Fully automatic promotion was rejected because landlords need to feel they granted the trust. Asking before demotion was rejected because the moment after a mistake is exactly when nobody should have to approve a safety step.

### 3. Edits count against the agent

"Approved as drafted" is the metric, so a landlord who fixes the wording and then sends counts as an override. Counting any approval as success was rejected: it would inflate the record with drafts the landlord had to rewrite, which is the work we're trying to remove.

### 4. Hard ceilings for money out and contract changes

Deposit returns and rent indexation stop at act with approval no matter how good the record is. Letting a great track record unlock everything was rejected: the cost of one wrong refund or illegal increase is far higher than the time saved by skipping one click.

### 5. Some cases are held at every level

A tenant message that disputes money always waits for a person, even if Tenant messages is at the top of the ladder. Relying on the agent's own confidence score was rejected as the only guard, since a confident wrong answer in a dispute is the worst outcome.

## What's faked

Everything an agent does. There's no model call anywhere: drafts, reasons, confidence labels and the morning summary are scripted. Track records start from invented numbers chosen so the demo path crosses a threshold. Payments, calendars, invoices and messaging channels don't exist. Tenants, homes and the landlord are invented. State lives in memory and resets on reload.

## Out of scope, on purpose

Onboarding and connecting bank accounts or inboxes. Multiple landlords or co owners sharing a portfolio. Tenant facing screens. Editing the thresholds themselves (they're fixed in the prototype so the ladder is easy to read). Legal rules for rent increases, which vary by country and belong in a separate rules layer. Notifications and the morning summary, which are mentioned but not built.

## Success metrics

North star: share of landlord actions per month that agents complete without the landlord rewriting them, across all workflows.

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

Open `index.html` in any browser (no build, no install).
