# Twitch Channel Points Miner

Self-contained Twitch Channel Points Miner by Eranio. It collects channel points, keeps watch streaks alive, tracks drops and quests and shows everything in a web dashboard. Installation is done through a Pelican egg (see below). The rest of this page is in German.

## Funktionen

- Kanalpunkte sammeln, Boni einsammeln, optional Vorhersagen
- Watch-Streaks halten
- Drops und Quests mit eigener Reihenfolge der Kategorien
- Dashboard mit eigener Einstellungsseite, alle Einstellungen im Browser änderbar
- Gastmodus: ohne Anmeldung sehen Besucher nur das, was freigegeben ist (Drops und Kanäle lassen sich ausblenden)
- Statistik in einer SQLite-Datenbank mit Archiv und Export
- Datenbank-Pflege (Aufräumen, Archivieren, Prüfen) direkt aus dem Miner
- Pelican-Egg mit automatischer Installation und Updates

## Installation über das Pelican-Egg

1. Das Egg aus `egg-twitch-channel-points-miner/egg-twitch-channel-points-miner-python-auto--install.yaml` im Panel importieren.
2. Einen Server mit diesem Egg anlegen und die Variablen setzen:

| Variable | Bedeutung |
|---|---|
| `CONFIG_PASSWORD` | Pflicht, mindestens 8 Zeichen. Schützt Einstellungsseite und Dashboard. Ohne Passwort startet der Miner nicht. |
| `TWITCH_USER` | Dein Twitch-Name. Nur für die erste Anmeldung nötig, danach darf das Feld leer bleiben. |
| `TWITCH_ANDROID_LOGIN` | Optional. Rückgabe-Adresse der Android-Anmeldung, falls sie nicht in der Konsole eingegeben wird. |
| `SERVER_NAME` | Titel, der im Dashboard angezeigt wird. |

3. Den Server starten. Bei der Installation werden Dateien geladen und eine schlanke `run.py` angelegt. Bei jedem Start prüft der Miner auf Updates.

## Erste Anmeldung

Beim ersten Start zeigt die Konsole einen Aktivierungscode und eine Adresse. Den Code auf der Twitch-Seite eingeben und bestätigen. Die Anmeldung wird gespeichert, danach läuft der Miner ohne weitere Eingabe. Bei der Android-Anmeldung die Rückgabe-Adresse in der Konsole oder über `TWITCH_ANDROID_LOGIN` eintragen.

## Einstellungen

Das Dashboard hat eine eigene Einstellungsseite. Dort werden Streamer, Kategorien, Drops-Reihenfolge, Benachrichtigungen, Gastmodus und Datenbank-Pflege eingestellt. Änderungen werden gespeichert und beim nächsten Neustart bzw. Neuladen übernommen. Die Konfiguration liegt im Ordner `config`.

## Sicherheit

- Setze ein langes, eigenes `CONFIG_PASSWORD`. Es schützt Einstellungen und Dashboard.
- Betreibe das Dashboard öffentlich nur hinter HTTPS (zum Beispiel über einen Reverse Proxy), da Anmeldedaten sonst unverschlüsselt übertragen werden.
- Der Ordner `config` und die gespeicherte Twitch-Anmeldung dürfen nicht weitergegeben werden.

## Lizenz

GPL-3.0, siehe `LICENSE`.

---

Eigenständige Weiterentwicklung von Eranio. Ursprünglich basierend auf dem Twitch Channel Points Miner (GPL-3.0).
