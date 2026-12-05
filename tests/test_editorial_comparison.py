from dataclasses import replace

import pytest

from author import WritingRoom
from author.editorial import ALTERNATIVES, CONTEXT, LABEL, SOURCE, apply_choice, prepare_exercise


@pytest.mark.parametrize(("choice", "expected_revision"), [("original", 1), ("A", 2), ("B", 2)])
def test_two_none_declarations_leave_the_choice_with_the_editor(tmp_path, choice, expected_revision):
    room = WritingRoom(tmp_path)
    options = prepare_exercise(room)
    for key, candidate in options.items():
        compared = room.compare_candidate(candidate)
        assert compared["source_text"] == SOURCE
        assert compared["context"] == CONTEXT
        assert compared["returned_prose"] == ALTERNATIVES[key]
        assert compared["provider_declaration"] == ("NONE",)
        assert compared["return_channel"] == "other"
    assert not list((tmp_path / "decisions").iterdir())
    assert room.read_chapter(LABEL) == (1, SOURCE)
    assert apply_choice(room, options, choice) == (expected_revision, ALTERNATIVES.get(choice, SOURCE))


def test_read_only_comparison_uses_the_assigned_edition_and_raw_trailer(tmp_path):
    room = WritingRoom(tmp_path)
    options = prepare_exercise(room)
    c = options["A"]
    room.register_source(LABEL, "Later editor's chapter", expected_revision=1)
    assert room.compare_candidate(c)["source_text"] == SOURCE
    assert room.read_chapter(LABEL) == (2, "Later editor's chapter")
    with pytest.raises(ValueError, match="saved record"):
        room.compare_candidate(replace(c, prose="Altered"))
    source_file = tmp_path / "objects" / (c.source_sha256 + ".md")
    source_file.write_text("Other text", encoding="utf-8")
    with pytest.raises(ValueError, match="saved digest"):
        room.compare_candidate(c)


def test_missing_declaration_stays_missing_for_legacy_assignment(tmp_path):
    room = WritingRoom(tmp_path)
    a = room.prepare_assignment(source_label=LABEL, source_text=SOURCE, channel="human", brief="Review.")
    old = replace(a, source_revision=None)
    room.store.write_json("assignments", a.id, old.as_dict())
    c = room.ingest_return(old, "<<<BEGIN_CANDIDATE>>>\nA plain revision.\n<<<END_CANDIDATE>>>")
    review = room.compare_candidate(c)
    assert review["source_revision"] is None
    assert review["context"] == ()
    assert review["provider_declaration"] == ("MISSING",)
    assert review["return_channel"] == "human"


def test_public_reading_exercise_matches_reopened_results(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    out = tmp_path / "editorial.html"
    env = {**os.environ, "PYTHONPATH": str(root / "src")}
    subprocess.run([sys.executable, str(root / "tools/build_editorial_example.py"), str(out)],
                   cwd=tmp_path, check=True, env=env)
    assert out.read_bytes() == (root / "docs/editorial-review.html").read_bytes()
