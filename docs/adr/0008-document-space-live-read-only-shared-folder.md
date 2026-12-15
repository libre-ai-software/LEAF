# ADR 0008 — The Document space is a live, read-only shared folder

- Status: accepted
- Date: 2026-12-15
- Supersedes in part: ADR 0004 (how Agents read Documents, and the per-Session Document versions in the audit log)
- Amends: `../../ARCHITECTURE.md` (agent sandboxing, deployment)

## Context

ADR 0004 had Agents read Documents through a read-only MCP tool filtered by the gateway, and required the audit log to record which Document versions each Session read. Agent tools (Claude Code, Codex, OpenCode) work best with plain files: they list, grep and open them natively, in the same way whichever tool runs. Documents are not only text pages: they can be any file, such as Markdown, text, PDF, Word or spreadsheets. Keeping versions and snapshots of those files is more machinery than LEAF needs.

## Decision

- The **Document space is a shared folder**: a tree of sub-folders holding the Project's Documents as files of any format. The folder itself is the Document space. There is no separate store behind it.
- `DocumentStore` is the API that writes into that folder: uploads from the UI, and writes by an Agent that has an explicit permission. A third-party module (for example a Confluence or Notion sync) is a job that writes into the folder, not a replacement store. Writes are atomic (temporary file, then rename), so a reader never sees a half-written file.
- There is **no version history**. An update overwrites a Document and a delete removes it. Anyone who needs history keeps the Documents in git or in the source system they sync from.
- A Document is **identified by its path**. A move is a delete plus an add. Specs link to Documents by path, and broken links are flagged (in the Spec view and at the Suite's entry check) rather than prevented.
- Every sandbox **mounts its Project's Document space read-only and live**, at a fixed path outside the Workspace, so Documents can never be committed by accident. Changes are visible straight away to running Sessions, including suspended ones (ADR 0002). Agents are not told about changes.
- The whole folder is mounted, never single files, so that atomic renames show up inside the sandbox:
  - Docker: a read-only bind mount of the Project's directory on a local volume.
  - Kubernetes: one ReadWriteMany PVC that only the Documents module writes to, mounted `readOnly` in each sandbox pod with `subPath: <project>`. A storage class that supports RWX becomes a requirement.
- There is **no access filtering inside a space**. Every Agent of the Project sees the whole space. Anything that must stay hidden does not belong there.
- Agents read **original files only**. The base sandbox image ships extractors (PDF, Office documents, spreadsheets). Projects that use their own image must provide them.
- The read-only Documents MCP tool is **removed**.

## Considered Options

- **Read-only MCP tool** (ADR 0004). Rejected: agents handle files natively and better, and the mount needs no gateway filtering.
- **Immutable snapshot pinned for each Session**, with a manifest of Document versions kept for the audit log. Rejected: it means managing versions of arbitrary files, snapshot creation, deduplication and garbage collection, which is too much machinery for the value it adds.
- **Text renditions next to each binary file.** Rejected: the Documents module would have to convert every format, and the folder tree agents see would no longer match what humans uploaded.

## Consequences

- A Session's Document context **cannot be reproduced**. The audit log no longer records the Document versions a Session read. It records every **change** to a Document space instead (add, update, move, delete, with who and when), so you can still tell which files existed during a Session.
- A Document can change or disappear while an Agent is using it.
- Kubernetes deployments need RWX storage (NFS, CephFS, EFS, …).
- Sandboxes now see their Project's Document space in addition to their Repository.
