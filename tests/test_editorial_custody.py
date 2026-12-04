from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
from threading import Barrier

import pytest

from author import WritingRoom
from author.integrity import sha256_text
from author.protocol import ProtocolError


def reply(prose="a revised scene", trailer="NEW_CANON: NONE"):
    return f"<<<BEGIN_CANDIDATE>>>\n{prose}\n<<<END_CANDIDATE>>>\n{trailer}"


def assign(room, label="chapter", text="original", id=None):
    return room.prepare_assignment(source_label=label, source_text=text, channel="human",
                                   brief="Preserve the ending", assignment_id=id)


def adopt(room, candidate):
    return room.decide(candidate, action="adopt", human="Avery", reason="Reviewed the wording")


def test_newer_edit_preserved_after_reopen(tmp_path):
    room = WritingRoom(tmp_path)
    c = room.ingest_return(assign(room), reply())
    d = adopt(room, c)
    other = WritingRoom(tmp_path)
    rev, _ = other.read_chapter("chapter")
    other.register_source("chapter", "human correction", expected_revision=rev)
    with pytest.raises(ValueError, match="changed"):
        room.promote(parent_text="original", candidate=c, decision=d)
    assert WritingRoom(tmp_path).read_chapter("chapter") == (2, "human correction")


def test_identical_text_on_another_chapter_and_after_undo(tmp_path):
    room = WritingRoom(tmp_path)
    left = assign(room, "left")
    right = assign(room, "right")
    c = room.ingest_return(left, reply())
    room.register_source("left", "other", expected_revision=1)
    room.register_source("left", "original", expected_revision=2)
    with pytest.raises(ValueError, match="changed"):
        room.promote(parent_text="original", candidate=c, decision=adopt(room, c))
    other = room.ingest_return(right, reply("right only"))
    room.promote(parent_text="original", candidate=other, decision=adopt(room, other))
    assert WritingRoom(tmp_path).read_chapter("left") == (3, "original")
    assert WritingRoom(tmp_path).read_chapter("right") == (2, "right only")


def test_superseded_decision_then_real_adoption(tmp_path):
    room = WritingRoom(tmp_path)
    c = room.ingest_return(assign(room), reply("First line.\n\nSecond line."))
    old = adopt(room, c)
    room.decide(c, action="retain_parent", human="Avery", reason="Keep the original")
    with pytest.raises(ValueError, match="superseded"):
        WritingRoom(tmp_path).promote(parent_text="original", candidate=c, decision=old)
    fresh = adopt(room, c)
    with pytest.raises(ValueError, match="superseded"):
        room.promote(parent_text="original", candidate=c, decision=old)
    assert room.read_chapter("chapter") == (1, "original")
    for _ in range(2):
        assert WritingRoom(tmp_path).promote(parent_text="original", candidate=c,
                                             decision=fresh) == "First line.\n\nSecond line."
    assert room.read_chapter("chapter")[0] == 2
    assert len(list((tmp_path / "decision-history").glob("*.json"))) == 3


@pytest.mark.parametrize("blank", ["", " \t ", "\n\n", "\r\n \t\r\n"])
def test_no_blank_prose_or_candidate(tmp_path, blank):
    room = WritingRoom(tmp_path)
    with pytest.raises(ProtocolError):
        room.ingest_return(assign(room), reply(blank))
    assert not list((tmp_path / "candidates").glob("*.json"))
    assert room.read_chapter("chapter")[1] == "original"


def test_identical_replies_have_two_links_and_idempotent_redelivery(tmp_path):
    room = WritingRoom(tmp_path)
    a, b = assign(room, id="A"), assign(room, id="B")
    first = room.ingest_return(a, reply())
    assert room.ingest_return(a, reply()) == first
    second = room.ingest_return(b, reply())
    assert first.id != second.id and first.return_sha256 == second.return_sha256
    links = [json.loads(p.read_text()) for p in (tmp_path / "returns").glob("*.json")]
    assert {v["assignment_id"] for v in links} == {"A", "B"}
    with pytest.raises(ValueError, match="already belongs"):
        room.prepare_assignment(source_label="chapter", source_text="original", brief="different",
                                channel="other", assignment_id="A")


@pytest.mark.parametrize(("trailer", "declaration", "facts"), [
    ("", "MISSING", ()), ("NEW_CANON: UNKNOWN", "UNKNOWN", ()),
    ("NEW_CANON: new sibling", "new sibling", ("new sibling",))])
