# Tempowechsel, Fermaten und Sprungzeichen Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude reads tempo changes, fermatas and repeat/jump signs; ScoreCap writes them to MusicXML and, with MuseScore 4 installed, to a `.mscz` in which they also play.

**Architecture:** The notation grows marks on events (fermata, tempo) and words on the `bar` line (repeats, endings, jumps); `transcript.parse` checks them and `to_musicxml` writes them. A new Qt-free module `musescore.py` converts the MusicXML with the MuseScore CLI and patches the two things the import loses (gradual tempo changes, jumps) in the `.mscx`. `reader.transcribe` writes `.mscz` when asked for one and falls back to MusicXML.

**Tech Stack:** Python 3, PySide6 (only in app.py), xml.etree, zipfile, subprocess, pytest.

**Spec:** docs/superpowers/specs/2026-12-30-tempo-fermaten-spruenge-design.md

## Global Constraints

- Audiveris path unchanged.
- Bars stay as printed: repeats are never written out.
- Tempo marks only in the first voice; a repeat that holds for some voices only is not written as a repeat.
- Without MuseScore ScoreCap is no worse than today: MusicXML, plus one status note that rall. and jumps stay text.
- No second reading pass, no extra images.
- AGENTS.md: English code, German docs, behaviour tests named as sentences, frozen dataclasses with `ValueError`, lines < 88, `from __future__ import annotations`, every visible text through `tr()` + `tools/update_translations.py`.
- Marker and Jump go as direct children of `<Measure>`, not into `<voice>` (MuseScore 4.7 ignores them there).
- Marker labels as tested on 2026-12-30: segno `segno`, To Coda `coda`, Coda (target) `codab`, Fine `fine`.

## Review Focus

1. A score with an end repeat but no start repeat — repeats from the beginning, no correction round. (Task 2 test)
2. A divided first voice (Soprano 1/2): tempo marks are written once, not once per line. (Task 3 test)
3. Jump or tempo marks still wrong after the last correction round — only those marks are dropped, notes and dynamics kept. (Task 3 test)
4. MuseScore present but the conversion fails or times out — the reading is saved as MusicXML next to the chosen name. (Task 5 test)
5. *a tempo* with no initial tempo known — the words are shown, no `<sound tempo>` invented. (Task 3 test)

---

### Task 1: Fermatas and tempo marks on events

**Files:**
- Modify: `scorecap/transcript.py` (constants, `Event`, `_peel`, `_event`, `parse`, `NOTATION`)
- Test: `tests/test_transcript.py`

**Interfaces:**
- Produces:
  - `GRADUAL: dict[str, str]` word → MuseScore `tempoChangeType`: `rall.`→`rallentando`, `rit.`→`ritardando`, `accel.`→`accelerando`, `allarg.`→`allargando`; prefixed `molto `/`poco ` keep the base word's type.
  - `Event.fermata: bool = False`, `Event.tempo: str = ""` (the mark as written, underscores turned to spaces), `Event.slows_until: bool = False` (a gradual change ends with this event).
  - `tempo_kind(mark: str) -> tuple[str, int | None]`: `("set", 56)` for `=56` / `=56 Scorrendo`, `("back", None)` for `a tempo`, `("first", None)` for `Tempo I`, `("gradual", None)` for a `GRADUAL` word with optional `molto`/`poco`; `ValueError` otherwise.

Notation (into `NOTATION`, with one example line each): fermata `^` right after the value (`G4:w^`, `r:q^`, `R^`); tempo as a bracketed prefix before any dynamic, spaces as underscores (`[=56_Scorrendo]`, `[a_tempo]`, `[Tempo_I]`, `[rall.]`, `[molto_rall.]`); `]` as the last suffix closes a gradual change on that note. Full order: `[rall.]f:<x:C4:q^~!]`. Rules: tempo only in the first voice, on its rest if it rests; a gradual change without `]` runs to the next tempo mark; a fermata goes in every voice that prints it.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_fermata_holds_on_the_note_it_stands_over(): ...
    # parse "S: G4:w^" -> bars[i].music[0][0].fermata is True; "R^" and "r:q^" too
