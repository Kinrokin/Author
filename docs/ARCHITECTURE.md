# Architecture

Sovereign Author separates **creative generation** from **authoritative custody**.

```text
                     HUMAN AUTHOR
                         │
                  explicit decision
                         │
        ┌────────────────▼────────────────┐
        │ Deterministic Writing Room      │
        │ source hashes · state · audit   │
        └───────┬──────────────┬──────────┘
                │              │
        source-bound packet    │ validated return
                │              │
          ┌─────▼─────┐  ┌─────▼─────┐
          │ Model A   │  │ Model B   │     ...
          │ writer    │  │ reader    │
          └───────────┘  └───────────┘
```

## Core invariants

1. **Source binding.** Every assignment carries the SHA-256 of the source it was prepared against.
2. **Model outputs are candidates.** Receipt is not adoption.
3. **Human-only promotion.** Promotion checks the saved latest decision for the saved candidate.
4. **Canon quarantine.** A missing or unknown declaration requires a recorded review. Explicit proposals require ratification of their exact list.
5. **Parent mismatch fails closed.** The chapter label, content digest and revision must match the saved parent when promotion commits.
6. **Provider independence.** The controller does not require a particular model provider.
7. **Deterministic custody.** Hashing, storage, parsing, and promotion rules do not depend on model judgment.

## Why this architecture

Long-form creative work has a different failure mode from ordinary chat: a plausible sentence can silently
change continuity, erase a better parent passage, or become "canon" merely because later models saw it.
Sovereign Author treats creative model output as an external proposal and keeps the authoritative state local.

## Local persistence and upgrades

`working/source.json` retains the most recently changed label and digest. Its chapters map records
each label's revision and content digest, plus the latest adoption receipt for retry.
Writers serialize through an operating-system file lock. Text and records are staged in the
same directory and atomically replaced. A failure before the chapter replacement can leave
unused immutable objects without advancing the chapter. The local filesystem and trusted
editor are prerequisites. Network shares, power-loss durability and direct third-party file
edits are outside the tested deployment.

Early single-chapter pointers reopen under their saved label. A legacy promotion often used
the label `working`. When one original chapter can be identified from saved candidates it is
retained. If several labels match, inspect the old text and use
`room.bind_legacy_chapter(label, expected_sha256=digest)` to name it explicitly.
Existing objects, assignments, provider-return records and human decisions remain on disk.
