# Architecture — LEAF: Libre Extensible Agentic Factory

## Vision and principles

LEAF (Libre Extensible Agentic Factory) is a 100% MIT-licensed orchestration platform for coding agents, where the spec is the central object: a ticket carries a specification, agents execute it in isolated sandboxes, and every action is traced. It runs on a workstation via Docker and scales out on Kubernetes without code changes.

- **Fully MIT**: SSO, audit, RBAC and integrations are part of the core, not of an enterprise edition. This is the difference from OpenHands, Coder or Archestra.
- **Small core, built-in modules, plugins for the rest**: LEAF is used as is and extended one piece at a time. The core and its modules know nothing about GitHub, Jira or Claude Code: they open extension points that plugins implement, so a developer can swap or add one integration and keep everything else.
- **The spec is the source of truth**: ticket → spec → suite → tasks → code → PR, with a traceable link at each step.
- **Agnostic**: SCM (GitHub, GitLab, Bitbucket, Gitea), agent (Claude Code, Codex, OpenCode, Gemini CLI or your own agent tool), model (API or self-hosted).
- **Zero trust toward the agent**: it never holds the LLM or SCM secrets, has no network access by default, and every code change goes through a PR; its other writes (draft specs, tickets, documents) happen only in a conversation, with the permissions of the human who started it.
- **Same code, two topologies**: a single process with SQLite for local use, separate services with Postgres and a message queue on K8s.
- **A single language**: TypeScript from the core to the UI, SDK and Kubernetes integration included.

## Overview

Four layers: interfaces, core, modules (extended by plugins) and execution. Agents never directly touch secrets or external services: everything goes through the egress proxy.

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

  subgraph MOD["Modules"]
    direction LR
    SPECS["Specs & tickets<br/>TrackerProvider"]
    DOCS["Documents<br/>DocumentSource"]
    WS["Code"]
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

  PLG["Plugins<br/>bundled or third-party"]

  EXTS["External services<br/>SCMs · trackers · LLM providers"]

  IF --> API --> CORE
  CORE <--> MOD
  PLG -. implement extension points .-> MOD
  PLG -. use core services .-> CORE
  CORE --> EXE
  SB --> PX --> EXTS
  SB -. read-only .-> DS

  classDef focus fill:#ffe6b3,stroke:#d48a00,stroke-width:2px
  class SPECS focus
```

The Specs & tickets module (highlighted) is the functional heart of the product. Modules are built in and configured, never replaced; what changes from one installation to another goes through their extension points, implemented by plugins.

## End-to-end spec-driven flow

No agent touches the code before a human has validated the spec. After that, three checks guard the loop: spec validation in the Specs & tickets module, CI, and human review of the suite PRs.

```mermaid
flowchart LR
  T["Ticket"] --> D["Draft spec<br/>draft, in database"]
  D --> V{{"① Human spec validation"}}
  V -->|validated| S["Suite<br/>group of specs"]
  S --> G["Run engine entry check:<br/>outside dependencies implemented, no drift"]
  G --> B["Suite and spec branches<br/>spec commit first"]
  B --> R["Workflow steps<br/>agents and scripts in sandboxes"]
  R --> CI{{"② CI"}}
  CI -->|auto-merge| SBR["Suite branch"]
  SBR --> PR["One suite PR per repository<br/>service account"]
  PR --> H{{"③ Human PR review"}}
  H -->|merge| I["Spec implemented<br/>in main branch"]
  H -.->|changes requested:<br/>rework on the suite branch| R
  H -.->|PR closed without merge:<br/>targets rejected, new run| G

  classDef check fill:#ffe6b3,stroke:#d48a00,stroke-width:2px
  class V,CI,H check
