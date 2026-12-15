# ADR 0004 — Documents are a separate base module

- Status: accepted, superseded in part by ADR 0008 (how Agents read Documents, audit of Document versions)
- Date: 2026-05-16
- Amends: `../../ARCHITECTURE.md` (Specs & Tickets module scope, list of base modules)

## Context

Each Project has a Document space shared by all its Repositories. `../../ARCHITECTURE.md` placed "Confluence-style knowledge pages" inside the Specs & Tickets module. Specs are now kept separate from the Document space (ADR 0001). Agents run in sandboxes with no network access, so they need a controlled way to read documents.

## Decision

- "Knowledge pages" are renamed **Documents**, and they live in the Project's **Document space**.
- Documents are owned by a new base module, **Documents**, which implements `DocumentStore`. It is scoped Organization > Project, like Specs & Tickets, and can be replaced by a third-party module, for example a Confluence or Notion sync.
- Agents read Documents through a **read-only MCP tool** filtered by the gateway. Documents are not copied into the Workspace. Writes go through the public API, either by a human or by an agent with an explicit permission.
- A Spec can **link** to Documents but never embeds them.

## Consequences

- Specs & Tickets is reduced to Epics, Tickets and Specs.
- There are now eight base modules.
- The context an Agent reads from Documents is not versioned with the code. The audit log has to record which Document versions each Session read, so the work stays traceable.
