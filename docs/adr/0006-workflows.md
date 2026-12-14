# ADR 0006 — Workflows are declarative YAML with Suite-level and Spec-level Steps

- Status: accepted
- Date: 2026-05-16
- Amends: `../../ARCHITECTURE.md` (run engine steps, `WorkflowStep`, Planner)

## Context

Projects need different processes. A prototype runs a short loop with no reviewers, while production work adds code, security and accessibility review. `../../ARCHITECTURE.md` listed a fixed sequence of run-engine steps plus pluggable `WorkflowStep`s and hooks, without a single place that describes the whole process.

## Decision

A **Workflow** is a fixed, declarative **YAML** configuration that describes the **Steps** of a Run:

- It has at least two levels:
  - **Suite-level** Steps run once for the whole Suite, for example opening the Suite PRs.
  - **Spec-level** Steps run for each Spec, for example implement → code review → security review.
- Each Step names the **Agent** assigned to it.
- Each Step has a **kind**:
  - `agent`: done by an Agent in a Session and sandbox.
  - `system`: done by the run engine or a module (open the Suite PRs, wait for CI, run a scanner), with no Agent and no sandbox.
  - `human`: an approval gate assigned to a role, with no sandbox.
- **An Agent always acts on a single Repository.** Suite-level `agent` Steps run once per Repository of the Suite, each on that Repository's `suite/<name>` branch. Other Repositories can be read only through a read-only MCP tool. Multi-repo Workspaces are out of scope.
- Each Step can be marked **blocking**, meaning the flow stops until it succeeds.
- Each Step can name a Step to **loop back** to on error, for example a failed review going back to implement.

Illustrative shape (not final):

```yaml
id: production
suite:
  steps:
    - id: open-suite-prs
      kind: system
spec:
  steps:
    - id: implement
      kind: agent
      agent: implementer
    - id: code-review
      kind: agent
      agent: code-reviewer
      blocking: true
      on_error: implement
    - id: security-review
      kind: agent
      agent: security-reviewer
      blocking: true
      on_error: implement
```

## Consequences

- The run engine executes Workflows. Its own rules (entry check, Spec committed first, service account, quotas, Suite PR) still cannot be bypassed: a Workflow cannot remove them.
- Loop-backs need a limit, such as a maximum number of iterations, to prevent endless loops. Hitting the limit should block and ask a human.
- The Planner's role and how Steps relate to Tasks must be redefined.
- Still open: how a Project selects its Workflow, and where Workflows are stored.
