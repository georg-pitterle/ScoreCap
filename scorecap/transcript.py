"""Short score notation in, checked bars and MusicXML out."""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Sequence
from xml.etree import ElementTree

log = logging.getLogger(__name__)

STEPS = "CDEFGAB"
SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ALTERS = {"": 0, "n": 0, "#": 1, "##": 2, "b": -1, "bb": -2}
VALUES = {"w": Fraction(4), "h": Fraction(2), "q": Fraction(1),
          "e": Fraction(1, 2), "s": Fraction(1, 4)}
TYPES = {"w": "whole", "h": "half", "q": "quarter", "e": "eighth", "s": "16th"}
# Each mark with the level a player keeps from it on. An accent gets none:
# a lasting level would leave everything after a sfz loud.
DYNAMICS = {"ppp": 18, "pp": 36, "p": 54, "mp": 71, "mf": 89, "f": 106,
            "ff": 124, "fff": 142, "sfz": None, "fp": None}
HAIRPINS = {"<": "crescendo", ">": "diminuendo"}
# Signs on a bar line: segno and coda mark where a bar starts, the rest act
# at its end.
SIGNS = ("segno", "coda", "to-coda", "fine", "dc", "dc-al-fine", "dc-al-coda",
         "ds", "ds-al-fine", "ds-al-coda")
# Each gradual tempo change with the name MuseScore plays it under.
GRADUAL = {"rall.": "rallentando", "rit.": "ritardando",
           "accel.": "accelerando", "allarg.": "allargando"}
CLEFS = {"G": ("G", 2, 0), "G8": ("G", 2, -1), "F": ("F", 4, 0)}
VOICE_PROGRAM = 53  # General MIDI "Voice Oohs": a sung line, not a piano
PIANO_PROGRAM = 1   # General MIDI "Acoustic Grand Piano", for every instrument

# The contract with whoever reads the score; the reader's prompt quotes it.
NOTATION = """title: The Road Home
key: -1
tempo: 92
voice S: Soprano, G
voice T: Tenor, G8
voice B: Bass, F
instrument P: Piano, G
instrument L: Piano, F

bar 3/4 pickup
S: p:C5:q
T: p:C4:q
B: p:A3:q
P: mp:F4+A4+C5:q
L: F2:q

bar
S: <D5:q C5:q! [rall.]A4:q~]
T: D4:q C4:h
B: G3+Bb3:h.^
P: Bb4+D5:q A4+C5:q F4+A4:q
L: G2:e D3:e G3:h

- `key` counts sharps (positive) or flats (negative); `tempo` is quarters per
  minute and may be left out.
- One `voice` line per staff or sung voice: a short key, its name, its clef -
  G (treble), G8 (treble sounding an octave lower, tenors) or F (bass).
- One `instrument` line per staff of the piano or another instrument, named
  as the score does, in the clef the staff mostly uses. Lines with the same
  name are one instrument: the piano's two staves. Where a staff plays two
  rhythms at once, give it a second line with the same name and clef.
- `bar` opens each bar. A time signature after it holds until the next one;
  `pickup` marks an incomplete bar, which every voice must fill equally.
- Repeats and jumps go on the `bar` line, once for all voices, as printed:
  `|:` a repeat starts with this bar, `:|` one ends with it; `1.`, `2.`,
  `1.2.` the ending this bar lies in (on every bar of the bracket);
  `segno` and `coda` (the coda itself) where this bar starts; `to-coda`,
  `fine`, `dc`, `dc-al-fine`, `dc-al-coda`, `ds`, `ds-al-fine`,
  `ds-al-coda` where it ends: `bar 3/4 |: segno`, `bar 1. :|`,
  `bar 2. ds-al-coda`. A repeat printed for only some voices is not written.
- Every voice has one line in every bar.
- A token is pitch:value. Values are w h q e s (whole to sixteenth); `.` or
  `..` dots it, a trailing `3` makes it a triplet note (`e3`).
- Pitches are written as they sound, with octave: C4 is middle C. Write the
  accidental the key signature or an earlier accidental in the bar implies:
  `Bb3`, `F#4`, `Bn3` is plain B.
- `G3+Bb3:h` is a chord - two or more notes the voice divides into, or
  that an instrument strikes together.
- `~` at the end ties the note to the next one of the same pitch.
- `x:` before the pitch marks a spoken or shouted note: `x:C4:q`.
- `r:q` is a rest, `R` alone a rest for the whole bar.
- A dynamic mark goes before the note it stands under and holds from there:
  `p:C5:q`. Marks are ppp pp p mp mf f ff fff sfz fp. A mark printed in a rest before
  the entry may stand on the rest: `p:r:q`, `p:R`.
- `<` before a note opens a crescendo hairpin there, `>` a diminuendo; `!`
  after the note it ends on closes it: `<D5:q C5:q!`. A hairpin may run over
  bar lines. Write "cresc." and "dim." in words as hairpins too, ending where
  the next mark or the dashes end.
- A hairpin that begins or ends inside a held note covers the whole note:
  put `<` or `>` on that note, or close with `!` after it. Do not split a
  note to place a hairpin.
- Tempo marks stand in square brackets before the note, spaces written as
  `_`, and only in the first voice - on its rest if it rests there:
  `[=56_Scorrendo]` for a new metronome mark with its word (`[=56]` without
  one), `[a_tempo]`, `[Tempo_I]`, and for a gradual change `[rall.]`,
  `[rit.]`, `[accel.]`, `[allarg.]`, also with `molto_` or `poco_`. A `]`
  after the note a gradual change ends on closes it, where its dashes end;
  without one it ends with the bar after the one it began in.
- `^` right after the value is a fermata over that note or rest (`G4:w^`,
  `r:q^`, `R^`), in every voice that has it printed.
- On one note the marks go in this order: `[rall.]f:<x:C4:q^~!]`.
- `%` starts a comment line.
"""