def test_a_new_metronome_mark_mid_piece_is_read_with_its_word():
    # "[=56_Scorrendo]f:F5:q" -> event.tempo == "=56 Scorrendo", event.dynamic == "f"
    # tempo_kind("=56 Scorrendo") == ("set", 56)
def test_a_rallentando_closes_where_its_dashes_end():
    # "[rall.]C5:h C5:h]" -> first.tempo == "rall.", second.slows_until
def test_a_tempo_mark_in_a_lower_voice_goes_back_for_correction():
    # T line carries "[a_tempo]" -> TranscriptError naming "bar N, Tenor"
def test_a_gradual_change_that_ends_without_beginning_goes_back_for_correction(): ...
def test_an_unknown_tempo_word_is_named_with_its_bar():
    # "[presto]" -> problem mentions "presto" and the bar
```

- [ ] **Step 2: Run them, expect FAIL** — `.venv/Scripts/python.exe -m pytest tests/test_transcript.py -q`
- [ ] **Step 3: Implement** the fields with validation in `__post_init__`, peeling in `_peel` (return a small frozen `_Marks` dataclass instead of the growing tuple; `without_dynamics` keeps fermata and tempo), and `_flow_problems(bars, voices, skip)` next to `_hairpin_problems` for the two checks.
- [ ] **Step 4: Run the whole suite, expect PASS** — `.venv/Scripts/python.exe -m pytest -q`
- [ ] **Step 5: Commit** — `feat: read fermatas and tempo changes with Claude`

### Task 2: Repeats, endings and jumps on the bar line

**Files:**
- Modify: `scorecap/transcript.py` (`Bar`, `parse`, `NOTATION`)
- Test: `tests/test_transcript.py`

**Interfaces:**
- Produces: `Bar.opens_repeat: bool = False`, `Bar.closes_repeat: bool = False`, `Bar.ending: str = ""` (`"1"`, `"2"`, `"1,2"`), `Bar.signs: tuple[str, ...] = ()` drawn from `SIGNS = ("segno", "coda", "to-coda", "fine", "dc", "dc-al-fine", "dc-al-coda", "ds", "ds-al-fine", "ds-al-coda")`; `ValueError` for an unknown sign. `segno`/`coda` mark the bar's start, the rest its end.

Bar-line words: `|:`, `:|`, `1.` / `2.` / `1.2.` (every bar inside the bracket carries it), and the `SIGNS`. Example: `bar 4/4 |: segno`, `bar 1. :|`, `bar 2. ds-al-coda`.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_repeat_with_two_endings_is_read_bar_by_bar(): ...
def test_an_end_repeat_without_a_start_repeats_from_the_beginning():
    # parse succeeds, no problem
def test_a_first_ending_without_its_repeat_goes_back_for_correction(): ...
def test_a_second_ending_without_a_first_goes_back_for_correction(): ...
def test_a_dal_segno_without_a_segno_goes_back_for_correction(): ...
def test_al_coda_without_to_coda_or_coda_goes_back_for_correction(): ...
def test_al_fine_without_fine_goes_back_for_correction(): ...
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement** reading the words in `parse` (unknown words on a bar line become a problem with the bar number) and `_jump_problems(bars)`.
- [ ] **Step 4: Run the whole suite, expect PASS**
- [ ] **Step 5: Commit** — `feat: read repeats, endings and jumps with Claude`

### Task 3: Write them to MusicXML; keep them through splitting and the last fallback

**Files:**
- Modify: `scorecap/transcript.py` (`to_musicxml`, `_part`, `_note`, new `without_flow`), `scorecap/reader.py` (`_notes_only`, `PROMPT`)
- Test: `tests/test_transcript.py`, `tests/test_voices.py`, `tests/test_reader.py`

**Interfaces:**
- Consumes: Task 1 and 2 fields, `tempo_kind`, `GRADUAL`.
- Produces: `without_flow(text: str) -> str` — the notation with tempo marks, `]`, fermatas and every bar-line word except time signature and `pickup` removed. MusicXML: tempo directions only in part 1, first line, `placement="above"`: `metronome` + `sound tempo` for set/back/first (back = tempo before the latest gradual start, first = `Score.tempo`; no number known → `words` only); gradual = `words` + `dashes type="start"`, closing `dashes type="stop"` after the `]` note (or before the next tempo mark). Fermata: `<notations><fermata type="upright"/>` on the first note of the event. Barlines in every part: left `heavy-light` + `repeat forward`, `ending type="start" number=...`; right `light-heavy` + `repeat backward`, `ending type="stop"` (last bar of a bracket that repeats) or `discontinue` (last bracket). Signs only in part 1: `segno` / `coda` direction-types with `sound segno="segno"` / `coda="coda"`; `to-coda`, `fine`, D.C./D.S. as `words` ("To Coda", "Fine", "D.C.", "D.C. al Fine", "D.S. al Coda" …) with `sound tocoda="coda"`, `fine="yes"`, `dacapo="yes"`, `dalsegno="segno"`.
- `reader._notes_only` tries `without_flow(text)` first, then `without_dynamics(without_flow(text))`; logs which marks were dropped.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_repeat_with_two_endings_arrives_as_one_in_the_file(): ...
def test_a_tempo_after_a_rallentando_plays_the_tempo_from_before():
    # tempo 92, "[=60]" later, "[rall.]" ..., "[a_tempo]" -> sound tempo="60"
def test_a_tempo_without_a_known_tempo_shows_its_words_only(): ...
def test_tempo_i_returns_to_the_opening_tempo(): ...
def test_a_fermata_is_written_in_every_voice_that_was_read_with_it(): ...
def test_a_dal_segno_al_coda_is_written_with_what_a_player_needs_to_jump(): ...
# tests/test_voices.py
def test_a_divided_first_voice_writes_its_tempo_marks_once(): ...
# tests/test_reader.py
def test_jumps_still_wrong_after_the_last_correction_cost_only_the_jumps(): ...
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement**; add to `PROMPT` one paragraph: write tempo changes, fermatas, repeats, endings and D.C./D.S. as the notation says; a tempo mark goes into the first voice only; a repeat printed for some voices only is not written.
- [ ] **Step 4: Run the whole suite, expect PASS**
- [ ] **Step 5: Commit** — `feat: write tempo changes, fermatas and jumps to MusicXML`

### Task 4: `musescore.py` — find, convert, patch

**Files:**
- Create: `scorecap/musescore.py`
- Create: `tests/data/flow.mscx` (trimmed from the spike: a `TextLine` with `beginText` "rall.", `StaffText` segno / "To Coda" / "D.S. al Coda" / coda)
- Test: `tests/test_musescore.py`

**Interfaces:**
- Produces:
  - `DEFAULT = Path(r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe")`
  - `find_musescore() -> Path | None` — default path, else the program behind `.mscz` (`winreg`, `HKEY_CLASSES_ROOT\.mscz` → its `shell\open\command`); `None` when neither exists.
  - `patch(mscx: str) -> tuple[str, list[str]]` — the patched text and what could not be patched (for the log). `TextLine` whose `beginText` is a `GRADUAL` word → `Spanner type="GradualTempoChange"` with `tempoChangeType`; `StaffText` segno / coda / "To Coda" / "Fine" → `Marker` with the labels from Global Constraints; D.C./D.S. texts → `Jump` (`jumpTo` `segno` or `start`, `playUntil` `coda` / `fine` / `end`, `continueAt` `codab` for al Coda); moved out of `<voice>` to the start of their `<Measure>`.
  - `convert(musicxml: Path, target: Path, program: Path, run=subprocess.run) -> list[str]` — runs `program -o <target> <musicxml>` (timeout 120 s, no window), opens the `.mscz` zip, patches its `.mscx`, writes it back through a `.part` file; returns `patch`'s leftovers; raises `ConversionFailed` on a non-zero exit, timeout or missing output.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_rallentando_line_becomes_a_tempo_change_that_plays(): ...
def test_dal_segno_al_coda_becomes_a_jump_with_its_markers_in_the_bar(): ...
def test_text_that_is_no_jump_stays_as_it_was(): ...
def test_a_failed_conversion_leaves_no_half_written_file(): ...  # fake run
def test_without_musescore_installed_none_is_found(): ...  # monkeypatched paths
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement** (regex/ElementTree on the `.mscx`; keep MuseScore's formatting of everything else untouched).
- [ ] **Step 4: Run the whole suite, expect PASS**
- [ ] **Step 5: Spike check by hand** — convert the spike file with `convert`, export MIDI with the CLI: 60 notes and a slowing tempo map (as on 2026-12-30), also for `ritardando`, `accelerando`, `allargando`. Note the result in the ledger.
- [ ] **Step 6: Commit** — `feat: let jumps and gradual tempo changes play in MuseScore`

### Task 5: Save as `.mscz` from the Claude export

**Files:**
- Modify: `scorecap/reader.py` (`transcribe`), `scorecap/app.py` (`export_musicxml`, `_on_musicxml_done`), translations (`tools/update_translations.py`)
- Modify: `docs/bedienung.md`, `docs/aufbau.md`
- Test: `tests/test_reader.py`, `tests/test_musicxml_ui.py`

**Interfaces:**
- Consumes: `musescore.find_musescore`, `musescore.convert`, `ConversionFailed`.
- Produces: `transcribe(..., musescore: Path | None = None, convert=musescore.convert)` — for a `.mscz` target writes the MusicXML into `work_dir` and converts; on `ConversionFailed` writes `target.with_suffix(".musicxml")` and returns that path. The returned path is what was written.
- App: for the Claude export with MuseScore found, the dialog title "Save the score", filters `MuseScore (*.mscz)` first and `MusicXML (*.musicxml)`, default name `<stem>.mscz`. Without MuseScore as today; the done status adds "rall. and jumps are text only - install MuseScore 4 to have them play". When the returned suffix differs from the chosen one, status: "MuseScore could not convert it - saved as MusicXML: {name}".

- [ ] **Step 1: Write the failing tests**

```python
def test_a_score_saved_as_mscz_goes_through_musescore(): ...      # fake convert
def test_a_failed_conversion_still_saves_the_reading_as_musicxml(): ...
def test_without_musescore_the_claude_export_offers_musicxml(): ... # ui
def test_with_musescore_the_claude_export_offers_mscz_first(): ...  # ui
```

- [ ] **Step 2: Run, expect FAIL**
- [ ] **Step 3: Implement**; run `tools/update_translations.py`; docs: bedienung says what comes along now, that MuseScore 4 is needed for it to play and what is text without it; aufbau describes the second step and why only these elements are patched.
- [ ] **Step 4: Run the whole suite, expect PASS**
- [ ] **Step 5: Commit** — `feat: save the Claude reading as a MuseScore score that plays its jumps`

### Task 6: Measure (throwaway, not committed)

- [ ] Sonnet on Dawn (original PDF, reference `dawn3`), Here comes the sun, Uptown Funk (PDF + the user's `.mscz` from `Desktop\SS2026`).
- [ ] Notes and dynamics as before (Dawn: 1 rhythm error + free passage; dynamics ≥ 90 % per voice).
- [ ] Repeats, endings, jumps: all right. Tempo marks and fermatas: ≥ 90 % per piece, one beat tolerance, checked at the PDF.
- [ ] Open the `.mscz` files through the CLI to MIDI: jumps and rall. play.
- [ ] D.S./Coda: no material yet — say so in the final report.
