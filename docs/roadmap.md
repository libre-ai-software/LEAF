# Roadmap and open questions

[← Documentation](../README.md#documentation)

The MVP must prove the full ticket → spec → PR loop on a single SCM before expanding.

1. **MVP**: core (OIDC, simple RBAC, audit), internal tracker with specs as directories of Markdown files and images (validated in the module, committed when implementation starts), spec dependencies, Code module with read and diff, conversations, GitHub, Claude Code and OpenCode harness launchers, container sandbox, Docker Compose.
2. **v0.5**: GitLab and Bitbucket, gVisor, Helm chart, LLM gateway with budgets, published TypeScript plugin SDK, first third-party plugin (Jira sync).
3. **v1.0**: SAML + SCIM, pre-warmed sandbox pools on K8s, Kata/Firecracker, SIEM export, multi-tenancy, signed plugin registry, code editing in the UI.
4. **After v1**: plugin SDKs for other languages (Python, Go…), Git LFS support, then import into the Specs & tickets module, to sync and rebuild specs from SCM issues or from specs already present in a repository.

Possible optimizations, to add only if measurements justify them:

- Setup snapshots: a read-only copy of the setup command's result, produced from the main branch in a sandbox with no agent, from which later workspaces start.
- A small LEAF process in each sandbox that holds the connection to the harness and buffers its events, so running and suspended sessions survive a restart of the core.
- For very large repositories, a limited history depth, or workspaces that borrow git objects from the repository clone through a read-only mount (git alternates). The latter is nearly as cheap as worktrees, but lets the agent read every object of the repository, and the repository clone must then never prune an object still in use.

Open questions:

- The maturity of agent-sandbox for pre-warmed pools on K8s.
- Docker access on macOS with Lima or Colima running Sysbox or gVisor, to be confirmed by a proof of concept. Until then, the Weak isolation level gives Docker access on Docker Desktop.
- How a project chooses its agent catalog and its workflow, and where workflows are stored. The intended direction is to configure workflows per repository in LEAF itself (UI and API) rather than in `.leaf/workflow.yaml`. That affects `version`, the entry check and the `.leaf/` push check. It is also why a `script` step can turn on Docker access (`docker: true`) with no project setting: the workflow will no longer be editable by anyone who can merge to main.
- The terms of proprietary harnesses, Claude Code first: whether LEAF may drive them as planned, to be checked before the first release.
- How each launcher adds the profile to its harness's system prompt: ACP only offers it as an unstable feature, and OpenCode's equivalent is to be confirmed.
- Whether Claude Code and Codex speak ACP natively or only through third-party ACP adapters (Zed maintains one for each), and what LEAF does if an adapter lags behind its harness or is abandoned.
- Signing commits in the core before pushing (it changes commit hashes, so the workspace must then be reset to the pushed history).
- Submodules: each is another repository, possibly with its own SCM connection, which conflicts with an agent acting on a single repository.
- Whether plugins can extend the web UI after v1.0 (panels in defined slots), as a new extension point.

Key decisions, each described in full in the linked document:

- **Governance**: LEAF remains a free, collaborative project, with no backing company and no managed offering. Funding relies on donations.
- **Name**: LEAF, for *Libre Extensible Agentic Factory*, the repository name. *Factory* rather than *Forge*: a forge usually means a code host such as GitHub, GitLab or Forgejo, which LEAF plugs into rather than replaces.
- **Specs** ([Specs & tickets](specs-and-tickets.md)): drafted and validated only in LEAF, with no spec PR; committed with their implementation; frozen once validated, so evolving one means a new spec that `supersedes` it; checked for drift by a cron.
- **Suites** ([The run engine](run-engine.md)): specs are implemented in suites, with one suite branch and one suite PR per repository as the only human code-review point; requested changes start a rework in the same run.
- **Orchestration** ([The run engine](run-engine.md), [Workflows](workflows.md)): the run lifecycle and its rules live in the core and cannot be bypassed. Strategy is not a plugin: it lives in declarative workflows and in agents.
- **Workspaces** ([The run engine](run-engine.md#repository-clones-and-workspaces)): one repository clone kept by LEAF, a fresh independent clone per session or `script` task, no worktrees.
- **Dependencies** ([The run engine](run-engine.md#dependency-setup), [Deployment](deployment.md#package-cache)): one setup command per repository and a package cache; no sandbox writes to something another reads.
- **Extensibility** ([Plugin system](plugin-system.md)): modules are built in and configured, never replaced; plugins only implement extension points and call core services, never internal interfaces or each other, and own no table, UI or workflow step.
- **Agents** ([Agents](agents.md)): no in-house harness, LEAF only drives existing ones; one harness per project (OpenCode covers self-hosted models); agents have no identity of their own.
- **Sessions** ([Agents](agents.md#sessions)): the core talks to every harness over ACP, directly or through an ACP adapter, and keeps the only authoritative transcript; harness launchers only return a launch recipe; a lost session is replaced, not restored.
- **Conversations** ([Conversations](conversations.md)): in the MVP; they never change code, and act only through three LEAF actions with the user's permissions; conversations and runs never see each other.
- **Documents** ([Document space](documents.md)): one shared folder per project, with no version history and no MCP tool for reading.
- **Kubernetes** ([Deployment](deployment.md)): no operator or CRDs; the run engine is the only source of truth for run state, and Kubernetes only an executor.
- **Sandboxing** ([Deployment](deployment.md#agent-sandboxing)): the isolation level is set per deployment; no secret enters a sandbox; the run engine pushes the agent's commits; network closed by default.
