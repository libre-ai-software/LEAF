# Architecture — LEAF: Libre Extensible Agentic Forge

Dec 4, 2026 · @Xavier

## Vision and principles

LEAF (Libre Extensible Agentic Forge) is a 100% MIT-licensed orchestration platform for coding agents, where the spec is the central object: a ticket carries a specification, agents execute it in isolated sandboxes, and every action is traced. It runs on a workstation via Docker and scales out on Kubernetes without code changes.

- **Fully MIT**: SSO, audit, RBAC and integrations are part of the core, not of an enterprise edition. This is the difference from OpenHands, Coder or Archestra.
- **Small core, everything else in modules**: the core knows nothing about GitHub, Jira or Claude Code. It exposes interfaces that modules implement.
- **The spec is the source of truth**: ticket → spec → suite → tasks → code → PR, with a traceable link at each step.
- **Agnostic**: SCM (GitHub, GitLab, Bitbucket, Gitea), agent (Claude Code, Codex, OpenCode, in-house agent), model (API or self-hosted).
- **Zero trust toward the agent**: it never holds the LLM or SCM secrets, has no network access by default, and every write goes through a PR.
- **Same code, two topologies**: a single process with SQLite for local use, separate services with Postgres and a message queue on K8s.
- **A single language**: TypeScript from the core to the UI, SDK and Kubernetes integration included.

## Overview

Four layers: interfaces, core, modules and execution. Agents never directly touch secrets or external services: everything goes through the egress proxy.

```mermaid
flowchart TB
  subgraph IF["Interfaces"]
    direction LR
    UI["Web UI"]
    CLI["CLI"]
    EXT["Third-party integrations"]
  end

  API["Public API<br/>REST + OpenAPI · SSE / WebSocket"]

  subgraph CORE["Core"]
    direction LR
    ID["Identity and SSO"]
    AUTHZ["Authorization"]
    AUDIT["Audit"]
    BUS["Event bus"]
    RUNS["Run engine"]
    SEC["Secrets"]
  end

  subgraph MOD["Base modules"]
    direction LR
    SPECS["Specs & tickets<br/>SpecStore · TrackerProvider"]
    DOCS["Documents<br/>DocumentStore"]
    WS["Code workspace<br/>WorkspaceProvider"]
    SCM["SCMs<br/>ScmProvider"]
    AGT["Agent harnesses<br/>AgentHarness"]
    LLM["LLM gateway<br/>ModelProvider"]
    OBS["Observability<br/>Exporter"]
  end

  subgraph EXE["Execution"]
    direction LR
    SB["Ephemeral sandboxes<br/>container · gVisor · Kata"]
    PX["Egress proxy<br/>credential injection"]
    DS["Document spaces<br/>shared folders"]
  end

  EXTS["External services<br/>SCMs · trackers · LLM providers"]

  IF --> API --> CORE
  CORE <--> MOD
  CORE --> EXE
  SB --> PX --> EXTS
  SB -. read-only .-> DS

  classDef focus fill:#ffe6b3,stroke:#d48a00,stroke-width:2px
  class SPECS focus
```

The Specs & tickets module (highlighted) is the functional heart of the product; the others are replaceable building blocks behind the core's interfaces.

## The core

The core does only six things, and every module goes through it to do them. It must stay small, stable and strictly versioned (semver on its interfaces).

| Service | Role | Proposed choice |
| --- | --- | --- |
| Identity and SSO | OIDC and SAML login, SCIM provisioning, service accounts for agents | Native OIDC + SAML via Dex or Keycloak as an option |
| Authorization | RBAC per organization, project and module; fine-grained policies (who can run which agent on which repository) | RBAC model + policy engine (OPA/Cedar) |
| Audit | Append-only log of every mutation and every agent action (tool called, file modified, command), with the human identity that triggered it | Hash-chained table + SIEM export (OTLP, syslog, S3) |
| Event bus | All modules communicate through typed events (`ticket.ready`, `run.finished`, `pr.merged`) | Locally: in-process; on K8s: NATS JetStream |
| Run engine | Lifecycle of each run and rules no module can bypass (see below); durable execution: crash recovery, timeouts, retries, human approvals | Temporal or Restate; Postgres table for the MVP |
| Secrets | Encrypted vault (AES-256-GCM), on-the-fly injection on the proxy side or use by the core itself (SCM credential for pushes, registry credentials), never in the sandbox | Native + Vault, AWS/GCP Secret Manager connectors |

On top sits a single **public API** (REST + OpenAPI, plus an SSE or WebSocket stream for real time) serving the UI, the CLI and third-party integrations. Nothing bypasses the API: that is what makes the audit reliable.

### The run engine

The run lifecycle lives in the core because its rules are product and security guarantees: a third-party module must not be able to bypass them. The engine, however, contains no strategy: what happens during a run is described by the repository's **workflow**, a declarative YAML file of steps, and each step names an **agent** configured by the project from a profile of an **agent catalog** (see [Workflows and agents](#workflows-and-agents)).

Specs are never implemented one at a time: they are grouped into a **suite**. Starting a suite starts one **run** per repository its specs target: a run is one implementation attempt of a suite in one repository, and the runs of a suite are fully independent (a block or failure in one never stops another). For each run, the engine always goes through the same stages:

