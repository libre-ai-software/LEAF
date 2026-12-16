# ADR 0011 — Docker access through a Docker daemon per Session, inside the sandbox

- Status: accepted
- Date: 2026-12-16
- Amends: `../../ARCHITECTURE.md` (agent sandboxing, deployment)

## Context

Agents need Docker to run containers for tests (Testcontainers, `docker compose up` of a database or broker) and to check that a Dockerfile builds. Locally, LEAF itself starts sandboxes through the host's Docker socket. Giving that socket to an Agent, even behind a filtering proxy, would let it start containers on the host, outside its quotas and Network rules, and one filtering mistake would open the whole host.

## Decision

- **A sandbox never sees the host's Docker**, whatever the isolation level.
- **Docker access** is a right of an Agent, **off by default** and enabled per Agent in its Project's configuration. It covers running containers and building images. Pushing images to a registry is not allowed: an image built in a Session dies with it.
- A Session with Docker access gets **its own Docker daemon, inside its sandbox**. Containers the Agent starts are nested in the sandbox: they count against its quotas, share its network, and are destroyed with it.
- Nesting must not need `--privileged`. The runtime depends on the isolation level:

  | Level | Runtime that allows Docker inside |
  | --- | --- |
  | Standard | Sysbox (Linux hosts only) |
  | Hardened | gVisor (runsc) |
  | Strong | Kata Containers |

  A plain container without Sysbox offers no Docker access. If an Agent has Docker access and its Project's isolation level cannot provide it, the Run's entry check fails with that reason.
- **Docker's traffic follows the sandbox's Network rules**, with no Docker-specific exception: both the containers' outgoing traffic and the daemon's image pulls go through the egress proxy.
- Image pulls go through the Organization's **Registry mirror**, a pull-through cache that every Session's daemon uses and that needs no Network rule. The mirror's upstream registries are set as Organization Network rules.
- While a Session is suspended (ADR 0002), its Docker daemon and containers stay as they are, and keep counting against the Session's quotas. The maximum wait still ends the Session and removes everything.
- `dockerd` is not required in the Sandbox image: LEAF adds it at sandbox start when Docker access is on (ADR 0012).

## Considered Options

- **A privileged Docker-in-Docker sidecar per Session.** Rejected: `--privileged` breaks the isolation that the levels promise.
- **A filtering proxy in front of the host's Docker daemon.** Rejected: the Agent's containers would run as siblings on the host, outside quotas and Network rules, and the host would be one filtering mistake away from compromise.

## Consequences

- Local installations that want Docker access at the Standard level need Sysbox installed on a Linux host.
- macOS has no Linux kernel, so Docker access there means running LEAF inside an open-source Linux VM, Lima or Colima (an Ubuntu VM), with Sysbox or gVisor installed in it. The Strong level (Kata) also needs nested virtualization, which Apple's Virtualization framework offers only on M3 chips or later with macOS 15 or later. **This is not proven yet: a proof of concept with Lima or Colima on macOS must confirm it is feasible** before Docker access is promised on macOS. Docker Desktop's own nesting (Enhanced Container Isolation) is not an option, since it is neither open source nor free.
- On Windows, the same applies inside WSL2, which has a real Linux kernel.
- Kubernetes nodes need a RuntimeClass for gVisor or Kata to offer Docker access.
- Sessions with Docker access start slower and use more memory and disk. Disk quotas must account for pulled and built images.
- The Registry mirror becomes part of a LEAF installation, and of the air-gapped setup.
