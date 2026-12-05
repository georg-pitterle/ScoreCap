# Dynamik beim Lesen mit Claude

Stand 2026-12-05. Ergänzt den Export „Mit Claude, eine Zeile je Stimme“
([reader.py](../../../scorecap/reader.py)). Der Audiveris-Weg bleibt, wie er
ist.

## Wozu

Aus der MusicXML-Datei entstehen Übe-MP3s: in MuseScore öffnen, eine Stimme
laut, exportieren. Heute klingen sie von vorn bis hinten gleich laut, weil der
Claude-Weg keine Dynamik kennt. Wer übt, soll aber hören, wo es leise wird und
wo ein Crescendo hinführt, und beim Öffnen in MuseScore die Zeichen auch in den
Noten sehen.

Gewollt sind beide Wirkungen: **sichtbar** in den Noten und **hörbar** in der
MP3.

## Ziele

- Claude liest feste Dynamikzeichen und Gabeln mit und schreibt sie in die
  Kurznotation.
- Die MusicXML-Datei enthält sie so, dass MuseScore sie anzeigt **und**
  abspielt: Zeichen als Lautstärkesprung, Gabeln als allmähliches An- und
  Abschwellen.
- Jede Stimme bekommt ihre Dynamik, auch das Klavier.
- Eine Stimme, die ScoreCap in „1“ und „2“ teilt, behält die Dynamik in beiden
  Zeilen.

## Nicht-Ziele

- Audiveris-Weg: Dort bleibt Dynamik draußen ([nur Klingendes](
  2026-09-23-musicxml-nur-klingendes-design.md)). Die Erkennung hat sie dort zu
  oft falsch.
- Tempoangaben in Worten (rall., a tempo, allarg.), Artikulation, Akzente,
  Fermaten, Liedtext.
- Eine Dynamik, die nur über einer einzelnen Note eines Akkords steht.

## Anti-Ziele

- **Die Noten dürfen nicht schlechter werden.** Die Dynamik ist eine Zugabe.
  Liest Claude die Noten an Dawn oder Earth Song spürbar schlechter als in der
  Messung vom 2026-12-05 (Sonnet: Dawn 97,9 / 100 / 100 / 96,3 %, Earth Song
  98,7 / 100 / 98,1 / 100 %), ist die Funktion gescheitert, auch wenn die
  Dynamik stimmt.
- Kein spürbar teurerer Export: kein zweiter Durchgang, keine zusätzlichen
  Bilder.

## Gewählter Weg

Drei Wege standen zur Wahl:

- **A. Zeichen direkt an der Note in der Notenzeile.** Gewählt. Die Dynamik
  hängt an etwas, das Claude ohnehin richtig schreibt. Es muss nichts zählen,
  und die Prüfung fängt offene Gabeln ab.
- B. Eine eigene Dynamikzeile je Takt mit Schlagpositionen (`p@1 <@2 !@3`).
  Verworfen: Claude müsste Schläge abzählen, und eine falsche Position fällt
  keiner Prüfung auf.
- C. Ein zweiter Durchgang nur für Dynamik. Verworfen: Jeder Export kostet
  spürbar mehr, gegen die gerade erst halbierten Kosten.

## Die Notation

Drei Ergänzungen an einem Notentoken, alle wahlweise:

```
bar
S: p:D5:q <C5:q A4:q!
B: >G3:h D3:q

bar
S: mf:G4:h.
B: G2:h! f:x:C3:q
```

- **Dynamikzeichen** als Vorsilbe mit Doppelpunkt: `pp: p: mp: mf: f: ff:`,
  dazu `sfz:` und `fp:`. Es gilt ab dieser Note. Erlaubt auch vor einer Pause
  (`p:r:q`), denn manche Partitur setzt das Zeichen schon in die Pause davor.
- **Gabel auf** mit `<` (Crescendo) oder `>` (Diminuendo) direkt vor der Note,
  an der sie beginnt.
- **Gabel zu** mit `!` hinter der Note, an der sie endet. Eine Gabel kann über
  Takte und Systeme laufen.
- **Gabel in einer gehaltenen Note:** Beginnt oder endet eine Gabel in einer
  gehaltenen Note, gilt sie für die ganze Note. Claude teilt keine Note, um
  eine Gabel zu platzieren. *Entscheidung des Nutzers, 2026-12-05, an Dawn
  Takt 22 und 25: Das Anschwellen beginnt mit dem ersten Schlag und läuft
  über die ganze Note.* Eine Form, mit der eine Gabel auf derselben Note
  endet und die nächste beginnt (`!>`), wurde erprobt und wieder verworfen:
  Sie rettete keine Gabel und ließ Claude in Takt 5 ein Diminuendo
  erfinden.
- Reihenfolge an einem Token: Dynamik, Gabel auf, `x:`, Tonhöhe, Wert, `~`,
  `!`. Beispiel: `f:<x:C4:q~!` ist zwar unwahrscheinlich, aber gültig.
- „cresc.“ und „dim.“ in Worten schreibt Claude ebenfalls als Gabel. In der
  Datei werden sie zur Gabel, nicht zum Wort. Das ist meine Entscheidung: Es
  klingt gleich, und das Ende ist eindeutig.
