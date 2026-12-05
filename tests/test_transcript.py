"""Reading the short notation, and the MusicXML written from it."""

import pytest

from scorecap import transcript
from scorecap.transcript import NOTATION, TranscriptError, parse, to_musicxml

EXAMPLE = NOTATION.split("\n\n- ")[0]

CHOIR = """\
title: Evening
key: 1
voice S: Soprano, G
voice B: Bass, F

bar 4/4
S: G4:h F#4:q G4:q~
B: G2+D3:w

bar
S: G4:w
B: R

bar 3/4
S: A4:q B4:e C5:e D5:q
B: D3:h.
"""


def test_the_example_the_reader_is_shown_reads_without_complaint():
    score = parse(EXAMPLE)

    assert [voice.name for voice in score.voices] == [
        "Soprano", "Tenor", "Bass", "Piano", "Piano"
    ]
    assert [bar.number for bar in score.bars] == [0, 1]


def test_a_bar_that_is_too_long_is_rejected_naming_the_voice_and_the_bar():
    too_long = CHOIR.replace("S: A4:q B4:e C5:e D5:q", "S: A4:q B4:q C5:e D5:q")

    with pytest.raises(TranscriptError) as caught:
        parse(too_long)

    assert "bar 3, Soprano" in str(caught.value)
    assert "3.5 beats" in str(caught.value)


def test_every_wrong_bar_is_reported_at_once():
    """A reader asked to correct itself should not be sent back for each one."""
    wrong = CHOIR.replace("G4:w", "G4:h").replace("D3:h.", "D3:h")

    with pytest.raises(TranscriptError) as caught:
        parse(wrong)

    assert len(caught.value.problems) == 2


def test_a_voice_left_out_of_a_bar_is_named():
    with pytest.raises(TranscriptError) as caught:
        parse(CHOIR.replace("B: R\n", ""))

    assert "bar 2, Bass: missing" in str(caught.value)


def test_a_token_that_is_no_note_is_named_with_its_bar():
    with pytest.raises(TranscriptError) as caught:
        parse(CHOIR.replace("D3:h.", "D3:z"))

    assert "bar 3, Bass" in str(caught.value)


def test_a_pickup_may_be_short_but_the_voices_must_agree_on_it():
    uneven = EXAMPLE.replace("T: p:C4:q", "T: p:C4:h")

    with pytest.raises(TranscriptError) as caught:
        parse(uneven)

    assert "bar 0" in str(caught.value)


def test_a_triplet_counts_two_thirds_of_its_value():
    score = parse(CHOIR.replace("B4:e C5:e", "B4:e3 C5:e3 B4:e3"))

    assert score.bars[2].sung(0) == score.bars[2].length


def test_flats_and_sharps_sound_where_they_are_written():
    assert transcript.Pitch.parse("Bb3").midi == 58
    assert transcript.Pitch.parse("F#4").midi == 66
    assert transcript.Pitch.parse("C4").midi == 60


# --- dynamics ---------------------------------------------------------------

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
        parse(DYNAMIC.replace("p:C5:q", "pppp:C5:q"))

    assert "bar 1, Soprano" in str(caught.value)


def test_a_misread_mark_is_not_blamed_on_the_hairpin_around_it():
    """Claude corrects what it is told; a false lead costs a round."""
    with pytest.raises(TranscriptError) as caught:
        parse(DYNAMIC.replace("p:C5:q", "pppp:C5:q"))

    assert caught.value.problems == ("bar 1, Soprano: no such dynamic: pppp",)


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


# --- MusicXML ---------------------------------------------------------------


@pytest.fixture(scope="module")
def written():
    return to_musicxml(parse(CHOIR))


def test_the_written_musicxml_has_a_part_per_voice_and_every_bar(written):
    names = [p.findtext("part-name") for p in written.iter("score-part")]
    parts = written.findall("part")

    assert names == ["Soprano", "Bass"]
    assert [len(part.findall("measure")) for part in parts] == [3, 3]


def test_a_tie_into_the_same_pitch_sounds_as_one_note(written):
    soprano = written.findall("part")[0]
    ties = [
        (note.findtext("pitch/step"), tie.get("type"))
        for note in soprano.iter("note")
        for tie in note.findall("tie")
    ]

    assert ties == [("G", "start"), ("G", "stop")]


def test_a_chord_is_written_as_notes_that_sound_together(written):
    bass = written.findall("part")[1]
    first = bass.find("measure").findall("note")

    assert [n.find("chord") is not None for n in first] == [False, True]


