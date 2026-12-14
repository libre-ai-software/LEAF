# ADR 0007 — The Planner module is removed; a Task is one execution of a Step

- Status: accepted
- Date: 2026-05-16
- Amends: `../../ARCHITECTURE.md` (base modules, `Planner` interface, run engine step 2)

## Context

In `../../ARCHITECTURE.md`, the Planner module split a Spec into Tasks, chose an Agent for each Task and decided their order. Workflows (ADR 0006) now assign Agents to Steps and define the order of Steps. Keeping the Planner would split the same responsibility between two places.

## Decision

- The **Planner** module and the `Planner` core interface are **removed**. If a Spec needs to be split into smaller pieces, a Workflow Step does it, for example a `plan` Step with its own Agent.
- A **Task** is **one execution of one Step**, for one Spec target (Spec-level) or for the Suite (Suite-level). It is assigned to the Agent of that Step.
- A loop-back creates a **new Task** for the target Step. Earlier Tasks are never reused, so each attempt keeps its own audit trail.
- The order **between Specs** in a Suite comes from `depends_on`, and the run engine works it out. The Workflow defines only the order **within** one Spec or one Suite.

## Consequences

- The run engine's "Plan" step disappears. The run engine reads the Workflow and the dependency graph directly.
- The list of base modules shrinks by one. With Documents added (ADR 0004), it stays at seven.
- There is no longer a strategy plug-in point. Strategy is now expressed in Workflow YAML and Agent profiles.
