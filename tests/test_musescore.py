"""Turning the MusicXML into a MuseScore score that plays its jumps."""

import re
import subprocess
import zipfile
from pathlib import Path

import pytest

from scorecap import musescore

FLOW = (Path(__file__).parent / "data" / "flow.mscx").read_text(encoding="utf-8")


def measures(mscx):
    return re.findall(r"<Measure>.*?</Measure>", mscx, re.S)


def test_a_rallentando_line_becomes_a_tempo_change_that_plays():
    patched, left = musescore.patch(FLOW)

    assert 'Spanner type="GradualTempoChange"' in patched
    assert "<tempoChangeType>rallentando</tempoChangeType>" in patched
    assert 'Spanner type="TextLine"' not in patched
    assert left == []


def test_dal_segno_al_coda_becomes_a_jump_with_its_markers_in_the_bar():
    patched, _ = musescore.patch(FLOW)
    bars = measures(patched)

    assert "<label>segno</label>" in bars[0]
    assert "<label>coda</label>" in bars[1]
    assert "<jumpTo>segno</jumpTo>" in bars[2]
    assert "<playUntil>coda</playUntil>" in bars[2]
    assert "<continueAt>codab</continueAt>" in bars[2]
    assert "<label>codab</label>" in bars[3]
    for bar in bars:
        for voice in re.findall(r"<voice>.*?</voice>", bar, re.S):
            assert "<Marker>" not in voice and "<Jump>" not in voice


def test_a_segno_is_drawn_at_the_start_of_its_bar_and_to_coda_at_the_end():
    """MuseScore 4.7 draws a marker without its type right-aligned in the bar."""
    patched, _ = musescore.patch(FLOW)
    bars = measures(patched)

    assert "<markerType>segno</markerType>" in bars[0]
    assert "<markerType>coda</markerType>" in bars[1]
    assert "<markerType>codab</markerType>" in bars[3]


def test_da_capo_al_fine_jumps_to_the_start_and_plays_until_fine():
    text = FLOW.replace("D.S. al Coda", "D.C. al Fine").replace("To Coda", "Fine")

    patched, _ = musescore.patch(text)

    assert "<jumpTo>start</jumpTo>" in patched
    assert "<playUntil>fine</playUntil>" in patched
    assert "<label>fine</label>" in patched


def test_text_that_is_no_jump_stays_as_it_was():
    text = FLOW.replace("<text>To Coda</text>", "<text>softly</text>")

    patched, _ = musescore.patch(text)

    assert "<text>softly</text>" in patched
    assert "<label>coda</label>" not in patched


def test_a_line_that_is_no_tempo_change_stays_a_line_and_is_reported():
    text = FLOW.replace("<beginText>rall.</beginText>", "<beginText>espr.</beginText>")

    patched, left = musescore.patch(text)

    assert 'Spanner type="TextLine"' in patched
    assert left == ["espr."]


def _fake_run(make):
    def run(command, **kwargs):
        target = Path(command[2])
        if make:
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("score.mscx", FLOW)
        return subprocess.CompletedProcess(command, 0 if make else 1, "", "")
    return run


def test_a_converted_score_plays_its_jumps(tmp_path):
    target = tmp_path / "song.mscz"

    musescore.convert(tmp_path / "song.musicxml", target, Path("ms.exe"),
                      run=_fake_run(make=True))

    with zipfile.ZipFile(target) as archive:
        assert "<Jump>" in archive.read("score.mscx").decode("utf-8")


def test_a_failed_conversion_leaves_no_half_written_file(tmp_path):
    target = tmp_path / "song.mscz"

    with pytest.raises(musescore.ConversionFailed):
        musescore.convert(tmp_path / "song.musicxml", target, Path("ms.exe"),
                          run=_fake_run(make=False))

    assert list(tmp_path.iterdir()) == []


def test_without_musescore_installed_none_is_found(monkeypatch, tmp_path):
    monkeypatch.setattr(musescore, "DEFAULT", tmp_path / "missing.exe")
    monkeypatch.setattr(musescore, "_associated", lambda: None)

    assert musescore.find_musescore() is None
