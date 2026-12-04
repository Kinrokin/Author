from pathlib import Path

import pytest

from author import WritingRoom
from author.cli import demo


def proposal(room, label="orchard"):
    parent = "The gate is shut."
    assignment = room.prepare_assignment(source_label=label, source_text=parent, channel="human",
                                         brief="Revise the gate scene")
    candidate = room.ingest_return(assignment, "<<<BEGIN_CANDIDATE>>>\nThe gate has a key.\n"
                                   "<<<END_CANDIDATE>>>\nNEW_CANON: UNKNOWN")
    decision = room.decide(candidate, action="adopt", human="Avery", reason="Prefer this sentence")
    return parent, candidate, decision


@pytest.mark.parametrize("entered", [(" UnKnOwN ",), [" missing\t"], "key", [None]])
def test_uncertain_answers_cannot_authorize_new_prose(tmp_path, entered):
    room = WritingRoom(tmp_path)
    parent, candidate, decision = proposal(room)
    with pytest.raises(ValueError):
        room.review_canon(candidate, facts=entered, human="Avery", reason="Checking the key")
    with pytest.raises(ValueError, match="separate canon review"):
        WritingRoom(tmp_path).promote(parent_text=parent, candidate=candidate, decision=decision)
    assert room.read_chapter("orchard") == (1, parent)


def test_reopened_review_matches_candidate_and_accepted_facts(tmp_path):
    room = WritingRoom(tmp_path)
    parent, candidate, decision = proposal(room)
    _, other, _ = proposal(room, "garden")
    receipt = room.review_canon(other, facts=["  The gate has a key. "], human="Avery", reason="Added a key")
    assert receipt["approved_facts"] == ["The gate has a key."]
    reopened = WritingRoom(tmp_path)
    reopened.store.write_json("canon-reviews", candidate.id, receipt)
    with pytest.raises(ValueError, match="for this return"):
        reopened.promote(parent_text=parent, candidate=candidate, decision=decision)
    own = reopened.review_canon(candidate, facts=(), human="Avery", reason="The earlier chapter established the key")
    reopened.store.write_json("canon-reviews", candidate.id, dict(own, approved_facts=[" UNKNOWN "]))
    with pytest.raises(ValueError, match="concrete facts"):
        reopened.promote(parent_text=parent, candidate=candidate, decision=decision)
    reopened.review_canon(candidate, facts=(), human="Avery", reason="Compared the earlier chapter again")
    assert reopened.promote(parent_text=parent, candidate=candidate, decision=decision) == candidate.prose
    assert WritingRoom(tmp_path).read_chapter("orchard") == (2, candidate.prose)


def test_each_demo_packet_remains_available(tmp_path, capsys):
    paths = []
    for _ in range(2):
        demo(tmp_path)
        path = next(i.split(": ", 1)[1] for i in capsys.readouterr().out.splitlines() if i.startswith("Assignment packet: "))
        paths.append(Path(path))
    assert paths[0] != paths[1]
    assert all(path.is_file() and (path.parent / "adopted-chapter.md").is_file() for path in paths)
