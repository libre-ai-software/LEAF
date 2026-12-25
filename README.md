<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/leaf-logo-dark.svg">
    <img src="assets/brand/leaf-logo.svg" alt="LEAF — Libre Extensible Agentic Factory" width="560">
  </picture>
</p>

# LEAF: Libre Extensible Agentic Factory

Open-source orchestration for coding agents, from spec to pull request.

A human validates a spec; agents implement it in isolated sandboxes, following the repository's workflow; one pull request per repository brings the work back for human review. Every step is traced, from the ticket to the line of code. LEAF is MIT-licensed in full, SSO, audit and RBAC included, runs on a workstation with Docker and scales out on Kubernetes.

## Status

LEAF is at the design stage: this repository holds its architecture, written while the MVP is specified. There is no code to run yet.

## Reading the documentation

1. [Glossary](GLOSSARY.md): the domain terms, each defined once.
2. [Architecture](ARCHITECTURE.md): the vision, the overview, the spec-driven flow and the modules.
3. [`docs/architecture/`](docs/architecture/): one document per part, listed in the architecture's [documentation map](ARCHITECTURE.md#documentation-map). The [roadmap](docs/architecture/roadmap.md) holds the milestones, open questions and key decisions.

## License

[MIT](LICENSE).