1. **Entry check**: via `SpecStore`, it checks that every spec of the suite is `validated` and not flagged as drifted, and that every dependency outside the suite is `implemented`. It also checks that every sandbox image the run needs has passed its scan, and that the project's isolation level can provide Docker access to every agent that has it. Otherwise, it refuses to start, with the reason. Spec links to documents that no longer exist are flagged, without blocking.
2. **Branches**: via `ScmProvider`, in the run's repository, it creates `suite/<name>` from the main branch. Each `spec/<id>` branch is created later, when its spec target starts, from the current state of `suite/<name>`, so it already contains the specs merged before it. The first commit of each spec branch is the spec, under the service account and before any agent action.
3. **Execution**: it runs the workflow. Suite-level steps run once per run, in two phases: `suite.before` steps run before any spec-level step, and `suite.after` steps run once every spec branch of the run has merged into the suite branch (stage 4). Spec-level steps run for each spec target of the run, in the order given by `depends_on` (a dependency inside the suite only orders spec targets of the same repository: it is met once it has merged into the run's suite branch; between specs that share no repository it orders nothing, since the validated spec is the contract and the agent can read the other repository through the read-only MCP tool). Each execution of a step is a **task**:
   - `agent` steps run in a sandbox, in one or more **sessions**, via `AgentHarness`. An agent always acts on a single repository, and the engine enforces the sandbox quotas, while the LLM gateway enforces the token budgets of the project and organization. When the agent needs a human decision, or the LLM gateway refuses calls because the project's or organization's token budget has run out, the task becomes `awaiting_human`: the session is suspended with its sandbox kept alive, then resumed where it stopped (see [Agent sandboxing](#agent-sandboxing)), for instance once the budget is raised. The agent only commits; the run engine pushes its commits to the spec branch with the SCM credential, which never enters the sandbox (see [Push](#push)).
   - `system` steps are done by the engine or a module (wait for CI, run a scanner…).
   - `human` steps are approval gates: any human of the project can approve or reject, with no role assignment, and the audit trail records who decided. Approval makes the task `succeeded`; rejection makes it `failed`, its comment becoming the task's report, so the normal failure rules apply (for example `on_error: implement` with the comment as input). An optional `timeout` (for example `72h`) fails the task when it expires; by default the gate waits. At spec level a `human` step gates one spec target; in `suite.before` or `suite.after` it gates the whole run.

   A step can be blocking, and can loop back to an earlier step of the same list on error; a loop-back creates a new task, which receives the failing task's error report as input, so every attempt keeps its own audit trail. Each loop-back is capped by the failing step's `retries`. When a step fails, the engine applies, in order: if it has `on_error` and retries left, loop back; else if it is blocking, the task becomes `awaiting_human` and the flow stops for that spec target or run until a human retries, overrides or aborts; else the flow continues and the failure is recorded on the task and shown in the suite PR description.
4. **Merge into the suite**: once a spec target's tasks are done and CI passes, its spec branch merges automatically into the suite branch, with no human review, and the spec target becomes `awaiting_review`. CI is an engine gate that no workflow can remove. If CI fails or the merge conflicts, the engine first merges `suite/<name>` into the spec branch, so the conflict lands in a workspace and never on the suite branch, then applies the workflow's `spec.merge.on_error` loop-back, with the CI logs or conflict report as input, up to `spec.merge.retries`. The merge is always blocking: when retries run out, or with no `spec.merge` declared, the spec target waits for a human.
5. **Suite PR**: once every spec target of the run is `awaiting_review` and the `suite.after` steps are done, it has `ScmProvider` open the run's PR, from `suite/<name>` to the main branch, without waiting for the runs of other repositories. Suite PRs are the only human code-review point: fewer PRs than one per spec, each one larger. A merged PR makes its spec targets `merged`; a PR closed without merging makes them `rejected`, without affecting other repositories, so a spec can end up partially merged. A new run of the same suite in that repository retries only its `rejected` targets: it deletes and recreates `suite/<name>` from the main branch and puts those targets back to `pending`. If the fix requires changing a spec, a new spec that `supersedes` it is written, in a new suite, since validated specs never change.

Nothing outside the workflow and the engine's own gates can block a run: there are no blocking hooks. A check that must be able to block is a `system` step, which a module can provide.

The run engine is the only source of truth for a run's state. Docker or Kubernetes are only executors: no run state is stored anywhere else (no Kubernetes custom resource).

Spec state remains owned by the Specs & tickets module, which the core queries through the `SpecStore` interface. It is distinct from `TrackerProvider`, which is reserved for synchronization with external trackers (Jira, Linear, SCM issues).

### Workflows and agents

A **workflow** is a fixed, declarative YAML configuration of the steps of a run, set per repository (there is no project-level workflow and no inheritance between levels), at two levels:

- **Suite-level** steps run once per run (so once per repository), in one of two phases: `before` (after the branches are created, before any spec-level step) or `after` (once every spec branch of the run has merged into the suite branch, before the suite PR opens), for example integration tests on the suite branch. A suite-level `agent` step works on the run's `suite/<name>` branch.
- **Spec-level** steps run for each spec target of the run, all of them: a spec cannot opt out of a step, since the workflow, not the spec's author, decides which checks guard the code, for example implement → code review → security review.

Each step has a kind (`agent`, `system` or `human`); an `agent` step names its agent. A step can be marked `blocking`, meaning the flow stops for that spec target or run until it succeeds or a human decides; a non-blocking step that fails lets the flow continue, and its failure is shown in the suite PR description. `human` steps are always blocking: the engine rejects `blocking: false` on them. A step can also name a step to loop back to on error (`on_error`), with `retries`, the maximum number of loop-backs it can trigger: `1` when omitted, at most `10`, which the engine enforces at load time. The retry counter belongs to the failing step and is kept per spec target (spec-level) or per run (suite-level): a new run starts at zero, and each step keeps its own counter even when several steps loop back to the same target. `on_error` and `blocking` are independent: `on_error` says how to try to fix a failure, `blocking` says whether to stop when retries are exhausted. A loop-back stays within its own list: `on_error` names an earlier step of the same level and phase (spec-level to spec-level for the same spec target, `suite.before` to `suite.before`, `suite.after` to `suite.after`). The task it creates receives the failing task's error report (test output, CI logs, review findings…) as input. A step marked `when: on_error` (default `always`) is skipped in the normal flow, with no task or session, and the skip is audited: it only runs when a loop-back reaches it, after which the flow continues in order, so the failing step runs again. To fix a `suite.after` failure, the workflow therefore adds its own `when: on_error` agent step on the suite branch, before the check. The engine rejects a workflow at load time if an `on_error` points forward or to another level or phase, or if a `when: on_error` step is the target of no `on_error`. `spec.max_parallel` caps how many spec targets of a run run at once: `1` when omitted (one after another), at most `10`, enforced at load time; ready spec targets (dependencies merged) start in dependency order, ties broken by spec id, and project quotas can lower the effective limit. The fixed merge stage (stage 4) takes an optional `spec.merge` block with the same `on_error` and `retries` rules, its `on_error` naming a spec-level step; CI stays an engine gate, though a workflow may add an earlier `system` step that waits for CI for faster feedback. The order between specs comes from `depends_on`, worked out by the engine; a workflow only orders the steps within one spec or one run. Splitting a spec into smaller pieces, when needed, is itself a step, for example a `plan` step with its own agent, whose plan is its task report: validated specs never change. Steps of a spec target share the spec branch as code state (suite-level steps share the suite branch), and every task ends with a **report** (status, summary, optional findings, and the `sessionId` of the session that produced it: the task's last session when it had several, the earlier ones staying listed on the task; `system` and `human` tasks have no session, so their reports carry no `sessionId`), stored by the engine and never committed. A new task receives the reports of the earlier tasks of the same spec target, or of its run for suite-level steps, which also see the reports of the run's spec targets. Reports are a summary, not a replacement: the full transcript of every session is stored and kept at least until the run ends (suite PR merged or closed), then follows the organization's retention setting, and deleting it never removes audit entries. Humans consult sessions in the UI and API; an agent can read the sessions of earlier tasks of its own run on request, through a read-only MCP tool, but only reports are passed to it by default. An `agent` step with `commits: false` (default `true`) can only report, for example a reviewer: the engine pushes nothing from its tasks; `system` and `human` steps never commit. A workflow cannot remove the engine's rules (entry check, spec committed first, service account, quotas, suite PRs). A workflow carries an explicit `version`: a change to its file is ignored until the `version` changes. Each run records, at its entry check, the workflow version it uses, so editing a workflow never affects a running run; it applies to runs started afterwards, including a retry run. The workflow lives in the repository as `.leaf/workflow.yaml` and is read from the main branch at the entry check, never from a suite or spec branch; the engine refuses to push any agent change to `.leaf/`, so humans change it through a normal PR. The engine freezes the first content it accepts for each `version`: different content under a registered `version` is ignored, with a warning shown on the repository, and a `version` lower than the highest registered one is rejected. A new `version` is validated when first seen (`on_error` only backward within the same level and phase, every `when: on_error` step targeted, `retries` at most 10, `spec.max_parallel` at most 10, `human` steps blocking, every named agent configured in the project, unique step `id`s); if it is invalid, the entry check refuses to start with a generic error saying the workflow configuration is invalid, and no earlier version is used instead.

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
      kind: system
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

An **agent** always acts on a single repository; it can read the other repositories of the suite only through a read-only MCP tool. It is a profile from an **agent catalog**, configured for one project:

- **Agent catalog**: a git repository, loaded by the core at startup, that holds agent profiles and their skills. A profile contains only the raw profile (system prompt and instructions) and its skills; no harness, model, thinking level, sandbox image or MCP tools. Profiles are versioned as code and reviewed like any other code; changing the catalog requires restarting the core. LEAF ships a base catalog as a separate repository. Which catalog fits depends on the workflow: a prototype doesn't need the reviewer agents (code, security, accessibility) that production work does. A catalog is not a project repository: specs never target it.
- **Project configuration**: the project chooses one agent harness for all its agents. For each agent, it adds a name that is unique in the project (several agents can share one profile), the model, a default thinking level, MCP tools, Docker access and, optionally, a sandbox image that overrides the repository's. Agents have no budget of their own: token budgets are set per organization and per project, and the LLM gateway enforces them. An `agent` step can override the thinking level of its agent, but not its model. It keeps a version history of each agent's system prompt: when the catalog publishes a new profile version, the agent updates automatically, and earlier versions stay available to return to. Since a profile can change between runs, each run records, when it starts, the exact settings of every agent it uses (profile version, harness and project settings). A later change to the harness or to an agent only affects later runs, and a suspended session always resumes with the harness that started it.
- **Identity**: an agent has none of its own. Its commits and actions are recorded under the service account, together with the human who started the run.

An agent harness drives a tool (Claude Code, Codex…) and is not an agent; the model and the thinking level are settings of the agent. The thinking level uses a scale shared by all harnesses (`off`, `low`, `medium`, `high`, `max`; `off` by default), and each harness translates it into its tool's own setting. When the model does not support the requested level, the harness falls back to the nearest level it supports (`off` if it has none), and the session records the level it actually used, so a model change never breaks a workflow.

## Base modules

Seven modules shipped out of the box, each replaceable by a third-party implementation that honors the same interface.

| Module | What it does | Implemented interface |
| --- | --- | --- |
| **Specs & tickets** | Epics, tickets, spec editor (a spec is a directory: a `SPEC.md` plus optional Markdown files and images; drafts in the module, final versions in the repository; mandatory frontmatter in `SPEC.md`, free-form body with optional templates, EARS for example), ticket ↔ spec ↔ PR links | `SpecStore`, `TrackerProvider` |
| **Documents** | The project's document space: a shared folder of files of any format (Markdown, PDF, Office documents…), written through the API or synced from an outside system (Confluence, Notion…), and mounted read-only and live into every sandbox of the project (see [Document space](#document-space)) | `DocumentStore` |
| **Code workspace** | Clone, file tree, file reading and editing, diff, search (ripgrep + symbol index via LSP/tree-sitter), terminal; usable by a human in the UI as well as by an agent | `WorkspaceProvider` |
| **SCMs** | GitHub, GitLab, Bitbucket Cloud and Data Center, Gitea: app/OAuth auth, webhooks, branches, PR/MR, CI statuses, review comments | `ScmProvider` |
| **Agent harnesses** | Drive Claude Code, Codex, OpenCode, Gemini CLI or an in-house agent through a common protocol (ACP or equivalent); a harness drives a tool and is not an agent | `AgentHarness` |
| **LLM gateway** | Single access point to models (LiteLLM or equivalent): keys kept server-side, token budgets per organization and per project (never per agent), call log; it serves every model through the API each agent harness speaks, so any model works with any harness | `ModelProvider` |
| **Observability** | OpenTelemetry traces of runs, token costs, merge rate, dashboards | `Exporter` |

The Specs & tickets module is the most differentiating: it can run standalone (internal tracker) or sync bidirectionally with Jira, Linear, GitLab Issues or GitHub Issues through `TrackerProvider` connectors.

### Spec lifecycle: validated in LEAF, committed with its implementation

A spec belongs to a project and targets one or more of its repositories. It is validated in the Specs & tickets module, and only enters each targeted repository when its implementation starts, in the same branch as the code.

1. **Draft (`draft`)**: the spec lives in the Specs & tickets module: all its files, `SPEC.md`, other Markdown files and images alike, with their history and comments. The UI editor saves them there. Nothing is written to the repository.
2. **Optional draft sync**: a per-project option publishes draft specs to the associated SCM's ticketing system (GitHub Issues, GitLab Issues…), through its `TrackerProvider` connector. The body of `SPEC.md` becomes the issue's description, and every other file of the spec's directory (other Markdown files, images…) is uploaded as an attachment of the issue, whether `SPEC.md` links to it directly or not. Links to those files, in the description, are rewritten to point to the attachments. Attachments follow the SCM platform's own rules (maximum file size, allowed file types…), which each `TrackerProvider` connector reports: a file the platform refuses is left out, the description says so in its place, and the spec is flagged in the UI as partially synced. The sync never blocks the draft. The sync is one-way, from LEAF to the SCM: LEAF remains the owner of the content, and nothing is re-imported from the issue.
3. **Validation (`validated`)**: an explicit human action in the module, restricted to authorized roles. It is blocked as long as the frontmatter is invalid, a relative link in one of the spec's Markdown files points to a file missing from the spec's directory (or outside it), the spec's directory exceeds its size limit, unresolved comments remain, a declared dependency does not exist, or the dependencies form a cycle. This is the first checkpoint of the flow, and the only validation of the spec: no spec PR is opened. After validation, the spec no longer changes: none of its files can be added, edited or removed.
4. **Implementation start (`in_progress`)**: when a run of a suite that contains the spec passes its entry check. In each targeted repository, the run engine commits the spec's whole directory (`specs/<id>/`, with `SPEC.md` and every other file) as the first commit of the spec branch, under the service account and before any agent action. The agent thus finds it in its workspace, and the spec reaches the main branch with the suite PR. Progress is tracked per **spec target**, a (spec, repository) pair: `pending → in_progress → awaiting_review → merged | rejected`.
5. **Implemented (`implemented`)**: every spec target is `merged`, meaning the suite PRs have reached the main branch of every targeted repository. The spec also stays in the module on the editor side, with the path and commit of its version in each repository. There is no cross-repository atomic merge: a suite PR closed without merging rejects only the spec targets of that repository, and a new run of the same suite in that repository retries them.
6. **Consistency check**: a scheduled job (cron) in the module regularly checks that each implemented spec in the module is identical to its version in the main branch of each targeted repository, file by file: a file added, changed or removed in `specs/<id>/` counts as a mismatch. No webhook: the cron alone is enough. On a mismatch, nothing is overwritten automatically: the spec is flagged as drifted in the UI, a `spec.drifted` event is emitted (and audited), and new runs on this spec or its dependents are blocked until a human chooses which version to keep.
7. **Evolution**: a validated spec no longer changes. Evolving a feature means writing a new spec that replaces the old one (`supersedes: <id>`), as with ADRs; it follows the same lifecycle. The decision history stays readable in the repository.

The tracking status (`in_progress`, `implemented`, `superseded`) lives only in the database: the committed `SPEC.md` keeps `status: validated`, which avoids modifying the spec in the repository at every step.

### Dependencies between specs

A spec declares the specs that must be implemented before it (`depends_on`). The module builds the project's dependency graph:

- **At validation**: each dependency must exist, and the graph must not contain a cycle.
- **At start**: a dependency inside the same suite is met once it has merged into the suite branch; a dependency outside the suite must already be `implemented`, or the run engine refuses to start. Specs with no dependency between them can be implemented in parallel.
- **In the UI**: the graph is visible, with blocked specs and what blocks them.
- **Within the project**: a spec can depend on any spec of the same project, whatever repositories they target.
- **Superseded dependency**: if a dependency X is superseded by X′ (`supersedes`), the dependency remains satisfied by X's implementation; it is not automatically carried over to X′. The spec-writing agent decides case by case whether to depend on X′ and adds it if needed.

### Spec format

A spec is a directory. Only `SPEC.md` is mandatory: it is the entry point, and it references the spec's other files by relative links. Those files can be of any format and are named and arranged freely, for example more detailed Markdown (`technical.md`, `design.md`) or images (screenshots of a prototype, mockups). They all belong to the spec: they are drafted, commented on, validated and frozen with it; the editor lets users add, rename and remove them. Files of a spec are not documents, and documents from the Document space are linked by path, never copied into a spec. A relative link to a file outside the spec's directory blocks validation, whereas a broken link to a document is only flagged: the spec is self-contained and cannot change after validation.

```
specs/SPEC-042/
├── SPEC.md              # mandatory: frontmatter + entry point
├── technical.md
├── design.md
└── img/
    └── prototype.png
```

In `SPEC.md`, only the YAML frontmatter is mandatory; it is validated on save and on validation. The other files have no frontmatter. The body is free-form Markdown: the module offers templates (EARS, acceptance criteria…) without imposing any.

```markdown
---
id: SPEC-042             # format customizable per project
title: CSV export of runs
status: validated        # draft | validated (tracking beyond that lives in the database)
ticket: LEAF-118
depends_on: [SPEC-031, SPEC-038]   # mandatory, empty list if none
supersedes: SPEC-017     # optional
---

(free-form body, linking for example to [the technical design](technical.md)
and ![the prototype](img/prototype.png))
```

A spec's directory is limited in size: the total of all its files must not exceed **5 MB by default**, configurable per project, which bounds the growth images bring to repositories. The editor refuses a file that would go over the limit. Image descriptions are not required: an agent whose model cannot read images works from the spec's text alone, so the text should carry what the agent must not miss.

Identifiers are customizable: the spec `id` format is configured per project, and any internal identifiers (requirements, criteria) are up to the team, with no platform enforcement.

This split gives:

- **For the implementation agent**: the whole spec, images included, is in the workspace from the branch's first commit, with no extra API call; the specs it depends on are already in the suite branch or the main branch.
- **For the repository**: only specs that are actually implemented enter it, together with the code that realizes them, in the same PR.
- **For traceability**: from a line of code to the spec via git (commit → PR → spec), down to the requirement when the team uses identifiers, and from the ticket to the drafting history in the database.
- **For the editor**: all specs, whatever their status, remain viewable in the UI without reading the repository.

### Document space

Each project has exactly one document space, shared by all its repositories: a shared folder holding the project's documents as files of any format (Markdown, text, PDF, Word, spreadsheets…) in a tree of sub-folders. The folder itself is the document space; there is no separate store behind it.

- **Writes**: `DocumentStore` is the API that writes into the folder, from UI uploads or from an agent with an explicit permission. A third-party module (a Confluence or Notion sync, for example) is a job that writes into the folder, not a replacement store. Writes are atomic (temporary file, then rename), so a reader never sees a half-written file.
- **No version history**: an update overwrites a document and a delete removes it. Teams that need history keep their documents in git or in the system they sync from. The audit log records every change to a document space (add, update, move, delete, with who and when), so the files that existed during a session can be told, though a session's document context cannot be reproduced.
- **Identity by path**: a document is named by its path, with no other metadata; a move is a delete plus an add. Specs link to documents by path, and broken links are flagged (in the spec view and at the run's entry check) rather than prevented.
- **Read-only, live mount**: every sandbox mounts its project's whole document space read-only, at a fixed path outside the workspace, so documents never end up in a commit. Changes are visible straight away to running sessions, suspended ones included, without notifying agents; a document can change or disappear while an agent uses it. The whole folder is mounted, never single files, so atomic renames show up inside the sandbox.
- **No access filtering** inside a space: every agent of the project sees all of it. Anything that must stay hidden does not belong there.
- **Original files only**: agents read the files as uploaded, with the document extractors (PDF, Office documents, spreadsheets) that LEAF adds to every sandbox.

## Module system

A module = a declarative manifest + code implementing one or more core interfaces. It only requests the permissions it declares, and the core denies everything else.

```yaml
# module.yaml
id: acme/tracker-jira
version: 1.2.0
core: ">=1.0 <2.0"
runtime: grpc            # in-process | grpc | wasm
implements:
  - TrackerProvider@v1
permissions:
  events: [subscribe: "ticket.*", publish: "ticket.synced"]
  secrets: [jira_api_token]
  network: ["*.atlassian.net"]
config_schema: ./config.schema.json
ui:
  panels: [./ui/ticket-sidebar.js]
migrations: ./migrations/
```

Three execution modes, from most integrated to most isolated:

1. **In-process (TypeScript)**: reserved for built-in modules, packages loaded by the core at startup.
2. **Separate gRPC process**: the default mode for third-party modules, in any language. The core embeds a module host inspired by go-plugin (HashiCorp): it launches the process, negotiates the interface version and monitors its health. On K8s, each module becomes a Deployment declared in the Helm chart.
3. **WebAssembly (Extism)**: for small untrusted extensions (rules, transformations, hooks), in a sandbox without network access.

Proposed extension points:

- **Providers**: implementations of core interfaces (specs, documents, SCM, tracker, agent, model, secrets, storage).
- **Workflow steps**: new `system` steps that workflows can use (security scan, doc generation…); review by a second agent is an `agent` step with its own agent.
- **Hooks**: reactions to events (notifications, syncs, metrics). They cannot block an action: a check that must block is a workflow step.
- **UI panels**: web components loaded into defined slots of the interface.
- **MCP tools**: each module can expose tools to agents through an MCP server filtered by the gateway, for example read-only access to the other repositories of the suite. Documents are not an MCP tool: they are mounted as files.

Modules are published as signed OCI images (cosign), which also serves as the distribution registry.

## Agent sandboxing

Each session executes in its own ephemeral sandbox, destroyed at the end. It only sees the repository it works on, plus its project's document space mounted read-only outside the workspace. The isolation level is chosen per project according to risk.

| Level | Technology | Runtime for Docker access | Use |
| --- | --- | --- | --- |
| Standard | Container + seccomp + non-root user + read-only filesystem outside the workspace | Sysbox (Linux hosts only) | Local, trusted internal repositories |
| Hardened | gVisor (runsc) | gVisor | Default on K8s |
| Strong | Kata Containers or Firecracker microVM | Kata Containers | Multi-tenant, external code, untrusted agents |

While its task is `awaiting_human`, a session is suspended, not ended: its sandbox stays alive (Docker daemon and containers included) and the session resumes exactly where it stopped, with the same process, agent state, working copy and uncommitted files. A maximum wait ends the session and removes everything; the wait counts against quotas differently from active time, and pre-warmed pools and autoscaling account for these idle sandboxes. The run engine's durable execution tracks suspended sessions and routes the human's answer to the right sandbox. If a node or worker crashes, a suspended session is lost, and a new session starts from the branch and the conversation transcript. The audit log records the suspension, the human decision and its author, and the resumption.

Rules applied at every level:

- **No secrets in the sandbox**: LLM calls go through an egress proxy that injects credentials; the agent only sees a short-lived token scoped to this run. The SCM credential (PAT, app or OAuth token) is held only by the core's vault and never enters a sandbox.
- **Network closed by default**: egress only through the proxy, which enforces **network rules**: `allow` or `deny` rules on domain names (wildcards and optional port, no raw IPs), set per organization and per project. Everything is denied unless a rule allows it, a project can only narrow what its organization allows, and `deny` wins. Every denied connection is recorded in the audit log. NetworkPolicies on K8s, and the sandbox's Docker network locally, only force all traffic through the proxy.
- **No direct push**: the agent only commits in its workspace, and the sandbox has no route to the SCM; no network rule can open one. The run engine pushes for it (see [Push](#push)). Only the SCMs module opens the PR, under a service account.
- **Docker access**: off by default, enabled per agent. A session with Docker access gets its own Docker daemon inside its sandbox, through the runtime of its isolation level, never `--privileged` and never the host's socket. It can run containers and build images, but not push images: an image built in a session dies with it. Its containers are nested in the sandbox: they count against the session's quotas, share its network, follow its network rules with no Docker-specific exception, and are destroyed with it. Image pulls go through the organization's **registry mirror**, a pull-through cache that needs no network rule of its own; its upstream registries are set as organization network rules. Sessions with Docker access start slower and use more memory and disk, which disk quotas account for.
- **Quotas**: CPU, memory, disk and maximum duration per session, added up per task and run; exceeding them = clean stop and an audit event. Token usage is recorded per session and added up the same way, but token budgets belong to the organization and project and are enforced by the LLM gateway. There is deliberately no token cap per session or per agent: the maximum duration bounds a runaway session.
- **Full traceability**: every executed command and every tool call is recorded in the audit log, tied to the person who launched the run.
- **Sandbox images**: each repository sets a default sandbox image, which an agent can override (a security reviewer that needs scanners, for example). It is either a registry reference pinned by digest or a `devcontainer.json` in the repository, built by the platform; a tag is resolved to a digest when configured and stays pinned until changed, so every session of a run starts from the same image. Every image is scanned before its first use, and the host pulls it, outside the sandbox and its network rules, with registry credentials kept in the core's vault. An image only carries the repository's toolchain, plus `git` and a shell, so stock images such as `node:22` work: LEAF adds its own tooling at sandbox start from a read-only mount of self-contained binaries that run on glibc and musl bases (the agent tool, the document extractors for PDF, Office and spreadsheets, and `dockerd` when Docker access is on), and updates it without any change to projects or images.

Locally, gVisor also works with Docker Engine on Linux; on macOS and Windows, the Standard level remains the default. Docker access at the Standard level needs Sysbox on a Linux kernel. On Windows, that means WSL2. On macOS, it means running LEAF inside an open-source Linux VM, Lima or Colima, with Sysbox or gVisor installed in it; the Strong level also needs nested virtualization, which Apple's Virtualization framework offers only on M3 chips or later with macOS 15 or later. This is not proven yet: a proof of concept must confirm it before Docker access is promised on macOS. Docker Desktop's Enhanced Container Isolation is not an option, being neither open source nor free.

### Push

The run engine takes the agent's commits out of the workspace through the sandbox's control channel, never through a git remote the agent can see, and pushes them with the SCM credential, always to the branch it chose for the task, never one named by the agent.

- **Push points**: at the end of the task, before a session is suspended (so the human sees the work in progress), and at periodic checkpoints while there are new commits (every 10 minutes by default, configurable). A crashed session loses only the commits made since its last push.
- **Checks**: the engine refuses to push if the history is not a fast-forward of the last pushed commit (which also protects the spec's first commit), if a commit changes the spec's directory `specs/<id>/` or the workflow in `.leaf/` (never allowed), if the task's step has `commits: false`, if a commit changes CI configuration (`.github/workflows/`, `.gitlab-ci.yml`…) unless the agent is explicitly allowed to, or if a commit is not authored by the service account.
- **Refused push**: at a checkpoint or before a suspension, the reason goes back to the agent, which fixes its history in the same session; nothing is pushed until it is valid. At the end of the task, the task fails and the workflow's loop-back applies.
- **Authorship**: commits are authored by the service account, with trailers naming the agent, the session and the human who started the run. They are not signed, since no key can enter the sandbox; repositories that require signed commits on every branch must exempt `spec/` and `suite/` branches.
- **No fetch or pull**: everything the agent needs is in the workspace prepared by the run engine; other repositories are reachable only through the read-only MCP tool.

Secret scanning of commits is not a push check: it is an optional `system` step provided by a module.

## End-to-end spec-driven flow

No agent touches the code before a human has validated the spec. After that, three checks guard the loop: spec validation in the Specs & tickets module, CI, and human review of the suite PRs.

```mermaid
flowchart TB
  T["Ticket"] --> D["Draft spec<br/>draft, in database"]
  D --> V{{"① Human spec validation"}}
  V -->|validated| S["Suite<br/>group of specs"]
  S --> G["Run engine entry check:<br/>outside dependencies implemented, no drift"]
  G --> B["Suite and spec branches<br/>spec commit first"]
  B --> R["Workflow steps<br/>agents in sandboxes"]
  R --> CI{{"② CI"}}
  CI -->|auto-merge| SBR["Suite branch"]
  SBR --> PR["One suite PR per repository<br/>service account"]
  PR --> H{{"③ Human PR review"}}
  H -->|merge| I["Spec implemented<br/>in main branch"]
  H -.->|PR closed without merge:<br/>targets rejected, new run| G

  classDef check fill:#ffe6b3,stroke:#d48a00,stroke-width:2px
  class V,CI,H check
```

Each object keeps its links: from a ticket, you can find its spec, its suites and runs (with their audit log) and its PRs; from a merged line of code, you can trace back to the spec that motivated it.

## Deployment

The same code deploys in two topologies: a single container to get started with one command, separate services to scale up.

|  | Local (Docker Engine) | Scale (Kubernetes) |
| --- | --- | --- |
| Installation | `docker compose up` | Helm chart |
| Processes | One "all-in-one" Node process (API, workers, UI) | API, workers, scheduler, LLM gateway, modules: separate Deployments |
| Database | SQLite or Postgres in a container | Managed Postgres or CloudNativePG |
| Event bus | In-memory | NATS JetStream |
| Sandboxes | Sibling containers started by LEAF via the host's Docker socket, which is never exposed to a sandbox (Sysbox or gVisor runtime for Docker access) | One pod per session, created by workers via the Kubernetes API, gVisor or Kata RuntimeClass |
| Registry mirror | Pull-through cache container | Pull-through cache Deployment |
| Storage | Local volume | S3-compatible bucket (artifacts, logs, snapshots) |
| Document spaces | Local volume, bind-mounted read-only into sandboxes | ReadWriteMany PVC (NFS, CephFS, EFS…), mounted read-only with `subPath: <project>` |
| SSO | Local user or OIDC | OIDC / SAML + SCIM |
| Scaling | Vertical | Worker autoscaling based on the queue (KEDA) |

No operator or custom resources (CRDs): workers directly create each session's pod and its NetworkPolicy via the Kubernetes API, and third-party modules are Deployments declared in the Helm chart. The run engine thus remains the only source of truth for run state, with no duplicate state in etcd.

A pool of pre-warmed sandboxes cuts run startup to a few seconds. It can rely on agent-sandbox (a `kubernetes-sigs` project, Apache 2.0, designed for agent sandboxes and their pre-warmed pools) if its evaluation is conclusive, or on a pod pool maintained by the scheduler.

To plan from the start: an air-gap-compatible chart (mirrored images, self-hosted models via vLLM or Ollama), and a namespace-based multi-tenant mode.

## Recommended tech stack

TypeScript everywhere, on Node.js LTS: a single language for the core, the UI, the SDKs and the Kubernetes integration. Three reasons:

- **The agent ecosystem is in TypeScript**: reference MCP SDK, ACP, Claude Agent SDK, OpenCode. LEAF drives these agents, so it may as well speak their language.
- **End-to-end shared types**: the same schema (a spec's frontmatter, for example) serves the editor, the API and the generated OpenAPI.
- **The largest contributor pool**, with no second toolchain to maintain.

The core's workload is mostly network waiting (API, SCMs, LLMs), which suits Node's model. Heavy processing runs in external binaries (ripgrep) or worker threads (tree-sitter indexing).

| Layer | Choice | Why |
| --- | --- | --- |
| Core, API, workers | TypeScript on Node.js LTS | A single language, distributed as a Docker image |
| Web UI | TypeScript + React, Monaco editor | Monaco for the Code module, rich Markdown editor (Tiptap) for specs |
| Contracts | Zod for the API and frontmatter, protobuf for module interfaces | OpenAPI generated from Zod schemas |
| Module host | gRPC (Connect-RPC) + in-house host inspired by go-plugin | Launch, handshake, interface version, health |
| Module SDKs | TypeScript, Python, Go | Generated from the interfaces' protobuf files; only the TypeScript SDK supports in-process mode |
| WASM extensions | Extism (JS SDK) | Network-less sandbox for untrusted extensions |
| Kubernetes | `@kubernetes/client-node` | Sandbox pods created directly by workers, no operator |
| Database | Postgres (SQLite locally) | Migrations with Atlas, queries with Kysely or Drizzle |
| Durable workflows | Temporal or Restate | First-class TypeScript SDK; crash recovery, long human approvals |
| Bus | NATS JetStream (nats.js client) | Lightweight; locally, in-memory in-process bus |
| Authentication | Native OIDC (openid-client), SAML via Dex | Dex is Apache 2.0, MIT-compatible |
| Policies | Cedar (WASM package) or OPA (sidecar) | Access rules versioned as code |
| Observability | OpenTelemetry (JS SDK) | Export to Prometheus, Grafana, Langfuse |

License caveat: every dependency must be MIT-compatible (MIT, Apache 2.0, BSD). AGPL, SSPL or BSL components (Coder, Redis 7.4 and later, Terraform) must be excluded from the core; Temporal Server, NATS and Dex are compatible. An automated CI check (license-checker) enforces this from the first commit.

Supply-chain caveat: a "zero trust" project cannot import from npm without rules. In the core: few direct dependencies, pnpm with a frozen lockfile and install scripts disabled, verified npm provenance, automated auditing in CI and reviewed updates.

## Roadmap and open questions

The MVP must prove the full ticket → spec → PR loop on a single SCM before expanding.

1. **MVP**: core (OIDC, simple RBAC, audit), internal tracker with specs as directories of Markdown files and images (validated in the module, committed when implementation starts), spec dependencies, Code module with read and diff, GitHub, a Claude Code harness and an OpenCode harness, container sandbox, Docker Compose.
2. **v0.5**: GitLab and Bitbucket, gVisor, Helm chart, LLM gateway with budgets, published gRPC SDK, first third-party module (Jira sync).
3. **v1.0**: SAML + SCIM, pre-warmed sandbox pools on K8s, Kata/Firecracker, SIEM export, multi-tenancy, signed module registry, code editing in the UI.
4. **After v1**: import into the Specs & tickets module, to sync and rebuild specs from SCM issues or from specs already present in a repository.

Open questions:

- The maturity of agent-sandbox for pre-warmed pools on K8s.
- Docker access on macOS with Lima or Colima running Sysbox or gVisor, to be confirmed by a proof of concept.
- How a project chooses its agent catalog and its workflow, and where workflows are stored.
- Signing commits in the core before pushing (it changes commit hashes, so the workspace must then be reset to the pushed history).

Key decisions:

- **Governance**: LEAF remains a free, collaborative project, with no backing company and no managed offering. Funding relies on donations.
- **Name**: LEAF, for *Libre Extensible Agentic Forge*, the repository name.
- **Specs**: written and validated in the Specs & tickets module (drafts in the database, optional one-way LEAF → SCM sync). Validation happens only in LEAF, with no spec PR. A spec belongs to a project and can target several of its repositories. A spec is a directory: a mandatory `SPEC.md` plus any other files it needs (Markdown, images…), all validated and frozen together, within a size limit per spec (5 MB by default, configurable per project). It is committed to each targeted repository when its implementation starts, as the first commit of its spec branch, and reaches the main branch with the suite PR. It also stays in the module, and a cron checks that they match (on mismatch: spec flagged as drifted, runs blocked, human arbitration). A validated spec no longer changes: any evolution goes through a new spec (`supersedes`).
- **Dependencies**: `depends_on` is mandatory in the frontmatter; a spec only starts once its dependencies are implemented, or merged into the suite branch for a dependency in the same suite. Dependencies can cross repositories within a project; a superseded dependency remains satisfied, and the spec-writing agent decides whether to depend on the new version.
- **Suites**: specs are implemented in suites, through a `suite/<name>` branch per repository; spec branches merge into it automatically after CI, and one suite PR per repository is the human review point.
- **Orchestration**: the run lifecycle lives in the core (run engine), with its non-bypassable rules (dependencies, spec committed first, service account, quotas, mandatory suite PR). Strategy is not a plug-in: it is expressed in declarative workflows (suite-level and spec-level steps) and in agent profiles from an agent catalog, configured per project. Splitting a spec, when needed, is a workflow step. The core reads spec state through the `SpecStore` interface, distinct from `TrackerProvider`.
- **Documents**: each project has one document space, a shared folder of files of any format, mounted read-only and live into its sandboxes. No version history, no MCP tool.
- **Kubernetes**: no operator or CRDs. The run engine is the only source of truth for run state; Kubernetes is only an executor.
- **Agents**: no in-house agent tool; LEAF only drives existing tools via `AgentHarness`, one harness per project (OpenCode covers self-hosted models). An agent is a catalog profile configured for one project under its own name (model, default thinking level, MCP tools, optional sandbox image override, Docker access), with no identity of its own.
- **Sandboxing**: the SCM credential stays in the core and the run engine pushes the agent's commits; Docker access through a Docker daemon per session, inside the sandbox; sandbox images set per repository, pinned and scanned, with LEAF tooling added at start; network rules per organization and project, default deny, `deny` wins.
- **Spec format**: a directory with a mandatory `SPEC.md`; only its frontmatter (`id`, `title`, `status`, `ticket`, `depends_on`, and optionally `supersedes`) is mandatory; free-form Markdown body with optional templates, and free-form additional files; identifiers customizable per project.
