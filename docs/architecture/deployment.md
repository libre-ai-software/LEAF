# Deployment

[← Architecture overview](../../ARCHITECTURE.md)

The same code deploys in two topologies: a single container to get started with one command, separate services to scale up.

|  | Local (Docker Engine) | Scale (Kubernetes) |
| --- | --- | --- |
| Installation | `docker compose up` | Helm chart |
| Processes | One "all-in-one" Node process (API, workers, git service, UI), plus one Compose service per third-party plugin | API, workers, scheduler, git service (single instance), LLM gateway, third-party plugins: separate Deployments |
| Database | SQLite or Postgres in a container | Managed Postgres or CloudNativePG |
| Event bus | In-memory | NATS JetStream |
| Sandboxes | Sibling containers started by LEAF via the host's Docker socket, which is never exposed to a sandbox (Sysbox or gVisor runtime, or a privileged DinD sidecar at the Weak level, for Docker access) | One pod per session, created by workers via the Kubernetes API, gVisor or Kata RuntimeClass |
| Registry mirror | Pull-through cache container | Pull-through cache Deployment |
| Package cache | Pull-through cache container | Pull-through cache Deployment |
| Repository clones | Local volume | Volume of the git service, mounted by no other pod |
| Storage | Local volume | S3-compatible bucket (artifacts, logs, snapshots) |
| Document spaces | Local volume, bind-mounted read-only into sandboxes | ReadWriteMany PVC (NFS, CephFS, EFS…), mounted read-only with `subPath: <project>` |
| SSO | Local user or OIDC | OIDC / SAML + SCIM |
| Scaling | Vertical | Worker autoscaling based on the queue (KEDA) |

On Kubernetes, workers get each workspace's content from the git service and copy it into the sandbox through its control channel: a sandbox never connects to the git service. While the git service restarts, new tasks wait and running sessions continue. It can be split by repository later if one instance is not enough.

No operator or custom resources (CRDs): workers directly create each session's pod and its NetworkPolicy via the Kubernetes API, and third-party plugins are Deployments declared in the Helm chart. The run engine thus remains the only source of truth for run state, with no duplicate state in etcd.

A pool of pre-warmed sandboxes cuts run startup to a few seconds. It can rely on agent-sandbox (a `kubernetes-sigs` project, Apache 2.0, designed for agent sandboxes and their pre-warmed pools) if its evaluation is conclusive, or on a pod pool maintained by the scheduler.

To plan from the start: an air-gap-compatible chart (mirrored images, agent tools supplied as files, self-hosted models via vLLM or Ollama), and a namespace-based multi-tenant mode.

## Agent sandboxing

Each session executes in its own ephemeral sandbox, destroyed at the end. It only sees the repository it works on (every repository of its project, read-only, for a conversation), plus its project's document space mounted read-only outside the workspace. The isolation level is set once per deployment by the operator, according to the risk of the code and agents it runs. The level is a property of the hosts, and the risk of a weak level is shared by every tenant on them, so the choice stays with the people who run the infrastructure. It is a hardening standard of the infrastructure, not a setting: organizations, projects and the UI never see it.

| Level | Technology | Runtime for Docker access | Use |
| --- | --- | --- | --- |
| Weak | Container, as Standard (Local only) | Privileged DinD sidecar per session | Local hosts without Sysbox (Docker Desktop on macOS or Windows), single tenant, trusted repositories and agents |
| Standard | Container + seccomp + non-root user + read-only filesystem outside the workspace | Sysbox (Linux hosts only) | Default locally; trusted internal repositories |
| Hardened | gVisor (runsc) | gVisor | Default on K8s |
| Strong | Kata Containers or Firecracker microVM | Kata Containers | Multi-tenant, external code, untrusted agents |

The operator also chooses whether the deployment offers Docker access. At startup, LEAF checks that the runtimes its level needs are present (gVisor or Kata for the sandboxes and, when Docker access is offered, Sysbox, gVisor, Kata or a working privileged DinD), and refuses to start if one is missing, naming it, so a configuration error reaches the operator at boot rather than an agent halfway through a run. Projects and the UI only see whether Docker access is available: when it is not, no agent can be given Docker access.