- Gilt ein Zeichen im Chorsatz für alle, etwa ein p zwischen den Systemen,
  schreibt Claude es in jede Stimme, die es betrifft. Das Klavier bekommt
  seine eigene Dynamik.

Die Regeln kommen in `NOTATION` in [transcript.py](../../../scorecap/transcript.py),
den Text, den der Prompt zitiert, samt einer Zeile im Beispiel.

## Die Prüfung

`transcript.parse` meldet zusätzlich, jeweils mit Takt und Stimme:

- ein unbekanntes Dynamikzeichen,
- eine Gabel, die geschlossen wird, ohne offen zu sein,
- eine Gabel, die geöffnet wird, während schon eine offen ist,
- eine Gabel, die am Ende des Stücks noch offen ist.

Diese Meldungen gehen wie Takte, die nicht aufgehen, in die Korrekturrunden.
Eine falsche Dynamik, die syntaktisch stimmt, findet die Prüfung nicht. Dafür
gibt es die Messung unten.

## Die Datei

- Ein Dynamikzeichen wird ein `<direction>` mit `<dynamics>` vor der Note,
  darunter ein `<sound dynamics="…">`. Das Zeichen macht es sichtbar, der Sound
  macht es auch in Programmen hörbar, die das Zeichen nicht deuten.
- Eine Gabel wird ein `<wedge type="crescendo|diminuendo">` vor ihrer ersten
  Note und ein `<wedge type="stop">` am Ende ihrer letzten Note.
- In Stimmen mit mehreren Zeilen (Klavier) tragen die Richtungsangaben Stimme
  und System, damit sie bei der richtigen Hand landen.

## Aufteilen

`voices.split` gibt die Ereignisse einer geteilten Stimme mit
`dataclasses.replace` an jede Zeile weiter. Hängen Dynamik und Gabel am
`Event`, kommen sie ohne Weiteres in „Bass 1“ und „Bass 2“ an. Zu prüfen
bleibt: Eine Zeile, die an der betreffenden Stelle pausiert, darf die Gabel
nicht verlieren und nicht offen lassen.

## Anleitung

[bedienung.md](../../../docs/bedienung.md) sagt heute pauschal: „Dynamik …
bleibt draußen“. Künftig gilt das nur für Audiveris. Beim Lesen mit Claude
kommen Dynamik und Gabeln mit, und die MP3 folgt ihnen.

## Messung

Nach dem Bau ein Lauf von Sonnet an Dawn und Earth Song, ausgewertet wie am
2026-12-05:

- **Noten:** müssen im Rahmen der Messung vom 2026-12-05 bleiben (siehe
  Anti-Ziele).
- **Dynamik, nur Dawn:** Je Stimme werden die Dynamikzeichen (Einsatzzeit,
  Zeichen) und die Gabeln (Beginn, Ende, Richtung) mit `Dawn.mxl` verglichen.
  Dawn hat je Stimme 9 bis 12 Zeichen und 15 bis 20 Gabeln. Earth Song hat
  fast keine und zählt hier nicht.

**Schwelle für die Dynamik:** mindestens 90 % je Stimme, gerechnet als
Treffer ÷ (Zeichen und Gabeln der Partitur + was Claude zusätzlich schreibt).
Zu viele Gabeln sind also ebenso ein Fehler wie fehlende. Gemessen wird in
Zeit, nicht in Noten: Eine Note daneben ist bei Achteln egal, bei langen
Noten nicht.

- Ein Zeichen trifft, wenn es höchstens einen Schlag daneben steht.
- Eine Gabel trifft, wenn Anfang und Ende höchstens einen Schlag daneben
  liegen, entweder wie gestochen oder nach der Regel oben über die ganze
  gehaltene (gebundene) Note gezogen.

*Präzisiert am 2026-12-05.* `Dawn.mxl` ist dabei an den Stellen korrigiert,
die am PDF geprüft wurden: *p* in Takt 17 und *mp* in Takt 19 in allen
Stimmen, *pp* in Takt 36 im Sopran fehlten; die Gabel über der
Ganztaktpause in Takt 35 (Alt, Tenor, Bass) klingt nicht und zählt nicht.

Liegt die Dynamik darunter, wird die Funktion nicht ausgeliefert.

Die Auswertung ist ein Wegwerf-Skript wie bei der Messreihe, kein Test.

## Tests

Verhalten aus Sicht des Nutzers, ohne Claude:

- Ein Forte in der Notation steht in der Datei als Forte und klingt lauter.
- Eine Gabel, die nicht geschlossen wird, geht zur Korrektur zurück.
- Eine geteilte Stimme behält ihre Dynamik in beiden Zeilen.
- Eine Gabel über einen Taktstrich kommt geschlossen in der Datei an.

## Dem Bauenden überlassen

- Die Zahlen für `sound dynamics`: An den üblichen Werten orientieren (pp 36,
  p 54, mp 71, mf 89, f 106, ff 124; sfz und fp nach MuseScore-Export).
- Wie `Event` Dynamik und Gabel trägt, solange es unveränderlich bleibt.
- Wo genau ein Gabel-Ende in der Datei steht, damit MuseScore die Gabel bis
  zum Ende der letzten Note zieht. Das an einer echten Datei in MuseScore
  prüfen.
