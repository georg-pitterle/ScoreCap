# Dynamics When Reading With Claude Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude reads dynamic marks and hairpins along with the notes, and the
MusicXML file shows them and plays them, so rehearsal MP3s get louder and
softer where the score does.

**Architecture:** The short notation gains three optional marks on a note
token (a `p:` prefix, `<`/`>` opening a hairpin, a trailing `!` closing it).
`transcript.py` parses them onto the frozen `Event`, checks that hairpins open
and close in turn, and writes `<direction>` elements around the notes.
`voices.split` already hands events to each line with `dataclasses.replace`,
so divided voices keep the marks. The prompt in `reader.py` tells Claude to
write them.

**Tech Stack:** Python 3.11+, `xml.etree.ElementTree`, pytest. No new
dependency.

**Spec:** [docs/superpowers/specs/2026-12-05-dynamik-claude-design.md](../specs/2026-12-05-dynamik-claude-design.md)

## Global Constraints

- Code, docstrings, comments and test names in English; everything under
  `docs/` in German.
- `from __future__ import annotations`, relative imports, lines under 88
  characters, frozen data classes, invalid values raise `ValueError` in the
  constructor.
- Tests check behaviour, never construction: no `isinstance`, no call counts,
  no reading of source. Test names are whole sentences about what the user
  experiences. Each test runs in milliseconds.
- The Audiveris path (`omr.py`, `playable_only`) does not change: dynamics
  stay out there.
- Dynamic marks: `pp p mp mf f ff sfz fp`. Hairpins: `<` crescendo, `>`
  diminuendo, `!` closes.
- `<sound dynamics>`: pp 36, p 54, mp 71, mf 89, f 106, ff 124. `sfz` and `fp`
  get no `<sound>`: a lasting level would be wrong for an accent; MuseScore
  plays them from the mark itself.
- No test starts Claude Code; `reader` tests inject the run function as they
  do today.
- Run tests with `.venv/Scripts/python.exe -m pytest -q`.
- Conventional Commits naming the benefit; do not push; do not touch
  `CHANGELOG.md` or the version.
- The branch `sonnet-reader` already holds the uncommitted switch to Sonnet
  (`scorecap/reader.py`, `MODEL`) and the spec. Task 1 commits both before
  anything else.

## Review Focus

- **A dynamic on a whole-bar rest** (`p:R`): parses, and the direction stands
  at the start of that measure. Test in Task 2 and Task 4.
- **A hairpin in a divided voice that ends on a single note or runs through a
  rest:** every line gets the hairpin opened and closed, none is left open.
  Test in Task 3.
- **The piano's two lines on one staff:** each direction carries the voice
  and staff of its line, so a right-hand crescendo does not land on the left
  hand. Test in Task 4.
- **Every mark on one token** (`f:<x:C4:q~!`) and `fp:` never read as `f:`.
  Test in Task 2.
- **A hairpin that opens and closes on the same note** (`<C5:q!`) is valid, not
  reported. Test in Task 2.

---

### Task 1: Commit the Sonnet switch and the spec

**Files:**
- Commit: `scorecap/reader.py` (already changed), `docs/superpowers/specs/2026-12-05-dynamik-claude-design.md`, this plan

- [ ] **Step 1: Run the reader tests**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_reader.py`
Expected: all pass.

- [ ] **Step 2: Commit the model switch on its own**

```bash
git add scorecap/reader.py
git commit -m "feat: read scores with Claude at half the cost to the plan"
```

- [ ] **Step 3: Commit spec and plan**

```bash
git add docs/superpowers/specs/2026-12-05-dynamik-claude-design.md docs/superpowers/plans/2026-12-05-dynamik-claude.md
git commit -m "docs: plan dynamics for scores read with Claude"
```

---

### Task 2: Notation carries dynamics and hairpins, checked

**Files:**
- Modify: `scorecap/transcript.py` (`Event`, `_event`, `parse`, `NOTATION`)
- Test: `tests/test_transcript.py`

**Interfaces:**
- Produces: `transcript.DYNAMICS: dict[str, int | None]` - mark to `<sound
  dynamics>` value, `None` for `sfz` and `fp`.
- Produces: `Event.dynamic: str = ""` (a key of `DYNAMICS` or empty),
  `Event.opens: str = ""` (`"<"`, `">"` or empty), `Event.closes: bool =
  False`. `Event.__post_init__` raises `ValueError` for an unknown mark or
  opener.

- [ ] **Step 1: Write the failing tests**

```python
DYNAMIC = """\
voice S: Soprano, G
voice B: Bass, F

bar 4/4
S: p:C5:q <D5:q E5:h
B: p:R

bar
S: F5:h! fp:G5:h
B: f:<x:C3:q~! x:C3:q C3:h
"""


