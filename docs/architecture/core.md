# The core

[← Architecture overview](../../ARCHITECTURE.md)

The core does only six things, and every module and plugin goes through it to do them. It must stay small, stable and strictly versioned (semver on its interfaces).

| Service | Role | Proposed choice |
| --- | --- | --- |
| Identity and SSO | OIDC and SAML login, SCIM provisioning, service accounts for agents | Native OIDC + SAML via Dex or Keycloak as an option |
| Authorization | RBAC per organization, project and module; fine-grained policies (who can run which agent on which repository) | RBAC model + policy engine (OPA/Cedar) |
| Audit | Append-only log of every mutation and every agent action (tool called, file modified, command), with the human identity that triggered it | Hash-chained table + SIEM export (OTLP, syslog, S3) |
| Event bus | All modules and plugins communicate through typed events (`ticket.ready`, `run.finished`, `pr.merged`) | Locally: in-process; on K8s: NATS JetStream |
| Run engine | Lifecycle of each run and rules no module or plugin can bypass (see [The run engine](#the-run-engine)); durable execution: crash recovery, timeouts, retries, human approvals | Temporal or Restate; Postgres table for the MVP |
| Secrets | Encrypted vault (AES-256-GCM), on-the-fly injection on the proxy side or use by the core itself (SCM credential for pushes, registry credentials), never in the sandbox | Native + Vault, AWS/GCP Secret Manager backends |

On top sits a single **public API** (REST + OpenAPI, plus an SSE or WebSocket stream for real time) serving the UI, the CLI and third-party integrations. Nothing bypasses the API: that is what makes the audit reliable.

## The run engine

The run lifecycle lives in the core because its rules are product and security guarantees: a plugin must not be able to bypass them. The engine, however, contains no strategy: what happens during a run is described by the repository's **workflow**, a declarative YAML file of steps, and each step names an **agent** configured by the project from a profile of an **agent catalog** (see [Workflows and agents](#workflows-and-agents)).

Specs are never implemented one at a time: they are grouped into a **suite**. Starting a suite starts one **run** per repository its specs target: a run is one implementation attempt of a suite in one repository, and the runs of a suite are fully independent (a block or failure in one never stops another). For each run, the engine always goes through the same stages:

1. **Entry check**: via `SpecStore`, it checks that every spec of the suite is `validated` and not flagged as drifted, and that every dependency outside the suite is `implemented`. It also checks that every sandbox image the run needs has passed its scan, and that the project's isolation level can provide Docker access to every agent that has it and to every `script` step with `docker: true`. Otherwise, it refuses to start, with the reason. Spec links to documents that no longer exist are flagged, without blocking.
2. **Branches**: via `ScmProvider`, in the run's repository, it creates `suite/<name>` from the main branch. Each `spec/<id>` branch is created later, when its spec target starts, from the current state of `suite/<name>`, so it already contains the specs merged before it. The first commit of each spec branch is the spec, under the service account and before any agent action.
3. **Execution**: it runs the workflow. Suite-level steps run once per run, in two phases: `suite.before` steps run before any spec-level step, and `suite.after` steps run once every spec branch of the run has merged into the suite branch (stage 4). Spec-level steps run for each spec target of the run, in the order given by `depends_on` (a dependency inside the suite only orders spec targets of the same repository: it is met once it has merged into the run's suite branch; between specs that share no repository it orders nothing, since the validated spec is the contract and the agent can read the other repository through the read-only MCP tool). Each execution of a step is a **task**:
   - `agent` steps run in a sandbox, in one or more **sessions**, via `AgentHarness`. An agent always acts on a single repository, and the engine enforces the sandbox quotas, while the LLM gateway enforces the token budgets of the project and organization. When the agent needs a human decision, or the LLM gateway refuses calls because the project's or organization's token budget has run out, the task becomes `awaiting_human`: the session is suspended with its sandbox kept alive, then resumed where it stopped (see [Agent sandboxing](deployment.md#agent-sandboxing)), for instance once the budget is raised. The agent only commits; the run engine pushes its commits to the spec branch with the SCM credential, which never enters the sandbox (see [Push](deployment.md#push)).
   - `script` steps run a fixed shell `command` in a sandbox, with no agent and no session (tests, a linter, a scanner…). Each task gets one sandbox of its own, started for the task and destroyed when the command exits, holding a fresh checkout of the task's branch at its current head (`spec/<id>` at spec level, `suite/<name>` at suite level). The command runs with `sh -c` from the workspace root. Exit code `0` makes the task `succeeded`. Any other exit code, an expired `timeout` or a sandbox crash makes it `failed`, and the normal failure rules apply. A script never commits: anything it changes in the workspace is discarded. Its sandbox follows the same rules as an agent's (quotas, network rules, read-only document space, no secrets), with Docker access only when the step sets `docker: true`, and quotas and audit entries are recorded on the task. Workflows define scripts inline: plugins cannot add any.
   - `system` steps are done by the engine itself, with no sandbox (wait for CI…). Only the core provides `system` steps: plugins cannot add any.
   - `human` steps are approval gates: any human of the project can approve or reject, with no role assignment, and the audit trail records who decided. Approval makes the task `succeeded`; rejection makes it `failed`, its comment becoming the task's report, so the normal failure rules apply (for example `on_error: implement` with the comment as input). An optional `timeout` (for example `72h`) fails the task when it expires; by default the gate waits. At spec level a `human` step gates one spec target; in `suite.before` or `suite.after` it gates the whole run.

   A step can be blocking, and can loop back to an earlier step of the same list on error; a loop-back creates a new task, which receives the failing task's error report as input, so every attempt keeps its own audit trail. Each loop-back is capped by the failing step's `retries`. When a step fails, the engine applies, in order: if it has `on_error` and retries left, loop back; else if it is blocking, the task becomes `awaiting_human` and the flow stops for that spec target or run until a human retries, overrides or aborts; else the flow continues and the failure is recorded on the task and shown in the suite PR description.
4. **Merge into the suite**: once a spec target's tasks are done and CI passes, its spec branch merges automatically into the suite branch, with no human review, and the spec target becomes `awaiting_review`. CI is an engine gate that no workflow can remove. If CI fails or the merge conflicts, the engine first merges `suite/<name>` into the spec branch, so the conflict lands in a workspace and never on the suite branch, then applies the workflow's `spec.merge.on_error` loop-back, with the CI logs or conflict report as input, up to `spec.merge.retries`. The merge is always blocking: when retries run out, or with no `spec.merge` declared, the spec target waits for a human.
5. **Suite PR**: once every spec target of the run is `awaiting_review` and the `suite.after` steps are done, it has `ScmProvider` open the run's PR, from `suite/<name>` to the main branch, without waiting for the runs of other repositories. Suite PRs are the only human code-review point: fewer PRs than one per spec, each one larger. A merged PR makes its spec targets `merged`; a PR closed without merging makes them `rejected`, without affecting other repositories, so a spec can end up partially merged. A new run of the same suite in that repository retries only its `rejected` targets: it deletes and recreates `suite/<name>` from the main branch and puts those targets back to `pending`. If the fix requires changing a spec, a new spec that `supersedes` it is written, in a new suite, since validated specs never change.

Nothing outside the workflow and the engine's own gates can block a run: there are no blocking hooks. A check that must be able to block is a workflow step.

The run engine is the only source of truth for a run's state. Docker or Kubernetes are only executors: no run state is stored anywhere else (no Kubernetes custom resource).

Spec state remains owned by the Specs & tickets module, which the core queries through the `SpecStore` interface. `SpecStore` is internal, not an extension point: no plugin can replace it. It is distinct from `TrackerProvider`, the extension point that plugins implement to sync with external trackers (Jira, Linear, SCM issues).

## Workflows and agents

A run's strategy comes from two pieces of configuration: a **workflow**, which lists the steps of a run, and **agents**, which carry out its `agent` steps.

### Workflows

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
      command: npm ci && npm run test:integration
      timeout: 45m
      blocking: true
      on_error: fix-integration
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

#### Levels and phases

Steps are declared at two levels:

- **Suite-level** steps run once per run (so once per repository), in one of two phases:
  - `before`: after the branches are created, before any spec-level step.
  - `after`: once every spec branch of the run has merged into the suite branch, before the suite PR opens, for example integration tests on the suite branch.

  A suite-level `agent` step works on the run's `suite/<name>` branch.
- **Spec-level** steps run for each spec target of the run, all of them, for example implement → code review → security review. A spec cannot opt out of a step: the workflow, not the spec's author, decides which checks guard the code.

Steps of a spec target share the spec branch as code state; suite-level steps share the suite branch.

#### Step fields

| Field | Values | Meaning |
| --- | --- | --- |
| `id` | string, unique in the workflow | Names the step, for example as an `on_error` target |
| `kind` | `agent`, `script`, `system`, `human` | Who executes the step (see [the run engine](#the-run-engine), stage 3) |
| `agent` | agent name | For `agent` steps: the project agent that runs it |
| `command` | shell string | Required for `script` steps, and only allowed on them: run with `sh -c` from the workspace root |
| `image` | sandbox image, pinned | For `script` steps: overrides the repository's default sandbox image, for example a scanner's own image |
| `docker` | boolean, default `false` | For `script` steps: gives the task Docker access, with no project setting needed. The entry check refuses the run if the project's isolation level cannot provide it |
| `timeout` | duration | For `script` steps (default `30m`, capped by the sandbox quotas) and `human` steps (no default: the gate waits). When it expires, the task fails |
| `blocking` | boolean | When the step fails with no retries left, the flow stops for that spec target or run until it succeeds or a human decides. A non-blocking step that fails lets the flow continue, and its failure is shown in the suite PR description. `human` steps are always blocking: the engine rejects `blocking: false` on them |
| `on_error` | step `id` | Step to loop back to when this step fails (see [Failures and loop-backs](#failures-and-loop-backs)) |
| `retries` | `1` to `10`, default `1` | Maximum number of loop-backs this step can trigger |
| `when` | `always` (default), `on_error` | An `on_error` step is skipped in the normal flow and only runs when a loop-back reaches it |
| `commits` | boolean, default `true` | For `agent` steps: with `commits: false`, the agent can only report (a reviewer, for example) and the engine pushes nothing from its tasks. `system` and `human` steps never commit, and neither do `script` steps, which reject the field |

An `agent` step can also override the thinking level of its agent, but not its model.

A `script` step's command gets a fixed set of environment variables: `LEAF_STEP_ID`, `LEAF_LEVEL` (`spec` or `suite`), `LEAF_BRANCH`, `LEAF_SPEC_ID` and `LEAF_SPEC_DIR` (spec level only), and `LEAF_REPORT`, the path of an optional findings file (SARIF, for example). It receives no earlier reports and no secrets, and the step has no `env` field: a step that needs context is an `agent` step.

#### Failures and loop-backs

`on_error` and `blocking` are independent: `on_error` says how to try to fix a failure, `blocking` says whether to stop when retries are exhausted.

- **Loop-back**: `on_error` names an earlier step of the same level and phase: spec-level to spec-level for the same spec target, `suite.before` to `suite.before`, `suite.after` to `suite.after`. The task it creates receives the failing task's error report (test output, CI logs, review findings…) as input.
- **Retry counters**: the counter belongs to the failing step and is kept per spec target (spec-level) or per run (suite-level). A new run starts at zero, and each step keeps its own counter even when several steps loop back to the same target.
- **`when: on_error` steps**: skipped in the normal flow, with no task or session, and the skip is audited. When a loop-back reaches one, it runs, then the flow continues in order, so the failing step runs again. To fix a `suite.after` failure, the workflow therefore adds its own `when: on_error` agent step on the suite branch, before the check.
- **Merge stage**: the fixed merge stage ([stage 4](#the-run-engine)) takes an optional `spec.merge` block with the same `on_error` and `retries` rules, its `on_error` naming a spec-level step. CI stays an engine gate, though a workflow may add an earlier `system` step that waits for CI for faster feedback, or a `script` step that runs the same checks in a sandbox.

#### Ordering and parallelism

- **Between specs**: the order comes from `depends_on`, worked out by the engine. A workflow only orders the steps within one spec or one run.
- **`spec.max_parallel`** caps how many spec targets of a run run at once: `1` when omitted (one after another), at most `10`. Ready spec targets (dependencies merged) start in dependency order, ties broken by spec id, and project quotas can lower the effective limit.
- **Splitting a spec** into smaller pieces, when needed, is itself a step, for example a `plan` step with its own agent, whose plan is its task report: validated specs never change.

#### Reports and sessions

Every task ends with a **report**, stored by the engine and never committed. It holds:

- the status,
- a summary,
- optional findings,
- the `sessionId` of the session that produced it: the task's last session when it had several, the earlier ones staying listed on the task. `system` and `human` tasks have no session, so their reports carry no `sessionId`. Neither do `script` tasks: their summary holds the command, its exit code and the tail of its combined output (the last 200 lines, up to 64 KB), and their findings are read from the `LEAF_REPORT` file when the command writes one.

A new task receives the reports of the earlier tasks of the same spec target, or of its run for suite-level steps, which also see the reports of the run's spec targets.

Reports are a summary, not a replacement:

- **Transcripts**: the full transcript of every session, and the full command output of every `script` task, is stored and kept at least until the run ends (suite PR merged or closed), then follows the organization's retention setting. Deleting it never removes audit entries.
- **Access**: humans consult sessions and script outputs in the UI and API. An agent can read the sessions and script outputs of earlier tasks of its own run on request, through a read-only MCP tool, but only reports are passed to it by default.

#### Storage and versioning

- **Location**: the workflow lives in the repository as `.leaf/workflow.yaml`. It is read from the main branch at the entry check, never from a suite or spec branch. The engine refuses to push any agent change to `.leaf/`, so humans change it through a normal PR.
- **Explicit `version`**: a change to the file is ignored until the `version` changes.
- **Frozen versions**: the engine freezes the first content it accepts for each `version`. Different content under a registered `version` is ignored, with a warning shown on the repository, and a `version` lower than the highest registered one is rejected.
- **Pinned per run**: each run records, at its entry check, the workflow version it uses, so editing a workflow never affects a running run. It applies to runs started afterwards, including a retry run.

#### Validation

A new `version` is validated at load time, when first seen. The engine rejects it unless:

- every `on_error` points backward, within the same level and phase,
- every `when: on_error` step is the target of an `on_error`,
- `retries` is at most `10`,
- `spec.max_parallel` is at most `10`,
- every `human` step is blocking,
- every `script` step has a `command`, and sets no `agent`, `thinking` or `commits`,
- every named agent is configured in the project,
- step `id`s are unique.

If it is invalid, the entry check refuses to start with a generic error saying the workflow configuration is invalid, and no earlier version is used instead.

### Agents

An **agent** always acts on a single repository; it can read the other repositories of the suite only through a read-only MCP tool. It is a profile from an **agent catalog**, configured for one project.

#### Agent catalog

A git repository, loaded by the core at startup, that holds agent profiles and their skills.

- **Content**: a profile contains only the raw profile (system prompt and instructions) and its skills; no harness, model, thinking level, sandbox image or MCP tools.
- **Versioning**: profiles are versioned as code and reviewed like any other code; changing the catalog requires restarting the core.
- **Base catalog**: LEAF ships a base catalog as a separate repository. Which catalog fits depends on the workflow: a prototype doesn't need the reviewer agents (code, security, accessibility) that production work does.
- **Not a project repository**: specs never target a catalog.

#### Project configuration

The project chooses one agent harness for all its agents. For each agent, it sets:

- a name that is unique in the project (several agents can share one profile),
- the model,
- a default thinking level,
- MCP tools,
- Docker access,
- optionally, a sandbox image that overrides the repository's.

Agents have no budget of their own: token budgets are set per organization and per project, and the LLM gateway enforces them.

The project configuration keeps a version history of each agent's system prompt: when the catalog publishes a new profile version, the agent updates automatically, and earlier versions stay available to return to. Since a profile can change between runs, each run records, when it starts, the exact settings of every agent it uses (profile version, harness and project settings). A later change to the harness or to an agent only affects later runs, and a suspended session always resumes with the harness that started it.

#### Identity

An agent has none of its own. Its commits and actions are recorded under the service account, together with the human who started the run.

#### Harnesses and thinking level

An agent harness drives a tool (Claude Code, Codex…) and is not an agent; the model and the thinking level are settings of the agent.

- **Shared scale**: the thinking level uses a scale shared by all harnesses (`off`, `low`, `medium`, `high`, `max`; `off` by default), and each harness translates it into its tool's own setting.
- **Fallback**: when the model does not support the requested level, the harness falls back to the nearest level it supports (`off` if it has none), and the session records the level it actually used, so a model change never breaks a workflow.
