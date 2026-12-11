# 002 One typed work tree

> Superseded by [003](003-endeavour-hierarchy.md): Endeavour is the container, not a kind.

The owner thinks in nested pursuits: a life area contains goals, projects, tasks and recurring commitments, and those can nest further. Separate tables per kind would force a row to move between systems when a spark becomes a project. Multiple parents would make "where does this live?" ambiguous.

Use one `endeavours` table with a `parent_id`, a `kind`, shared fields and a few kind-specific fields. Every node has one home. Cross-cutting relationships use an undirected `endeavour_links` table. Weekly commitments use a `commitment_checkins` table and a strict today-only check-in rule; a missed Monday–Sunday week resets the streak. Moves are validated against the node's own subtree.

Consequences: parent and cycle rules live in application code and tests rather than the schema; the table name remains `endeavours` even though it holds every kind; the sidebar renders the tree and the overview derives its panels from the same flat list. The Atlas visual direction (blue-black-cornflower, Geist, contour ambient layer) is recorded in the work-tree spec.
