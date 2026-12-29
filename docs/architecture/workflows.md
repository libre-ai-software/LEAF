# Workflows

[← Architecture overview](../../ARCHITECTURE.md)

A **workflow** is a fixed, declarative YAML configuration of the steps of a run. It is set per repository: there is no project-level workflow and no inheritance between levels.

```yaml
# illustrative shape
id: production
version: 3
suite:
  before: []
  after:
    - id: fix-integration
      kind: agent
      agent: integration-fixer
      when: on_error
    - id: integration-tests
      kind: script
      command: npm run test:integration
      timeout: 45m
      blocking: true
      on_error: fix-integration
  merge:
    on_error: fix-integration   # receives the report of a conflict with main
    retries: 2
  rework:                       # when a reviewer requests changes
    - id: rework
      kind: agent
      agent: implementer
spec:
  max_parallel: 2
  steps:
    - id: implement
      kind: agent
      agent: implementer
    - id: code-review
      kind: agent
      agent: code-reviewer
      commits: false
      setup: false   # only reads the code
      blocking: true
      on_error: implement
      retries: 3
    - id: security-review
      kind: agent
      agent: security-reviewer
      commits: false
      blocking: true
      on_error: implement
  merge:
    on_error: implement   # receives CI logs or the conflict report
    retries: 2
```

A workflow cannot remove the engine's rules (entry check, spec committed first, service account, quotas, suite PRs).

## Levels and phases

Steps are declared at two levels:

