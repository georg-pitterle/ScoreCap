# Tempowechsel, Fermaten und Sprungzeichen beim Lesen mit Claude

Stand 2026-12-30. Ergänzt den Export „Mit Claude, eine Zeile je Stimme“
([reader.py](../../../scorecap/reader.py),
[transcript.py](../../../scorecap/transcript.py)) und baut auf der Dynamik
auf ([Dynamik](2026-12-05-dynamik-claude-design.md)). Der Audiveris-Weg bleibt,
wie er ist.

## Wozu

Die Datei aus ScoreCap wird in MuseScore kontrolliert und ausgebessert und geht
dann an PartFocus, das daraus Übe-Tracks je Stimme macht. Heute fehlt ihr alles,
was den Ablauf eines Stücks bestimmt: Tempowechsel, Fermaten, Wiederholungen,
Klammern und Sprünge. Der Nutzer trägt das in MuseScore von Hand nach, und
solange er es nicht tut, laufen die Tracks stur im Anfangstempo von vorn bis
hinten durch.

Gewollt ist mehr Inhalt, nicht mehr Genauigkeit. Diese drei Dinge zuerst,
später Liedtext, Artikulation und Bögen.

Wie bei der Dynamik zählen beide Wirkungen: **sichtbar** in den Noten und
**hörbar** beim Abspielen in MuseScore und damit in PartFocus.

## Ziele

- Claude liest mit und schreibt in die Kurznotation:
  - **Tempo:** Metronomzahlen, auch mitten im Stück („Scorrendo ♩ = 56“);
    Rückkehr („a tempo“, „Tempo I“); allmähliche Wechsel (*rall.*, *rit.*,
    *accel.*, *allarg.*, *molto rall.*, *poco rit.* …) mit Anfang und Ende.
  - **Fermaten** auf Noten und Pausen.
  - **Sprungzeichen:** Wiederholungen, 1./2. (und weitere) Klammern, Segno,
    Coda, *To Coda*, *D.C.*, *D.S.*, *al Fine*, *al Coda*, *Fine*.
- Die Datei, die ScoreCap speichert, enthält sie so, dass MuseScore sie
  anzeigt **und** abspielt.
- Die Takte bleiben die des Drucks: Wiederholungen werden nicht
  ausgeschrieben, damit Taktnummern beim Kontrollieren am PDF stimmen.

## Nicht-Ziele

- Audiveris-Weg.
- Liedtext, Artikulation, Phrasierungsbögen, Atemzeichen, Studierbuchstaben —
  spätere Runden.
- Vortragsangaben ohne Tempowirkung (*espressivo*, *più espr.*, *placido*):
  bleiben draußen.
- Eine Wiederholung, die nur für einige Stimmen gilt (Dawn, Schluss: Tenor und
  Bass wiederholen, Sopran und Alt halten). MuseScore kennt nur Wiederholungen
  für alle Stimmen. *Meine Entscheidung:* Claude schreibt dort keine
  Wiederholung; die Takte stehen einmal da, wie gedruckt.

## Anti-Ziele

- **Die Noten dürfen nicht schlechter werden.** Dawn am Original-PDF liegt
  heute bei einem einzigen Rhythmusfehler (Bass, Takt 28) neben der freien
  Stelle ab Takt 48 (Messung 2026-12-05). Wird es spürbar mehr, ist die
  Funktion gescheitert, auch wenn Tempo und Sprünge stimmen.
- Die Dynamik darf nicht schlechter werden (Dawn je Stimme über 90 %).
- Kein spürbar teurerer Export: kein zweiter Durchgang, keine zusätzlichen
  Bilder.
- Ohne MuseScore darf ScoreCap nicht schlechter dastehen als heute.

## Gewählter Weg

Ein Versuch am 2026-12-30 mit MuseScore 4.7.8 hat geprüft, was von MusicXML in
MuseScore ankommt — gemessen an den abgespielten Noten und dem Tempoverlauf
eines MIDI-Exports:

| Zeichen | über MusicXML | im MuseScore-Format |
|---|---|---|
| Metronomzahl, *a tempo* mit Zahl | spielt | spielt |
| Fermate | spielt (doppelte Länge) | spielt |
| Wiederholung, Klammern | spielt | spielt |
| *rall.* u. ä. | nur Textlinie | spielt (`GradualTempoChange`) |
| Segno, Coda, *D.S.*, *D.C.*, *Fine* | nur Text | spielt (`Marker`, `Jump`) |

Bei den Sprüngen liegt es nicht an der Schreibweise: Drei Varianten blieben
Text, und selbst MuseScores eigener MusicXML-Export kommt ohne Sprünge zurück.