def test_a_dynamic_mark_holds_from_the_note_it_stands_on():
    score = parse(DYNAMIC)
    soprano = [event.dynamic for bar in score.bars for event in bar.music[0]]

    assert soprano == ["p", "", "", "", "fp"]


def test_a_hairpin_may_run_across_a_barline():
    score = parse(DYNAMIC)
    soprano = [event for bar in score.bars for event in bar.music[0]]

    assert soprano[1].opens == "<"
    assert soprano[3].closes


def test_every_mark_fits_on_one_note():
    note = parse(DYNAMIC).bars[1].music[1][0]

    assert (note.dynamic, note.opens, note.spoken, note.tied, note.closes) == (
        "f", "<", True, True, True
    )


def test_a_rest_for_the_whole_bar_may_carry_the_dynamic_of_the_entry():
    assert parse(DYNAMIC).bars[0].music[1][0].dynamic == "p"


def test_a_hairpin_may_open_and_close_on_one_note():
    parse(DYNAMIC.replace("<D5:q E5:h", "<D5:q! E5:h").replace("F5:h!", "F5:h"))


def test_an_unknown_dynamic_is_named_with_its_bar():
    with pytest.raises(TranscriptError) as caught:
        parse(DYNAMIC.replace("p:C5:q", "ppp:C5:q"))

    assert "bar 1, Soprano" in str(caught.value)


def test_a_hairpin_left_open_is_sent_back_naming_where_it_began():
    with pytest.raises(TranscriptError) as caught:
        parse(DYNAMIC.replace("F5:h!", "F5:h"))

    assert "Soprano" in str(caught.value)
    assert "bar 1" in str(caught.value)


def test_a_hairpin_that_closes_without_opening_is_named():
    with pytest.raises(TranscriptError) as caught:
        parse(DYNAMIC.replace("C3:h\n", "C3:h!\n"))

    assert "bar 2, Bass" in str(caught.value)


def test_a_second_hairpin_cannot_open_while_one_is_open():
    with pytest.raises(TranscriptError) as caught:
        parse(DYNAMIC.replace("E5:h", ">E5:h"))

    assert "bar 1, Soprano" in str(caught.value)
```

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_transcript.py`
Expected: the new tests FAIL (unknown token / missing attributes); the old
ones pass.

- [ ] **Step 3: Implement in `scorecap/transcript.py`**

- `DYNAMICS` with the values from Global Constraints.
- `Event` gains `dynamic`, `opens`, `closes`, validated in `__post_init__`.
- `_event(token)` peels, in this order: a trailing `!`, a trailing `~`, a
  leading `<mark>:` whose mark is a key of `DYNAMICS` (match the whole segment
  before the first `:`, so `fp:` is never `f:`), a leading `<` or `>`, then
  what it reads today (`R`, `x:`, `r:`, pitch). An unknown lowercase segment
  before a pitch is an error that names it.
- `parse` tracks, per voice, the bar where the open hairpin began. Problems,
  in the existing `bar N, Voice: ...` form: `a hairpin closes that never
  opened`, `a hairpin opens while the one from bar M is still open`; after the
  last bar `Voice: the hairpin from bar M is never closed` (must contain
  `bar M`). On one event, the opener counts before the closer.
- `NOTATION`: one rule line per mark (dynamic prefix and where it holds, `<`
  `>` `!`, "cresc." and "dim." written as hairpins, a mark may stand on a rest),
  and the example gains `p:` on the soprano's pickup and a hairpin over bar 1.
  The example must keep parsing: `test_the_example_the_reader_is_shown_reads_without_complaint`
  guards it.

- [ ] **Step 4: Run the tests**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_transcript.py`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add scorecap/transcript.py tests/test_transcript.py
git commit -m "feat: read dynamics and hairpins in the notation and check them"
```

