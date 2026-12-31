# Recommended tech stack

[← Documentation](../README.md#documentation)

TypeScript everywhere, on Node.js LTS: a single language for the core, the UI, the plugin SDK and the Kubernetes integration. Three reasons:

- **The agent ecosystem is in TypeScript**: reference MCP SDK, ACP, Claude Agent SDK, OpenCode. LEAF drives these agents, so it may as well speak their language.
- **End-to-end shared types**: the same schema (a spec's frontmatter, for example) serves the editor, the API and the generated OpenAPI.
- **The largest contributor pool**, with no second toolchain to maintain.

The core's workload is mostly network waiting (API, SCMs, LLMs), which suits Node's model. Heavy processing runs in external binaries (ripgrep) or worker threads (tree-sitter indexing).

| Layer | Choice | Why |
| --- | --- | --- |
| Core, API, workers | TypeScript on Node.js LTS | A single language, distributed as a Docker image |
| Web UI | TypeScript + React, Monaco editor | Monaco for the Code module, rich Markdown editor (Tiptap) for specs |
| Contracts | Zod for the API and frontmatter, protobuf for extension points | OpenAPI generated from Zod schemas |
| Plugin host | gRPC (Connect-RPC) + in-house host inspired by go-plugin | Handshake, extension point and core service versions, health |
| Plugin SDK | TypeScript | Generated from the extension points' protobuf files; bundled plugins use it in-process. SDKs for other languages will come later |
| Kubernetes | `@kubernetes/client-node` | Sandbox pods created directly by workers, no operator |
| Database | Postgres, everywhere (a Docker container locally) | Drizzle ORM for the schema and queries, drizzle-kit for migrations |
| Durable execution | Temporal or Restate | First-class TypeScript SDK; crash recovery, long human approvals |
| Bus | NATS JetStream (nats.js client) | Lightweight; locally, in-memory in-process bus |
| Authentication | Native OIDC (openid-client), SAML via Dex | Dex is Apache 2.0, MIT-compatible |
| Policies | OPA (sidecar) | Access rules versioned as code, in Rego |
| Observability | OpenTelemetry (JS SDK) | Export to Prometheus, Grafana, Langfuse |

License caveat: every dependency must be MIT-compatible (MIT, Apache 2.0, BSD). AGPL, SSPL or BSL components (Coder, Redis 7.4 and later, Terraform) must be excluded from the core; Temporal Server, NATS and Dex are compatible. Harnesses and ACP adapters are not dependencies: LEAF does not ship them, and each deployment downloads its own (see [Harnesses](agents.md#harnesses)). An automated CI check (license-checker) enforces this from the first commit.

Supply-chain caveat: a "zero trust" project cannot import from npm without rules. In the core: few direct dependencies, pnpm with a frozen lockfile and install scripts disabled, verified npm provenance, automated auditing in CI and reviewed updates.
