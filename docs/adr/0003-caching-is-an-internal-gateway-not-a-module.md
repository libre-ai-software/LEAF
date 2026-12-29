# Caching is an internal gateway, not a module

Sandboxes install packages and pull images through pull-through caches. One internal component of the execution layer, the **artifact cache gateway**, stands in front of all of them and enforces their common rules: session token, organization separation, network rules, read-only access and audit. It is neither a module nor a core service, and opens no extension point: users never work with a cache, its settings already belong to network rules and the vault, and a plugin there would put third-party code on the path of every dependency an agent installs.

The software behind the gateway is **proposed**, not settled: Zot for images and Verdaccio for npm. It was chosen from documentation and source code only. The backends for PyPI, Maven and other ecosystems are still open.

## Considered Options

- **An "artifact manager" module**: rejected, since LEAF only caches artifacts. It would become right if LEAF had to keep, publish or let users browse what sessions build. That would need a store separate from the caches, because what an agent builds is untrusted and must never be served as if it came from an upstream.
- **Pulp for images, or for every ecosystem**: attractive as one service whose domains could map to organizations. Not chosen because, as of December 2026, pull-through caching is a tech preview in both its container and npm plugins, and it needs Postgres where a local LEAF can run on SQLite. From its code, its npm plugin also passes upstream tarball URLs through unchanged, which clients that follow them cannot reach from a closed network. It remains a candidate for PyPI and Maven.
- **CNCF Distribution for images**: simpler than Zot, but each instance proxies a single upstream.

## Consequences

- A cached artifact is served without contacting its upstream, so the egress proxy alone cannot apply a project's `deny` rule to it: the gateway must check the rules on every request.
- Backends stay replaceable, since sandboxes only ever see the gateway.
- Verdaccio only covers npm, and its upstreams and storage live in its config file, so we expect one instance per organization, with publishing and self-registration turned off.
- Docker's `registry-mirrors` setting only covers Docker Hub. For other registries, the sandbox's `dockerd` needs the containerd image store and one `hosts.toml` per registry.
- Before the backends are settled, a proof of concept must show, with the network closed, that a sandbox's `dockerd` pulls from Docker Hub and from another registry through Zot, and that `pnpm install` works through Verdaccio.
