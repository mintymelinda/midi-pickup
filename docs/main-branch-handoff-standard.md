# Main-Branch Handoff Standard

## Requirement

The `main` branch must remain in a state that can be handed to a new engineer at any time. An engineer who has never participated in prior discussions must be able to clone `main`, understand the project and its current boundaries, identify the next useful work, and begin safely without relying on private conversation history or the author being available.

This is a continuous project constraint, not a milestone or a final-release task. Every merged change must preserve it.

## What a handoff-ready `main` must explain

A new engineer must be able to find the following information in the repository:

1. **Project identity and goal** — what is being built, the intended user-visible outcome, and the current product objective.
2. **Current scope and architecture** — the active development phase, approved architecture and interfaces, explicit non-goals, and any superseded designs that must not be treated as current.
3. **Actual repository state** — which capabilities and decisions are present on `main`, which work is complete, which work remains open, and which assumptions or limitations still apply.
4. **Next actions** — a prioritized, actionable sequence of work with dependencies and objective acceptance criteria. "Continue development" is not a sufficient next step.
5. **How to work safely** — environment/setup instructions, build and test commands, validation procedures, and how to interpret the important checks.
6. **Evidence and unresolved risk** — links to relevant specifications, reports and review artifacts, plus explicit provenance for facts, assumptions, unverified behavior and known blockers.

The README must be a useful entry point and point to the authoritative roadmap and deeper references. There must be one clearly identified source of truth for current work order and status; competing historical plans must be labelled as historical or superseded.

When work is split across parallel tracks, each track must have a clearly bounded authoritative roadmap. The README must link both, state their distinct authority and dependencies, and identify which evidence or implementation crosses between them. A parallel roadmap must not silently change another roadmap's scope, acceptance gate or completion status. The experimental characterization roadmap may authorize prototype-only hardware while the synthetic roadmap remains synthetic; neither may imply production release.

## Main-branch truth rules

- `main` is the handoff baseline. A reader must not need an unmerged branch, open pull request, chat transcript or maintainer explanation to understand the current project or its next step.
- An open or draft pull request is proposed work, not part of `main`. Do not describe its implementation as present or completed on `main` until it is merged.
- Roadmap status must describe the repository state accurately. Mark work completed only when its implementation and required validation are on `main`; reconcile stale pending-approval or in-progress labels promptly after merge.
- When a change alters project direction, architecture, scope, current status, known risks, validation commands or next steps, update the README, authoritative roadmap and relevant technical/runbook documents in the same change.
- Do not leave a merged change with an obsolete next step, a missing dependency, an undocumented assumption or a broken handoff path.
- If work is intentionally deferred or blocked, record why, what evidence is missing, what must happen next and what must not be assumed.

## Pull-request handoff review

Before a pull request is considered ready to merge, review its proposed resulting `main` as though handing it to an unfamiliar engineer. Confirm that:

- the README still identifies the product, active scope and authoritative roadmap;
- the roadmap accurately distinguishes merged work from proposed work and gives the next actionable task;
- acceptance criteria and dependencies are clear enough to start without guessing;
- setup, test and validation instructions match the actual repository;
- technical claims distinguish sourced facts, calculations, synthetic models, simulations and physical measurements;
- any known limitation, unresolved decision or safety boundary remains visible; and
- the relevant required checks pass for the exact proposed branch head.

A pull request that changes code but leaves the project's direction unclear is not complete. Documentation is part of the deliverable, not deferred cleanup.

## Handoff check

At any point, an engineer starting from a clean clone of `main` should be able to answer, using repository documentation alone:

1. What is this project trying to deliver?
2. What is currently in scope, and what is explicitly out of scope?
3. What has actually landed on `main`, and what remains unproven or blocked?
4. What is the highest-priority next task, and how will its completion be accepted?
5. How do I set up the environment and run the relevant validation?

If any answer depends on an unmerged pull request or private historical context, the handoff is not ready and the documentation must be corrected.
