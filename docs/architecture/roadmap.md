# Roadmap and open questions

[← Architecture overview](../../ARCHITECTURE.md)

The MVP must prove the full ticket → spec → PR loop on a single SCM before expanding.

1. **MVP**: core (OIDC, simple RBAC, audit), internal tracker with specs as directories of Markdown files and images (validated in the module, committed when implementation starts), spec dependencies, Code module with read and diff, GitHub, a Claude Code harness and an OpenCode harness, container sandbox, Docker Compose.
2. **v0.5**: GitLab and Bitbucket, gVisor, Helm chart, LLM gateway with budgets, published gRPC SDK, first third-party plugin (Jira sync).
3. **v1.0**: SAML + SCIM, pre-warmed sandbox pools on K8s, Kata/Firecracker, SIEM export, multi-tenancy, signed plugin registry, code editing in the UI.
4. **After v1**: import into the Specs & tickets module, to sync and rebuild specs from SCM issues or from specs already present in a repository.

Open questions:

- The maturity of agent-sandbox for pre-warmed pools on K8s.
- Docker access on macOS with Lima or Colima running Sysbox or gVisor, to be confirmed by a proof of concept. Until then, the Weak isolation level gives Docker access on Docker Desktop.
- How a project chooses its agent catalog and its workflow, and where workflows are stored. The intended direction is to configure workflows per repository in LEAF itself (UI and API) rather than in `.leaf/workflow.yaml`. That affects `version`, the entry check and the `.leaf/` push check. It is also why a `script` step can turn on Docker access (`docker: true`) with no project setting: the workflow will no longer be editable by anyone who can merge to main.
- Signing commits in the core before pushing (it changes commit hashes, so the workspace must then be reset to the pushed history).
- Whether plugins can extend the web UI after v1.0 (panels in defined slots), as a new extension point.

Key decisions:

- **Governance**: LEAF remains a free, collaborative project, with no backing company and no managed offering. Funding relies on donations.
- **Name**: LEAF, for *Libre Extensible Agentic Factory*, the repository name. *Factory* rather than *Forge*: a forge usually means a code host such as GitHub, GitLab or Forgejo, which LEAF plugs into rather than replaces.
- **Specs**: written and validated in the Specs & tickets module (drafts in the database, optional one-way LEAF → SCM sync). Validation happens only in LEAF, with no spec PR. A spec belongs to a project and can target several of its repositories. A spec is a directory: a mandatory `SPEC.md` plus any other files it needs (Markdown, images…), all validated and frozen together, within a size limit per spec (5 MB by default, configurable per project). It is committed to each targeted repository when its implementation starts, as the first commit of its spec branch, and reaches the main branch with the suite PR. It also stays in the module, and a cron checks that they match (on mismatch: spec flagged as drifted, runs blocked, human arbitration). A validated spec no longer changes: any evolution goes through a new spec (`supersedes`).
- **Dependencies**: `depends_on` is mandatory in the frontmatter; a spec only starts once its dependencies are implemented, or merged into the suite branch for a dependency in the same suite. Dependencies can cross repositories within a project; a superseded dependency remains satisfied, and the spec-writing agent decides whether to depend on the new version.
- **Suites**: specs are implemented in suites, through a `suite/<name>` branch per repository; spec branches merge into it automatically after CI, and one suite PR per repository is the human review point.
- **Orchestration**: the run lifecycle lives in the core (run engine), with its non-bypassable rules (dependencies, spec committed first, service account, quotas, mandatory suite PR). Strategy is not a plugin: it is expressed in declarative workflows (suite-level and spec-level steps) and in agent profiles from an agent catalog, configured per project. Splitting a spec, when needed, is a workflow step. The core reads spec state through the `SpecStore` interface, distinct from `TrackerProvider`.
- **Extensibility**: LEAF is used as is and extended one piece at a time. Modules are built in and configured, never replaced; plugins implement their extension points, which are versioned interfaces and the only way to extend LEAF. `SpecStore`, `DocumentStore` and `WorkspaceProvider` stay internal; plugins call into LEAF only through Core services (`Tickets`, `Documents`, `PluginStore`), never through another plugin. A plugin declares only its extension points, the Core services it uses, secrets, network destinations, subscribed events and settings; it owns no database table and adds no UI or workflow step.
- **Documents**: each project has one document space, a shared folder of files of any format, mounted read-only and live into its sandboxes. No version history, no MCP tool.
- **Kubernetes**: no operator or CRDs. The run engine is the only source of truth for run state; Kubernetes is only an executor.
- **Agents**: no in-house agent tool; LEAF only drives existing tools via `AgentHarness`, one harness per project (OpenCode covers self-hosted models). An agent is a catalog profile configured for one project under its own name (model, default thinking level, MCP tools, optional sandbox image override, Docker access), with no identity of its own.
- **Sandboxing**: the SCM credential stays in the core and the run engine pushes the agent's commits; Docker access through a Docker daemon per session, inside the sandbox; sandbox images set per repository, pinned and scanned, with LEAF tooling added at start; network rules per organization and project, default deny, `deny` wins.
- **Spec format**: a directory with a mandatory `SPEC.md`; only its frontmatter (`id`, `title`, `status`, `ticket`, `depends_on`, and optionally `supersedes`) is mandatory; free-form Markdown body with optional templates, and free-form additional files; identifiers customizable per project.
