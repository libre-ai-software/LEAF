# ADR 0012 — Sandbox images: a Repository default, pinned and scanned, with LEAF tooling added at start

- Status: accepted
- Date: 2026-12-16
- Supersedes in part: ADR 0008 (Projects that use their own image must provide the document extractors)
- Amends: `../../CONTEXT.md` (Agent), `../../ARCHITECTURE.md` (agent sandboxing)

## Context

The glossary put the sandbox image on the Agent, configured per Project. But the toolchain an Agent needs (Node 22, JDK 21, …) follows the code it works on, not its role. LEAF also needs its own tooling in every sandbox: the agent tool driven by the Agent adapter, the document extractors (ADR 0008), and `dockerd` for Docker access (ADR 0011). Requiring every image to carry that tooling would force teams to rebuild their images each time LEAF updates it.

## Decision

- Each **Repository sets a default Sandbox image**. An Agent can **override** it, for example a security reviewer that needs scanners.
- A Sandbox image is given either as a **registry reference pinned by digest**, or as a **`devcontainer.json` in the Repository**, which the platform builds. A tag without a digest is resolved to a digest when it is configured, and stays pinned until someone changes it, so every Session of a Run starts from the same image.
- Every Sandbox image is **scanned before its first use**. A failed scan blocks the Run's entry check.
- The **host pulls** the Sandbox image, outside the sandbox and its Network rules, with registry credentials kept in the core's vault.
- A Sandbox image carries **only the Repository's toolchain**, plus `git` and a shell. LEAF **adds its own tooling at sandbox start**, from a read-only mount of self-contained binaries: the agent tool of the Agent adapter, the document extractors, and `dockerd` when Docker access is on.

## Considered Options

- **Image set per Agent only.** Rejected: every Agent of a Project would repeat the image of each Repository it works on.
- **Images must be built `FROM` a LEAF base image.** Rejected: teams would have to rebuild their images for every LEAF tooling update, and could not use stock images such as `node:22`.

## Consequences

- LEAF's tooling must be built as self-contained binaries that run on any common Linux base image (glibc and musl).
- LEAF can update its tooling without any change to Projects or images.
- A Run is reproducible with respect to its Sandbox image, but not to LEAF's tooling, which may change between Sessions.
