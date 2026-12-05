from __future__ import annotations

import argparse
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from .room import WritingRoom


def demo(root: Path):
    samples = files("author").joinpath("samples")
    original = samples.joinpath("chapter.md").read_text(encoding="utf-8")
    response = samples.joinpath("provider_return.txt").read_text(encoding="utf-8")
    workspace = root / "demo-runs" / uuid4().hex
    room = WritingRoom(workspace)
    label = "synthetic/chapter.md"

    def assign(text):
        return room.prepare_assignment(
            source_label=label, source_text=text, channel="human",
            brief="Offer an alternative that preserves the scene outcome.",
        )

    first = assign(original)
    packet_path = workspace / "DEMO_PACKET.md"
    packet = room.render_packet(first, original).encode("utf-8")
    packet_path.write_bytes(packet)
    # Retain the original latest-packet shortcut while keeping each run's own copy.
    room.store._replace(root / "DEMO_PACKET.md", packet)
    late = room.ingest_return(first, response)
    yes = room.decide(late, action="adopt", human="Demo editor", reason="Read the proposed ending")
    second_editor = WritingRoom(workspace)
    revision, opened = second_editor.read_chapter(label)
    correction = opened.replace("every pear tree ticking", "one pear tree ticking")
    second_editor.register_source(label, correction, expected_revision=revision)
    try:
        room.promote(parent_text=original, candidate=late, decision=yes)
    except ValueError as error:
        if "current chapter changed" not in str(error):
            raise
        print("Late adoption declined:", error)
    else:
        raise RuntimeError("the demonstration did not preserve the newer edit")
    _, survived = WritingRoom(workspace).read_chapter(label)
    print("After reopening:", survived.splitlines()[2])

    followup = assign(survived)
    renewed = response.replace("Ticking moved through the pear trees in scattered pockets",
                               "Ticking moved through the branches of that one pear tree")
    candidate = room.ingest_return(followup, renewed)
    decision = room.decide(candidate, action="adopt", human="Demo editor",
                           reason="The new version keeps the one-tree correction")
    room.promote(parent_text=survived, candidate=candidate, decision=decision)
    final_revision, final = WritingRoom(workspace).read_chapter(label)
    result_path = workspace / "adopted-chapter.md"
    result_path.write_text(final, encoding="utf-8")
    print(f"Approved revision {final_revision}:", final.splitlines()[-1])
    print("Assignment packet:", packet_path)
    print("Reopened chapter:", result_path)


def main():
    p = argparse.ArgumentParser(prog="author-room")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the two-editor synthetic chapter walkthrough")
    d.add_argument("--root", default=".author-room")
    edit = sub.add_parser("editorial", help="compare two synthetic returns and optionally apply a choice")
    edit.add_argument("--root", default=".author-room")
    edit.add_argument("--choose", choices=["original", "A", "B"], help="make a choice in a new isolated exercise")
    args = p.parse_args()
    if args.cmd == "demo":
        demo(Path(args.root))
    elif args.cmd == "editorial":
        from .editorial import walkthrough
        walkthrough(Path(args.root), args.choose)


if __name__ == "__main__":
    main()
