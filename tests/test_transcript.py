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


FLOW = """\
tempo: 92
voice S: Soprano, G
voice T: Tenor, G8

bar 4/4
S: C5:q D5:q [rall.]E5:h
T: C4:q D4:q E4:h

bar
S: F5:h G5:h^]
T: F4:h r:h^

bar
S: [=56_Scorrendo]f:F5:q E5:q [a_tempo]D5:h
T: R^
"""


def _soprano(text):
    return [event for bar in parse(text).bars for event in bar.music[0]]


def test_a_fermata_holds_on_the_note_it_stands_over():
    score = parse(FLOW)

    assert score.bars[1].music[0][1].fermata
    assert score.bars[1].music[1][1].fermata
    assert score.bars[2].music[1][0].fermata
    assert not score.bars[1].music[0][0].fermata


def test_a_new_metronome_mark_mid_piece_is_read_with_its_word():
    note = _soprano(FLOW)[5]

    assert (note.tempo, note.dynamic) == ("=56 Scorrendo", "f")
    assert transcript.tempo_kind(note.tempo) == ("set", 56)


def test_a_rallentando_closes_where_its_dashes_end():
    soprano = _soprano(FLOW)

    assert soprano[2].tempo == "rall."
    assert soprano[4].slows_until
    assert transcript.tempo_kind("molto rall.") == ("gradual", None)
    assert transcript.tempo_kind("a tempo") == ("back", None)
    assert transcript.tempo_kind("Tempo I") == ("first", None)


def test_a_tempo_mark_in_a_lower_voice_goes_back_for_correction():
    with pytest.raises(TranscriptError) as caught:
        parse(FLOW.replace("T: R^", "T: [a_tempo]R"))

    assert "bar 3, Tenor" in str(caught.value)


def test_a_gradual_change_that_ends_without_beginning_goes_back_for_correction():
    with pytest.raises(TranscriptError) as caught:
        parse(FLOW.replace("[rall.]E5:h", "E5:h"))

    assert "bar 2, Soprano" in str(caught.value)


def test_an_unknown_tempo_word_is_named_with_its_bar():
    with pytest.raises(TranscriptError) as caught:
        parse(FLOW.replace("[a_tempo]", "[presto]"))

    assert "bar 3, Soprano" in str(caught.value)
    assert "presto" in str(caught.value)


ROUND = """\
voice S: Soprano, G

bar 2/4 |: segno
S: C5:h

bar 1. :|
S: D5:h

bar 2. to-coda
S: E5:h

bar ds-al-coda
S: F5:h

bar coda
S: G5:h
"""


def test_a_repeat_with_two_endings_is_read_bar_by_bar():
    bars = parse(ROUND).bars

    assert [b.opens_repeat for b in bars] == [True, False, False, False, False]
    assert [b.closes_repeat for b in bars] == [False, True, False, False, False]
    assert [b.ending for b in bars] == ["", "1", "2", "", ""]
    assert [b.signs for b in bars] == [
        ("segno",), (), ("to-coda",), ("ds-al-coda",), ("coda",)
    ]
    assert bars[0].time == (2, 4)


def test_an_end_repeat_without_a_start_repeats_from_the_beginning():
    parse(ROUND.replace("bar 2/4 |: segno", "bar 2/4 segno"))


def test_a_first_ending_without_its_repeat_goes_back_for_correction():
    with pytest.raises(TranscriptError) as caught:
        parse(ROUND.replace("bar 1. :|", "bar 1."))

    assert "bar 2" in str(caught.value)


def test_a_second_ending_without_a_first_goes_back_for_correction():
    with pytest.raises(TranscriptError) as caught:
        parse(ROUND.replace("bar 1. :|", "bar :|"))

    assert "bar 3" in str(caught.value)


def test_a_dal_segno_without_a_segno_goes_back_for_correction():
    with pytest.raises(TranscriptError) as caught:
        parse(ROUND.replace("|: segno", "|:"))

    assert "bar 4" in str(caught.value)
    assert "segno" in str(caught.value)


def test_al_coda_without_to_coda_or_coda_goes_back_for_correction():
    with pytest.raises(TranscriptError):
        parse(ROUND.replace("2. to-coda", "2."))
    with pytest.raises(TranscriptError):
        parse(ROUND.replace("bar coda", "bar"))


def test_al_fine_without_fine_goes_back_for_correction():
    with pytest.raises(TranscriptError) as caught:
        parse(ROUND.replace("ds-al-coda", "ds-al-fine"))

    assert "fine" in str(caught.value)


def test_an_unknown_word_on_a_bar_line_is_named_with_its_bar():
    with pytest.raises(TranscriptError) as caught:
        parse(ROUND.replace("bar coda", "bar codetta"))

    assert "bar 5" in str(caught.value)
    assert "codetta" in str(caught.value)