**Weak level.** The sandbox is the same as at the Standard level; only Docker access differs. It is a named level, rather than a privileged fallback inside Standard, so that the weaker hardening stays explicit. A session with Docker access gets a `docker:dind` sidecar started with `--privileged`, whose socket alone is shared with the sandbox through a per-session volume (`DOCKER_HOST`); the LEAF tooling mount then adds the `docker` CLI to the sandbox, not `dockerd`. The sidecar joins the sandbox's network namespace, so its image pulls and its containers' traffic go through the same proxy and network rules, and its daemon pulls through the registry mirror. The sandbox and its sidecar share one parent cgroup that carries the session's CPU and memory quotas, and `/var/lib/docker` sits on a size-capped per-session volume that counts against the session's disk quota. The sidecar is created only for sessions with Docker access, and is suspended, resumed and removed with its sandbox. The sandbox never sees the host's socket, but whoever controls the sidecar's daemon is root on the host: a malicious agent or an escape from a nested container compromises the host and every session on it. Weak is therefore never offered on Kubernetes, where it would need privileged pods.

When its task becomes `awaiting_human` mid-session (the agent asked a question, or the token budget has run out), or when its conversation goes idle, a session is suspended: its sandbox stays alive (Docker daemon and containers included), and the session can resume exactly where it stopped, with the same process, agent state, working copy and uncommitted files. After a limited wait (1 hour by default, set by the operator for the whole deployment), the session ends and everything is removed; a new session takes over when the human answers (see [Suspension](agents.md#suspension)). The wait counts against quotas differently from active time, and pre-warmed pools and autoscaling account for these idle sandboxes. If a node, a worker or the core stops, its sessions are lost, suspended ones included, and new ones replace them (see [Crashes and replacement](agents.md#crashes-and-replacement)). The audit log records the suspension, the human decision and its author, and the resumption or replacement.

Rules applied at every level:

- **No secrets in the sandbox**: LLM calls go through an egress proxy that injects credentials; the agent only sees a short-lived token scoped to this run. The SCM credential (PAT, app or OAuth token) of each repository's SCM connection is held by the core's vault, handed only to the git service and to the `ScmProvider` plugin of its SCM, and never enters a sandbox.
- **Nothing writable is shared**: no sandbox can write to something another sandbox reads, dependency caches included (see [Artifact cache gateway](#artifact-cache-gateway)).
- **Network closed by default**: egress only through the proxy, which enforces **network rules**: `allow` or `deny` rules on domain names (wildcards and optional port, no raw IPs), set per organization and per project. Everything is denied unless a rule allows it, a project can only narrow what its organization allows, and `deny` wins. Every denied connection is recorded in the audit log. NetworkPolicies on K8s, and the sandbox's Docker network locally, only force all traffic through the proxy.
- **One address for MCP tools**: the core serves every MCP tool of a session at one internal address, reached through the egress proxy with no network rule of its own and a token valid for that session only. No MCP server runs in the sandbox.
- **No direct push**: the agent only commits in its workspace, and the sandbox has no route to the SCM; no network rule can open one. The run engine pushes for it (see [Push](#push)). Only the SCMs module opens the PR, under the service account of the repository's SCM connection.
- **Docker access**: off by default, enabled per agent or per `script` step, and never given in a conversation (`docker: true`, with no project setting), and only possible if the deployment offers it. A session or `script` task with Docker access gets its own Docker daemon, through the runtime of its isolation level, never the host's socket (nested containers would escape the session's quotas, network rules and lifecycle, and the socket is root on the host), and never `--privileged` except for the Weak level's sidecar. It can run containers and build images, but not push images: an image built in a session dies with it. Its containers are nested in the sandbox: they count against the session's quotas, share its network, follow its network rules with no Docker-specific exception, and are destroyed with it. Image pulls go through the **registry mirror**, a pull-through cache behind the [artifact cache gateway](#artifact-cache-gateway). Sessions with Docker access start slower and use more memory and disk, which disk quotas account for.
- **Quotas**: CPU, memory, disk and maximum duration per session, added up per task and run; exceeding them = clean stop and an audit event. Token usage is recorded per session and added up the same way, but token budgets belong to the organization and project and are enforced by the LLM gateway. There is deliberately no token cap per session or per agent: the maximum duration bounds a runaway session.
- **Full traceability**: every executed command and every tool call is recorded in the audit log, tied to the person who launched the run or started the conversation.
- **Sandbox images**: each repository sets a default sandbox image, which an agent or a `script` step can override (a conversation, which reads every repository, uses the agent's override or else a minimal LEAF base image) (a security reviewer that needs scanners, for example). It is either a registry reference pinned by digest or a `devcontainer.json` in the repository, built by the platform; a tag is resolved to a digest when configured and stays pinned until changed, so every session of a run starts from the same image. Every image is scanned before its first use, and the host pulls it, outside the sandbox and its network rules, with registry credentials kept in the core's vault. An image only carries the repository's toolchain, plus `git` and a shell, so stock images such as `node:22` work: LEAF adds its own tooling at sandbox start from a read-only mount of self-contained binaries that run on glibc and musl bases (the agent tool, which LEAF [downloads at deployment](agents.md#harnesses) rather than ships, the document extractors for PDF, Office and spreadsheets, and `dockerd` with the `docker` CLI when Docker access is on, only the CLI at the Weak level), and updates it without any change to projects or images.

Locally, gVisor also works with Docker Engine on Linux; on macOS and Windows, the Standard level remains the default. Docker access at the Standard level needs Sysbox on a Linux kernel. On Windows, that means WSL2. On macOS, it means running LEAF inside an open-source Linux VM, Lima or Colima, with Sysbox or gVisor installed in it; the Strong level also needs nested virtualization, which Apple's Virtualization framework offers only on M3 chips or later with macOS 15 or later. This is not proven yet: a proof of concept must confirm it before Docker access at the Standard level or above is promised on macOS. Docker Desktop's Enhanced Container Isolation is not an option, being neither open source nor free. Where none of this is possible, the Weak level offers Docker access on any Docker Engine, Docker Desktop included, at the cost of one privileged container per session; on Docker Desktop, that container is confined to Docker Desktop's Linux VM.

### Artifact cache gateway

Sandboxes reach two pull-through caches, the **registry mirror** for container images and the [package cache](#package-cache) for language packages, through one internal component, the **artifact cache gateway**. It is part of LEAF, but neither a module nor a core service, and no plugin extends it (see [ADR 0003](../adr/0003-caching-is-an-internal-gateway-not-a-module.md)). A sandbox never talks to a cache directly, and the same rules apply to both:

- **Access**: a sandbox reaches the gateway through the egress proxy, with no network rule of its own, so installs and image pulls work with the network closed. The gateway checks the short-lived token of the session or `script` task on every request.
- **Read-only**: the gateway refuses every write, such as publishing a package or pushing an image. Only LEAF fills the caches, from the upstream registries.
- **Upstreams**: the registries the caches fetch from are set as organization network rules, and the caches reach them through the egress proxy. A project's `deny` rules still apply: the gateway checks them on every request, since cached content is served without contacting its upstream.
- **Credentials**: tokens for private registries are set per organization, stay in the core's vault and are used only between the caches and their upstreams.
- **Tenancy**: cached content is separated by organization. Within one, private packages and images are visible to every project.
- **Audit**: every refused request is recorded in the audit log.

The proposed software is Zot for images and Verdaccio for npm, to be confirmed by a proof of concept; the backends for other ecosystems are still open.

### Package cache

Every sandbox installs language packages (npm, PyPI, Maven…) through the **package cache**, behind the artifact cache gateway. It avoids repeated downloads; each workspace still runs its own install (see [Dependency setup](run-engine.md#dependency-setup)).

An agent can therefore install any package from its organization's allowed registries, not only those of the lockfile: adding a dependency requires it. A malicious package stays confined to the sandbox, and a lockfile change is visible in the suite PR.

### Push

The run engine takes the agent's commits out of the workspace through the sandbox's control channel, never through a git remote the agent can see, and the git service pushes them with plain git and the SCM credential, always to the branch it chose for the task, never one named by the agent.

- **Push points**: at the end of the task, before a session is suspended (so the human sees the work in progress), before a planned stop of the core, and at periodic checkpoints while there are new commits (every 10 minutes by default, configurable). A crashed session loses only the commits made since its last push.
- **Quarantine**: commits are untrusted input. Only git objects are taken from a workspace, never hooks or config, and they enter the repository clone only once they pass the checks.
- **Checks**: the engine refuses to push if the history is not a fast-forward of the last pushed commit (which also protects the spec's first commit), if a commit changes the spec's directory `specs/<id>/` or the workflow in `.leaf/` (never allowed), if the task's step has `commits: false`, if a commit changes CI configuration (`.github/workflows/`, `.gitlab-ci.yml`…) unless the agent is explicitly allowed to, or if a commit is not authored by the service account.
- **Merged commits**: when an agent resolves a merge conflict, commits that already come from the base branch are not checked again; only the agent's own changes are.
- **Refused push**: at a checkpoint or before a suspension, the reason goes back to the agent, which fixes its history in the same session; nothing is pushed until it is valid. At the end of the task, the task fails and the workflow's loop-back applies.
- **Authorship**: commits are authored by the service account, with trailers naming the agent, the session and the human who started the run. They are not signed, since no key can enter the sandbox; repositories that require signed commits on every branch must exempt `spec/` and `suite/` branches.
- **No fetch or pull**: everything the agent needs is in the workspace prepared by the run engine; other repositories are reachable only through the read-only MCP tool.

Secret scanning of commits is not a push check: it is an optional workflow step.
