# Module system

[← Architecture overview](../../ARCHITECTURE.md)

A module = a declarative manifest + code implementing one or more core interfaces. It only requests the permissions it declares, and the core denies everything else.

```yaml
# module.yaml
id: acme/tracker-jira
version: 1.2.0
core: ">=1.0 <2.0"
runtime: grpc            # in-process | grpc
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

Two execution modes, from most integrated to most isolated:

1. **In-process (TypeScript)**: reserved for built-in modules, packages loaded by the core at startup.
2. **Separate gRPC process**: the default mode for third-party modules, in any language. The core embeds a module host inspired by go-plugin (HashiCorp): it launches the process, negotiates the interface version and monitors its health. On K8s, each module becomes a Deployment declared in the Helm chart.
Proposed extension points:

- **Providers**: implementations of core interfaces (specs, documents, SCM, tracker, agent, model, secrets, storage).
- **Workflow steps**: new `system` steps that workflows can use (security scan, doc generation…); review by a second agent is an `agent` step with its own agent.
- **Hooks**: reactions to events (notifications, syncs, metrics). They cannot block an action: a check that must block is a workflow step.
- **UI panels**: web components loaded into defined slots of the interface.
- **MCP tools**: each module can expose tools to agents through an MCP server filtered by the gateway, for example read-only access to the other repositories of the suite. Documents are not an MCP tool: they are mounted as files.

Modules are published as signed OCI images (cosign), which also serves as the distribution registry.
