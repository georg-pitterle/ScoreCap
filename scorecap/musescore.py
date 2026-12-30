"""MusicXML in, a MuseScore score out whose jumps and tempo changes play."""

from __future__ import annotations

import html
import logging
import os
import re
import shlex
import subprocess
import sys
import zipfile
from pathlib import Path

from .transcript import GRADUAL

log = logging.getLogger(__name__)

DEFAULT = Path(r"C:\Program Files\MuseScore 4\bin\MuseScore4.exe")
TIMEOUT = 120  # seconds; a choir score converts in a few

# What the MusicXML import leaves as plain text, and what plays instead.
# Labels as MuseScore 4.7 follows them (tried on 2026-12-30): "coda" is the
# To Coda sign, "codab" the coda a jump continues at.
_MARKERS = {
    "<sym>segno</sym>": "segno",
    "<sym>coda</sym>": "codab",
    "To Coda": "coda",
    "Fine": "fine",
}
_JUMPS = {
    "D.C.": ("start", "end", ""),
    "D.C. al Fine": ("start", "fine", ""),
    "D.C. al Coda": ("start", "coda", "codab"),
    "D.S.": ("segno", "end", ""),
    "D.S. al Fine": ("segno", "fine", ""),
    "D.S. al Coda": ("segno", "coda", "codab"),
}
_LINE = re.compile(r'<Spanner type="TextLine">(.*?)</Spanner>', re.S)
_STAFF_TEXT = re.compile(
    r"[ \t]*<StaffText>\s*(<eid>[^<]*</eid>)?\s*<text>(.*?)</text>\s*"
    r"</StaffText>\n?",
    re.S,
)
_MEASURE = re.compile(r"<Measure>.*?</Measure>", re.S)


class ConversionFailed(Exception):
    """MuseScore did not turn the MusicXML into a score."""


def _associated() -> Path | None:
    """The program Windows opens a .mscz with, if it is there."""
    if sys.platform != "win32":
        return None
    try:
        import winreg

        kind = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, ".mscz")
        command = winreg.QueryValue(
            winreg.HKEY_CLASSES_ROOT, rf"{kind}\shell\open\command"
        )
        program = Path(shlex.split(command, posix=False)[0].strip('"'))
    except (OSError, ValueError, IndexError) as error:
        log.info("no program for .mscz: %s", error)
        return None
    return program if program.is_file() else None


def find_musescore() -> Path | None:
    """MuseScore 4 where it installs itself, else whatever opens a .mscz."""
    if DEFAULT.is_file():
        return DEFAULT
    return _associated()


def _gradual(word: str) -> str | None:
    base = html.unescape(word).strip().lower()
    base = base.removeprefix("molto ").removeprefix("poco ")
    return GRADUAL.get(base)


def _lines(mscx: str, left: list[str]) -> str:
    """Every gradual tempo line made a tempo change, its end along with it.

    The lines do not overlap, so each end belongs to the start before it.
    """
    pending: list[bool] = []

    def swap(match: re.Match) -> str:
        body = match.group(1)
        begin = re.search(r"<beginText>(.*?)</beginText>", body, re.S)
        if begin is None:  # the end of a line
            playing = pending.pop(0) if pending else False
        else:
            kind = _gradual(begin.group(1))
            playing = kind is not None
            pending.append(playing)
            if not playing:
                left.append(html.unescape(begin.group(1)))
                return match.group(0)
            body = body.replace(
                "<TextLine>",
                f"<GradualTempoChange>\n<tempoChangeType>{kind}</tempoChangeType>",
                1,
            ).replace("</TextLine>", "</GradualTempoChange>", 1)
        if not playing:
            return match.group(0)
        return f'<Spanner type="GradualTempoChange">{body}</Spanner>'

    return _LINE.sub(swap, mscx)


def _sign(eid: str, text: str) -> str | None:
    words = html.unescape(text).strip()
    if text in _MARKERS or words in _MARKERS:
        label = _MARKERS.get(text) or _MARKERS[words]
        # Without its type MuseScore 4.7 draws every marker right-aligned,
        # so a segno sat over the bar after the one it belongs to.
        return (
            f"<Marker>{eid}<text>{text}</text><label>{label}</label>"
            f"<markerType>{label}</markerType></Marker>"
        )
    if words in _JUMPS:
        to, until, then = _JUMPS[words]
        rest = f"<continueAt>{then}</continueAt>" if then else ""
        return (
            f"<Jump>{eid}<text>{text}</text><jumpTo>{to}</jumpTo>"
            f"<playUntil>{until}</playUntil>{rest}</Jump>"
        )
    return None


def _signs(mscx: str) -> str:
    """Jump texts made jumps and markers, moved out to their bar.

    Inside a voice MuseScore 4.7 keeps them but never follows them.
    """
    def bar(match: re.Match) -> str:
        measure = match.group(0)
        found: list[str] = []

        def take(text_match: re.Match) -> str:
            sign = _sign(text_match.group(1) or "", text_match.group(2))
            if sign is None:
                return text_match.group(0)
            found.append(sign)
            return ""

        measure = _STAFF_TEXT.sub(take, measure)
        if found:
            measure = measure.replace("<voice>", "".join(found) + "\n<voice>", 1)
        return measure

    return _MEASURE.sub(bar, mscx)


def patch(mscx: str) -> tuple[str, list[str]]:
    """The score with its gradual tempo changes and jumps made to play.

    Also returns the words of every line that stayed a plain line - a tempo
    change written in a way not recognised - for the log.
    """
    left: list[str] = []
    return _signs(_lines(mscx, left)), left


def convert(
    musicxml: Path, target: Path, program: Path, run=subprocess.run
) -> list[str]:
    """Write `target` as a MuseScore score of `musicxml`, jumps playing.

    Goes through a partial file, so a failed conversion leaves nothing
    behind. Returns what could not be made to play, for the log.
    """
    raw = target.with_name(target.stem + ".raw.mscz")
    partial = target.with_name(target.name + ".part")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = run(
            [str(program), "-o", str(raw), str(musicxml)],
            capture_output=True,
            timeout=TIMEOUT,
            creationflags=flags,
        )
        if done.returncode != 0 or not raw.is_file():
            raise ConversionFailed(
                f"MuseScore ended with {done.returncode}: {done.stderr}".strip()
            )
        with zipfile.ZipFile(raw) as source, zipfile.ZipFile(
            partial, "w", zipfile.ZIP_DEFLATED
        ) as written:
            left: list[str] = []
            for item in source.infolist():
                data = source.read(item)
                if item.filename.endswith(".mscx"):
                    text, left = patch(data.decode("utf-8"))
                    data = text.encode("utf-8")
                written.writestr(item, data)
        os.replace(partial, target)
    except (OSError, subprocess.TimeoutExpired, zipfile.BadZipFile) as error:
        raise ConversionFailed(str(error)) from error
    finally:
        raw.unlink(missing_ok=True)
        partial.unlink(missing_ok=True)
    if left:
        log.info("left as plain lines: %s", ", ".join(left))
    return left