Drei Wege standen zur Wahl:

- A. Weiter nur MusicXML; *rall.* und Sprünge bleiben Text, der Nutzer macht sie
  in MuseScore wirksam. Verworfen: Genau diese Handarbeit soll wegfallen.
- B. Den ganzen Export im MuseScore-Format schreiben. Verworfen: Ein Neubau in
  einem unbeschriebenen Format, das jedes MuseScore-Update brechen kann.
- **C. Beides.** Gewählt vom Nutzer. ScoreCap schreibt MusicXML wie heute,
  wandelt es mit der MuseScore-Kommandozeile in eine `.mscz` und ersetzt dabei
  nur, was der Import verliert: die Textlinien allmählicher Tempowechsel durch
  `GradualTempoChange`, die Sprungtexte durch `Marker` und `Jump`. Alles
  andere bleibt, wie MuseScore es importiert.

## Die Notation

Die Notation trennt, was allen gehört, von dem, was an einer Note hängt.
*Meine Vorschläge; die genaue Schreibweise ist dem Bauenden überlassen, solange
die Regeln unten gelten.*

**Am Takt (`bar`-Zeile)** — gilt für alle Stimmen, steht einmal:

- Wiederholung Anfang und Ende, die Klammer, in der der Takt liegt
  (`1.`, `2.`, `1.2.`), Segno, Coda (Ziel), *To Coda* am Taktende,
  *Fine* am Taktende, *D.C.* / *D.S.* mit *al Fine* / *al Coda* am Taktende.
- Ein Wiederholungsende gehört zu dem Takt, an dessen Ende es steht.

**An der Note** — wie die Dynamik ein Vorsatz oder Anhang:

- Tempo steht nur in der ersten Stimme (oberste Zeile), mit Schlag genau: eine
  neue Metronomzahl samt ihrem Wort („Scorrendo“), die Rückkehr (*a tempo*,
  *Tempo I*), Anfang und Ende eines allmählichen Wechsels samt seiner Art.
  Ohne Ende reicht ein allmählicher Wechsel bis zum Ende des Takts nach
  seinem Anfang, höchstens bis zur nächsten Tempoangabe. *Geändert nach der
  Messung vom 2026-12-30:* Claude schloss in Dawn keinen einzigen; das
  *rall.* in Takt 14 wäre sonst bis Takt 24 langsamer geworden. Die Regel
  trifft alle fünf Stellen in Dawn.
  Pausiert die erste Stimme dort, steht die Angabe auf ihrer Pause, wie eine
  Dynamik (`p:r:q`).
- *a tempo* und *Tempo I* brauchen keine Zahl von Claude: ScoreCap kennt das
  Tempo vor dem Wechsel bzw. am Anfang.
- Eine Fermate hängt an der Note oder Pause, über der sie steht, in jeder
  Stimme, in der sie gedruckt ist.

Die Regeln kommen in `NOTATION`, samt Beispielzeilen.

## Die Prüfung

`transcript.parse` meldet zusätzlich, mit Takt (und Stimme, wo eine gemeint
ist), und schickt es wie bisher in die Korrekturrunden:

- ein Wiederholungsende, auf das eine 2. Klammer folgen müsste, die fehlt, und
  umgekehrt eine Klammer ohne Wiederholung;
- *D.S.* ohne Segno, *al Coda* ohne *To Coda* oder ohne Coda, *al Fine* ohne
  *Fine*;
- ein allmählicher Tempowechsel, der endet, ohne begonnen zu haben;
- Tempoangaben in einer anderen als der ersten Stimme.

Ein Wiederholungsende ohne Anfang ist kein Fehler: Es springt an den Anfang.

Was die Prüfung am Ende der Korrekturrunden noch bemängelt, kostet wie bei der
Dynamik nur diese Zeichen, nicht die Noten.

## Die Datei

**MusicXML** (wie heute, erweitert): `<metronome>` und `<sound tempo>` an jeder
Metronomzahl und an *a tempo* / *Tempo I*; allmähliche Wechsel als `<words>`
mit `<dashes>`; `<fermata>`; `<barline>` mit `<repeat>` und `<ending>`;
`<segno>`, `<coda>` und Sprungtexte als `<words>`, jeweils mit den
`<sound>`-Attributen, die MusicXML dafür vorsieht. So bekommen auch andere
Programme so viel wie möglich.

**MuseScore** (`.mscz`), wenn MuseScore 4 gefunden wird:

