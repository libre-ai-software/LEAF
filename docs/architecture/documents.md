# Document space

[← Architecture overview](../../ARCHITECTURE.md)

Each project has exactly one document space, shared by all its repositories: a shared folder holding the project's documents as files of any format (Markdown, text, PDF, Word, spreadsheets…) in a tree of sub-folders. The folder itself is the document space; there is no separate store behind it.

- **Writes**: `DocumentStore` is the API that writes into the folder, from humans' uploads in the UI or the API, or from an agent in a conversation once its user confirms the write (see [Conversations](conversations.md)). A plugin implementing `DocumentSource` (a Confluence or Notion sync, for example) writes into the folder through the `Documents` core service, which the core implements on top of `DocumentStore`; it never calls or replaces `DocumentStore`, since `DocumentStore` is internal. Writes are atomic (temporary file, then rename), so a reader never sees a half-written file.
- **No version history**: an update overwrites a document and a delete removes it. Teams that need history keep their documents in git or in the system they sync from. The audit log records every change to a document space (add, update, move, delete, with who and when), so the files that existed during a session can be told, though a session's document context cannot be reproduced.
- **Identity by path**: a document is named by its path, with no other metadata; a move is a delete plus an add. Specs link to documents by path, and broken links are flagged (in the spec view and at the run's entry check) rather than prevented.
- **Read-only, live mount**: every sandbox mounts its project's whole document space read-only, at a fixed path outside the workspace, so documents never end up in a commit. Changes are visible straight away to running sessions, suspended ones included, without notifying agents; a document can change or disappear while an agent uses it. The whole folder is mounted, never single files, so atomic renames show up inside the sandbox.
- **No access filtering** inside a space: every agent of the project sees all of it. Anything that must stay hidden does not belong there.
- **Original files only**: agents read the files as uploaded, with the document extractors (PDF, Office documents, spreadsheets) that LEAF adds to every sandbox.