- **Suite-level** steps run for the run as a whole (so per repository), in one of three phases:
  - `before`: after the branches are created, before any spec-level step.
  - `after`: once every spec branch of the run has merged into the suite branch, and main has been merged into it, before the suite PR opens, for example integration tests on the suite branch. They run again after each rework.
  - `rework`: each time a reviewer requests changes on the suite PR, with the review as input (see [Rework](run-engine.md#rework)). Without any `rework` step, a review starts nothing.

  A suite-level `agent` step works on the run's `suite/<name>` branch.
- **Spec-level** steps run for each spec target of the run, all of them, for example implement → code review → security review. A spec cannot opt out of a step: the workflow, not the spec's author, decides which checks guard the code.

Steps of a spec target share the spec branch as code state; suite-level steps share the suite branch.

## Step fields

| Field | Values | Meaning |
| --- | --- | --- |
| `id` | string, unique in the workflow | Names the step, for example as an `on_error` target |
| `kind` | `agent`, `script`, `system`, `human` | Who executes the step (see [the run engine](run-engine.md), stage 3) |
| `agent` | agent name | For `agent` steps: the project agent that runs it |
| `thinking` | `off`, `low`, `medium`, `high`, `max` | For `agent` steps: overrides the agent's default thinking level for the step's tasks |
| `command` | shell string | Required for `script` steps, and only allowed on them: run with `sh -c` from the workspace root |
| `image` | sandbox image, pinned | For `script` steps: overrides the repository's default sandbox image, for example a scanner's own image |
| `docker` | boolean, default `false` | For `script` steps: gives the task Docker access, with no project setting needed. The entry check refuses the run if the deployment does not offer Docker access |
| `setup` | boolean, default `true` | For `agent` and `script` steps: `setup: false` skips the repository's [setup command](run-engine.md#dependency-setup), for a step that only reads the code or whose image lacks the toolchain. `system` and `human` steps reject the field |
| `timeout` | duration | For `script` steps (default `30m`, capped by the sandbox quotas) and `human` steps (no default: the gate waits). When it expires, the task fails |
| `blocking` | boolean | When the step fails with no retries left, the flow stops for that spec target or run until it succeeds or a human decides. A non-blocking step that fails lets the flow continue, and its failure is shown in the suite PR description. `human` steps are always blocking: the engine rejects `blocking: false` on them |
| `on_error` | step `id` | Step to loop back to when this step fails (see [Failures and loop-backs](#failures-and-loop-backs)) |
| `retries` | `1` to `10`, default `1` | Maximum number of loop-backs this step can trigger |
| `when` | `always` (default), `on_error` | An `on_error` step is skipped in the normal flow and only runs when a loop-back reaches it |
| `commits` | boolean, default `true` | For `agent` steps: with `commits: false`, the agent can only report (a reviewer, for example) and the engine pushes nothing from its tasks. `system` and `human` steps never commit, and neither do `script` steps, which reject the field |

An `agent` step can override the thinking level of its agent (`thinking`), but never its model.

A `script` step's command gets a fixed set of environment variables: `LEAF_STEP_ID`, `LEAF_LEVEL` (`spec` or `suite`), `LEAF_BRANCH`, `LEAF_SPEC_ID` and `LEAF_SPEC_DIR` (spec level only), and `LEAF_REPORT`, the path of an optional findings file (SARIF, for example). It receives no earlier reports and no secrets, and the step has no `env` field: a step that needs context is an `agent` step.

## Failures and loop-backs

`on_error` and `blocking` are independent: `on_error` says how to try to fix a failure, `blocking` says whether to stop when retries are exhausted.

- **Loop-back**: `on_error` names an earlier step of the same level and phase: spec-level to spec-level for the same spec target, `suite.before` to `suite.before`, `suite.after` to `suite.after`, `suite.rework` to `suite.rework`. The task it creates receives the failing task's error report (test output, CI logs, review findings…) as input.
- **Retry counters**: the counter belongs to the failing step and is kept per spec target (spec-level) or per run (suite-level). A new run starts at zero, so does each rework, and each step keeps its own counter even when several steps loop back to the same target.
- **`when: on_error` steps**: skipped in the normal flow, with no task or session, and the skip is audited. When a loop-back reaches one, it runs, then the flow continues in order, so the failing step runs again. To fix a `suite.after` failure, the workflow therefore adds its own `when: on_error` agent step on the suite branch, before the check.
- **Merge with main**: an optional `suite.merge` block, with the same `on_error` and `retries` rules, handles conflicts when the engine merges main into the suite branch ([stage 5](run-engine.md)). Its `on_error` names a `when: on_error` agent step of `suite.after`.
- **Merge stage**: the fixed merge stage ([stage 4](run-engine.md)) takes an optional `spec.merge` block with the same `on_error` and `retries` rules, its `on_error` naming a spec-level step. CI stays an engine gate, though a workflow may add an earlier `system` step that waits for CI for faster feedback, or a `script` step that runs the same checks in a sandbox.

## Ordering and parallelism

- **Between specs**: the order comes from `depends_on`, worked out by the engine. A workflow only orders the steps within one spec or one run.
- **`spec.max_parallel`** caps how many spec targets of a run run at once: `1` when omitted (one after another), at most `10`. Ready spec targets (dependencies merged) start in dependency order, ties broken by spec id, and project quotas can lower the effective limit.
- **Splitting a spec** into smaller pieces, when needed, is itself a step, for example a `plan` step with its own agent, whose plan is its task report: validated specs never change.

## Reports and sessions

Every task ends with a **report**, stored by the engine and never committed. An agent delivers it by calling [`submit_report`](agents.md#synchronization-with-the-core). It holds:

- the status,
- a summary,
- optional findings,
- the `sessionId` of the session that produced it: the task's last session when it had several, the earlier ones staying listed on the task. `system` and `human` tasks have no session, so their reports carry no `sessionId`. Neither do `script` tasks: their summary holds the command, its exit code and the tail of its combined output (the last 200 lines, up to 64 KB), and their findings are read from the `LEAF_REPORT` file when the command writes one.

A new `agent` task receives, in this order:

1. what triggered it, if anything: the failing task's report for a loop-back, the review for a rework, or the note of the human who retries,
2. the latest report of each other step of the same spec target, in full. A suite-level task gets the latest report of every step of the run and of each of its spec targets,
3. a list of the older attempts, one line each (step, attempt, status), which the agent can read on request.

It also receives the note of the human who started the run, if there is one. The older attempts are not passed in full because they mostly describe problems already fixed. [Agents](agents.md#input) says how this input is handed to the agent.

Reports are a summary, not a replacement:

- **Transcripts**: the full transcript of every session, and the full command output of every `script` task, is stored and kept at least until the run ends (suite PR merged or closed), then follows the organization's retention setting. Deleting it never removes audit entries.
- **Access**: humans consult sessions and script outputs in the UI and API. An agent can read the reports, sessions and script outputs of earlier tasks of its own run on request, never those of another run or of a conversation, through a read-only MCP tool, but only reports are passed to it by default.

## Storage and versioning

- **Location**: the workflow lives in the repository as `.leaf/workflow.yaml`. It is read from the main branch at the entry check, never from a suite or spec branch. The engine refuses to push any agent change to `.leaf/`, so humans change it through a normal PR.
- **Explicit `version`**: a change to the file is ignored until the `version` changes.
- **Frozen versions**: the engine freezes the first content it accepts for each `version`. Different content under a registered `version` is ignored, with a warning shown on the repository, and a `version` lower than the highest registered one is rejected.
- **Pinned per run**: each run records, at its entry check, the workflow version it uses, so editing a workflow never affects a running run. It applies to runs started afterwards, including a retry run.

## Validation

A new `version` is validated at load time, when first seen. The engine rejects it unless:

- every step's `on_error` points backward, within the same level and phase,
- `spec.merge.on_error` names a spec-level step, and `suite.merge.on_error` a `when: on_error` agent step of `suite.after`,
- every `when: on_error` step is the target of an `on_error`,
- `retries` is at most `10`,
- `spec.max_parallel` is at most `10`,
- every `human` step is blocking,
- no `system` or `human` step sets `setup`,
- every `script` step has a `command`, and sets no `agent`, `thinking` or `commits`,
- every named agent is configured in the project,
- step `id`s are unique.

If it is invalid, the entry check refuses to start with a generic error saying the workflow configuration is invalid, and no earlier version is used instead.