def test_canon_requires_explicit_review(tmp_path, trailer, declaration, facts):
    room = WritingRoom(tmp_path)
    c = room.ingest_return(assign(room), reply("The quoted note read:\nNEW_CANON: NONE", trailer))
    assert c.new_canon == (declaration,)
    d = adopt(room, c)
    with pytest.raises(ValueError, match="canon review"):
        room.promote(parent_text="original", candidate=c, decision=d)
    if facts:
        with pytest.raises(ValueError):
            room.review_canon(c, facts=(), human="Avery", reason="read")
    room.review_canon(c, facts=facts, human="Avery", reason="Compared to published story facts")
    assert WritingRoom(tmp_path).promote(parent_text="original", candidate=c, decision=d) == c.prose


def test_malformed_declarations_and_unsaved_candidate(tmp_path):
    room = WritingRoom(tmp_path)
    a = assign(room)
    for trailer in ("NEW_CANON: NONE\nNEW_CANON: UNKNOWN", "NEW_CANON: ;"):
        with pytest.raises(ProtocolError):
            room.ingest_return(a, reply(trailer=trailer))
    c = room.ingest_return(a, reply())
    d = adopt(room, c)
    with pytest.raises(ValueError, match="saved record"):
        room.promote(parent_text="original", candidate=replace(c, prose="altered"), decision=d)


def test_competing_editors_have_one_committed_winner(tmp_path):
    r = WritingRoom(tmp_path)
    a = assign(r)
    options = [r.ingest_return(a, reply(t)) for t in ("one", "two")]
    jobs = [(c, adopt(r, c)) for c in options]
    barrier = Barrier(2)
    def submit(job):
        c, d = job
        room = WritingRoom(tmp_path)
        barrier.wait(timeout=5)
        try:
            return room.promote(parent_text="original", candidate=c, decision=d)
        except ValueError as error:
            assert "changed" in str(error)
    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(submit, jobs))
    assert outcomes.count(None) == 1
    winner = next(t for t in outcomes if t is not None)
    assert r.read_chapter("chapter") == (2, winner)


def test_legacy_pointer_is_reopened_and_past_records_preserved(tmp_path):
    r = WritingRoom(tmp_path)
    digest = r.store.put_object("old text", ".md")
    old_a = assign(r, "legacy", "old text")
    value = old_a.as_dict()
    value.pop("source_revision")
    r.store.write_json("assignments", old_a.id, value)
    a = replace(old_a, source_revision=None)
    c = r.ingest_return(a, reply("historical adoption"))
    d = adopt(r, c)
    saved = vars(d).copy()
    saved.pop("id")
    r.store.write_json("decisions", c.id, saved)
    old_d = replace(d, id=None)
    r.store.write_json("working", "source", {"label":"legacy", "sha256": digest})
    revived = WritingRoom(tmp_path)
    assert revived.promote(parent_text="old text", candidate=c, decision=old_d) == c.prose
    # Legacy 0.1 promotion called every adopted chapter 'working'.
    r.store.write_json("working", "source", {"label":"working", "sha256": sha256_text(c.prose)})
    assert WritingRoom(tmp_path).read_chapter("legacy") == (1, c.prose)
    assert r.store.read_json("assignments", a.id) == value
    assert r.store.read_json("decisions", c.id) == saved


def test_cli_reopens_corrected_then_approved_chapter(tmp_path, capsys):
    from author.cli import demo
    demo(tmp_path)
    demo(tmp_path)
    transcript = capsys.readouterr().out
    assert transcript.count("Late adoption declined:") == 2
    assert transcript.count("one pear tree ticking") == 2
    assert transcript.count("Approved revision 3:") == 2
    for path in (tmp_path / "demo-runs").iterdir():
        _, text = WritingRoom(path).read_chapter("synthetic/chapter.md")
        assert text == (path / "adopted-chapter.md").read_text(encoding="utf-8")


def test_interrupted_reply_does_not_reapply(tmp_path, monkeypatch):
    r = WritingRoom(tmp_path)
    c = r.ingest_return(assign(r), reply())
    d = adopt(r, c)
    original = r._write_heads
    def lose_reply(label, heads):
        original(label, heads)
        raise ConnectionError("simulated lost response")
    monkeypatch.setattr(r, "_write_heads", lose_reply)
    with pytest.raises(ConnectionError):
        r.promote(parent_text="original", candidate=c, decision=d)
    reopened = WritingRoom(tmp_path)
    assert reopened.promote(parent_text="original", candidate=c, decision=d) == c.prose
    assert reopened.read_chapter("chapter") == (2, c.prose)


def test_packaged_samples_match_public_examples():
    from importlib.resources import files
    examples = Path(__file__).resolve().parents[1] / "examples"
    samples = files("author").joinpath("samples")
    assert samples.joinpath("chapter.md").read_bytes() == (examples / "synthetic_novel/chapter.md").read_bytes()
    assert samples.joinpath("provider_return.txt").read_bytes() == (examples / "provider_return.txt").read_bytes()
