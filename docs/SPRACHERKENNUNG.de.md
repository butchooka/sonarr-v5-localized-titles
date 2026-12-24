# Wirkung deutscher Titel auf Erkennung und Suche

Stand: Sonarr 5.0.0.3190. Der Patch ändert hier nichts. Die Effekte entstehen durch die Metadaten-Sprache selbst und gelten auch für das originale Sonarr v5.

## Hintergrund

Sonarr liest die Sprache aus dem Release-Namen. Damit ein Wort aus dem Folgentitel nicht als Sprache zählt, zieht es Sprachen ab, die im **gespeicherten Folgentitel** vorkommen. Ist dieser deutsch, passt er nicht mehr zu Releases mit englischem Folgentitel.

Beispiel: `Supernatural.S06E15.The.French.Mistake.1080p`

- Titel „The French Mistake“: „French“ gehört zum Titel, wird abgezogen.
- Titel „Über uns nur der Himmel“: „French“ bleibt stehen, das Release gilt als französisch.

Betroffene Stellen: `AggregateLanguages` (Suche, RSS) und `AugmentLanguageFromFileName`, `…FromFolder`, `…FromDownloadClientItem` (Import).

## Messung

30 bekannte Serien, 6239 Folgen, davon 5387 mit deutschem Titel. Geprüft mit den wichtigsten Mustern aus `LanguageParser`:

| Fall | Folgen |
|---|---|
| Englischer Titel enthält ein Sprachwort, z. B. „The One with the East German Laundry Detergent“ | 20 (0,4 %) |
| Deutscher Titel enthält ein Sprachwort, z. B. „Reigai vs. Original …“ | 2 |

## Folgen

- **Ohne Sprachbedingungen** in Custom Formats oder Profilen: keine Auswirkung auf die Auswahl von Releases. Nur die angezeigte Sprache kann falsch sein.
- **Mit Sprachbedingungen:** In seltenen Fällen wird ein englisches Release falsch bewertet. Am ehesten stört, dass ein englischer Titel mit „German“ das Release als deutsch erscheinen lässt.
- Releases mit `GERMAN` oder `GERMAN.DL` werden weiterhin richtig erkannt. Ausnahme: Enthält der deutsche Titel „Original“, kann beim Import die Originalsprache eines DL-Releases fehlen.
- Beim Import hat die Sprache aus der Datei selbst (MediaInfo) Vorrang, wenn die Tonspuren eine Sprachangabe haben.

## Specials

Specials sucht Sonarr über den Folgentitel und ordnet Releases auch darüber zu (`SpecialEpisodeSearchCriteria`, `FindEpisodeByTitle`). Mit deutschem Titel werden englisch benannte Specials schlechter gefunden, deutsch benannte besser. Specials ohne deutschen Titel behalten durch den Fallback den englischen. Normale Folgen sucht Sonarr über Staffel und Folge, dort ändert sich nichts.

## Empfehlung

Nichts ändern. Eine Korrektur müsste zusätzlich den englischen Titel speichern, also die Datenbank ändern, und würde den Rückweg zum Original erschweren.
