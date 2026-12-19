"""The decision register must agree with itself.

`docs/DECISIONS_PENDING.md` is the owner's list of open decisions, and
other documents quote its counts. On 2026-11-22 it disagreed with itself
in two ways at once:

* the `# Group 2` heading did not exist, so its six decisions sat under
  "Group 1 — Blocks the pilot" and the register read as though **seven**
  decisions blocked the pilot when only D-POS-02 ever did;
* the introductory table said Group 3 held 14 entries; it held 20. The
  resulting total of 21 had been copied into `docs/STATUS.md` and
  `docs/RMS_FINAL_COMPLETION_REPORT.md`.

Neither is the kind of thing a reader checks, and both change what the
project looks like it is waiting on. These tests count the document
mechanically and hold the quoting documents to the same number.

They assert **structure and arithmetic only**. Nothing here has an
opinion about what any decision should be, or when it is answered.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"
REGISTER = DOCS / "DECISIONS_PENDING.md"

#: `## D-POS-02 — ...`, the heading that opens one decision.
DECISION = re.compile(r"^## (D-[A-Z]+-\d+)\b", re.M)
#: `# Group 2 — ...`, a group heading.
GROUP = re.compile(r"^# Group (\d+) — ", re.M)
#: `| **3 — New scope, nothing is blocked** | 20 | ...`, the intro table.
TABLE_ROW = re.compile(r"^\|\s*\*\*(\d+) — [^|]*\*\*\s*\|\s*(\d+)\s*\|", re.M)


@pytest.fixture(scope="module")
def register() -> str:
    return REGISTER.read_text(encoding="utf-8")


def _counts_by_group(text: str) -> dict[int, int]:
    """How many decisions actually sit under each `# Group N` heading."""
    marks: list[tuple[int, int | None]] = [
        (m.start(), int(m.group(1))) for m in GROUP.finditer(text)
    ]
    marks += [(m.start(), None) for m in DECISION.finditer(text)]
    marks.sort()

    counts: dict[int, int] = {}
    current: int | None = None
    for _, group in marks:
        if group is not None:
            current = group
            counts.setdefault(group, 0)
        elif current is not None:
            counts[current] += 1
    return counts


def test_every_group_has_a_heading(register):
    """Four groups are described in the prose; four must exist. (Three until
    2026-12-19, when Group 4 -- legal and operations -- was added.)"""
    groups = sorted(int(m.group(1)) for m in GROUP.finditer(register))
    assert groups == [1, 2, 3, 4], (
        "the register describes four groups; found headings for "
        f"{groups}. A missing heading silently moves its decisions into "
        "the group above — which is how six 'confirm what is built' "
        "items came to sit under 'Blocks the pilot'."
    )


def test_the_intro_table_counts_match_the_decisions_in_each_group(register):
    actual = _counts_by_group(register)
    declared = {int(m.group(1)): int(m.group(2)) for m in TABLE_ROW.finditer(register)}
    assert declared == actual, (
        f"the summary table claims {declared}; the document contains "
        f"{actual}. Correct the table, not the decisions."
    )


def test_exactly_one_decision_blocks_the_pilot(register):
    """Group 1 is the only group with a deadline, and the project plans
    around its size. If a second decision ever becomes a blocker that is
    a real event, and this test is where it should be acknowledged."""
    assert _counts_by_group(register)[1] == 1


def test_every_decision_identifier_is_unique(register):
    ids = DECISION.findall(register)
    duplicates = {i for i in ids if ids.count(i) > 1}
    assert not duplicates, f"repeated decision identifiers: {sorted(duplicates)}"
    # 27 until 2026-12-19: Group 4 added D-LEGAL-01..04 and D-OPS-01..02, then
    # QR table ordering added D-QR-01..04.
    assert len(ids) == 37, (
        f"{len(ids)} decision sections found, expected 37. If a decision was "
        "genuinely added or answered, update this number and the documents "
        "listed in test_quoting_documents_agree_on_the_total."
    )


def test_the_summary_table_lists_every_decision(register):
    """The table at the foot is what people read instead of the body."""
    body = set(DECISION.findall(register))
    summary = register.split("# Summary", 1)[1]
    listed = set(re.findall(r"\|\s*\*{0,2}(D-[A-Z]+-\d+)\*{0,2}\s*\|", summary))
    assert body - listed == set(), f"absent from the summary table: {sorted(body - listed)}"
    assert listed - body == set(), f"in the summary table but not the body: {sorted(listed - body)}"


@pytest.mark.parametrize("document", ["STATUS.md", "RMS_FINAL_COMPLETION_REPORT.md"])
def test_quoting_documents_agree_on_the_total(document):
    """Both of these quoted "21 open decisions", which was 1 + 6 + 14 and
    wrong by six. A stale count here is how a reader concludes the
    project is waiting on less than it is."""
    text = (DOCS / document).read_text(encoding="utf-8")
    total = len(DECISION.findall(REGISTER.read_text(encoding="utf-8")))
    stale = re.findall(r"\b(\d+) open decisions\b", text)
    wrong = [n for n in stale if int(n) != total]
    assert not wrong, (
        f"{document} says {wrong} open decisions; the register contains {total}."
    )
