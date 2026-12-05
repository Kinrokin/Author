# Author

[![CI](https://github.com/Kinrokin/Author/actions/workflows/ci.yml/badge.svg)](https://github.com/Kinrokin/Author/actions/workflows/ci.yml)

## Which rewrite would you keep?

A writer returns a scene about Ruth walking home from the locksmith. Both alternatives report `NEW_CANON: NONE`. Two details from an earlier chapter constrain the assignment. Compare what the writers actually wrote, choose an ending, and open what the editing room saved.

[Try the fictional editor’s choice in your browser](https://kinrokin.github.io/Kinrokin/editor/) · [Download the standalone reading exercise](https://raw.githubusercontent.com/Kinrokin/Author/v0.2.2/docs/editorial-review.html) · [Get the installable release](https://github.com/Kinrokin/Author/releases/tag/v0.2.2)

Author is a local writing room for chapter revisions. A return’s declaration comes from the writer or model who supplied it. The room preserves the assigned passage, earlier facts, proposed text and human decision. The editor judges continuity. Each browser result was recorded by applying a different choice to an independent room and reopening its chapter.

## Why this exists

Most AI writing workflows optimize the prompt. Long-form work eventually fails somewhere else:

- a rewrite was produced against stale context;
- a model invented a fact that later sessions quietly treated as canon;
- the newest output replaced better original prose simply because it was newer;
- multiple "independent" reviewers were primed by one another;
- nobody can reconstruct which model saw which version;
- a massive agent burns premium context doing bookkeeping instead of writing.

Author moves those problems out of the prompt and into an explicit control plane.

## Architecture

```text
                         HUMAN AUTHOR
                              │
                        adopt / retain
                              │
                 ┌────────────▼────────────┐
                 │   deterministic room    │
                 │ hashes · state · audit  │
                 └───────┬────────┬────────┘
                         │        │
              exact packet        validated return
                         │        │
          ┌──────────────▼─┐    ┌─▼──────────────┐
          │ ChatGPT / GPT │    │ Gemini / other │
          │ writer/reader │    │ writer/reader  │
          └────────────────┘    └────────────────┘
```

The controller itself makes **no model calls**. That is a feature: premium model context is spent on creative work,
while cheap deterministic code handles custody.

## Core guarantees

- **Source-bound work** — assignments include the exact SHA-256 of their parent source.
- **Chapter-specific promotion** — the saved chapter revision and latest saved human decision are compared under the same room writer lock.
- **Human-only adoption** — receiving a model return never promotes it.
- **Canon review** — missing, uncertain and proposed facts require a separate recorded review. The reader still judges whether a provider's declaration is truthful.
- **Strict return boundaries** — only prose inside the expected enclosure becomes candidate text.
- **Provider independence** — ChatGPT, Gemini, Copilot, local models, or human writers can all use the same packet protocol.
- **Original can win** — generating an alternative does not create an obligation to use it.
- **Private-by-design portfolio** — the included novel and provider return are synthetic.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e . pytest
pytest

author-room editorial
author-room editorial --choose B
author-room demo --root .author-room
```

The editorial command first shows the assigned text, earlier story facts and each returned alternative. Supplying `--choose original`, `--choose A` or `--choose B` runs a fresh fictional decision and prints the reopened chapter. The separate two-editor demo prints the human editor’s surviving sentence after a late rewrite is declined. It then approves a fresh rewrite against that sentence and prints the reopened ending. Each run has its own synthetic room. The command displays paths to its assignment packet and adopted chapter. The same command works from a wheel or source distribution installed outside this checkout.

## What does approving a rewrite change?

Suppose the draft says “The gate is shut.” A rewrite adds a key. An editor can prefer the new sentence before deciding whether the key already existed in the story. Recording that prose preference leaves the saved chapter alone.

If the provider marked the story change unknown or omitted its declaration, compare the rewrite with the earlier chapters. If the key is already established, record an empty list of new facts and the reason. If it is genuinely new, record the fact explicitly. While the answer is still uncertain, leave the review open. Promoting the reviewed rewrite replaces the current chapter only if the latest prose decision and source revision still match. A reader can reopen the room and see which text survived.

## Minimal Python example

```python
from author import WritingRoom

parent = "The original scene."
room = WritingRoom(".author-room")
assignment = room.prepare_assignment(
    source_label="chapter-01.md",
    source_text=parent,
    channel="chatgpt",
    brief="Write a genuinely different alternative. Preserve the outcome.",
)

packet = room.render_packet(assignment, parent)
print(packet)  # hand this packet to a model or human writer
```

Expected return protocol:

```text
<<<BEGIN_CANDIDATE>>>
replacement prose
<<<END_CANDIDATE>>>
NEW_CANON: NONE
```

The model has generated a **candidate**, not an edit to the book.

For manual edits in two sessions, read the chapter revision with
`revision, text = room.read_chapter("chapter-01.md")`. Supply that revision to
`room.register_source("chapter-01.md", edited, expected_revision=revision)`.
An outdated edit is declined with the existing chapter intact. Use the same stable chapter label
when preparing future assignments. Labels can name different chapters containing identical text.

After ingestion, `room.compare_candidate(candidate)` reads the original assigned passage, its context constraints, the returned prose and the declaration from the saved return. The `return_channel` field identifies the channel recorded on the assignment. It is operator-supplied metadata. The original source remains visible even after a later editor changes the working chapter.

`room.decide(candidate, action="adopt", human="…", reason="…")` records a prose decision.
`room.promote(parent_text=parent, candidate=candidate, decision=decision)` applies it if still current.
For a missing or uncertain declaration, review the actual prose and call
`room.review_canon(candidate, facts=(), human="…", reason="…")` to record that no facts changed,
or pass the facts found. For a declared proposal, the reviewer must approve the exact declared list.
Return a corrected candidate if any proposal is unacceptable.

## What makes it different from a normal agent framework

Author intentionally keeps the most consequential authority **out of the model loop**. A model can write,
criticize, or propose. It cannot silently mutate the authoritative manuscript merely because it produced a plausible answer.

This pattern is useful anywhere a nondeterministic model proposes changes to a durable human-owned artifact:
long-form fiction, research drafts, policy documents, design systems, legal drafting workflows, and other
multi-session knowledge work.

## Evidence

The public reference implementation currently has:

- **Regression tests for independent editors, reopen/retry, return provenance, and canon review**
- CI across **Python 3.10, 3.11, 3.12, and 3.13**
- a privacy guard that fails if protected production names enter the public tree
- a runnable synthetic novel and provider-return workflow
- fail-closed tests for stale parents and unratified canon changes

See the [engineering case study](docs/CASE_STUDY.md) for the design problem, trade-offs, and transferable architecture.

## Repository map

```text
src/author/               deterministic controller
examples/synthetic_novel/ public, invented demonstration source
tests/                    provenance and fail-closed tests
docs/ARCHITECTURE.md      system model and invariants
docs/THREAT_MODEL.md      failure modes and controls
docs/DESIGN_DECISIONS.md  engineering rationale
docs/CASE_STUDY.md        engineering/portfolio case study
docs/PORTFOLIO.md         what the project demonstrates
.github/workflows/ci.yml   multi-version test + privacy guard
```

## Privacy boundary

This repository intentionally contains **no unpublished production manuscript, personal author corpus, real
provider transcript, API credential, or production Writing Room state**. The public example is synthetic.

## Status

`v0.2.2` is a local reference implementation for a trusted writer on one computer. The review exercises saved chapters, human decisions, canon declarations and clean package installation. Editorial quality, hosted collaboration and a manuscript’s continuity still require separate evidence.

## License

MIT. See [LICENSE](LICENSE).
