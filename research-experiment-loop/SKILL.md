---
name: research-experiment-loop
description: Understand papers, reproduce published results, and run reproducible scientific or engineering research with explicit project stages, canonical baselines, preregistered hypotheses, frozen provenance, machine-readable registries, cross-cycle interrupt scheduling, theory-practice balance, offline-to-online evidence ladders, visual review artifacts, symmetric verdicts, and claim closure. Use when starting paper study or replication, resuming research experiments, planning autonomous compute work, auditing old results, detecting stagnation or repeated failures, balancing theory with practice, converging competing method routes, investigating surprising results, transferring a research workflow to a new project, or deciding whether evidence is strong enough to promote a method or paper claim.
---

# Research Experiment Loop

Use this skill to turn exploratory research into small, auditable experiment cycles without suppressing useful intuition.

## Start Here

1. Read the nearest `AGENTS.md` and existing project control docs first.
2. Run `researchctl status` from the project root for a compact recovery view, then run
   `researchctl audit` when a `research/` registry exists.
3. Use `references/INDEX.md` to select only the references triggered by the current task. Do not preload
   unrelated modules; read every selected reference completely before acting.
4. If no registry exists, run `researchctl init`; supply the north star, primary problem,
   canonical baseline, evaluation protocol, and at least one stage-exit gate.
5. Use `researchctl stage` only at an experiment boundary. Keep one canonical baseline, one
   primary problem, and one active candidate; park unrelated lanes explicitly.
6. Paper reading and protocol recovery are control tasks, not experiments. Before reproduction compute,
   create a `replication` cycle. Before exploratory method changes, create one falsifiable experiment.
   Use `--template probe|oracle|instrumentation` for diagnostic-only work; only formal or replication
   cycles may be promoted.
7. Treat workflow changes as separate control work. Follow `references/workflow-evolution.md`; never
   auto-upgrade an active or frozen experiment, and require explicit user approval for changes to
   schema, provenance, verdict semantics, lifecycle, or agent authority.
8. Treat Markdown control files as event-triggered human views, not a second state machine. Read
   `references/control-docs.md` when creating or reorganizing `CURRENT_STATE`, `PLAN`, `TODO`,
   `DEVLOG`, `RESULTS_SCOREBOARD`, or daily reports; run `researchctl docs` after meaningful updates.

Project instructions always override this generic workflow.

## Choose A Lane

- **Planned lane**: closes a known matrix gap or tests a mechanism already named in the plan.
- **Breakthrough lane**: investigates a surprising large effect, visual anomaly, contradiction, or result that changes the likely research direction.

Do not demote a breakthrough lead merely because it was unplanned. Record its alternative explanations and define the cheapest discriminating test.

## Run One Cycle

### 1. Recover State

- Identify the canonical repo, branch, commit, dirty state, active experiment, current best baseline, and promotion gate.
- Distinguish the control, runtime, workflow, third-party, and artifact-store roles; do not collapse
  their provenance into one repo field.
- Confirm the current stage, north star, primary problem, canonical baseline ID, and parked lanes.
- Distinguish historical clues from fingerprinted evidence.
- Do not batch-clean untracked research artifacts.

### 2. Preregister

Write one sentence each for the question, hypothesis, independent variable, controls, primary metric, tail metric, visual evidence, alternative explanations, and stop conditions.

If the experiment cannot distinguish at least two explanations, redesign it before running.

### 3. Freeze Provenance

- Run `researchctl freeze` before outcome inspection.
- Bind dump, analysis, and online validation to one tracked code state.
- Record expanded config, data slice, seed/repetition policy, output path, and forbidden priors.
- When `research/repositories.yaml` exists, snapshot every declared control, runtime, workflow, and
  third-party Git role; reject tracked changes or drift from a pinned commit before formal compute.
- If source changes, commit or otherwise fingerprint it before regenerating evidence.
- Formal and replication cycles require a tracked-clean source state. Once frozen, do not rewrite,
  squash, or force-push the referenced history.
- Diagnostic templates inherit completion signals and project forbidden inputs. Formal cycles still
  require explicit seed and repetition policy.
- Set `RESEARCH_ACTOR` or pass `--created-by`; use `--approved-by` only for a real user/reviewer
  decision. Attribution supplements commit provenance and never replaces it.

### 4. Use The Evidence Ladder

Proceed in this order unless the preceding level cannot answer the question:

1. existing-artifact audit;
2. offline probe or simulation;
3. tracking-only or smallest runtime smoke;
4. full mapping/end-to-end run;
5. safety-set or benchmark expansion.

Do not use full runs to answer a question already settled offline.

### 5. Collect The Evidence Quartet

- numerical/probabilistic;
- spatial/visual;
- temporal/tail;
- causal intervention.

Read `references/evidence-and-verdicts.md` before making a strong positive or negative claim.

### 6. Produce A Human Review Artifact

Create a compact figure or sheet at the project's stable review path. Link the original artifacts rather than copying entire result trees. Explicitly record whether the user reviewed it. Register actual artifacts with `researchctl artifact`; do not register placeholders.

### 7. Judge Symmetrically

Apply the same provenance and evidence threshold to expected and unexpected results. Before claiming a signal is intrinsically weak, separate:

- signal information;
- calibration;
- temporal/reference alignment;
- consumer semantics;
- closed-loop feedback.

### 8. Close Or Escalate

Use `researchctl observe` for the post-run data walk. Record observations separately from interpretation, including unexpected spatial or tail behavior even when it was outside the hypothesis.

Close with `researchctl close`: verify that the expected action and completion signals occurred, then set the scientific decision, limitations, artifacts, human-review state, scoreboard/claim closure, and exactly one next discriminating question. An absent action cannot support a method verdict. Run the strict audit after closure. Promote only when the project-specific gate is met.

### 9. Evaluate Cross-Cycle Interrupts

Run `researchctl schedule` after closure. Keep it read-only by default. It may
recommend integrity review, breakthrough audit, reflection, constrained intuition, theory/practice
synchronization, synthesis, efficiency review, or human review. Use `--enqueue` only after checking
the reasons; queued tasks never launch experiments or modify method code. Complete them with
`researchctl task`.

For a long active run, append a cheap `researchctl checkpoint` event at a meaningful boundary.
The scheduler may then detect wall/compute stagnation before closure. A checkpoint never stops the
process or authorizes a scientific verdict.

## Use Subagents Deliberately

Subagents may act as read-only scout, blind visual observer, mechanism red-team, provenance auditor, or synthesis reviewer. Give each a narrow question and immutable inputs. The main agent retains code changes, evidence merging, and final scientific judgment.

## Routed Resources

`references/INDEX.md` groups the detailed references into core lifecycle, paper and literature,
workspace governance, and optional tools. The index states when to read and when to skip each module.

Use `researchctl` as the single command entry point. Before installation, invoke
`scripts/researchctl.py` from the skill root. Run `researchctl --help` for grouped commands and
`researchctl help <command>` for arguments. Direct script invocation is reserved for kit development
and debugging.
