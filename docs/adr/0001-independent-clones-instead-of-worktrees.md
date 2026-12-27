# Workspaces are independent clones, not git worktrees

LEAF keeps one bare clone of each repository outside any sandbox, and gives every session and `script` task a fresh, independent clone made from it. Worktrees would be faster and use less disk, but a worktree commits into the shared `.git`: every sandbox would need write access to it, so an agent could move other runs' branches, or plant a hook or git config that runs in the core, next to the SCM credential. We apply the same rule to everything sandboxes share, dependency caches included: no sandbox can write to something another sandbox reads.

## Considered Options

- **Git worktrees**: rejected for the reason above, and because on Kubernetes they need a read-write volume shared across nodes.
- **Clones that borrow objects from the kept clone** (git alternates on a read-only mount): nearly as cheap as worktrees, but the agent can read every object of the repository, and the kept clone must never prune an object still in use. It remains possible later for very large repositories.
- **One workspace reused by all the tasks of a spec target**: rejected, since uncommitted files or altered dependencies left by one agent would make later reviews and tests unreliable.
- **A package directory shared read-write between sandboxes**: rejected, since one compromised sandbox could poison the dependencies of every later one.

## Consequences

- Every workspace copies its branch's git objects and installs its dependencies again. A package cache that only LEAF writes to avoids repeated downloads, but not the rest of the install.
- Speeding up installs further means read-only snapshots of an install, which must never come from a sandbox where an agent ran.
