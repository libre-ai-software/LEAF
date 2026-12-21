# Plugin system

[← Architecture overview](../../ARCHITECTURE.md)

LEAF is meant to be used as is and extended one piece at a time: a developer keeps every module and changes only the integration they need, such as a tracker, an SCM or an agent harness. Three terms carry this:

- **Module**: a built-in functional area of LEAF, such as Specs & tickets or SCMs. A module is configured, never replaced.
- **Extension point**: a versioned interface, owned by the core or by a module, that a plugin implements, such as `TrackerProvider@v1`. It is the only way to extend LEAF.
- **Plugin**: a package that implements one or more extension points, and calls the core only through the Core services it declares. The GitHub and GitLab SCMs, the Claude Code and OpenCode harnesses and the read-only repository MCP tool are **bundled plugins**, shipped with LEAF; anyone can publish a third-party plugin for the same extension points.
- **Core service**: a versioned interface the core implements for plugins, such as `Tickets@v1`. It is the only way a plugin calls into LEAF. Extension points go from the core to plugins; Core services go from plugins to the core.

## Extension points

| Owner | Extension point | What a plugin does |
| --- | --- | --- |
| Core: event bus | `EventSubscriber` | Reacts to events: notifications, outside syncs. It cannot block anything: a check that must block is a workflow step. |
| Core: agents | `McpServer` | Exposes MCP tools to agents, filtered by the gateway, such as read-only access to the other repositories of the suite. Documents are not an MCP tool: they are mounted as files. |
| Specs & tickets | `TrackerProvider` | Syncs tickets and draft specs with an outside tracker (Jira, Linear, GitHub Issues, GitLab Issues…). |
| Documents | `DocumentSource` | Syncs a document space from an outside system (Confluence, Notion…), writing through the `Documents` Core service. |
| SCMs | `ScmProvider` | Connects an SCM: auth, webhooks, branches, PR/MR, CI statuses, review comments. |
| Agent harnesses | `AgentHarness` | Drives an agent tool (Claude Code, Codex, OpenCode, Gemini CLI…). |
| LLM gateway | `ModelProvider` | Serves models from a provider or a self-hosted endpoint. |
| Observability | `Exporter` | Sends traces, token costs and metrics to an outside backend. |

`SpecStore`, `DocumentStore` and `WorkspaceProvider` are **internal interfaces** between the core and its modules, neither extension points nor Core services: no plugin implements or calls them. Changing how specs are stored and validated, how the document space is written or how workspaces are prepared is a change to LEAF itself.

## Core services

A plugin never calls another plugin, and never calls an internal interface. When it needs something from LEAF, it calls a Core service: a narrow interface that the core implements on top of its internal interfaces and exposes only what a plugin is allowed to do. Internal interfaces can change freely; only Core services carry a semver guarantee toward plugins.

| Core service | Backed by | What a plugin does with it |
| --- | --- | --- |
| `Tickets` | Specs & tickets (`SpecStore`) | Reads, creates and updates tickets and draft specs, and records their external IDs. Used by `TrackerProvider`. |
| `Documents` | Documents (`DocumentStore`) | Writes, overwrites and deletes documents in a document space. Used by `DocumentSource`. |
| `PluginStore` | Core | Keeps the plugin's state in a key-value store, one per installed plugin. |

A Core service is added only when an extension point needs it. The other extension points get what they need as arguments of the core's calls, or through events. Publishing events is not a Core service: it is part of the extension point contract.

Core services are **global**: a plugin that uses `Tickets@v1` reaches the tickets of every project of every organization in the deployment, and a plugin that uses `Documents@v1` every document space. A plugin keys its own data by organization or project if it needs to. Install only plugins you trust with every tenant's data their Core services cover.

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
```

| Field | Meaning |
| --- | --- |
| `id`, `version` | The plugin's name and its own semver version. |
| `implements` | The extension points the plugin implements, and their major versions. |
| `uses` | The Core services the plugin calls, and their major versions. A plugin cannot call a Core service it does not list. |
| `secrets` | The only secrets the core hands to the plugin. |
| `network` | The only destinations the plugin can reach. |
| `events` | For an `EventSubscriber` only: the events it receives. |
| `config` | The JSON Schema of the settings the deployment operator gives the plugin when installing it. There is one set of settings per installed plugin, for the whole deployment. |

`implements` and `uses` are the whole compatibility contract: a plugin loads on any core that serves every version listed in both, and is refused otherwise.

The core denies everything a manifest does not declare. A plugin publishes only the events its extension points define (a `TrackerProvider` emits `ticket.synced`, for example), never events of its own.

A plugin owns no table in LEAF's database and ships no migrations. A plugin that needs state keeps it in `PluginStore`, which it must declare in `uses`, or in its own outside storage.

Only the operator of a LEAF deployment installs plugins, through the Helm chart; an organization administrator cannot. Since Core services are global, installing a plugin trusts it with the data of every organization.

## Execution

The plugin host chooses how a plugin runs; the manifest does not say:

1. **Bundled plugins** are TypeScript packages loaded in-process by the core at startup. They call Core services in-process.
2. **Third-party plugins** run as separate gRPC processes, in any language. The core embeds a plugin host inspired by go-plugin (HashiCorp): it launches the process, negotiates the extension point and Core service versions and monitors its health. The plugin calls Core services back over gRPC, through the plugin host. On K8s, each third-party plugin becomes a Deployment declared in the Helm chart.

## What a plugin cannot do

- **Block a run**: there are no blocking hooks; a check that must block is a workflow step.
- **Add workflow steps**: only the core provides `system` steps, and `script` steps are defined inline in each workflow.
- **Replace a module**, or implement or call an internal interface.
- **Call another plugin**: a plugin talks only to the core, through Core services.
- **Extend the web UI**: there are no UI panels before v1.0 (see [Roadmap](roadmap.md)).
- **Own tables** in LEAF's database.

## Distribution

Plugins are published as signed OCI images (cosign), which also serves as the distribution registry.
