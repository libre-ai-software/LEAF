# ADR 0009 — A Spec is a directory, with SPEC.md as its entry point

- Status: accepted
- Date: 2026-12-16
- Amends: ADR 0001 and ADR 0003 (what is committed as "the Spec"), `../../ARCHITECTURE.md` (spec lifecycle, spec format, consistency check)

## Context

`../../ARCHITECTURE.md` treated a Spec as a single Markdown file, committed as `specs/<id>.md`. Real specifications rarely fit in one file. A feature often needs a technical part and a design part, written separately, and images such as screenshots of a prototype or mockups of the screen to build. Putting all of that in one Markdown file makes it hard to read. Storing the extra files as Documents doesn't work either: Documents have no version history, can change at any time, and never enter the Repository. A Spec, by contrast, is frozen once validated and is committed with the code it describes.

## Decision

- A **Spec is a directory**. It holds a mandatory **`SPEC.md`** and any number of other files of any format, such as `technical.md`, `design.md` or `prototype.png`, possibly in sub-folders.
- `SPEC.md` is the **entry point**. It carries the frontmatter (`id`, `title`, `status`, `ticket`, `depends_on`, `supersedes`) and references the other files by **relative links**. No other file has a frontmatter, and the platform imposes no names or layout for them.
- Every file in the directory **belongs to the Spec**. The files are drafted, commented on and validated together, and freeze together once the Spec is validated. Changing any of them means writing a new Spec that `supersedes` this one.
- The whole directory is committed as `specs/<id>/` in each targeted Repository, as the first commit of the Spec branch.
- **Validation is blocked** while a relative link in a Markdown file of the Spec points to a file that is not in the directory, or points outside it. This is stricter than links to Documents, which are only flagged (ADR 0008), because the Spec is self-contained and cannot change after validation.
- The consistency check compares the **whole directory**. A file that was added, changed or removed in a Repository's main branch flags the Spec as drifted.
- When a draft Spec is published to the SCM's issue tracker (the optional one-way draft sync), `SPEC.md` becomes the issue's description and **every other file of the directory** is uploaded as an **attachment** of the issue, whether `SPEC.md` links to it or not, with links in the description rewritten to the attachments. The SCM platform's limits (maximum file size, allowed file types…) apply: a file it refuses is left out and named in the description, and the Spec is flagged as partially synced, without blocking the draft.
- A Spec's directory has a **size limit**: the total size of all its files, **5 MB by default**, configurable per Project. The editor refuses a file that would exceed it, and validation is blocked while a Spec is over it.
- Image descriptions are **not required**. An Agent whose Model cannot read images works from the Spec's text alone.
- Files in a Spec directory are not Documents, and Documents are never copied into a Spec. A Spec still **links** to Documents by path.

## Considered Options

- **A single Markdown file with images embedded as data URIs or hosted elsewhere.** Rejected: data URIs make the file unreadable and bloat diffs, and hosted images can change or disappear after validation.
- **Extra files as Documents in the Document space.** Rejected: Documents have no history, change live, and never reach the Repository, so the Spec as validated could not be reproduced.

## Consequences

- The Specs & Tickets module stores drafts of binary files (images, PDFs) as well as Markdown, and the editor must let users add, rename and remove files in a Spec.
- Each `TrackerProvider` connector must support issue attachments and report the limits of its platform.
- Agents find the whole Spec, images included, in their Workspace under `specs/<id>/`. They read images only if their Model supports it; otherwise they work from the text alone, so the text should carry what the Agent must not miss.
- Images now enter the Repository with every implemented Spec. The per-Spec size limit keeps that growth bounded.
