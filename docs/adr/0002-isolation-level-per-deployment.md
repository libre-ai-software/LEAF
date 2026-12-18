# Isolation level per deployment, with a Weak level

The sandbox isolation level (Weak, Standard, Hardened, Strong) is set once per deployment by the operator. It is a hardening standard of the infrastructure, not a setting: Organizations, Projects and the UI never see it, and it is documented only to state how hard each deployment is. This reverses the earlier rule that each Project chose its level according to risk. The level is a property of the hosts, the risk of a weak level is shared by every tenant on them, and a per-Project choice would put a security decision with people who don't run the infrastructure.

Projects and the UI see only one capability: whether **Docker access** is available. At startup LEAF checks that the runtimes its level needs are present, and refuses to start, naming the missing runtime, if they are not. Configuration errors therefore reach the operator at boot, not an Agent halfway through a Run.

The new **Weak** level, Local only, gives Docker access on hosts without Sysbox (Docker Desktop on macOS and Windows, for example). The sandbox is the same container as at Standard. A Session with Docker access gets a per-Session `docker:dind` sidecar started with `--privileged`, and only that sidecar's socket is shared with the sandbox. The sidecar joins the sandbox's network namespace and its parent cgroup, keeps `/var/lib/docker` on a size-capped per-Session volume, and is suspended, resumed and removed with the sandbox. The existing network, quota and lifecycle rules for Docker access therefore still hold. The sandbox still never sees the host's Docker, but control of the sidecar's daemon means root on the host, so Weak is for single-tenant deployments running trusted code. It is never offered on Kubernetes, where it would need privileged pods.

## Considered Options

- **Host socket bind-mounted into the sandbox (Docker-out-of-Docker)**: rejected. Nested containers would escape the Session's quotas, Network rules and lifecycle, and the socket is root on the host.
- **Privileged DinD as a fallback runtime inside Standard**: rejected. It would blur Standard's guarantee; a named level keeps the weaker hardening explicit.
- **Level chosen per Organization or Project, with an Organization opt-in for Weak**: rejected. See above: the level belongs to the infrastructure.
- **Failing at Session start when Docker access is unavailable**: rejected in favour of the boot check and the Docker access capability.
