# The core

[← Documentation](../README.md#documentation)

The core does only six things, and every module and plugin goes through it to do them. It must stay small, stable and strictly versioned (semver on its interfaces). These six **core components** are distinct from **core services**, the interfaces the core implements for plugins (see [Plugin system](plugin-system.md#core-services)).

| Component        | Role                                                                                                                                                                                | Proposed choice                                     |
|------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------|
| Identity and SSO | OIDC and SAML login, SCIM provisioning, the service account of each repository's SCM connection, under which agents' work is recorded                                               | Native OIDC + SAML via Dex or Keycloak as an option |
| Authorization    | RBAC per organization, project and module; fine-grained policies (who can run which agent on which repository)                                                                      | RBAC model + OPA policy engine                      |
| Audit            | Append-only log of every mutation and every agent action (tool called, file modified, command), with the human identity that triggered it                                           | Hash-chained table + SIEM export (OTLP, syslog, S3) |
| Event bus        | All modules and plugins communicate through typed events (`ticket.ready`, `run.finished`, `pr.merged`)                                                                              | Locally: in-process; on K8s: NATS JetStream         |
| Run engine       | Lifecycle of each run and rules no module or plugin can bypass (see [The run engine](run-engine.md)); durable execution: crash recovery, timeouts, retries, human approvals         | Temporal or Restate; Postgres table for the MVP     |
| Secrets          | Encrypted vault (AES-256-GCM), on-the-fly injection on the proxy side or use by the core itself (SCM credential for fetches and pushes, registry credentials), never in the sandbox | Native + Vault, AWS/GCP Secret Manager backends     |

The run engine's git operations go through the **git service**, the part of the core that owns the [repository clones](run-engine.md#repository-clones-and-workspaces). It also serves the Code module, and is neither a seventh component nor a core service that plugins can call.

On top sits a single **public API** (REST + OpenAPI, plus an SSE or WebSocket stream for real time) serving the UI, the CLI and third-party integrations. Nothing bypasses the API: that is what makes the audit reliable.

## Where the rest is described

- [The run engine](run-engine.md): suites, runs, the five run stages, tasks and sessions.
- [Workflows](workflows.md): the per-repository `.leaf/workflow.yaml`, its steps, loop-backs, reports and validation.
- [Agents](agents.md): agent catalogs, project configuration, harnesses, thinking levels and sessions.
- [Conversations](conversations.md): free exchanges between a user and an agent, outside any run.
