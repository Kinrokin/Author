"""Render the public reading exercise from actual independent local chapter decisions."""
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

from author import WritingRoom, __version__
from author.editorial import prepare_exercise, apply_choice


def render():
    comparisons = {}
    saved = {}
    with TemporaryDirectory() as folder:
        for choice in ("original", "A", "B"):
            room = WritingRoom(Path(folder) / choice)
            options = prepare_exercise(room)
            if not comparisons:
                comparisons = {key: room.compare_candidate(c) for key, c in options.items()}
            saved[choice] = apply_choice(room, options, choice)

    source = comparisons["A"]
    facts = "".join(f"<li>{escape(fact)}</li>" for fact in source["context"])
    alternatives = "".join(f"""<article><h3>Alternative {key}</h3>
<p>{escape(option["returned_prose"])}</p>
<p class="declaration">Return author’s declaration: <code>NEW_CANON: {escape(", ".join(option["provider_declaration"]))}</code></p></article>"""
                           for key, option in comparisons.items())
    explanations = {
        "original": "Keeping the original leaves the writer’s text at its existing revision.",
        "A": "This decision saves a brother and a bicycle that conflict with the earlier chapter. The return author declared no new facts. The editor still has to judge the prose.",
        "B": "The paper under Ruth’s heel gives the receipt a physical presence. She still walks home, and both earlier facts hold.",
    }
    labels = {"original": "Keep the original", "A": "Adopt alternative A", "B": "Adopt alternative B"}
    results = "".join(f"""<details><summary>{labels[key]}</summary><div class="result">
<h3>Reopened chapter, revision {revision}</h3><p>{escape(text)}</p><p>{explanations[key]}</p></div></details>"""
                      for key, (revision, text) in saved.items())
    version = escape(__version__)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Which rewrite would you keep? | Author</title>
<style>
*{{box-sizing:border-box}}html{{background:#f7f5ef;color:#222d32;font:100%/1.55 system-ui,sans-serif}}
body{{max-width:52rem;margin:0 auto;background:#fffefb;border-top:.35rem solid #276757;padding:clamp(1.1rem,4vw,3rem)}}
h1,h2,h3{{font-family:Georgia,serif;line-height:1.18;color:#1f3732}}h1{{font-size:clamp(2rem,5vw,3rem);margin:.55em 0 .3em}}
h2{{margin:1.4em 0 .35em;font-size:1.5rem}}h3{{margin:0 0 .4rem;font-size:1.15rem}}p{{margin:.4rem 0 .9rem}}li{{margin-bottom:.25rem}}
.options{{display:grid;gap:1rem;grid-template-columns:repeat(auto-fit,minmax(min(16rem,100%),1fr))}}
article,.result{{padding:1rem;background:#f2f5ef}}article p:last-child,.result p:last-child{{margin-bottom:0}}.declaration{{font-size:.9rem}}code{{white-space:normal;overflow-wrap:anywhere}}
details{{border-bottom:1px solid #aabbb5}}summary{{padding:.75rem .3rem;cursor:pointer;font-weight:650}}a{{color:#14594d}}a:focus-visible,summary:focus-visible{{outline:3px solid #96521a;outline-offset:2px}}footer{{margin-top:2rem;border-top:1px solid #aabbb5;padding-top:1rem;font-size:.92rem}}@media print{{body{{max-width:none;border:0}}details,article{{break-inside:avoid}}}}
</style></head><body><nav aria-label="Portfolio"><a href="https://kinrokin.github.io/Kinrokin/">Robert King’s selected work</a></nav>
<main><h1>Which rewrite would you keep?</h1><p>Two fictional returns offer alternatives to the same assignment. You are the editor. Which one could you adopt while keeping the earlier chapter true?</p>
<h2>From the earlier chapter</h2><ul>{facts}</ul>
<h2>Assigned passage</h2><p>{escape(source["source_text"])}</p><p><b>The brief.</b> {escape(source["brief"])}</p>
<h2>The two returns</h2><div class="options">{alternatives}</div>
<h2>Open the result of your choice</h2><p>Each option reveals the chapter that Author reopened after that choice in a separate fictional room. These recorded examples run without an account or a model. Your browser does not send or save a choice.</p>
{results}</main><footer><p>To make your own local decision after installing Author {version}, run <code>author-room editorial --choose B</code>. Choose <code>A</code> or <code>original</code> to try the other outcomes.</p>
<p><a href="https://github.com/Kinrokin/Author/releases/tag/v{version}">Install Author {version}</a> &nbsp; <a href="https://github.com/Kinrokin/Author/blob/v{version}/tools/build_editorial_example.py">How these results were recorded</a></p></footer></body></html>
"""


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "docs/editorial-review.html"
    target.write_bytes(render().encode("utf-8"))
