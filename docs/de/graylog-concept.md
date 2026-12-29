# Graylog-Konzept für betuxy.toolbox.vector

*[English version](../en/graylog-concept.md)*

**Automatisiert:** Die Rolle [`betuxy.toolbox.graylog_setup`](roles/graylog_setup.md) legt alles in diesem Dokument
(Index-Sets, Streams, Alerts 1-31, Dashboards) über die API an. Dieses Dokument erklärt die Gründe;
bei Änderungen bitte beides synchron halten (`roles/graylog_setup/defaults/main.yml`).

Passend zu den Feldern, die die Rolle an jedes Event hängt. In Graylog erscheinen die zusätzlichen
GELF-Felder ohne führenden Unterstrich (`_customer` -> `customer`).

## 1. Felder, auf denen alles aufbaut

| Feld | Werte | Hinweis |
|---|---|---|
| `customer` | z. B. `acme`, `internal` | ein Server pro Kunde |
| `env` | `prod test dev int internal` | |
| `source`, `role` | `prod-web-01`, `web` | Hostname: Vector sendet ihn als GELF-`host`, Graylog speichert ihn als **`source`** (ein Feld `host` gibt es nicht) |
| `site` | `www.example.com` / Verzeichnis unter `/var/www` | nur wo erkennbar |
| `category` | `security web database mail system app` | Grundlage der Streams |
| `log_type` | `access error audit slowquery system app heartbeat` | |
| `severity` / `level` | `emerg`..`debug` / 0..7 | `level:<=3` = Fehler und schlimmer |
| `event` | `ssh_login_failed`, `f2b_ban`, `oom_kill`, `backup_success`, ... | Liste: [Rollendokumentation](roles/vector.md#suchfelder-für-graylog) |
| `service` | `apache`, `nginx`, `mariadb`, `sshd`, Containername, ... | |
| Zahlen | `status`, `duration_ms`, `query_time`, `rows_examined`, `uptime_seconds`, `apt_packages_count` | für Diagramme / avg / max |

## 2. Index-Sets (Aufbewahrung)

Die Aufbewahrung hängt am Index-Set, nicht am Stream. Vorschlag:

| Index-Set | Streams | Aufbewahrung | Grund |
|---|---|---|---|
| `security` | Security | 365 Tage | Nachweis, Analyse von Vorfällen |
| `web-access` | Web Access | 14 Tage | hohes Volumen, personenbezogen (IP gekürzt, aber Pfade/User-Agent) |
| `apps` | Apps | 30 Tage | eigene Feldtypen der Anwendungen (siehe 6.) |
| `default` | Web Errors, Datenbank, Mail, System | 90 Tage | |
| `heartbeat` | Heartbeat | 7 Tage | nur für „lebt der Host“ |

DSGVO: längere Aufbewahrung von Access-Logs nur mit Begründung im Verzeichnis der Verarbeitungstätigkeiten.

## 3. Streams

Für alle gilt: **„Remove matches from 'Default Stream'“** aktivieren, sonst wird alles doppelt gespeichert.

| Stream | Regeln (alle müssen zutreffen) | Index-Set |
|---|---|---|
| Security | `category` = `security` | security |
| Web Access | `log_type` = `access` | web-access |
| Web Errors | `category` = `web`; `log_type` != `access` (invertiert) | default |
| Datenbank | `category` = `database` | default |
| Mail | `category` = `mail` | default |
| System | `category` = `system`; `event` != `heartbeat` (invertiert) | default |
| Apps | `category` = `app` | apps |
| Heartbeat | `event` = `heartbeat` | heartbeat |
| Sentry | `stream` = `sentry` (Preset `sentry`) | apps |
| sGTM | `stream` = `sgtm` (eigenes Preset, `roles/vector/examples/host_vars/prod-sgtm-01.yml`) | web-access |
| (eigener) | `stream` = `<name>` (aus einem eigenen Preset, z. B. `shop`) | nach Bedarf |

Kunden nicht als eigene Streams anlegen, sondern über `customer:` filtern. Ausnahme: Ein Kunde soll
selbst in Graylog schauen -> eigener Stream `customer = <name>` plus Berechtigungen.

## 4. Alerts (Event Definitions, Typ „Filter & Aggregation“)

Benachrichtigung: `prod`/`int`/`internal` an die Bereitschaft (Teams/Mail/Pager),
`test`/`dev` höchstens als Sammelmail. Deshalb enthalten viele Suchen `env:prod`.

| # | Name | Suche | Bedingung | Gruppiert nach | Zeitraum | Prio |
|---|---|---|---|---|---|---|
| 1 | Host verstummt | `event:heartbeat AND source:<host>` | `count() < 1` | - | 5 min | high |
| 2 | Backup fehlt | `event:backup_success AND source:<host>` | `count() < 1` | - | 26 h | high |
| 3 | Backup fehlgeschlagen | `event:backup_failed` | `count() > 0` | source, unit_name | 5 min | high |
| 4 | OOM-Killer | `event:oom_kill` | `count() > 0` | source, process | 5 min | high |
| 5 | Platte voll | `event:disk_full` | `count() > 0` | source | 5 min | high |
| 6 | Dienst ausgefallen | `event:unit_failed AND env:prod` | `count() > 0` | source, unit_name | 5 min | high |
| 7 | Galera nicht primär | `event:galera_non_primary` | `count() > 0` | source | 1 min | high |
| 8 | Zertifikat nicht erneuert | `event:cert_renew_failed` | `count() > 0` | source, cert_name | 1 h | medium |
| 9 | 5xx-Häufung | `status_class:5xx AND env:prod` | `count() > 50` | site | 5 min | high |
| 10 | Website langsam | `log_type:access AND env:prod` | `avg(duration_ms) > 2000` | site | 10 min | medium |
| 11 | PHP Fatal | `event:php_fatal AND env:prod` | `count() > 5` | source | 10 min | medium |
| 12 | PHP-FPM am Limit | `event:fpm_max_children` | `count() > 0` | source | 15 min | medium |
| 13 | TYPO3-Fehler | `service:typo3 AND level:<=3 AND env:prod` | `count() > 20` | source, site | 10 min | medium |
| 14 | SSH-Brute-Force | `event:(ssh_login_failed OR ssh_invalid_user)` | `count() > 30` | source | 10 min | medium |
| 15 | Root-Login per SSH | `event:ssh_login_success AND user:root` | `count() > 0` | source, client_ip | 5 min | medium |
| 16 | sudo-Fehlversuche | `event:sudo_auth_failed` | `count() > 3` | source, user | 10 min | medium |
| 17 | DB-Zugriff verweigert | `event:db_access_denied` | `count() > 10` | source, user | 10 min | medium |
| 18 | Mails hängen | `event:mail_deferred` | `count() > 50` | source | 1 h | medium |
| 19 | Mails bouncen | `event:mail_bounced` | `count() > 20` | source | 1 h | low |
| 20 | SMTP-Login-Angriff | `event:mail_auth_failed` | `count() > 20` | source | 10 min | medium |
| 21 | Auto-Update kaputt | `event:unattended_upgrade_error` | `count() > 0` | source | 1 h | low |
| 22 | Kritisch, Sammel-Alert | `level:<=2 AND env:prod` | `count() > 0` | source, service | 5 min | high |
| 23 | Logs gehen verloren | `event:vector_file_unreadable` | `count() > 0` | source, unreadable_file | 15 min | high |
| 24 | Web-VM aus dem LB | `event:lb_backend_down AND env:prod` | `count() > 0` | source, server | 1 min | high |
| 25 | Keine Web-VM mehr | `event:lb_no_backend` | `count() > 0` | source, backend | 1 min | high |
| 26 | Monitoring kann nicht alarmieren | `event:icinga_notification_failed` | `count() > 0` | source | 15 min | high |
| 27 | Gluster: Split-Brain / Quorum | `event:(gluster_split_brain OR gluster_quorum_lost)` | `count() > 0` | source | 5 min | high |
| 28 | Gluster: Peer/Brick weg | `event:(gluster_peer_disconnected OR gluster_brick_disconnected) AND env:prod` | `count() > 0` | source | 5 min | medium |
| 29 | Redis kann nicht speichern | `event:redis_save_failed` | `count() > 0` | source | 15 min | medium |
| 30 | VPN-Brute-Force | `event:(vpn_auth_failed OR vpn_tls_failed)` | `count() > 20` | client_ip | 10 min | medium |
| 31 | Sentry selbst kaputt | `service:sentry AND level:<=3` | `count() > 20` | sentry_component | 10 min | low |

**Wichtig für 1 und 2:** Graylog kann nicht auf eine *fehlende Gruppe* alarmieren. Eine Definition
„gruppiert nach source, count() < 1“ löst bei einem verstummten Host nie aus, weil es für ihn gar
keine Gruppe gibt. Deshalb eine eigene Definition pro Host (ohne Gruppierung).
Bei vielen Hosts diese Definitionen über die Graylog-API aus dem Ansible-Inventory erzeugen
(jeder Host im Inventory = ein Alert) - so wird keiner vergessen.

## 5. Dashboards

Auf jedem Dashboard lässt sich in der Suchleiste oben nach `customer:` / `env:` filtern.

**MSP-Überblick**
- Tabelle: `customer`, `env`, Anzahl `level:<=3` der letzten 24 h
- Heartbeat-Tabelle (Suche `event:heartbeat`, letzte 10 min): `source`, `count()`, `latest(uptime_seconds)`
  -> Hosts mit wenigen Treffern oder kleiner Uptime fallen auf
- Balkendiagramm: `event` (ohne Heartbeat), Top 15, letzte 24 h
- Liniendiagramm: `severity` über die Zeit, gestapelt

**Web (pro Website)**
- Liniendiagramm: Requests über die Zeit nach `status_class`
- Tabelle: `site`, `count()`, `avg(duration_ms)`, `percentile(duration_ms, 95)`
- Tabelle: häufigste `path` mit `status_class:5xx`
- Tabelle: häufigste `path` mit `status:404` (Scanner/kaputte Links)
- Tabelle: häufigste `agent` (Bots erkennen)
- Liste: neueste Meldungen zu `category:web AND log_type:error`

**Security**
- Liniendiagramm: `event:(ssh_login_failed OR ssh_invalid_user OR mail_auth_failed)` über die Zeit
- Tabelle: häufigste `user` bei `ssh_login_failed` (welche Namen werden probiert)
- Balkendiagramm: `f2b_ban` nach `jail`
- Tabelle: `client_ip` (gekürzt), Top 20 der Bans
- Tabelle: `event:ssh_login_success` -> `source`, `user`, `client_ip`, Zeit
- Tabelle: `event:sudo_command` -> `source`, `user`, `target_user`, `sudo_command`

**Datenbank**
- Liniendiagramm: Anzahl `event:slow_query` und `max(query_time)`
- Tabelle: `db_schema`, `db_user`, `count()`, `avg(query_time)`, `max(rows_examined)`
- Liste: `event:(galera_state_change OR galera_non_primary)`

**System & Wartung**
- Tabelle: `event:(oom_kill OR unit_failed OR disk_full OR segfault)` -> `source`, `event`, Details
- Tabelle Patch-Stand: `event:(pkg_upgrade OR unattended_upgrade)` -> `source`, `latest(timestamp)`, `sum(apt_packages_count)`
- Tabelle Backups: `event:(backup_success OR backup_failed)` -> `source`, `unit_name`, `event`, letzter Zeitpunkt
- Liste: `event:cert_renew_failed`

**Mail**
- Liniendiagramm: `event` (mail_sent / mail_deferred / mail_bounced) über die Zeit
- Tabelle: häufigste `mail_to_domain` bei `mail_bounced`

**Apps & Container**
- Tabelle: `service`, `container_image`, `count()` für `level:<=3`
- Liste: neueste Fehler `category:app AND level:<=3`

## 6. Stolperfallen

- **Feldtypen:** Graylog legt den Typ eines Feldes mit dem ersten Wert pro Index fest.
  Kommt `status` einmal als Text an, scheitern spätere Zahlen. Die Rolle liefert
  `status`, `level`, `duration_ms`, `query_time` immer als Zahl.
- **JSON aus Anwendungen** (automatisch geparst) bringt beliebige Feldnamen und Typen mit.
  Zwei Apps mit `id` einmal als Zahl, einmal als Text -> Indexierungsfehler.
  Deshalb Apps in ein eigenes Index-Set legen; bei Problemen dort ein Field-Type-Profil setzen.
- **Zeitzone:** Graylog zeigt in der Zeitzone des Benutzers an; die Rolle sendet UTC.
- **Neue Felder** erscheinen in der Feldliste von Graylog erst nach der nächsten
  Index-Rotation mit dem richtigen Typ - „unknown“ am Anfang ist normal.
