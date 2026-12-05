from __future__ import annotations
from pathlib import Path
import uuid
from .integrity import sha256_text
from .models import Assignment, Candidate, Decision
from .protocol import validate_return
from .store import Store

class WritingRoom:
    """Deterministic controller. It never calls a model itself."""

    def __init__(self, root: str | Path):
        self.store = Store(root)

    def _heads(self):
        state = self.store.find_json("working", "source")
        if state is None:
            return {}
        if "chapters" in state:
            return state["chapters"]
        # Early rooms used one pointer. Promotions called the chapter "working".
        label = state["label"]
        if label == "working":
            labels = set()
            for path in (self.store.root / "candidates").glob("*.json"):
                candidate = self.store.read_json("candidates", path.stem)
                if sha256_text(candidate["prose"]) != state["sha256"]:
                    continue
                assignment = self.store.read_json("assignments", candidate["assignment_id"])
                labels.add(assignment["source_label"])
            if len(labels) == 1:
                label = labels.pop()
            elif len(labels) > 1:
                raise ValueError("legacy chapter identity is ambiguous; use bind_legacy_chapter")
        return {label: {"sha256": state["sha256"], "revision": 1}}

    def bind_legacy_chapter(self, label: str, *, expected_sha256: str):
        """Explicitly name a single legacy pointer, preserving its exact text."""
        if not label.strip():
            raise ValueError("chapter label required")
        with self.store.locked():
            old = self.store.read_json("working", "source")
            if "chapters" in old or old["sha256"] != expected_sha256:
                raise ValueError("legacy pointer no longer matches")
            self._write_heads(label, {label: {"sha256": expected_sha256, "revision": 1}})

    def _write_heads(self, label, heads):
        self.store.write_json("working", "source", {
            "label": label, "sha256": heads[label]["sha256"], "chapters": heads,
        })

    def _verified_text(self, digest, extension, mismatch):
        obj = self.store.root / "objects" / (digest + extension)
        text = obj.read_bytes().decode("utf-8")
        # Early Windows writers used text mode. Preserve a true CRLF object if it matches.
        if sha256_text(text) != digest:
            text = text.replace("\r\n", "\n")
        if sha256_text(text) != digest:
            raise ValueError(mismatch)
        return text

    def read_chapter(self, label: str) -> tuple[int, str]:
        head = self._heads()[label]
        return head["revision"], self._verified_text(
            head["sha256"], ".md", "chapter object does not match its saved digest")

    def register_source(self, label: str, text: str, *, expected_revision: int | None = None) -> str:
        """Save an editor's text. Pass its open revision for conflict-aware edits."""
        if not label.strip():
            raise ValueError("chapter label required")
        with self.store.locked():
            heads = self._heads()
            current = heads.get(label)
            revision = current["revision"] if current else 0
            if expected_revision is not None and revision != expected_revision:
                raise ValueError("chapter changed since it was opened")
            digest = self.store.put_object(text, ".md")
            if not current or current["sha256"] != digest:
                heads[label] = {"sha256": digest, "revision": revision + 1}
                self._write_heads(label, heads)
            return digest

    def prepare_assignment(self, *, source_label: str, source_text: str, channel: str, brief: str,
                           context: tuple[str, ...] = (), assignment_id: str | None = None) -> Assignment:
        if not source_label.strip():
            raise ValueError("chapter label required")
        with self.store.locked():
            heads = self._heads()
            digest = self.store.put_object(source_text, ".md")
            head = heads.get(source_label)
            if head is not None and head["sha256"] != digest:
                raise ValueError("assignment source differs from current chapter; reopen the chapter")
            revision = head["revision"] if head else 1
            a = Assignment(assignment_id or f"A-{uuid.uuid4().hex}", digest, source_label,
                           channel, brief, tuple(context), source_revision=revision)
            prior = self.store.find_json("assignments", a.id)
            if prior is not None and prior != a.as_dict():
                raise ValueError("assignment identifier already belongs to other work")
            if head is None:
                heads[source_label] = {"sha256": digest, "revision": revision}
                self._write_heads(source_label, heads)
            self.store.write_json("assignments", a.id, a.as_dict())
            return a

    def render_packet(self, assignment: Assignment, source_text: str) -> str:
        if sha256_text(source_text) != assignment.source_sha256:
            raise ValueError("source text does not match the assignment source hash")
        context = "\n".join(f"- {x}" for x in assignment.context) or "- none"
        return f"""# SOURCE-BOUND WRITING ASSIGNMENT

Assignment: {assignment.id}
Channel: {assignment.channel}
Source: {assignment.source_label}
Source SHA-256: {assignment.source_sha256}

## Brief
{assignment.brief}

## Context constraints
{context}

## Source
<<<BEGIN_SOURCE>>>
{source_text}
<<<END_SOURCE>>>

Return replacement prose only inside:
<<<BEGIN_{assignment.expected_enclosure}>>>
...
<<<END_{assignment.expected_enclosure}>>>

After the enclosure, include exactly one line:
NEW_CANON: NONE
or
NEW_CANON: UNKNOWN
or
NEW_CANON: <semicolon-separated proposals>
"""

    def ingest_return(self, assignment: Assignment, raw_return: str) -> Candidate:
        with self.store.locked():
            if self.store.read_json("assignments", assignment.id) != assignment.as_dict():
                raise ValueError("assignment does not match saved record")
            checked = validate_return(raw_return, assignment.source_sha256, assignment.expected_enclosure)
            rid = self.store.put_object(raw_return)
            # Candidate identity binds the assignment and its exact returned bytes.
            cid = "C-" + sha256_text(assignment.id + "\0" + rid)
            c = Candidate(cid, assignment.id, assignment.source_sha256, assignment.channel,
                          checked["prose"], rid, checked["new_canon"])
            self.store.write_json("returns", cid, {"assignment_id": assignment.id, "sha256": rid})
            self.store.write_json("candidates", cid, c.as_dict())
            return c

    def _saved_candidate(self, candidate: Candidate):
        if candidate.as_dict() != self.store.read_json("candidates", candidate.id):
            raise ValueError("candidate differs from saved record")

    def decide(self, candidate: Candidate, *, action: str, human: str, reason: str) -> Decision:
        if action not in {"adopt", "retain_parent", "reject"}:
            raise ValueError("invalid decision")
        if not human.strip() or not reason.strip():
            raise ValueError("record the deciding editor and reason")
        with self.store.locked():
            self._saved_candidate(candidate)
            d = Decision(candidate.id, action, human, reason, id=uuid.uuid4().hex)
            previous = self.store.find_json("decisions", candidate.id)
            if previous and "id" not in previous:
                self.store.write_json("decision-history", "legacy-" + candidate.id, previous)
            self.store.write_json("decision-history", d.id, vars(d))
            self.store.write_json("decisions", candidate.id, vars(d))
            return d

    def _checked_return(self, candidate, assignment):
        raw = self._verified_text(candidate.return_sha256, ".txt", "return object differs from saved digest")
        return validate_return(raw, candidate.source_sha256, assignment["expected_enclosure"])

    def _declared_facts(self, candidate):
        # Read the provider's actual trailer, including for pre-upgrade candidates.
        assignment = self.store.read_json("assignments", candidate.assignment_id)
        return self._checked_return(candidate, assignment)["new_canon"]

    def compare_candidate(self, candidate: Candidate) -> dict:
        """Read the assigned source, context and returned prose before an editorial decision."""
        self._saved_candidate(candidate)
        assignment = self.store.read_json("assignments", candidate.assignment_id)
        if assignment["source_sha256"] != candidate.source_sha256 or assignment["channel"] != candidate.channel:
            raise ValueError("candidate and saved assignment differ")
        checked = self._checked_return(candidate, assignment)
        if checked["prose"] != candidate.prose:
            raise ValueError("candidate prose differs from its saved return")
        return {
            "assignment_id": candidate.assignment_id, "candidate_id": candidate.id,
            "source_label": assignment["source_label"], "source_revision": assignment.get("source_revision"),
            "source_text": self._verified_text(candidate.source_sha256, ".md",
                                               "chapter object does not match its saved digest"),
            "context": tuple(assignment.get("context", ())), "brief": assignment["brief"],
            "return_channel": assignment["channel"], "returned_prose": checked["prose"],
            "provider_declaration": checked["new_canon"], "return_sha256": candidate.return_sha256,
        }

    @staticmethod
    def _reviewed_facts(facts, declared):
        if not isinstance(facts, (list, tuple)) or any(not isinstance(fact, str) for fact in facts):
            raise ValueError("supply a list or tuple of reviewed facts")
        facts = tuple(fact.strip() for fact in facts)
        if any(not fact or fact.upper() in {"NONE", "UNKNOWN", "MISSING"} for fact in facts):
            raise ValueError("record concrete facts or an empty reviewed list")
        if declared == ("NONE",) or (declared not in {("MISSING",), ("UNKNOWN",)} and facts != declared):
            raise ValueError("review must address the candidate's declared facts")
        return facts

    def review_canon(self, candidate: Candidate, *, facts: tuple[str, ...], human: str, reason: str):
        """Ratify the declared facts, or state the result of reviewing uncertain prose."""
        if not human.strip() or not reason.strip():
            raise ValueError("record the canon reviewer and reason")
        with self.store.locked():
            self._saved_candidate(candidate)
            declared = self._declared_facts(candidate)
            facts = self._reviewed_facts(facts, declared)
            receipt = {"candidate_id": candidate.id, "return_sha256": candidate.return_sha256,
                       "declaration": list(declared), "approved_facts": list(facts),
                       "human": human, "reason": reason}
            self.store.write_json("canon-reviews", candidate.id, receipt)
            return receipt

    def promote(self, *, parent_text: str, candidate: Candidate, decision: Decision) -> str:
        if decision.candidate_id != candidate.id or decision.action != "adopt":
            raise ValueError("human adoption decision required")
        if sha256_text(parent_text) != candidate.source_sha256:
            raise ValueError("candidate is not bound to this parent")
        with self.store.locked():
            self._saved_candidate(candidate)
            saved = self.store.find_json("decisions", candidate.id)
            expected = vars(decision).copy()
            if decision.id is None:
                expected.pop("id")  # a decision recorded by version 0.1
            if saved != expected:
                raise ValueError("adoption was superseded or never recorded")
            declared = self._declared_facts(candidate)
            a = self.store.read_json("assignments", candidate.assignment_id)
            label = a["source_label"]
            heads = self._heads()
            head = heads.get(label)
            if head is None and "source_revision" not in a:
                legacy = self.store.find_json("working", "source")
                if legacy and "chapters" not in legacy and legacy["label"] == "working":
                    raise ValueError("bind the existing legacy chapter before promotion")
                # Older rooms could contain assignments before saving any chapter.
                head = {"sha256": candidate.source_sha256, "revision": 1}
            receipt = {"candidate_id": candidate.id, "decision_id": decision.id}
            if head and head.get("adoption") == receipt:
                return candidate.prose
            if declared != ("NONE",):
                review = self.store.find_json("canon-reviews", candidate.id)
                if (not isinstance(review, dict) or review.get("candidate_id") != candidate.id
                        or review.get("return_sha256") != candidate.return_sha256
                        or review.get("declaration") != list(declared)
                        or not all(isinstance(review.get(k), str) and review[k].strip()
                                   for k in ("human", "reason"))):
                    raise ValueError("record a separate canon review for this return before adoption")
                self._reviewed_facts(review.get("approved_facts"), declared)
            if not head or head["sha256"] != candidate.source_sha256 or head["revision"] != a.get("source_revision", 1):
                raise ValueError("current chapter changed; compare the rewrite and prepare a new assignment")
            digest = self.store.put_object(candidate.prose, ".md")
            heads[label] = {"sha256": digest, "revision": head["revision"] + 1, "adoption": receipt}
            self._write_heads(label, heads)  # one commit point for the text pointer and retry receipt
        return candidate.prose