_PITCH = re.compile(r"([A-G])(bb|b|##|#|n)?(-?\d)")
_VALUE = re.compile(r"([whqes])(\.{0,2})(3?)")
_TIME = re.compile(r"(\d+)/(\d+)")
_SET_TEMPO = re.compile(r"=(\d+)(?: .*)?")


def tempo_kind(mark: str) -> tuple[str, int | None]:
    """What a tempo mark does: set a number, go back, or change gradually.

    "a tempo" returns to the tempo before the last gradual change, "Tempo I"
    to the opening one; the number for both is known from the score.
    """
    number = _SET_TEMPO.fullmatch(mark)
    if number:
        return "set", int(number.group(1))
    if mark.lower() == "a tempo":
        return "back", None
    if mark.lower() == "tempo i":
        return "first", None
    base = mark.lower().removeprefix("molto ").removeprefix("poco ")
    if base in GRADUAL:
        return "gradual", None
    raise ValueError(f"no such tempo mark: {mark}")


class TranscriptError(ValueError):
    """The notation does not add up; each problem names its bar and voice."""

    def __init__(self, problems: Sequence[str]) -> None:
        self.problems = tuple(problems)
        super().__init__("\n".join(self.problems))


@dataclass(frozen=True)
class Pitch:
    step: str
    alter: int
    octave: int

    def __post_init__(self) -> None:
        if self.step not in STEPS:
            raise ValueError(f"no such note: {self.step}")
        if self.alter not in (-2, -1, 0, 1, 2):
            raise ValueError(f"no such accidental: {self.alter}")

    @classmethod
    def parse(cls, text: str) -> Pitch:
        match = _PITCH.fullmatch(text)
        if match is None:
            raise ValueError(f"not a pitch: {text!r}")
        step, accidental, octave = match.groups()
        return cls(step, ALTERS[accidental or ""], int(octave))

    @property
    def midi(self) -> int:
        return 12 * (self.octave + 1) + SEMITONES[self.step] + self.alter

    def __str__(self) -> str:
        accidental = {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[self.alter]
        return f"{self.step}{accidental}{self.octave}"


@dataclass(frozen=True)
class Event:
    """A note, a chord or a rest. No pitches is a rest; no value fills the bar.

    `dynamic` is the mark that holds from here on, `opens` the hairpin that
    begins here, `closes` whether one ends with this event. `tempo` is a
    tempo mark standing here, `slows_until` ends a gradual change with this
    event, `fermata` holds it.
    """

    pitches: tuple[Pitch, ...] = ()
    value: str = ""
    dots: int = 0
    triplet: bool = False
    tied: bool = False
    spoken: bool = False
    dynamic: str = ""
    opens: str = ""
    closes: bool = False
    fermata: bool = False
    tempo: str = ""
    slows_until: bool = False

    def __post_init__(self) -> None:
        if self.tempo:
            tempo_kind(self.tempo)
        if self.dynamic and self.dynamic not in DYNAMICS:
            raise ValueError(f"no such dynamic: {self.dynamic}")
        if self.opens and self.opens not in HAIRPINS:
            raise ValueError(f"no such hairpin: {self.opens}")
        if self.value and self.value not in VALUES:
            raise ValueError(f"no such note value: {self.value}")
        if not self.value and (self.pitches or self.dots or self.triplet):
            raise ValueError("only a rest can fill a whole bar")
        if not 0 <= self.dots <= 2:
            raise ValueError("at most two dots")
        if self.tied and not self.pitches:
            raise ValueError("a rest cannot be tied")

    @property
    def is_rest(self) -> bool:
        return not self.pitches

    @property
    def fills_bar(self) -> bool:
        return not self.value

    def duration(self, bar_length: Fraction) -> Fraction:
        """Length in quarter notes; a whole-bar rest takes the bar's."""
        if self.fills_bar:
            return bar_length
        length = VALUES[self.value] * (2 - Fraction(1, 2**self.dots))
        return length * Fraction(2, 3) if self.triplet else length


@dataclass(frozen=True)
class Voice:
    """A sung voice, or with `played` one line of an instrument's staff."""

    key: str
    name: str
    clef: str
    played: bool = False

    def __post_init__(self) -> None:
        if self.clef not in CLEFS:
            raise ValueError(f"no such clef: {self.clef} (G, G8 or F)")


@dataclass(frozen=True)
class Bar:
    """One bar: what each voice sings in it, in the order of the voices."""

    number: int
    time: tuple[int, int]
    music: tuple[tuple[Event, ...], ...]
    pickup: bool = False
    opens_repeat: bool = False
    closes_repeat: bool = False
    ending: str = ""
    signs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        beats, beat_type = self.time
        if beats < 1 or beat_type not in (1, 2, 4, 8, 16):
            raise ValueError(f"no such time signature: {beats}/{beat_type}")
        if self.ending and not re.fullmatch(r"\d+(,\d+)*", self.ending):
            raise ValueError(f"no such ending: {self.ending}")
        for sign in self.signs:
            if sign not in SIGNS:
                raise ValueError(f"no such sign: {sign}")

    @property
    def length(self) -> Fraction:
        beats, beat_type = self.time
        return Fraction(4 * beats, beat_type)

    def sung(self, voice: int) -> Fraction:
        return sum(
            (event.duration(self.length) for event in self.music[voice]), Fraction(0)
        )


@dataclass(frozen=True)
class Score:
    title: str
    fifths: int
    voices: tuple[Voice, ...]
    bars: tuple[Bar, ...]
    tempo: int | None = None

    def __post_init__(self) -> None:
        if not -7 <= self.fifths <= 7:
            raise ValueError(f"no such key signature: {self.fifths}")
        if not self.voices:
            raise ValueError("a score needs at least one voice")
        if not self.bars:
            raise ValueError("a score needs at least one bar")
        for bar in self.bars:
            if len(bar.music) != len(self.voices):
                raise ValueError(f"bar {bar.number} does not have every voice")


# --- reading ------------------------------------------------------------------


@dataclass(frozen=True)
class _Marks:
    """A token taken apart: the note itself and everything written around it."""

    note: str
    tempo: str = ""
    dynamic: str = ""
    opens: str = ""
    fermata: bool = False
    tied: bool = False
    closes: bool = False
    slows_until: bool = False

    def token(self, dynamics: bool = True, flow: bool = True) -> str:
        """The token written again, with or without each kind of mark."""
        text = self.note
        if flow and self.fermata:
            text += "^"
        if self.tied:
            text += "~"
        if dynamics:
            text = (f"{self.dynamic}:" if self.dynamic else "") + self.opens + text
            text += "!" if self.closes else ""
        if flow:
            tempo = self.tempo.replace(" ", "_")
            text = (f"[{tempo}]" if tempo else "") + text
            text += "]" if self.slows_until else ""
        return text


def _peel(token: str) -> _Marks:
    """The note itself, and the marks around it."""
    # A "]" without its "[" is the end of a gradual change, not of a mark.
    slows_until = token.endswith("]") and token.count("]") > token.count("[")
    token = token.removesuffix("]") if slows_until else token
    closes = token.endswith("!")
    token = token.removesuffix("!")
    tied = token.endswith("~")
    token = token.rstrip("~")
    fermata = token.endswith("^")
    token = token.removesuffix("^")
    tempo = ""
    if token.startswith("["):
        tempo, _, token = token[1:].partition("]")
        tempo = tempo.replace("_", " ")
    dynamic = ""
    mark, sep, rest = token.partition(":")
    # The whole segment decides, so "fp:" is never read as "f:"; "x" and
    # "r" are the spoken note and the rest, not dynamics.
    if sep and mark.isalpha() and mark.islower() and mark not in ("x", "r"):
        dynamic, token = mark, rest
    opens = token[:1] if token[:1] in HAIRPINS else ""
    return _Marks(
        token[len(opens):], tempo, dynamic, opens, fermata, tied, closes, slows_until
    )


def _rewritten(text: str, dynamics: bool, flow: bool) -> str:
    lines, in_bars = [], False
    for line in text.splitlines():
        stripped = line.strip()
        in_bars = in_bars or stripped == "bar" or stripped.startswith("bar ")
        key, sep, music = line.partition(":")
        if in_bars and sep and not stripped.startswith(("bar", "%", "```")):
            notes = [_peel(token).token(dynamics, flow) for token in music.split()]
            line = f"{key}: {' '.join(notes)}"
        lines.append(line)
    return "\n".join(lines)


def without_dynamics(text: str) -> str:
    """The same notation with every dynamic mark and hairpin taken out."""
    return _rewritten(text, dynamics=False, flow=True)


def without_flow(text: str) -> str:
    """The same notation without tempo marks, fermatas, repeats or jumps."""
    lines = []
    for line in _rewritten(text, dynamics=True, flow=False).splitlines():
        words = line.split()
        if words and words[0] == "bar":
            kept = [w for w in words[1:] if _TIME.fullmatch(w) or w == "pickup"]
            line = " ".join(["bar", *kept])
        lines.append(line)
    return "\n".join(lines)


def _event(token: str) -> Event:
    peeled = _peel(token)
    token, dynamic = peeled.note, peeled.dynamic
    if dynamic and dynamic not in DYNAMICS:
        raise ValueError(f"no such dynamic: {dynamic}")
    marks = {
        "dynamic": dynamic, "opens": peeled.opens, "closes": peeled.closes,
        "fermata": peeled.fermata, "tempo": peeled.tempo,
        "slows_until": peeled.slows_until,
    }
    tied = peeled.tied
    if token == "R":
        return Event(**marks)
    spoken = token.startswith("x:")
    if spoken:
        token = token[2:]
    head, sep, value = token.rpartition(":")
    match = _VALUE.fullmatch(value)
    if not sep or match is None:
        raise ValueError(f"no note value in {token!r}")
    letter, dots, triplet = match.groups()
    pitches = () if head == "r" else tuple(Pitch.parse(p) for p in head.split("+"))
    pitches = tuple(sorted(set(pitches), key=lambda p: -p.midi))
    return Event(pitches, letter, len(dots), bool(triplet), tied, spoken, **marks)


def _beats(length: Fraction) -> str:
    return str(float(length)).removesuffix(".0")


def _header(line: str, fields: dict[str, str], voices: list[Voice]) -> None:
    name, _, value = line.partition(":")
    name, value = name.strip(), value.strip()
    kind, _, key = name.partition(" ")
    if kind in ("voice", "instrument") and key.strip():
        label, _, clef = value.rpartition(",")
        voices.append(
            Voice(key.strip(), label.strip(), clef.strip(), kind == "instrument")
        )
    elif name in ("title", "key", "tempo"):
        fields[name] = value
    else:
        raise ValueError(f"unknown line {line!r}")


def parse(text: str) -> Score:
    """The score the notation describes, every bar checked against its time.

    Every problem is collected before giving up, so a reader asked to
    correct the notation hears about all of them at once.
    """
    fields: dict[str, str] = {}
    voices: list[Voice] = []
    raw: list[tuple[list[str], dict[str, str]]] = []  # bar-line words, lines
    problems: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith(("%", "```")):
            continue
        try:
            if line == "bar" or line.startswith("bar "):
                raw.append((line.split()[1:], {}))
            elif raw:
                key, _, music = line.partition(":")
                if key.strip() in raw[-1][1]:
                    raise ValueError(f"voice {key.strip()} twice in one bar")
                raw[-1][1][key.strip()] = music.strip()
            else:
                _header(line, fields, voices)
        except ValueError as error:
            problems.append(f"line {number}: {error}")
    if not voices:
        problems.append("no voices declared")
    if not raw:
        problems.append("no bars")
    if problems:
        raise TranscriptError(problems)

    first = 0 if "pickup" in raw[0][0] else 1
    names = {voice.key: voice for voice in voices}
    bars: list[Bar] = []
    unread: set[int] = set()  # voices with a line that could not be read
    time: tuple[int, int] | None = None
    for index, (words, lines) in enumerate(raw):
        number = first + index
        try:
            signature, pickup, marks = _bar_line(words)
        except ValueError as error:
            problems.append(f"bar {number}: {error}")
            signature, pickup, marks = "", False, {}
        if signature:
            beats, beat_type = _TIME.fullmatch(signature).groups()
            time = (int(beats), int(beat_type))
        if time is None:
            problems.append(f"bar {number}: no time signature yet")
            continue
        for key in lines.keys() - names.keys():
            problems.append(f"bar {number}: no voice called {key}")
        music = []
        for at, voice in enumerate(voices):
            if voice.key not in lines:
                problems.append(f"bar {number}, {voice.name}: missing")
                music.append(())
                unread.add(at)
                continue
            try:
                music.append(tuple(_event(t) for t in lines[voice.key].split()))
            except ValueError as error:
                problems.append(f"bar {number}, {voice.name}: {error}")
                music.append(())
                unread.add(at)
        try:
            bars.append(Bar(number, time, tuple(music), pickup, **marks))
        except ValueError as error:
            problems.append(f"bar {number}: {error}")
            continue
        problems += _length_problems(bars[-1], voices)
    # A line that could not be read lost its hairpin marks with it; checking
    # them would send the reader after a hairpin that is not wrong.
    problems += _hairpin_problems(bars, voices, skip=unread)
    problems += _flow_problems(bars, voices, skip=unread)
    problems += _jump_problems(bars)
    try:
        score = Score(
            fields.get("title", ""),
            int(fields.get("key", "0")),
            tuple(voices),
            tuple(bars),
            int(fields["tempo"]) if fields.get("tempo") else None,
        )
    except ValueError as error:
        problems.append(str(error))
    if problems:
        raise TranscriptError(problems)
    return score


def _bar_line(words: Sequence[str]) -> tuple[str, bool, dict]:
    """The time signature, whether a pickup, and the repeat marks and signs."""
    signature, pickup = "", False
    marks: dict = {"signs": ()}
    for word in words:
        if _TIME.fullmatch(word):
            signature = word
        elif word == "pickup":
            pickup = True
        elif word == "|:":
            marks["opens_repeat"] = True
        elif word == ":|":
            marks["closes_repeat"] = True
        elif re.fullmatch(r"(\d+\.)+", word):
            marks["ending"] = ",".join(word.rstrip(".").split("."))
        elif word in SIGNS:
            marks["signs"] += (word,)
        else:
            raise ValueError(f"unknown word on the bar line: {word}")
    return signature, pickup, marks


def _jump_problems(bars: Sequence[Bar]) -> list[str]:
    """Endings and jumps that a player could not follow.

    An end repeat without a start is fine: it goes back to the beginning.
    """
    problems = []
    brackets: list[list[Bar]] = []  # runs of bars in the same ending
    for bar in bars:
        if bar.ending and brackets and brackets[-1][-1].ending == bar.ending and (
            brackets[-1][-1].number == bar.number - 1
        ):
            brackets[-1].append(bar)
        elif bar.ending:
            brackets.append([bar])
    for at, bracket in enumerate(brackets):
        first, last = bracket[0], bracket[-1]
        before = brackets[at - 1][-1] if at else None
        after = brackets[at + 1][0] if at + 1 < len(brackets) else None
        follows = before is not None and before.number == first.number - 1
        followed = after is not None and after.number == last.number + 1
        if followed and not last.closes_repeat:
            problems.append(
                f"bar {last.number}: ending {last.ending} does not end in a repeat"
            )
        if not follows and "1" not in first.ending.split(","):
            problems.append(
                f"bar {first.number}: ending {first.ending} without the one before"
            )
        if not followed and last.closes_repeat:
            problems.append(
                f"bar {last.number}: ending {last.ending} is not followed by the "
                "next one"
            )
    signs = {sign for bar in bars for sign in bar.signs}
    for bar in bars:
        for sign in bar.signs:
            if sign.startswith("ds") and "segno" not in signs:
                problems.append(f"bar {bar.number}: {sign} without a segno")
            if sign.endswith("al-coda") and not {"to-coda", "coda"} <= signs:
                problems.append(
                    f"bar {bar.number}: {sign} needs both to-coda and coda"
                )
            if sign.endswith("al-fine") and "fine" not in signs:
                problems.append(f"bar {bar.number}: {sign} without a fine")
    return problems


def _hairpin_problems(
    bars: Sequence[Bar], voices: Sequence[Voice], skip: set[int]
) -> list[str]:
    """Every hairpin that does not open and close in turn, voice by voice.

    A hairpin left open would swell to the end of the piece; one closed
    twice means a beginning was missed.
    """
    problems = []
    for index, voice in enumerate(voices):
        if index in skip:
            continue
        began: int | None = None
        for bar in bars:
            for event in bar.music[index]:
                if event.opens and began is not None:
                    problems.append(
                        f"bar {bar.number}, {voice.name}: a hairpin opens while "
                        f"the one from bar {began} is still open"
                    )
                elif event.opens:
                    began = bar.number
                if event.closes and began is None:
                    problems.append(
                        f"bar {bar.number}, {voice.name}: a hairpin closes "
                        "that never opened"
                    )
                elif event.closes:
                    began = None
        if began is not None:
            problems.append(
                f"{voice.name}: the hairpin from bar {began} is never closed"
            )
    return problems


def _flow_problems(
    bars: Sequence[Bar], voices: Sequence[Voice], skip: set[int]
) -> list[str]:
    """Tempo marks outside the first voice, and gradual changes ending unbegun.

    The tempo holds for everyone, so it is written once; a second copy in
    another voice could disagree with the first.
    """
    problems = []
    slowing = False
    for bar in bars:
        for index, voice in enumerate(voices):
            if index in skip:
                continue
            for event in bar.music[index]:
                if event.tempo and index:
                    problems.append(
                        f"bar {bar.number}, {voice.name}: tempo marks belong in "
                        f"the first voice only ({event.tempo})"
                    )
                    continue
                if index:
                    continue
                if event.tempo:
                    slowing = tempo_kind(event.tempo)[0] == "gradual"
                if event.slows_until and not slowing:
                    problems.append(
                        f"bar {bar.number}, {voice.name}: a gradual tempo change "
                        "ends that never began"
                    )
                elif event.slows_until:
                    slowing = False
    return problems


def _length_problems(bar: Bar, voices: Sequence[Voice]) -> list[str]:
    """What is wrong with how long each voice sings in this bar.

    A pickup may be shorter than its time signature, but all voices still
    have to agree on how much shorter - else they drift apart from here on.
    """
    problems = []
    sung = [bar.sung(index) for index in range(len(voices))]
    for voice, events, length in zip(voices, bar.music, sung):
        if not events:
            continue
        if any(e.fills_bar for e in events) and len(events) > 1:
            problems.append(
                f"bar {bar.number}, {voice.name}: R must stand alone in its bar"
            )
        elif bar.pickup and length > bar.length:
            problems.append(
                f"bar {bar.number}, {voice.name}: {_beats(length)} beats in a "
                f"pickup to {bar.time[0]}/{bar.time[1]}"
            )
        elif not bar.pickup and length != bar.length:
            problems.append(
                f"bar {bar.number}, {voice.name}: {_beats(length)} beats where "
                f"{bar.time[0]}/{bar.time[1]} holds {_beats(bar.length)}"
            )
    if bar.pickup and len({s for s, e in zip(sung, bar.music) if e}) > 1:
        problems.append(f"bar {bar.number}: the voices disagree on the pickup")
    return problems


# --- writing ------------------------------------------------------------------


def _sub(parent: ElementTree.Element, tag: str, text: object = None, **attrib: str):
    element = ElementTree.SubElement(parent, tag, attrib)
    if text is not None:
        element.text = str(text)
    return element


def _divisions(score: Score) -> int:
    """Ticks per quarter note that measure every note in the score exactly."""
    divisions = 1
    for bar in score.bars:
        for events in bar.music:
            for event in events:
                divisions = math.lcm(divisions, event.duration(bar.length).denominator)
    return divisions


@dataclass(frozen=True)
class _Part:
    """The lines one MusicXML part is made of, each with its staff, from 1."""

    name: str
    lines: tuple[int, ...]
    staves: tuple[int, ...]
    played: bool

    @property
    def clefs(self) -> dict[int, int]:
        """The first line on each staff; its clef is the staff's."""
        firsts: dict[int, int] = {}
        for line, staff in zip(self.lines, self.staves):
            firsts.setdefault(staff, line)
        return firsts


def _parts(voices: Sequence[Voice]) -> list[_Part]:
    """Every sung voice a part of its own; an instrument's lines one part.

    An instrument's lines share a staff where they share its clef - the
    second rhythm of a right hand - so the piano keeps its two staves.
    """
    parts: list[_Part] = []
    for index, voice in enumerate(voices):
        last = parts[-1] if parts else None
        if voice.played and last and last.played and last.name == voice.name:
            clefs = [voices[line].clef for line in last.clefs.values()]
            staff = (
                clefs.index(voice.clef) + 1
                if voice.clef in clefs
                else len(clefs) + 1
            )
            parts[-1] = _Part(
                last.name, last.lines + (index,), last.staves + (staff,), True
            )
        else:
            parts.append(_Part(voice.name, (index,), (1,), voice.played))
    return parts


def _attributes(measure, score: Score, part: _Part, bar: Bar, first: bool) -> None:
    attributes = _sub(measure, "attributes")
    if first:
        _sub(attributes, "divisions", _divisions(score))
        key = _sub(attributes, "key")
        _sub(key, "fifths", score.fifths)
    time = _sub(attributes, "time")
    _sub(time, "beats", bar.time[0])
    _sub(time, "beat-type", bar.time[1])
    if not first:
        return
    staves = part.clefs
    if len(staves) > 1:
        _sub(attributes, "staves", len(staves))
    for staff, line in staves.items():
        sign, clef_line, octave = CLEFS[score.voices[line].clef]
        clef = _sub(
            attributes, "clef", **({"number": str(staff)} if len(staves) > 1 else {})
        )
        _sub(clef, "sign", sign)
        _sub(clef, "line", clef_line)
        if octave:
            _sub(clef, "clef-octave-change", octave)


def _note(measure, event: Event, pitch: Pitch | None, chord: bool, ticks: int,
          ties: tuple[bool, bool], voice: int, staff: int | None) -> None:
    note = _sub(measure, "note")
    if chord:
        _sub(note, "chord")
    if pitch is None:
        _sub(note, "rest", **({"measure": "yes"} if event.fills_bar else {}))
    else:
        written = _sub(note, "pitch")
        _sub(written, "step", pitch.step)
        if pitch.alter:
            _sub(written, "alter", pitch.alter)
        _sub(written, "octave", pitch.octave)
    _sub(note, "duration", ticks)
    stops, starts = ties
    if stops:
        _sub(note, "tie", type="stop")
    if starts:
        _sub(note, "tie", type="start")
    _sub(note, "voice", voice)
    if not event.fills_bar:
        _sub(note, "type", TYPES[event.value])
        for _ in range(event.dots):
            _sub(note, "dot")
    if event.triplet:
        modification = _sub(note, "time-modification")
        _sub(modification, "actual-notes", 3)
        _sub(modification, "normal-notes", 2)
    if event.spoken:
        _sub(note, "notehead", "x")
    if staff is not None:
        _sub(note, "staff", staff)
    held = event.fermata and not chord
    if stops or starts or held:
        notations = _sub(note, "notations")
        if stops:
            _sub(notations, "tied", type="stop")
        if starts:
            _sub(notations, "tied", type="start")
        if held:
            _sub(notations, "fermata", type="upright")


def _direction(measure, voice: int, staff: int | None, kind: str, value: str):
    """A dynamic mark or a hairpin end, where the line's next note is.

    Voice and staff go with it, so a right-hand crescendo does not land on
    the left hand. A stop written after its last note ends the hairpin with
    that note sounded, not before it.
    """
    direction = _sub(measure, "direction", placement="below")
    kind_of = _sub(direction, "direction-type")
    if kind == "dynamics":
        _sub(_sub(kind_of, "dynamics"), value)
    else:
        # Numbered by line: two hands swelling at once would otherwise share
        # number 1, and a player pairs each stop with the wrong start.
        _sub(kind_of, "wedge", type=value, number=str(voice))
    _sub(direction, "voice", voice)
    if staff is not None:
        _sub(direction, "staff", staff)
    level = DYNAMICS.get(value) if kind == "dynamics" else None
    if level is not None:
        _sub(direction, "sound", dynamics=str(level))


SIGN_WORDS = {
    "to-coda": ("To Coda", {"tocoda": "coda"}),
    "fine": ("Fine", {"fine": "yes"}),
    "dc": ("D.C.", {"dacapo": "yes"}),
    "dc-al-fine": ("D.C. al Fine", {"dacapo": "yes"}),
    "dc-al-coda": ("D.C. al Coda", {"dacapo": "yes"}),
    "ds": ("D.S.", {"dalsegno": "segno"}),
    "ds-al-fine": ("D.S. al Fine", {"dalsegno": "segno"}),
    "ds-al-coda": ("D.S. al Coda", {"dalsegno": "segno"}),
}


def _tempi(score: Score) -> dict[tuple[int, int], int | None]:
    """The number each tempo mark of the first voice plays at, by bar and event.

    None where the score does not say: a gradual change, or a return to a
    tempo that was never given.
    """
    numbers: dict[tuple[int, int], int | None] = {}
    current, before = score.tempo, score.tempo
    for at, bar in enumerate(score.bars):
        for place, event in enumerate(bar.music[0]):
            if not event.tempo:
                continue
            kind, number = tempo_kind(event.tempo)
            if kind == "gradual":
                before = current
                numbers[at, place] = None
                continue
            if kind == "set":
                current = number
            elif kind == "back":
                current = before
            else:
                current = score.tempo
            numbers[at, place] = current
    return numbers


def _closed(score: Score) -> set[tuple[int, int]]:
    """The gradual changes of the first voice that the reading closed itself."""
    closed: set[tuple[int, int]] = set()
    open_at: tuple[int, int] | None = None
    for at, bar in enumerate(score.bars):
        for place, event in enumerate(bar.music[0]):
            if event.tempo:
                gradual = tempo_kind(event.tempo)[0] == "gradual"
                open_at = (at, place) if gradual else None
            if event.slows_until and open_at is not None:
                closed.add(open_at)
                open_at = None
    return closed


def _tempo_direction(measure, mark: str, number: int | None) -> None:
    """A tempo mark over the first voice, sounding where its number is known."""
    direction = _sub(measure, "direction", placement="above")
    kind, _ = tempo_kind(mark)
    word = mark.partition(" ")[2] if kind == "set" else mark
    if word:
        _sub(_sub(direction, "direction-type"), "words", word)
    if kind == "set":
        metronome = _sub(_sub(direction, "direction-type"), "metronome")
        _sub(metronome, "beat-unit", "quarter")
        _sub(metronome, "per-minute", number)
    if kind == "gradual":
        _sub(_sub(direction, "direction-type"), "dashes", type="start", number="1")
    _sub(direction, "voice", 1)
    if number is not None:
        _sub(direction, "sound", tempo=str(number))


def _dashes_stop(measure) -> None:
    direction = _sub(measure, "direction", placement="above")
    _sub(_sub(direction, "direction-type"), "dashes", type="stop", number="1")
    _sub(direction, "voice", 1)


def _same_ending(bar: Bar, other: Bar | None) -> bool:
    return bool(
        other and other.ending == bar.ending
        and abs(other.number - bar.number) == 1
    )


def _left_barline(measure, bar: Bar, previous: Bar | None) -> None:
    starts = bool(bar.ending) and not _same_ending(bar, previous)
    if not (bar.opens_repeat or starts):
        return
    barline = _sub(measure, "barline", location="left")
    if bar.opens_repeat:
        _sub(barline, "bar-style", "heavy-light")
    if starts:
        numbers = bar.ending.split(",")
        _sub(barline, "ending", ". ".join(numbers) + ".",
             number=", ".join(numbers), type="start")
    if bar.opens_repeat:
        _sub(barline, "repeat", direction="forward")


def _right_barline(measure, bar: Bar, following: Bar | None) -> None:
    ends = bool(bar.ending) and not _same_ending(bar, following)
    if not (bar.closes_repeat or ends):
        return
    barline = _sub(measure, "barline", location="right")
    if bar.closes_repeat:
        _sub(barline, "bar-style", "light-heavy")
    if ends:
        _sub(barline, "ending", number=", ".join(bar.ending.split(",")),
             type="stop" if bar.closes_repeat else "discontinue")
    if bar.closes_repeat:
        _sub(barline, "repeat", direction="backward")


def _start_signs(measure, bar: Bar) -> None:
    for sign in ("segno", "coda"):
        if sign in bar.signs:
            direction = _sub(measure, "direction", placement="above")
            _sub(_sub(direction, "direction-type"), sign)
            _sub(direction, "sound", **{sign: sign})


def _end_signs(measure, bar: Bar) -> None:
    for sign in bar.signs:
        if sign in SIGN_WORDS:
            words, sound = SIGN_WORDS[sign]
            direction = _sub(measure, "direction", placement="above")
            _sub(_sub(direction, "direction-type"), "words", words)
            _sub(direction, "sound", **sound)


def _part(root, score: Score, index: int, part: _Part) -> None:
    element = _sub(root, "part", id=f"P{index + 1}")
    divisions = _divisions(score)
    several = len(part.clefs) > 1
    flats = {
        line: [event for bar in score.bars for event in bar.music[line]]
        for line in part.lines
    }
    positions = dict.fromkeys(part.lines, 0)
    # Tempo and jumps hold for everyone: written once, over the first line.
    leads = index == 0
    tempi = _tempi(score) if leads else {}
    closed = _closed(score) if leads else set()
    slowing = False
    slowing_from: int | None = None  # where an unclosed gradual change began
    for number, bar in enumerate(score.bars):
        measure = _sub(
            element,
            "measure",
            number=str(bar.number),
            **({"implicit": "yes"} if bar.pickup else {}),
        )
        previous = score.bars[number - 1] if number else None
        following = (
            score.bars[number + 1] if number + 1 < len(score.bars) else None
        )
        _left_barline(measure, bar, previous)
        if number == 0 or bar.time != score.bars[number - 1].time:
            _attributes(measure, score, part, bar, number == 0)
        if number == 0 and score.tempo and index == 0:
            direction = _sub(measure, "direction", placement="above")
            kind = _sub(direction, "direction-type")
            metronome = _sub(kind, "metronome")
            _sub(metronome, "beat-unit", "quarter")
            _sub(metronome, "per-minute", score.tempo)
            _sub(direction, "sound", tempo=str(score.tempo))
        if leads:
            _start_signs(measure, bar)
        for order, (line, staff) in enumerate(zip(part.lines, part.staves)):
            if order:
                # Each line of the part starts again at the bar's beginning.
                previous = part.lines[order - 1]
                _sub(_sub(measure, "backup"), "duration",
                     int(bar.sung(previous) * divisions))
            flat = flats[line]
            placed = (order + 1, staff if several else None)
            tempo_line = leads and order == 0
            for place, event in enumerate(bar.music[line]):
                if tempo_line and event.tempo:
                    if slowing:
                        _dashes_stop(measure)
                    _tempo_direction(measure, event.tempo, tempi[number, place])
                    slowing = tempo_kind(event.tempo)[0] == "gradual"
                    slowing_from = (
                        number if slowing and (number, place) not in closed
                        else None
                    )
                position = positions[line]
                before = flat[position - 1] if position else None
                after = flat[position + 1] if position + 1 < len(flat) else None
                ticks = int(event.duration(bar.length) * divisions)
                if event.dynamic:
                    _direction(measure, *placed, "dynamics", event.dynamic)
                if event.opens:
                    _direction(measure, *placed, "wedge", HAIRPINS[event.opens])
                for chord, pitch in enumerate(event.pitches or (None,)):
                    ties = (
                        bool(before and before.tied and pitch in before.pitches),
                        bool(event.tied and after and pitch in after.pitches),
                    )
                    _note(measure, event, pitch, chord > 0, ticks, ties, *placed)
                if event.closes:
                    _direction(measure, *placed, "wedge", "stop")
                if tempo_line and event.slows_until and slowing:
                    _dashes_stop(measure)
                    slowing = False
                positions[line] += 1
        if leads:
            _end_signs(measure, bar)
            # Left open, a gradual change ends with the next bar: Claude
            # rarely closes one, and slowing on to a tempo mark ten bars
            # later is worse than stopping a bar early.
            ends = slowing_from is not None and number > slowing_from
            if slowing and (following is None or ends):
                _dashes_stop(measure)
                slowing = False
        _right_barline(measure, bar, following)


def to_musicxml(score: Score) -> ElementTree.Element:
    """The score as MusicXML, one part per voice and one per instrument.

    A tie is written only where the next note carries the same pitch on: a
    bow into a different note is a slur, and a slur does not sound. Dynamics
    and hairpins are written so that a player both shows and follows them.
    """
    root = ElementTree.Element("score-partwise", version="4.0")
    if score.title:
        work = _sub(root, "work")
        _sub(work, "work-title", score.title)
    part_list = _sub(root, "part-list")
    parts = _parts(score.voices)
    for index, part in enumerate(parts):
        ident = f"P{index + 1}"
        score_part = _sub(part_list, "score-part", id=ident)
        _sub(score_part, "part-name", part.name)
        instrument = _sub(score_part, "score-instrument", id=f"{ident}-I1")
        _sub(instrument, "instrument-name", part.name)
        midi = _sub(score_part, "midi-instrument", id=f"{ident}-I1")
        channel = index % 15 + 1
        # Channel 10 is the drum kit; a voice there would play as percussion.
        _sub(midi, "midi-channel", channel + 1 if channel >= 10 else channel)
        _sub(midi, "midi-program", PIANO_PROGRAM if part.played else VOICE_PROGRAM)
    for index, part in enumerate(parts):
        _part(root, score, index, part)
    return root
