# No Model Run In Phase 11D-C1

Phase 11D-C1 does not load a model, adapter, checkpoint, or local runtime.

## Forbidden In This Folder For C1

- model loading code
- adapter path usage
- training code
- cache generation
- parquet or arrow datasets
- runtime app wiring

## What This Folder Is For

- define task contracts
- define evaluation-case schema
- store small synthetic cases
- prepare Phase 11D-C2 prompt-only evaluation

## What Phase 11D-C2 May Do Next

- run prompt-only evaluation against a separately controlled inference boundary
- parse and post-check outputs with deterministic rules
- write task-specific eval reports

That future run still does not imply runtime approval.

## C2 Runner Rule

The committed C2 runner is mock/offline by default.

- No real model is loaded by default
- No repo-owned adapter path is used
- Any future real prompt runtime must be opt-in and external
