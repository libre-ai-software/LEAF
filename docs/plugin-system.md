# Plugin system

[← Documentation](../README.md#documentation)

LEAF is meant to be used as is and extended one piece at a time: a developer keeps every module and changes only the integration they need, such as a tracker, an SCM or a harness launcher. Four terms carry this:

- **Module**: a built-in functional area of LEAF, such as Specs & tickets or SCMs. A module is configured, never replaced.
- **Extension point**: a versioned interface, owned by the core or by a module, that a plugin implements, such as `TrackerProvider@v1`. It is the only way to extend LEAF.
- **core service**: a versioned interface the core implements for plugins, such as `Tickets@v1`. It is the only way a plugin calls into LEAF. Extension points go from the core to plugins; core services go from plugins to the core.
- **Plugin**: a package that implements one or more extension points, and calls the core only through the core services it declares. The GitHub and GitLab SCMs, the Claude Code and OpenCode harness launchers and the read-only repository MCP tool are **bundled plugins**, shipped with LEAF; anyone can publish a third-party plugin for the same extension points.

## Extension points

| Owner            | Extension point   | What a plugin does                                                                                                                                                                                                                                                                                                                                |
|------------------|-------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Core: event bus  | `EventSubscriber` | Reacts to events: notifications, outside syncs. It cannot block anything: a check that must block is a workflow step.                                                                                                                                                                                                                             |
| Core: run engine | `McpServer`       | Exposes MCP tools to agents, such as read-only access to the other repositories of the suite. The core serves them to sessions, at the same address as its own. The run engine gives each session only the MCP tools its project set on its agent. Agents read documents as mounted files, not through an MCP tool.                               |
| Specs & tickets  | `TrackerProvider` | Syncs tickets both ways with an outside tracker (Jira, Linear, GitHub Issues, GitLab Issues…), and publishes draft specs to it one way, from LEAF.                                                                                                                                                                                                |
| Documents        | `DocumentSource`  | Syncs a document space from an outside system (Confluence, Notion…), writing through the `Documents` core service.                                                                                                                                                                                                                                |
| SCMs             | `ScmProvider`     | Connects a repository to its SCM's API, through the repository's own SCM connection: auth, webhooks, PR/MR (draft state and replies included), CI statuses, reviews and their comments, "changes requested" being one common event. Git operations (branches, pushes, merges) are done by the run engine with plain git, through the git service. |
| Harnesses        | `HarnessLauncher` | Returns the recipe that starts and configures a harness (Claude Code, Codex, OpenCode, Gemini CLI…), and declares the exact versions of the harness and of its ACP adapter, if any. The core runs the recipe and talks to the harness over ACP (see [Harnesses](agents.md#harnesses)).                                                            |
| LLM gateway      | `ModelProvider`   | Serves models from a provider or a self-hosted endpoint.                                                                                                                                                                                                                                                                                          |
| Observability    | `Exporter`        | Sends traces, token costs and metrics to an outside backend.                                                                                                                                                                                                                                                                                      |

`SpecStore`, `DocumentStore` and `WorkspaceProvider` are **internal interfaces** between the core and its modules, neither extension points nor core services: no plugin implements or calls them. `WorkspaceProvider` is how the run engine asks the git service for a [workspace](run-engine.md#repository-clones-and-workspaces). Changing how specs are stored and validated, how the document space is written or how workspaces are prepared is a change to LEAF itself.

## Core services

A plugin never calls another plugin, and never calls an internal interface. When it needs something from LEAF, it calls a core service: a narrow interface that the core implements on top of its internal interfaces and exposes only what a plugin is allowed to do. Internal interfaces can change freely; only core services carry a semver guarantee toward plugins.

| Core service  | Backed by                     | What a plugin does with it                                                                                                                                 |
|---------------|-------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `Tickets`     | Specs & tickets (`SpecStore`) | Reads, creates and updates tickets, reads draft specs, and records the external IDs of both. It never changes a spec's content. Used by `TrackerProvider`. |
| `Documents`   | Documents (`DocumentStore`)   | Writes, overwrites and deletes documents in a document space. Used by `DocumentSource`.                                                                    |
| `PluginStore` | Core                          | Keeps the plugin's state in a key-value store, one per installed plugin.                                                                                   |

A core service is added only when an extension point needs it. The other extension points get what they need as arguments of the core's calls, or through events. Publishing events is not a core service: it is part of the extension point contract.

Core services are **global**: a plugin that uses `Tickets@v1` reaches the tickets of every project of every organization in the deployment, and a plugin that uses `Documents@v1` every document space. A plugin keys its own data by organization or project if it needs to. Install only plugins you trust with every tenant's data their core services cover.

## Manifest

```yaml
# plugin.yaml
id: acme/tracker-jira
version: 1.2.0
implements: [TrackerProvider@v1]
uses: [Tickets@v1, PluginStore@v1]
secrets: [jira_api_token]
network: ["*.atlassian.net"]
config: ./config.schema.json
project_config: ./project-config.schema.json
```

| Field | Meaning |
| --- | --- |
| `id`, `version` | The plugin's name and its own semver version. |
| `implements` | The extension points the plugin implements, and their major versions. |
| `uses` | The core services the plugin calls, and their major versions. A plugin cannot call a core service it does not list. |
| `secrets` | The names of the only secrets the core hands to the plugin. Each organization stores its own values in the core's vault, and the plugin receives only those of the organization a call concerns. SCM credentials are the exception: they belong to each repository's SCM connection, and an `ScmProvider` plugin receives only the one of the repository a call concerns. |
| `network` | The only destinations the plugin can reach. |
| `events` | For an `EventSubscriber` only: the events it receives. |
| `config` | The JSON Schema of the settings each organization's administrators give the plugin. |
| `project_config` | Optional: the JSON Schema of the settings each project gives the plugin, such as the Jira project a LEAF project syncs with. |

`implements` and `uses` are the whole compatibility contract: a plugin loads on any core that serves every version listed in both, and is refused otherwise.

The core denies everything a manifest does not declare. A plugin publishes only the events its extension points define (a `TrackerProvider` emits `ticket.synced`, for example), never events of its own.

A plugin owns no table in LEAF's database and ships no migrations. A plugin that needs state keeps it in `PluginStore`, which it must declare in `uses`, or in its own outside storage.

Only the operator of a LEAF deployment installs plugins, through the deployment's declarative plugin list: Helm values on Kubernetes, a Compose override locally. An organization administrator cannot install one, but gives each installed plugin its organization's settings and secrets. Since core services are global, installing a plugin trusts it with the data of every organization.

## Execution

The plugin host chooses how a plugin runs; the manifest does not say:

1. **Bundled plugins** are TypeScript packages loaded in-process by the core at startup. They call core services in-process.
2. **Third-party plugins** run as separate gRPC processes, each in a container declared in the plugin list: a Deployment on K8s, a Compose service locally. The core embeds a plugin host inspired by go-plugin (HashiCorp): it connects to each plugin, negotiates the extension point and core service versions and monitors its health. The plugin calls core services back over gRPC, through the plugin host. The protocol is language-neutral, but LEAF provides only a TypeScript SDK for now; SDKs for other languages will come later (see [Roadmap](roadmap.md)).

## What a plugin cannot do

- **Block a run**: there are no blocking hooks; a check that must block is a workflow step.
- **Add workflow steps**: only the core provides `system` steps, and `script` steps are defined inline in each workflow.
- **Replace a module**, or implement or call an internal interface.
- **Call another plugin**: a plugin talks only to the core, through core services.
- **Extend the web UI**: there are no UI panels before v1.0 (see [Roadmap](roadmap.md)).
- **Own tables** in LEAF's database.

## Distribution

Plugins are published as OCI images signed with cosign, so any OCI registry can distribute them.
