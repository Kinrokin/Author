"""A fictional editor's choice, executed against the normal local WritingRoom."""
from pathlib import Path
from uuid import uuid4

from .room import WritingRoom


LABEL = "fictional/receipt.md"
SOURCE = "At the garage door, Ruth tucked the receipt into her shoe. The road home had never looked so long."
CONTEXT = ("Ruth is an only child.", "She sold her bicycle to pay the locksmith.")
BRIEF = "Keep the walk home and the established facts. Give the receipt a physical presence."
ALTERNATIVES = {
    "A": 'Her brother wheeled her bicycle out of the garage. "Hop on," he said. Ruth slipped the receipt into her shoe.',
    "B": "Ruth folded the receipt twice and slipped it under her insole. It made a small, sharp ridge under her heel all the way home.",
}


def prepare_exercise(room):
    assignment = room.prepare_assignment(source_label=LABEL, source_text=SOURCE, channel="other",
                                         brief=BRIEF, context=CONTEXT)
    return {
        key: room.ingest_return(assignment, f"<<<BEGIN_CANDIDATE>>>\n{text}\n<<<END_CANDIDATE>>>\nNEW_CANON: NONE")
        for key, text in ALTERNATIVES.items()
    }


def apply_choice(room, candidates, choice):
    """Apply only the chosen exercise path and return the durable chapter."""
    if choice == "original":
        for candidate in candidates.values():
            room.decide(candidate, action="retain_parent", human="Fictional sample editor",
                        reason="Keep the assigned text for this exercise.")
    else:
        candidate = candidates[choice]
        decision = room.decide(candidate, action="adopt", human="Fictional sample editor",
                               reason=f"The reader selected alternative {choice} in this fictional exercise.")
        room.promote(parent_text=SOURCE, candidate=candidate, decision=decision)
    return WritingRoom(room.store.root).read_chapter(LABEL)


def walkthrough(root: Path, choice=None):
    room = WritingRoom(root / "editor-exercises" / uuid4().hex)
    candidates = prepare_exercise(room)
    comparison = room.compare_candidate(candidates["A"])
    print("Fictional two-return exercise. Both responses are prepared examples.")
    print("Assignment:", comparison["brief"])
    print("Earlier story facts:", *comparison["context"], sep="\n  ")
    print("Assigned chapter:", comparison["source_text"], sep="\n")
    for key, candidate in candidates.items():
        comparison = room.compare_candidate(candidate)
        print(f"\nAlternative {key}:\n{comparison['returned_prose']}")
        print("Return author’s NEW_CANON declaration:", ", ".join(comparison["provider_declaration"]))
    if choice is None:
        print("\nBoth declarations came from the supplied returns. Compare the prose with the earlier facts.")
        print("Rerun with --choose original, --choose A, or --choose B to try a choice in a fresh sample room.")
    else:
        revision, reopened = apply_choice(room, candidates, choice)
        print(f"\nYour choice: {choice}\nReopened revision {revision}:\n{reopened}")
    print("Local exercise folder:", room.store.root)