def test_a_whole_bar_rest_lasts_the_whole_bar(written):
    bass = written.findall("part")[1]
    rest = bass.findall("measure")[1].find("note")
    divisions = int(bass.findtext("measure/attributes/divisions"))

    assert rest.find("rest").get("measure") == "yes"
    assert int(rest.findtext("duration")) == 4 * divisions


def test_the_time_signature_is_repeated_only_where_it_changes(written):
    soprano = written.findall("part")[0]

    assert [m.findtext("attributes/time/beats") for m in soprano] == ["4", None, "3"]


def test_a_tenor_line_is_written_with_its_octave_clef():
    tenor = to_musicxml(parse(EXAMPLE)).findall("part")[1]

    assert tenor.findtext(".//clef/clef-octave-change") == "-1"
    assert tenor.find("measure").get("implicit") == "yes"


WITH_PIANO = """key: 0
voice S: Soprano, G
instrument R: Piano, G
instrument H: Piano, G
instrument L: Piano, F

bar 3/4
S: E5:h.
R: C5:q D5:q E5:q
H: E4+G4:h.
L: C3:q G3:h
"""


@pytest.fixture(scope="module")
def accompanied():
    return to_musicxml(parse(WITH_PIANO))


def test_the_piano_is_one_part_on_two_staves_beside_the_singers(accompanied):
    names = [p.findtext("part-name") for p in accompanied.iter("score-part")]
    piano = accompanied.findall("part")[1]
    clefs = [
        (clef.get("number"), clef.findtext("sign")) for clef in piano.iter("clef")
    ]

    assert names == ["Soprano", "Piano"]
    assert piano.findtext("measure/attributes/staves") == "2"
    assert clefs == [("1", "G"), ("2", "F")]


def test_a_piano_chord_sounds_together_and_every_line_starts_with_the_bar(
    accompanied,
):
    piano = accompanied.findall("part")[1]
    divisions = int(piano.findtext("measure/attributes/divisions"))
    onsets, now = [], 0
    for element in piano.find("measure"):
        if element.tag == "backup":
            now -= int(element.findtext("duration"))
        elif element.tag == "note":
            if element.find("chord") is None:
                start = now
                now += int(element.findtext("duration"))
            onsets.append(
                (element.findtext("pitch/step") + element.findtext("pitch/octave"),
                 element.findtext("staff"), start / divisions)
            )

    assert onsets == [
        ("C5", "1", 0), ("D5", "1", 1), ("E5", "1", 2),
        ("G4", "1", 0), ("E4", "1", 0),
        ("C3", "2", 0), ("G3", "2", 1),
    ]


def test_the_piano_plays_as_a_piano_and_the_singers_as_voices(accompanied):
    programs = [
        p.findtext("midi-instrument/midi-program")
        for p in accompanied.iter("score-part")
    ]

    assert programs == [str(transcript.VOICE_PROGRAM), str(transcript.PIANO_PROGRAM)]


# --- dynamics in the file ---------------------------------------------------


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


def test_a_right_hand_crescendo_stays_with_the_right_hand():
    marked = WITH_PIANO.replace("R: C5:q D5:q E5:q", "R: <C5:q D5:q E5:q!")
    piano = to_musicxml(parse(marked)).findall("part")[1]
    placed = [
        (d.findtext("voice"), d.findtext("staff"))
        for d in directions(piano)
        if d.find(".//wedge") is not None
    ]

    assert placed == [("1", "1"), ("1", "1")]


TWO_HANDS = """\
instrument R: Piano, G
instrument L: Piano, F

bar 4/4
R: <C5:w
L: <C3:w

bar
R: D5:w!
L: D3:w!
"""


def test_both_hands_may_swell_at_once_without_their_hairpins_crossing():
    piano = to_musicxml(parse(TWO_HANDS)).find("part")
    wedges = [
        (w.get("type"), w.get("number"))
        for d in directions(piano)
        for w in d.iter("wedge")
    ]
    opened = [number for kind, number in wedges if kind != "stop"]
    closed = [number for kind, number in wedges if kind == "stop"]

    assert len(set(opened)) == 2
    assert sorted(closed) == sorted(opened)


def test_the_softest_and_loudest_marks_of_a_choir_score_are_read():
    score = parse(DYNAMIC.replace("p:C5:q", "ppp:C5:q").replace("f:<x", "fff:<x"))

    assert score.bars[0].music[0][0].dynamic == "ppp"
    assert score.bars[1].music[1][0].dynamic == "fff"