1. MuseScore wandelt die MusicXML-Datei um (`MuseScore4 -o x.mscz x.musicxml`).
2. ScoreCap ersetzt in der `.mscx` darin:
   - die Textlinie eines allmählichen Wechsels durch einen
     `GradualTempoChange` mit passendem `tempoChangeType`;
   - Segno, Coda, *To Coda*, *Fine* durch `Marker`, *D.C.* / *D.S.* durch
     `Jump` mit `jumpTo`, `playUntil`, `continueAt`.
   Marker und Jump stehen dabei direkt im `<Measure>`, nicht in `<voice>` —
   in `<voice>` ignoriert MuseScore 4.7 sie (Versuch vom 2026-12-30).
3. Was sich nicht ersetzen lässt, bleibt, wie es war: Text in den Noten. Das
   Log nennt es.

**Wo MuseScore gesucht wird:** am Standardort
`C:\Program Files\MuseScore 4\bin\MuseScore4.exe`, sonst über die Zuordnung der
Dateiendung `.mscz`. *Meine Entscheidung:* keine eigene Einstellung dafür in
dieser Runde.

**Speichern:** Mit MuseScore schlägt der Speichern-Dialog `.mscz` vor,
`.musicxml` bleibt wählbar. Ohne MuseScore gibt es wie heute `.musicxml`, und
die Statuszeile sagt einmal, dass *rall.* und Sprünge darin nur als Text
stehen. *Meine Entscheidung.*

Schlägt die Umwandlung fehl, speichert ScoreCap die MusicXML-Datei neben dem
gewählten Namen und sagt es; die Lesung ist nie verloren.

## Messung

Nach dem Bau ein Lauf von Sonnet:

- **Dawn** (Original-PDF, Referenz `dawn3`): Tempo und Fermaten. Dawn hat neue
  Metronomzahlen, *a tempo*, *Tempo I*, *rall.*, *molto rall.*, *allarg.*,
  *poco rit.* und eine Fermate. `dawn3` enthält die Fermaten, aber kaum
  Tempo: Tempo wird am PDF von Hand geprüft.
- **Here comes the sun** und **Uptown Funk** (PDF und MuseScore-Datei des
  Nutzers auf dem Desktop): Wiederholungen und Klammern.
- **Segno, Coda, *D.S.*:** In den MuseScore-Dateien des Nutzers kommt keins
  vor. Der Nutzer nennt ein Stück, das sie hat.

**Schwellen:**

- Sprungzeichen und Wiederholungen: **alle richtig.** Ein falscher Sprung
  verdirbt den ganzen Track.
- Tempoangaben und Fermaten: mindestens 90 % je Stück, gerechnet wie bei der
  Dynamik — Treffer ÷ (gedruckte + zusätzlich geschriebene), ein Schlag
  Toleranz.
- Noten und Dynamik: wie in den Anti-Zielen.

Liegt es darunter, wird die Funktion nicht ausgeliefert. Die Auswertung ist ein
Wegwerf-Skript, kein Test.

## Tests

Verhalten aus Sicht des Nutzers, ohne Claude und ohne MuseScore, wo es geht:

- Eine Wiederholung mit zwei Klammern kommt in der MusicXML-Datei als
  Wiederholung mit zwei Klammern an.
- Ein *D.S. al Coda* ohne Segno geht zur Korrektur zurück.
- Ein *a tempo* nach einem *rall.* spielt wieder das Tempo von vorher.
- Eine Fermate steht in jeder Stimme, in der sie gelesen wurde.
- Das Ersetzen in der `.mscx` macht aus einer *rall.*-Textlinie einen
  allmählichen Tempowechsel und aus einem *D.S. al Coda* einen Sprung — an
  einer kleinen, im Test mitgelieferten `.mscx`.
- Ohne MuseScore speichert der Export MusicXML.

Der Weg durch die echte MuseScore-Kommandozeile ist langsam; er läuft nicht in
den normalen Tests, sondern einmal von Hand vor dem Ausliefern.

## Dem Bauenden überlassen

- Die genaue Schreibweise der neuen Zeichen in der Notation.
- Welcher `tempoChangeType` zu welchem Wort gehört, und ob *molto* / *poco*
  einen eigenen Faktor bekommen oder MuseScores Vorgabe gilt.
- Wie die Ersetzung die Textlinien und Texte in der `.mscx` wiederfindet.
- Die Anleitung: [bedienung.md](../../bedienung.md) sagt, was jetzt mitkommt,
  dass MuseScore 4 dafür installiert sein muss und was ohne es fehlt;
  [aufbau.md](../../aufbau.md) beschreibt den zweiten Schritt.
