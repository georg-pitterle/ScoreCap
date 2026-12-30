"""Divided voices come out as lines a singer can follow."""

from scorecap.transcript import parse
from scorecap.voices import split


def lines(text: str) -> dict[str, list[str]]:
    score = split(parse(text))
    return {
        voice.name: [
            "+".join(str(p) for p in event.pitches) or "r"
            for bar in score.bars
            for event in bar.music[index]
        ]
        for index, voice in enumerate(score.voices)
    }


def midi(name: str) -> int:
    from scorecap.transcript import Pitch

    return Pitch.parse(name).midi


BASS_CHORDS = """\
voice B: Bass, F
bar 4/4
B: C3+E3+G3:w
bar
B: B2+F3+G3:w
bar
B: C3+E3+G3:w
"""


def test_a_three_note_bass_chord_becomes_three_lines_that_move_stepwise():
    split_up = lines(BASS_CHORDS)

    assert list(split_up) == ["Bass 1", "Bass 2", "Bass 3"]
    for sung in split_up.values():
        leaps = [abs(midi(a) - midi(b)) for a, b in zip(sung, sung[1:])]
        assert max(leaps) <= 2, sung


def test_the_top_line_takes_the_top_note_when_nothing_else_decides():
    split_up = lines(BASS_CHORDS)

    assert split_up["Bass 1"][0] == "G3"
    assert split_up["Bass 3"][0] == "C3"


def test_when_a_chord_thins_out_the_free_line_joins_the_nearest_note():
    thinning = """voice B: Bass, F
bar 4/4
B: C3+E3+G3:w
bar
B: E3+G3:w
"""
    split_up = lines(thinning)

    assert [sung[1] for sung in split_up.values()] == ["G3", "E3", "E3"]


def test_a_tie_survives_only_where_the_pitch_continues():
    tied = """\
voice A: Alto, G
bar 4/4
A: E4+G4:w~
bar
A: E4+A4:w
"""
    score = split(parse(tied))

    first_bar = score.bars[0]
    ties = {
        score.voices[index].name: first_bar.music[index][0].tied
        for index in range(len(score.voices))
    }
    assert ties == {"Alto 1": False, "Alto 2": True}


def test_a_voice_that_never_divides_keeps_its_name():
    assert list(lines("voice S: Soprano, G\nbar 2/4\nS: C5:h\n")) == ["Soprano"]


def test_a_rest_in_a_divided_voice_is_a_rest_in_every_line():
    rested = "voice B: Bass, F\nbar 2/4\nB: C3+G3:q r:q\n"

    assert lines(rested) == {"Bass 1": ["G3", "r"], "Bass 2": ["C3", "r"]}


def test_a_piano_chord_stays_a_chord_while_the_singers_divide():
    split_up = lines("""voice B: Bass, F
instrument P: Piano, F
bar 4/4
B: C3+G3:w
P: C3+E3+G3:w
""")

    assert split_up == {
        "Bass 1": ["G3"], "Bass 2": ["C3"], "Piano": ["G3+E3+C3"]
    }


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


def test_a_divided_first_voice_writes_its_tempo_marks_once():
    from scorecap.transcript import to_musicxml

    text = """tempo: 80
voice S: Soprano, G
bar 4/4
S: [rall.]C5+A4:h D5+B4:h]
bar
S: [a_tempo]C5+A4:w
"""
    written = to_musicxml(split(parse(text)))
    per_part = [
        len([d for d in part.iter("direction") if d.find(".//words") is not None])
        for part in written.findall("part")
    ]

    assert per_part == [2, 0]
