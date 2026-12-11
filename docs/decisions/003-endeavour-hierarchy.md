# 003 Endeavour containers and item kinds

Decision 002 treated Endeavour as one kind among goals, projects, milestones, tasks and commitments. That made the container ambiguous and allowed parent combinations the owner does not want.

An Endeavour is now a flat, owner-scoped container: name, why/intention, description, colour, icon, review cadence, next review and status. General is seeded, cannot be renamed or archived, and receives standalone items. Goals, projects, milestones, tasks and commitments are items inside an Endeavour.

The API enforces the parent matrix: Goals and Projects sit directly under an Endeavour and cannot parent each other; Milestones require a Goal or Project; Tasks and Commitments are peers and may sit under an Endeavour, Goal, Project or Milestone; neither may parent anything. Names are unique among siblings in an Endeavour. Item links are undirected; commitment check-ins remain one row per completed local day.

Migration 0006 replaces the mixed table with `endeavours` and `endeavour_items` and preserves existing rows. Consequences: the schema no longer permits an Endeavour as an item kind; the sidebar is a flat list of containers with item trees; the API separates container and item routes; the AI tools must use the same matrix.
