<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/leaf-logo-dark.svg">
    <img src="assets/brand/leaf-logo.svg" alt="LEAF — Libre Extensible Agentic Factory" width="560">
  </picture>
</p>

# LEAF: Libre Extensible Agentic Factory

Open-source orchestration for coding agents, from spec to pull request.

A human validates a spec; agents implement it in isolated sandboxes, following the repository's workflow; one pull request per repository brings the work back for human review. Every step is traced, from the ticket to the line of code. LEAF is MIT-licensed in full, SSO, audit and RBAC included, runs on a workstation with Docker and scales out on Kubernetes.

## Vision and principles

- **Fully MIT**: SSO, audit, RBAC and integrations are part of the core, not of an enterprise edition. This is the difference from OpenHands, Coder or Archestra.
- **Small core, built-in modules, plugins for the rest**: LEAF is used as is and extended one piece at a time. The core and its modules know nothing about GitHub, Jira or Claude Code: they open extension points that plugins implement, so a developer can swap or add one integration and keep everything else.
- **The spec is the source of truth**: ticket → spec → suite → tasks → code → PR, with a traceable link at each step.
- **Agnostic**: SCM (GitHub, GitLab, Bitbucket, Gitea), harness (Claude Code, Codex, OpenCode, Gemini CLI or your own), model (API or self-hosted).
- **Zero trust toward the agent**: it never holds the LLM or SCM secrets, has no network access by default, and every code change goes through a PR; its other writes (draft specs, tickets, documents) happen only in a conversation, with the permissions of the human who started it.
- **Same code, two topologies**: a single process and a Postgres container for local use, separate services with Postgres and a message queue on K8s.
- **A single language**: TypeScript from the core to the UI, plugin SDK and Kubernetes integration included.

## Status

LEAF is at the design stage: this repository holds its design documentation, written while the MVP is specified. There is no code to run yet.

## Documentation

Start with the [glossary](GLOSSARY.md), where each domain term is defined once, then the [overview](docs/overview.md): the four layers, the spec-driven flow and the seven modules.

### From spec to pull request

- [Specs & tickets](docs/specs-and-tickets.md): spec lifecycle, dependencies between specs, spec format.
- [Workflows](docs/workflows.md): `.leaf/workflow.yaml`: levels and phases, step fields, loop-backs, ordering, reports, versioning, validation.
- [Run engine](docs/run-engine.md): suites, runs, the five run stages, tasks and sessions, failure rules, rework; repository clones, workspaces, dependency setup and branch cleanup.
- [Agents](docs/agents.md): agent catalogs, project configuration, identity, harnesses and thinking levels; sessions: start, input, synchronization with the core, suspension, crashes.
- [Conversations](docs/conversations.md): free exchanges between a user and an agent, outside any run.
- [Document space](docs/documents.md): the per-project shared folder mounted read-only into sandboxes.

### Platform

- [Core](docs/core.md): the six core components (identity, authorization, audit, event bus, run engine, secrets) and the public API.
- [Plugin system](docs/plugin-system.md): modules, extension points, core services and plugins; plugin manifest, execution, limits, distribution.
- [Deployment](docs/deployment.md): local (Docker Engine) and scale (Kubernetes) topologies; agent sandboxing: isolation levels, suspended sessions, network rules, Docker access, quotas, sandbox images, package cache, push.
- [Recommended tech stack](docs/tech-stack.md): languages, libraries, license and supply-chain rules.

### Project

- [Roadmap and open questions](docs/roadmap.md): milestones, open questions, key decisions.

## License

[MIT](LICENSE).