@pytest.fixture(scope="module")
def flowing():
    return to_musicxml(parse(FLOW))


@pytest.fixture(scope="module")
def round_trip():
    return to_musicxml(parse(ROUND))


def _tempi(part):
    return [
        int(sound.get("tempo"))
        for direction in directions(part)
        for sound in direction.findall("sound")
        if sound.get("tempo")
    ]


def test_a_repeat_with_two_endings_arrives_as_one_in_the_file(round_trip):
    measures = round_trip.find("part").findall("measure")
    repeats = [
        (m.get("number"), r.get("direction"))
        for m in measures for r in m.iter("repeat")
    ]
    endings = [
        (m.get("number"), e.get("number"), e.get("type"))
        for m in measures for e in m.iter("ending")
    ]

    assert repeats == [("1", "forward"), ("2", "backward")]
    assert endings == [
        ("2", "1", "start"), ("2", "1", "stop"),
        ("3", "2", "start"), ("3", "2", "discontinue"),
    ]


def test_a_tempo_after_a_rallentando_plays_the_tempo_from_before():
    text = FLOW.replace("S: C5:q D5:q [rall.]E5:h", "S: [=60]C5:q D5:q [rall.]E5:h")

    assert _tempi(to_musicxml(parse(text)).find("part")) == [92, 60, 56, 60]


def test_a_tempo_returns_to_the_tempo_before_the_last_gradual_change(flowing):
    assert _tempi(flowing.find("part")) == [92, 56, 92]


def test_a_tempo_without_a_known_tempo_shows_its_words_only():
    part = to_musicxml(parse(FLOW.replace("tempo: 92\n", ""))).find("part")
    words = [w.text for d in directions(part) for w in d.iter("words")]

    assert "a tempo" in words
    assert _tempi(part) == [56]


def test_tempo_i_returns_to_the_opening_tempo():
    text = FLOW.replace("[a_tempo]", "[Tempo_I]")

    assert _tempi(to_musicxml(parse(text)).find("part")) == [92, 56, 92]


def test_a_rallentando_is_written_with_dashes_to_where_it_ends(flowing):
    soprano = flowing.find("part")
    dashes = [
        (m.get("number"), d.get("type"))
        for m in soprano.findall("measure") for d in m.iter("dashes")
    ]
    words = [w.text for d in directions(soprano) for w in d.iter("words")]

    assert dashes == [("1", "start"), ("2", "stop")]
    assert "rall." in words


def test_a_fermata_is_written_in_every_voice_that_was_read_with_it(flowing):
    held = [
        [m.get("number") for m in part.findall("measure") if m.find(".//fermata")
         is not None]
        for part in flowing.findall("part")
    ]

    assert held == [["2"], ["2", "3"]]


def test_tempo_marks_stand_only_over_the_first_part(flowing):
    assert _tempi(flowing.findall("part")[1]) == []


def test_a_dal_segno_al_coda_is_written_with_what_a_player_needs_to_jump(
    round_trip,
):
    sounds = {
        key: value
        for sound in round_trip.find("part").iter("sound")
        for key, value in sound.attrib.items()
    }
    words = [w.text for w in round_trip.find("part").iter("words")]

    assert sounds == {
        "segno": "segno", "tocoda": "coda", "dalsegno": "segno", "coda": "coda"
    }
    assert {"To Coda", "D.S. al Coda"} <= set(words)
    assert round_trip.find("part").find(".//segno") is not None


def test_a_rallentando_left_open_ends_with_the_next_bar_not_bars_later():
    """Claude rarely closes one; slowing for ten bars to the next mark is worse."""
    text = FLOW.replace("G5:h^]", "G5:h^").replace(
        "bar\nS: [=56", "bar\nS: A5:w\nT: R\n\nbar\nS: [=56"
    )
    soprano = to_musicxml(parse(text)).find("part")
    dashes = [
        (m.get("number"), d.get("type"))
        for m in soprano.findall("measure") for d in m.iter("dashes")
    ]

    assert dashes == [("1", "start"), ("2", "stop")]


def test_a_rallentando_closed_bars_later_runs_to_where_it_was_closed():
    text = FLOW.replace("G5:h^]", "G5:h^").replace(
        "bar\nS: [=56", "bar\nS: A5:w]\nT: R\n\nbar\nS: [=56"
    )
    soprano = to_musicxml(parse(text)).find("part")
    dashes = [
        (m.get("number"), d.get("type"))
        for m in soprano.findall("measure") for d in m.iter("dashes")
    ]

    assert dashes == [("1", "start"), ("3", "stop")]