---

### Task 3: Divided voices keep their dynamics

**Files:**
- Modify: `scorecap/voices.py` only if a test fails
- Test: `tests/test_voices.py`

**Interfaces:**
- Consumes: `Event.dynamic`, `Event.opens`, `Event.closes` from Task 2.

- [ ] **Step 1: Write the tests**

```python
DIVIDED = """\
voice B: Bass, F
bar 4/4
B: p:<C3+E3:h r:q G2:q!
bar
B: f:C3+G3:w
"""


def marks(text: str) -> dict[str, list[tuple[str, str, bool]]]:
    score = split(parse(text))
    return {
        voice.name: [
            (event.dynamic, event.opens, event.closes)
            for bar in score.bars
            for event in bar.music[index]
        ]
        for index, voice in enumerate(score.voices)
    }


def test_both_lines_of_a_divided_voice_get_its_dynamics():
    split_up = marks(DIVIDED)

    assert list(split_up) == ["Bass 1", "Bass 2"]
    for sung in split_up.values():
        assert [m[0] for m in sung] == ["p", "", "", "f"]


def test_a_hairpin_closes_in_every_line_even_where_one_rests():
    for sung in marks(DIVIDED).values():
        assert sum(1 for m in sung if m[1]) == sum(1 for m in sung if m[2]) == 1
```

- [ ] **Step 2: Run them**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_voices.py`
Expected: PASS without a change to `voices.py` (`replace` keeps the fields).
If one fails, fix `voices.py` so the marks travel with each strand, then
re-run.

- [ ] **Step 3: Commit**

```bash
git add tests/test_voices.py scorecap/voices.py
git commit -m "test: keep dynamics in every line of a divided voice"
```

---

### Task 4: The file shows and plays the dynamics

**Files:**
- Modify: `scorecap/transcript.py` (`_part`, a new `_direction` helper)
- Test: `tests/test_transcript.py`

**Interfaces:**
- Consumes: `DYNAMICS`, `Event.dynamic/opens/closes` from Task 2.
- Produces: in each `<measure>`, a `<direction>` before the notes of an event
  with a mark or opener, and a `<direction>` with `<wedge type="stop"/>` right
  after the notes of an event that closes.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.fixture(scope="module")
def dynamic():
    return to_musicxml(parse(DYNAMIC))


def directions(part):
    return [
        child
        for measure in part.findall("measure")
        for child in measure
        if child.tag == "direction"
    ]


def test_a_forte_reaches_the_file_as_a_forte_that_plays_louder(dynamic):
    bass = dynamic.findall("part")[1]
    levels = {
        d.find("direction-type/dynamics")[0].tag: d.find("sound")
        for d in directions(bass)
        if d.find("direction-type/dynamics") is not None
    }

    assert set(levels) == {"p", "f"}
    assert int(levels["f"].get("dynamics")) > int(levels["p"].get("dynamics"))


def test_an_accent_mark_is_shown_without_changing_the_level_for_good(dynamic):
    soprano = dynamic.findall("part")[0]
    fp = next(
        d for d in directions(soprano)
        if d.find("direction-type/dynamics/fp") is not None
    )

    assert fp.find("sound") is None


def test_a_hairpin_across_a_barline_arrives_closed(dynamic):
    soprano = dynamic.findall("part")[0]
    wedges = [w.get("type") for d in directions(soprano) for w in d.iter("wedge")]

    assert wedges == ["crescendo", "stop"]


def test_a_hairpin_ends_after_its_last_note(dynamic):
    second = dynamic.findall("part")[0].findall("measure")[1]
    tags = [
        "stop" if child.find(".//wedge") is not None else child.tag
        for child in second
        if child.tag in ("note", "direction")
    ]

    assert tags.index("stop") == tags.index("note") + 1


def test_the_dynamic_of_a_rested_bar_stands_at_its_start(dynamic):
    first = dynamic.findall("part")[1].find("measure")
    children = [c.tag for c in first if c.tag in ("note", "direction")]

    assert children[:2] == ["direction", "note"]
```