```

Each object keeps its links: from a ticket, you can find its spec, its suites and runs (with their audit log) and its PRs; from a merged line of code, you can trace back to the spec that motivated it.

## Modules

Seven modules ship with LEAF. A module is configured, not replaced: each one opens extension points, and a plugin, bundled or third-party, implements them (see [Plugin system](docs/architecture/plugin-system.md)).

| Module | What it does | Extension points |
| --- | --- | --- |
| **[Specs & tickets](docs/architecture/specs-and-tickets.md)** | Epics, tickets and the spec editor: specs are drafted and validated here, then committed with their implementation; ticket ↔ spec ↔ PR links | `TrackerProvider` |
| **[Documents](docs/architecture/documents.md)** | The project's document space: a shared folder of files of any format (Markdown, PDF, Office documents…), written by humans, by an agent in a conversation, or synced from an outside system (Confluence, Notion…), and mounted read-only and live into every sandbox of the project | `DocumentSource` |
| **Code** | Lets humans browse a repository in the UI: file tree, file reading, diff, search (ripgrep + symbol index via LSP/tree-sitter), read from the [repository clone](docs/architecture/run-engine.md#repository-clones-and-workspaces) LEAF keeps outside any sandbox, which can lag the SCM by one refresh interval; editing in the UI comes with v1.0. Agents do not use it: they work in their own workspace | None |
| **SCMs** | GitHub, GitLab, Bitbucket Cloud and Data Center, Gitea: one SCM connection per repository, app/OAuth auth, webhooks, PR/MR, CI statuses, review comments; git operations themselves are plain git, done by the run engine through the git service | `ScmProvider` |
| **Agent harnesses** | Run Claude Code, Codex, OpenCode, Gemini CLI or your own agent tool: a harness is a plugin that tells the core how to start a tool, and is not an agent; the core then talks to every tool through one protocol, ACP | `AgentHarness` |
| **LLM gateway** | Single access point to models (LiteLLM or equivalent): keys kept server-side, token budgets per organization and per project (never per agent), call log; it serves every model through the API each agent harness speaks, so any model works with any harness | `ModelProvider` |
| **Observability** | OpenTelemetry traces of runs, token costs, merge rate, dashboards | `Exporter` |

## Documentation map

Terms are defined once in the [glossary](GLOSSARY.md). Each part of the architecture has its own document under [`docs/architecture/`](docs/architecture/):

| Document | Covers |
| --- | --- |
| [The core](docs/architecture/core.md) | The six core components (identity, authorization, audit, event bus, run engine, secrets) and the public API |
| [The run engine](docs/architecture/run-engine.md) | Suites, runs, the five run stages, tasks and sessions, failure rules, rework; repository clones, workspaces, dependency setup and branch cleanup |
| [Workflows](docs/architecture/workflows.md) | `.leaf/workflow.yaml`: levels and phases, step fields, loop-backs, ordering, reports, versioning, validation |
| [Agents](docs/architecture/agents.md) | Agent catalogs, project configuration, identity, harnesses and thinking levels; sessions: start, input, synchronization with the core, suspension, crashes |
| [Conversations](docs/architecture/conversations.md) | Free exchanges between a user and an agent, outside any run |
| [Specs & tickets](docs/architecture/specs-and-tickets.md) | Spec lifecycle, dependencies between specs, spec format |
| [Document space](docs/architecture/documents.md) | The per-project shared folder mounted read-only into sandboxes |
| [Plugin system](docs/architecture/plugin-system.md) | Modules, extension points, core services and plugins; plugin manifest, execution, limits, distribution |
| [Deployment](docs/architecture/deployment.md) | Local (Docker Engine) and scale (Kubernetes) topologies; agent sandboxing: isolation levels, suspended sessions, network rules, Docker access, quotas, sandbox images, package cache, push |
| [Recommended tech stack](docs/architecture/tech-stack.md) | Languages, libraries, license and supply-chain rules |
| [Roadmap and open questions](docs/architecture/roadmap.md) | Milestones, open questions, key decisions |
| [Decision records](docs/adr/) | Why hard-to-reverse choices were made |
