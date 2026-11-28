# Issue tracker: GitHub Issues

Issues and specs for this repo live on GitHub at `corejetuo924762/dshgo-mod`.
`docs/agents/workspace.yaml` pins the backend (`backendId: github`); this file
describes what that backend means for the agent skills.

## Conventions

- The spec is an issue tagged `wayfinder:map` (a map) or a spec issue whose
  implementation tickets name it under `## Parent`.
- Implementation tickets are one issue each, numbered from `01`, never a single
  combined tickets issue.
- Triage state is a label, not a `Status:` line; the role strings are in
  `triage-labels.md` and their colours in `label-colors.yaml`.
- Comments and conversation history append as issue comments, not as a
  `## Comments` heading in the body.
- Progress is recorded in the body's `## 进度` section through the tracker tool,
  which also stamps the time.

## When a skill says "publish to the issue tracker"

Create an issue with the tracker tool, passing the parent, the blocking edges and
the labels in the same call. Do not write files under `.scratch/`; that directory
is not the source of truth and the backend no longer reads it.

## When a skill says "fetch the relevant ticket"

Read the issue by number. The user will normally pass the number or the URL.

## Wayfinding operations

Used by `/wayfinder`. The **map** is an issue whose children each link back to it.

- **Map**: the `wayfinder:map` issue (Notes / Decisions-so-far / Fog body).
- **Child ticket**: an issue with a `wayfinder:research`, `wayfinder:prototype`,
  `wayfinder:grilling` or `wayfinder:task` label, carrying the question in the body.
- **Blocking**: native issue dependencies, written as `Blocked by: #NN, #NN`. A
  ticket is unblocked when every issue it lists is closed.
- **Frontier**: open, unblocked, unclaimed children; first by number wins.
- **Claim**: assign the issue before any work.
- **Resolve**: append the answer under an `## Answer` heading, close the issue,
  and add a context pointer (gist + link) to the map's Decisions-so-far.