One more test, `test_a_right_hand_crescendo_stays_with_the_right_hand`,
against `WITH_PIANO` (already in the file; read it first to see its notes):
open a hairpin on the right hand's first note and close it on its last note
in the same bar. Assert that both wedge directions carry `<staff>1</staff>`
and the `<voice>` of the right-hand line, never the left hand's.

- [ ] **Step 2: Run them to see them fail**

Run: `.venv/Scripts/python.exe -m pytest -q tests/test_transcript.py`
Expected: the new tests FAIL (no `direction` elements).

- [ ] **Step 3: Implement in `scorecap/transcript.py`**

`_direction(measure, voice: int, staff: int | None, kind: str, value: str)`
writes one `<direction placement="below">` in MusicXML order:
`direction-type` (`dynamics/<mark>` or `wedge type=...`), then `voice`, then
`staff` when the part has several, then `sound dynamics` for a mark whose
`DYNAMICS` value is not `None`. In `_part`, for each event: mark and opener
directions before its notes, the stop direction after them. Docstring of
`to_musicxml` gains one line: dynamics and hairpins are written so a player
both shows and follows them.

- [ ] **Step 4: Run all tests**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all pass.

- [ ] **Step 5: Check one file in MuseScore by hand**

Write `DYNAMIC` through `to_musicxml` to a scratch file, open it in MuseScore,
and confirm the hairpin runs to the end of its last note and that playback
gets louder over it. If MuseScore ends the hairpin one note early or late,
move the stop direction and adjust `test_a_hairpin_ends_after_its_last_note`
to the placement that works.

- [ ] **Step 6: Commit**

```bash
git add scorecap/transcript.py tests/test_transcript.py
git commit -m "feat: write dynamics and hairpins so practice files swell and fade"
```

---

### Task 5: Claude is asked for the dynamics; the guide says so

**Files:**
- Modify: `scorecap/reader.py` (`PROMPT`)
- Modify: `docs/bedienung.md` (sections "Als MusicXML exportieren" and "Mit Claude: eine Zeile je Stimme")

- [ ] **Step 1: Extend `PROMPT`**

After the paragraph on instruments, one paragraph: write the dynamics and
hairpins as the notation describes; a mark printed once for the whole choir
goes into every voice it applies to; the piano gets its own. In the closing
check ("Check that every voice fills every bar"), add: and that every hairpin
closes.

- [ ] **Step 2: Update the guide**

In "In der Datei steht nur, was klingt", say this holds for Audiveris. In
"Mit Claude", add a short paragraph: Claude reads dynamics and hairpins; the
file shows them and MuseScore's MP3 follows them; "cresc." and "dim." become
hairpins. Keep the guide's voice and length.

- [ ] **Step 3: Run all tests**

Run: `.venv/Scripts/python.exe -m pytest -q`
Expected: all pass.

- [ ] **Step 4: Commit**

```bash
git add scorecap/reader.py docs/bedienung.md
git commit -m "feat: have Claude read the dynamics along with the notes"
```

---

### Task 6: Measure against Dawn and Earth Song

Throwaway, outside the repository, on the user's plan: about 4 minutes and
about 1 USD at API prices.

- [ ] **Step 1: Run Sonnet on both pieces**

Reuse the measurement script from 2026-12-05
(`C:\Users\georg\AppData\Local\Temp\claude\s\524171881859\scratchpad\claude_measure.py`,
`rescore.py`) or rebuild it if the scratchpad is gone: systems from
`lab.pages.clean_pages` cut with `scorecap.scan.find_systems`,
`reader.transcribe` with the default backend, notes scored per sung voice
with ties bound and divisi merged.

- [ ] **Step 2: Score the notes**

Pass: within the 2026-12-05 Sonnet result (Dawn 97.9 / 100 / 100 / 96.3 %,
Earth Song 98.7 / 100 / 98.1 / 100 %), allowing for run-to-run noise of a
note or two.

- [ ] **Step 3: Score the dynamics on Dawn**

Per voice, compare against `assets/test_music_xml/Dawn.mxl`: marks as (start
time, mark), hairpins as (start, end, direction). A hairpin whose end is one
note off counts as a hit. Pass: at least 90 % of marks and hairpins per voice.

- [ ] **Step 4: Report**

Write the table to the user. Below 90 % on dynamics, or notes clearly worse:
the feature does not ship; say so and stop.
