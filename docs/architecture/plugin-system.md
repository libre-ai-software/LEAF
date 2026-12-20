# Plugin system

[← Architecture overview](../../ARCHITECTURE.md)

LEAF is meant to be used as is and extended one piece at a time: a developer keeps every module and changes only the integration they need, such as a tracker, an SCM or an agent harness. Three terms carry this:

- **Module**: a built-in functional area of LEAF, such as Specs & tickets or SCMs. A module is configured, never replaced.
- **Extension point**: a versioned interface, owned by the core or by a module, that a plugin implements, such as `TrackerProvider@v1`. It is the only way to extend LEAF.
- **Plugin**: a package that implements one or more extension points. The GitHub and GitLab SCMs, the Claude Code and OpenCode harnesses and the read-only repository MCP tool are **bundled plugins**, shipped with LEAF; anyone can publish a third-party plugin for the same extension points.

## Extension points

| Owner | Extension point | What a plugin does |
| --- | --- | --- |
| Core: event bus | `EventSubscriber` | Reacts to events: notifications, outside syncs. It cannot block anything: a check that must block is a workflow step. |
| Core: agents | `McpServer` | Exposes MCP tools to agents, filtered by the gateway, such as read-only access to the other repositories of the suite. Documents are not an MCP tool: they are mounted as files. |
| Specs & tickets | `TrackerProvider` | Syncs tickets and draft specs with an outside tracker (Jira, Linear, GitHub Issues, GitLab Issues…). |
| Documents | `DocumentSource` | Syncs a document space from an outside system (Confluence, Notion…), writing through `DocumentStore`. |
| SCMs | `ScmProvider` | Connects an SCM: auth, webhooks, branches, PR/MR, CI statuses, review comments. |
| Agent harnesses | `AgentHarness` | Drives an agent tool (Claude Code, Codex, OpenCode, Gemini CLI…). |
| LLM gateway | `ModelProvider` | Serves models from a provider or a self-hosted endpoint. |
| Observability | `Exporter` | Sends traces, token costs and metrics to an outside backend. |

`SpecStore`, `DocumentStore` and `WorkspaceProvider` are **internal interfaces** between the core and its modules, not extension points: no plugin implements them. Changing how specs are stored and validated, how the document space is written or how workspaces are prepared is a change to LEAF itself.

## Manifest

```yaml
# plugin.yaml
id: acme/tracker-jira
version: 1.2.0
implements: [TrackerProvider@v1]
secrets: [jira_api_token]
network: ["*.atlassian.net"]
config: ./config.schema.json
```

| Field | Meaning |
| --- | --- |
| `id`, `version` | The plugin's name and its own semver version. |
| `implements` | The extension points and their major versions. They are the whole compatibility contract: a plugin loads on any core that serves every version it lists, and is refused otherwise. |
| `secrets` | The only secrets the core hands to the plugin. |
| `network` | The only destinations the plugin can reach. |
| `events` | For an `EventSubscriber` only: the events it receives. |
| `config` | The JSON Schema of the settings an administrator gives the plugin when installing it. |

The core denies everything a manifest does not declare. A plugin publishes only the events its extension points define (a `TrackerProvider` emits `ticket.synced`, for example), never events of its own.

A plugin owns no table in LEAF's database and ships no migrations. A plugin that needs state keeps it in the key-value store the core gives each installed plugin, or in its own outside storage.

## Execution

The plugin host chooses how a plugin runs; the manifest does not say:

1. **Bundled plugins** are TypeScript packages loaded in-process by the core at startup.
2. **Third-party plugins** run as separate gRPC processes, in any language. The core embeds a plugin host inspired by go-plugin (HashiCorp): it launches the process, negotiates the extension point versions and monitors its health. On K8s, each third-party plugin becomes a Deployment declared in the Helm chart.

## What a plugin cannot do

- **Block a run**: there are no blocking hooks; a check that must block is a workflow step.
- **Add workflow steps**: only the core provides `system` steps, and `script` steps are defined inline in each workflow.
- **Replace a module** or implement an internal interface.
- **Extend the web UI**: there are no UI panels before v1.0 (see [Roadmap](roadmap.md)).
- **Own tables** in LEAF's database.

## Distribution

Plugins are published as signed OCI images (cosign), which also serves as the distribution registry.
