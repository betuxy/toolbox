# Ansible-Rolle: betuxy.toolbox.vector

*[English version](../../../roles/vector/README.md)*

Installiert [Vector](https://vector.dev/) aus dem offiziellen APT-Repository als systemd-Dienst und sendet ausgewählte Logs (Presets) über GELF per TCP/TLS an Graylog.

Die gesamte Konfiguration wird aus **Jinja2-Templates** gerendert: auswählbare Log-Presets, DSGVO-Maskierung (IPs, Secrets, Query-Parameter) und VRL-Parsing. Das Gegenstück für Inputs, Streams, Index-Sets und Alerts in Graylog ist die Rolle [**`betuxy.toolbox.graylog_setup`**](graylog_setup.md).

## Voraussetzungen

- **Debian 13 (trixie) oder neuer** mit systemd, Architektur amd64, arm64 oder armhf. Auf anderen Systemen bricht `00-checks` ab.
- **Ausgehender HTTPS-Zugriff** vom Host auf `apt.vector.dev` (Pakete) und `install.datadoghq.com` (Signaturschlüssel).
- **Ein GELF-TCP-Input in Graylog**, erreichbar unter `vector_graylog_host`:`vector_graylog_port` (angelegt von `betuxy.toolbox.graylog_setup`, Port veröffentlicht von `betuxy.toolbox.graylog_cluster`).
- **`vector_customer`** und **`vector_graylog_host`** müssen im Inventory gesetzt sein (Pflicht).
- **Mit TLS/mTLS:** CA, Client-Zertifikat und Schlüssel liegen als Dateien auf dem Controller (Schlüssel mit ansible-vault verschlüsselt).
- **Lesezugriff:** Logdateien müssen für die Gruppe des Presets lesbar sein (siehe [Stolperfallen](#stolperfallen)).
- `gather_facts` ist nicht nötig; die Rolle sammelt die benötigten Facts selbst.

## Rollenvariablen

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `vector_version` | String | `"0.61.0"` | nein | Vector-Version (Upstream) |
| `vector_package_version` | String | `"{{ vector_version }}-1"` | nein | Exakte Version des zu installierenden Debian-Pakets (auch Downgrades) |
| `vector_package_hold` | Boolean | `true` | nein | Paket auf `hold` setzen, damit `apt upgrade` Vector nicht aktualisiert |
| `vector_apt_repo_uri` | String | `https://apt.vector.dev/` | nein | URI des APT-Repositorys (z. B. ein eigener Mirror) |
| `vector_apt_key_url` | String | `https://install.datadoghq.com/vector/keys/vector-packages.asc` | nein | Signaturschlüssel des Repositorys („Vector Package Signing (COSE)“, Fingerprint `FBC83025C7F26E39DBCCDCD9ED518768DAA61968`) |
| `vector_presets_default` | list(Dict) | `[{name: journald}]` | nein | Basisebene der Presets für jeden Host |
| `vector_presets` | list(Dict) | `[]` | nein | Preset-Ebene für group_vars |
| `vector_presets_additional` | list(Dict) | `[]` | nein | Preset-Ebene für host_vars, wird zuletzt eingemischt. Alle drei Ebenen haben die folgenden Unterfelder und werden nach `name` zusammengeführt (siehe [Presets](#presets)) |
| &emsp;`name` | String | - | ja | Name eines eingebauten Presets oder ein neuer Name (`a-z0-9_`) für ein eigenes Preset |
| &emsp;`enabled` | Boolean | `true` | nein | `false` deaktiviert ein in einer früheren Ebene aktiviertes Preset |
| &emsp;`description` | String | eingebaut | nein | Kopfzeile der gerenderten Konfigurationsdatei |
| &emsp;`groups` | list(String) | eingebaut / `[]` | nein | Unix-Gruppen, die Vector zum Lesen braucht (-> `SupplementaryGroups=`) |
| &emsp;`containers` | list(String) | eingebaut / `[]` | nein | Container mit eigenem Preset; `podman`/`docker` überspringen sie (`name-*` = Präfix) |
| &emsp;`journald_skip` | list(String) | eingebaut / `[]` | nein | `SYSLOG_IDENTIFIER`, die das Preset `journald` dann überspringt |
| &emsp;`sources` | Dict | eingebaut | eigene: ja | Vector-Sources (Name -> Source-Konfiguration); bei eingebauten Presets rekursiv über die Standardwerte gelegt |
| &emsp;`vrl` | String | eingebaut | eigene: ja | VRL-Programm eines eigenen Presets (bei eingebauten Presets nicht erlaubt) |
| &emsp;`drop_on_abort` | Boolean | eingebaut / `false` | nein | `abort` im VRL verwirft das Event |
| &emsp;`transform` | Dict | `{}` | nein | Zusätzliche Optionen für den Remap-Transform (z. B. `timezone`) |
| `vector_customer` | String | `""` | **ja** | Kunde, Feld `customer` an jedem Event (`a-z0-9-_`) |
| `vector_env` | String | Teil des Hostnamens vor dem ersten `-` | nein | Umgebung, Feld `env`; muss in `vector_env_allowed` enthalten sein |
| `vector_role` | String | Teil des Hostnamens nach dem ersten `-` | nein | Serverrolle, Feld `role` (`prod-web-01` -> `web`) |
| `vector_env_allowed` | list(String) | `[prod, test, dev, int, internal]` | nein | Erlaubte Werte für `vector_env` |
| `vector_extra_fields_default` / `vector_extra_fields` / `vector_extra_fields_additional` | list(Dict) | `[]` | nein | Feste Zusatzfelder an jedem Event, in Ebenen und nach `name` zusammengeführt |
| &emsp;`name` | String | - | ja | Feldname (`a-z0-9_`, kein reserviertes Feld wie `host`, `env`, `customer`) |
| &emsp;`value` | String / Number / Boolean | - | ja | Feldwert |
| `vector_healthcheck_paths` | list(String) | `[/healthcheck]` | nein | Access-Log-Zeilen (apache, nginx, haproxy) mit diesen Pfaden verwerfen |
| `vector_drop_conditions` | list(String) | `[]` | nein | Eigene VRL-Bedingungen; `true` -> das Event wird verworfen (läuft in `enrich`) |
| `vector_journald_drop_ansible` | Boolean | `true` | nein | `ansible-<modul> Invoked with ...` aus dem Journal verwerfen |
| `vector_journald_audit_identifiers` | list(String) | `[sshd, sudo, su, systemd-logind]` | nein | Diese Programme erhalten `log_type: audit` (Security-Stream) |
| `vector_mask_query_params` | list(String) | password, token, session, email ... | nein | Werte dieser Query-Parameter in allen Textfeldern -> `***` (Regex-Fragmente, ohne `'`) |
| `vector_mask_secrets` | Boolean | `true` | nein | Passwörter, Tokens, Schlüssel maskieren (siehe [Secrets maskieren](#secrets-maskieren)) |
| `vector_mask_patterns` | list(Dict) | `[]` | nein | Zusätzliche eigene Maskierungsmuster |
| &emsp;`regex` | String | - | ja | Regulärer Ausdruck (ohne `'`) |
| &emsp;`replace` | String | `***` | nein | Ersetzung, `$1` ... erlaubt |
| `vector_anonymize_ip` | Boolean | `true` | nein | Client-IPs kürzen (DSGVO) |
| `vector_anonymize_ipv4_prefix` | Integer | `24` | nein | IPv4 auf dieses Netz kürzen |
| `vector_anonymize_ipv6_prefix` | Integer | `48` | nein | IPv6 auf dieses Netz kürzen |
| `vector_tag_rules_default` / `vector_tag_rules` / `vector_tag_rules_additional` | list(Dict) | `[]` | nein | Eigene Event-Regeln, in Ebenen und nach `name` zusammengeführt, werden vor den eingebauten Regeln geprüft (siehe [Suchfelder](#suchfelder-für-graylog)) |
| &emsp;`name` | String | - | ja | Eindeutiger Regelname (`a-z0-9_`) |
| &emsp;`services` | list(String) | - | ja | Werte von `.service`, für die die Regel gilt (`"*"` = alle) |
| &emsp;`regex` | String | - | ja | Regex auf die Meldung (ohne `'`); benannte Gruppen `(?P<field>...)` werden zu Feldern |
| &emsp;`event` | String | - | ja | Wert für `.event` (`a-z0-9_`) |
| &emsp;`category` | String | - | ja | `security`, `web`, `database`, `mail`, `system` oder `app` |
| &emsp;`level` | Integer | `6` | nein | Mindest-Severity 0 (emerg) .. 7 (debug); kann die Severity nur erhöhen |
| `vector_heartbeat_interval_secs` | Integer | `60` | nein | Intervall des Heartbeat-Events (Graylog-Alert „Host verstummt“) |
| `vector_log_level` | String | `info` | nein | Log-Level von Vector selbst (`VECTOR_LOG`) |
| `vector_graylog_host` | String | `""` | **ja** | Hostname oder IP des GELF-TCP-Inputs: ein einzelner Graylog-Node oder der Load-Balancer-/Round-Robin-DNS-Name eines Clusters (siehe [Graylog-Cluster](#graylog-cluster)) |
| `vector_graylog_port` | Integer | `12201` | nein | Port des GELF-TCP-Inputs (GELF-Standard, veröffentlicht von `betuxy.toolbox.graylog_cluster`) |
| `vector_graylog_tls` | Boolean | `false` | nein | TLS zu Graylog |
| `vector_graylog_ca_src` | String | `""` | mit TLS | CA-Datei auf dem Controller |
| `vector_graylog_client_cert_src` | String | `""` | nein | Client-Zertifikat für mTLS (nur zusammen mit Schlüssel und TLS) |
| `vector_graylog_client_key_src` | String | `""` | nein | Client-Schlüssel für mTLS (ansible-vault) |
| `vector_buffer_max_size_mb` | Integer | `512` | nein | Disk-Buffer, solange Graylog nicht erreichbar ist (> 256) |
| `vector_buffer_when_full` | String | `block` | nein | `block` (nichts verwerfen) oder `drop_newest` |
| `vector_systemd_hardening` | Boolean | `true` | nein | Härtung im systemd-Drop-in (`ProtectSystem=strict`, keine Capabilities, ...) |
| `vector_render_root` | String | `""` | nein | Nur für Tests: Dateien unterhalb dieses Verzeichnisses statt unter `/` rendern |

## Zusammenspiel der Teile

```
Ansible controller                                Host
-------------------                               ---------------------------------------------
apt.vector.dev (vector=<version>-1)       -apt->  /usr/bin/vector, vector.service, user "vector"
templates/conf.d/00-base.yaml.j2          -tmpl-> /etc/vector/conf.d/00-base.yaml   (heartbeat, tag, enrich)
templates/conf.d/10-sink-graylog.yaml.j2  -tmpl-> /etc/vector/conf.d/10-sink-graylog.yaml (TLS via if)
vars: _vector_builtin_presets[<p>]  ┐
inventory: vector_presets*          ┴─> templates/conf.d/preset.yaml.j2 -tmpl-> /etc/vector/conf.d/<p>.yaml
templates/vrl/<p>.vrl.j2 (built-in) | vrl: (custom)  -tmpl-> /etc/vector/vrl/<p>.vrl
templates/vector.env.j2                   -tmpl-> /etc/default/vector  (VECTOR_LOG)
templates/vector-override.conf.j2         -tmpl-> /etc/systemd/system/vector.service.d/10--vector.conf
```

Ein Preset ist ein Eintrag wie dieser (`vars/main.yml`):

```yaml
apache_access:
  description: Apache access logs
  groups: [adm]                      # -> SupplementaryGroups= in the drop-in
  sources:                           # Vector sources 1:1
    apache_access_in:
      type: file
      include: [/var/log/apache2/*access*.log]
  drop_on_abort: true                # -> remap option
```

Daraus erzeugt `preset.yaml.j2` die Sources und genau einen Remap-Transform `preset_<name>`
(Inputs = alle Sources, `file: /etc/vector/vrl/<name>.vrl`) und gibt alles mit `to_nice_yaml`
aus - Einrückungsfehler sind damit ausgeschlossen. In die VRL-Templates werden Werte wie Hostname,
Kunde, Healthcheck-Pfade oder Skip-Listen als VRL-Literale eingesetzt (`| to_json`).

Das Drop-in ändert an der Unit des Pakets nur Folgendes:
- `ExecStart` / `ExecStartPre` / `ExecReload` -> `--config-dir /etc/vector/conf.d`
- `SupplementaryGroups=` -> Lesezugriff für die aktiven Presets
- Härtung (`ProtectSystem=strict`, keine Capabilities, ...), abschaltbar mit
  `vector_systemd_hardening: false`

Innerhalb von Vector:

```
<preset>_in (source) -> preset_<preset> (remap) -> tag (remap) -> enrich (remap) -> graylog (gelf)
```

## Presets

Presets werden in drei Ebenen gleicher Form konfiguriert - einer Liste von Objekten mit `name`:

| Variable                    | typischer Ort    | Zweck                                    |
|-----------------------------|------------------|------------------------------------------|
| `vector_presets_default`    | Rollen-Default   | Basis für jeden Host (`journald`)        |
| `vector_presets`            | group_vars       | Presets der Gruppe                       |
| `vector_presets_additional` | host_vars        | Ergänzungen, Änderungen, Abschaltungen für den Host |

Die Ebenen werden in dieser Reihenfolge nach `name` zusammengeführt (`plugins/filter/vector.py`): Ein
späterer Eintrag wird **rekursiv** in einen früheren gleichen Namens gemischt (Dicts werden vereinigt,
Listen und Skalare ersetzt), neue Namen werden angehängt. So kann ein Host ein Preset ergänzen, eines
aus seiner Gruppe ändern oder mit `enabled: false` abschalten - ohne die Liste der Gruppe zu wiederholen.

Ein Eintrag mit dem Namen eines [eingebauten Presets](#eingebaute-presets) aktiviert es; jeder weitere
Schlüssel überschreibt die eingebaute Definition. Alles, was Vector für die Source unterstützt,
funktioniert (`include`, `exclude`, `multiline`, `include_matches`, `exclude_containers`, `read_from`, ...):

```yaml
# group_vars
vector_presets:
  - name: apache_access              # second webroot
    sources:
      apache_access_in:
        include: [/var/log/apache2/*access*.log, /srv/shop/logs/access.log]
  - name: docker
    sources:
      docker_in:
        exclude_containers: [buildkit]
  - name: icinga2
    transform:                       # additional remap options
      timezone: Europe/Berlin

# host_vars
vector_presets_additional:
  - name: journald                   # do not read the kernel at all
    sources:
      journald_in:
        exclude_matches: { SYSLOG_IDENTIFIER: [kernel] }
  - name: docker                     # no Docker on this host
    enabled: false
```

Deaktivierte Presets löscht die Rolle aus `conf.d`/`vrl`, und ihre Gruppen verschwinden aus dem
Drop-in. Fehlerhafte Einträge (fehlender `name`, unbekannte Schlüssel wie ein vertipptes `sorces`,
ein eigenes Preset ohne `sources`/`vrl`) scheitern in `00-checks` mit klarer Meldung, falsche
Source-Optionen spätestens in `vector validate` vor dem Reload (das laufende Vector behält dann
die alte Konfiguration).

## Filter und Felder

Alle Schalter und Standardwerte: [Rollenvariablen](#rollenvariablen). Beispiel für eigene Verwerfungsregeln:

```yaml
vector_drop_conditions:
  - '.preset == "apache_access" && .status == 404 && starts_with(string(.path) ?? "", "/wp-")'
  - '.service == "CRON" && .level == 6'
```

Bedingungen müssen **fehlerfrei** sein (VRL): Bei Feldern unbekannten Typs in Funktionen
`string(.field) ?? ""` statt `.field` verwenden. Vergleiche mit `==` funktionieren immer.

## Eingebaute Presets

| Preset         | Quelle                              | Gruppe          | log_type       |
|----------------|-------------------------------------|-----------------|----------------|
| `journald`     | Journal (ohne Container)            | systemd-journal | system / audit |
| `podman`       | Journal, nur Podman-Container       | systemd-journal | app            |
| `apache_access`| `/var/log/apache2/*access*.log`     | adm             | access         |
| `apache_error` | `/var/log/apache2/*error*.log`      | adm             | error          |
| `php_fpm`      | `/var/log/php*-fpm.log`             | adm             | error          |
| `php_fpm_slow` | `/var/log/php-fpm/8.*/*.log`        | adm             | slow           |
| `typo3`        | `/var/www/*/var/log/typo3_*.log`    | www-data        | error          |
| `mariadb`      | `/var/log/mysql/*.log` (ohne Slow-Log) | adm          | error          |
| `mariadb_slow` | `/var/log/mysql/mariadb-slow.log`   | adm             | slowquery      |
| `galera`       | `/var/lib/mysql/innobackup.*.log`   | adm             | error          |
| `haproxy`      | `/var/log/haproxy.log` (httplog: status, path, backend, duration_ms) | adm | access / error |
| `nginx_access` | `/var/log/nginx/*access*.log`       | adm             | access         |
| `nginx_error`  | `/var/log/nginx/*error*.log`        | adm             | error          |
| `docker`       | Docker-API (alle Container)         | docker (!)      | app            |
| `fail2ban`     | `/var/log/fail2ban.log`             | adm             | audit          |
| `apt`          | apt `history.log`, `unattended-upgrades.log` | adm    | system         |
| `redis`        | `/var/log/redis/*.log`              | adm             | error          |
| `glusterfs`    | `/var/log/glusterfs/` (glusterd, Bricks, Mounts, `cmd_history.log`) | adm (Rechte!) | system / audit |
| `icinga2`      | `/var/log/icinga2/icinga2.log`      | adm             | system         |
| `sentry`       | Docker-API, Container `sentry-self-hosted-*` | docker | app / access   |
| `firewall`     | `/var/log/firewall`                 | adm             | firewall       |
| `mail`         | `/var/log/mail.log` (Systeme mit rsyslog) | adm       | mail           |

### Was verworfen wird (Filter)

| Preset | verworfen |
|---|---|
| `apache_access`, `nginx_access`, `haproxy` | Healthchecks (`vector_healthcheck_paths`, Pfad ohne Query-String) |
| `journald` | Container-Zeilen (-> podman), INFO-Ausgaben von Vector selbst (WARN/ERROR bleiben), Ansible-Modulaufrufe (`Invoked with ...`), Programme, die bereits ein aktives Datei-Preset liest (`journald_skip`, z. B. haproxy), stderr-Kopien von HAProxy |
| `podman`, `docker` | Container mit eigenem Preset (`containers:`, auch `prefix-*`), Vector selbst |
| `apt` | INFO/DEBUG-Routine von unattended-upgrades |
| `mariadb_slow` | Fragmente ohne `Query_time` |
| `redis` | debug/verbose |
| `glusterfs` | trace/debug, nur lesende CLI-Befehle (`volume status/info`, `peer status` ... - ruft das Monitoring jede Minute auf), zugehörige glusterd-Infos |
| `icinga2` | debug/notice |
| `sentry` | debug/trace, INFO von kafka/zookeeper/clickhouse/snuba/postgres/..., SDK-Ingest über nginx (`/api/<id>/envelope\|store/...`) mit 2xx/3xx, `sentry.access.api` INFO mit Antwort < 400 |

Das Preset `journald` erkennt zusätzlich (keine eigene Datei nötig):
postfix (`mail_*`), certbot (`cert_renew_failed`, `cert_renewed`), Backups als systemd-Units
`backup*.service`/`restic*`/`borg*` (`backup_success`, `backup_failed`), fail2ban mit
`logtarget = SYSTEMD-JOURNAL`, Node-/App-Dienste mit JSON-Ausgabe.

JSON-Zeilen (Node/pino/winston, Monolog ...) werden in **jedem** Preset automatisch geparst
(`tags.vrl`, Abschnitt 0). Node-Apps also einfach über systemd (-> `journald`) oder als
Container (-> `podman`/`docker`) betreiben und JSON loggen lassen.

### Empfohlene Access-Log-Formate (Antwortzeit + Website pro Zeile)

Apache (`site`, `duration_ms`):
```
LogFormat "%a %l %u %t \"%r\" %>s %O \"%{Referer}i\" \"%{User-Agent}i\" %v %D" vector
CustomLog ${APACHE_LOG_DIR}/access.log vector
```
`%a` statt `%h`: Hinter haproxy/CDN enthält `%h` die IP des Load Balancers, `%a` ist die von
`mod_remoteip` ermittelte Client-IP (`RemoteIPHeader X-Forwarded-For`,
`RemoteIPInternalProxy <LB-Netz>`). Im Lab-Cluster geprüft: Das `combined` von Debian (`%h`)
liefert hinter haproxy nur die IP des Load Balancers.
nginx:
```
log_format vector '$remote_addr - $remote_user [$time_local] "$request" '
                  '$status $body_bytes_sent "$http_referer" "$http_user_agent" '
                  '$host $request_time';
access_log /var/log/nginx/access.log vector;
```
Das alte `combined` und `other_vhosts_access.log` von Debian werden weiterhin verstanden.

Ein **JSON-LogFormat** (z. B. `json_custom`) wird automatisch erkannt (die Zeile beginnt mit `{`).
Diese Schlüssel werden auf die Standardfelder abgebildet, alle anderen ignoriert:

| JSON-Schlüssel | Apache | -> Feld |
|---|---|---|
| `remote_ip` | `%a` | `client_ip` (gekürzt) |
| `connection_ip` | `%{c}a` | `proxy_ip` (LB/CDN) |
| `host` | `%v` | `site`, `vhost` |
| `method`, `uri`, `protocol` | `%m %U %H` | `method`, `path`, `protocol`, `message` (`GET /path HTTP/1.1`) |
| `query` | `%q` | `query`, **Werte sensibler Parameter maskiert** (`token=***`, `pw=***`, `session=***`, `email=***` ...) |
| `status`, `bytes_sent` | `%>s %B` | `status`, `size` |
| `referer`, `user_agent` | | `referrer`, `agent` |
| `request_time_us` | `%D` | `duration_ms` |
| `time` | `%t` | Zeitstempel des Events |
| `request_handler` | `%R` | `request_handler` (php-fpm / statisch) |
| `xf_host`, `xf_proto`, `xf_port` | `X-Forwarded-*` | `forwarded_host`, `forwarded_proto`, `forwarded_port` |
| `health_check` | `%{HEALTH_CHECKER}e` | gesetzt -> die Zeile wird **verworfen** |

`proxy_ip_list` und `request_duration` (Duplikat von `request_time_us`) werden nicht übernommen.
Healthcheck über eine Umgebungsvariable: `SetEnvIf Request_URI "^/healthcheck$" HEALTH_CHECKER=1`
(`vector_healthcheck_paths` gilt zusätzlich weiter).
Hinweis: Apache schreibt nicht druckbare Zeichen als `\xhh` - das ist kein gültiges JSON. Solche
(seltenen) Zeilen kommen ungeparst an.

## Eigene Presets (für eigene Streams)

Jeder Preset-Name, der nicht eingebaut ist, definiert ein eigenes Preset. Es braucht `sources` und
`vrl` (Beispiel: `examples/host_vars/prod-web-01.yml`):

```yaml
vector_presets_additional:
  - name: shop_worker
    description: Shop worker
    groups: [www-data]                # Unix groups for reading the logs
    containers: []                    # containers podman/docker then skip ("project-*" = prefix)
    journald_skip: []                 # SYSLOG_IDENTIFIERs journald then skips
    sources:
      shop_worker_in: { type: file, include: [/var/www/shop/var/log/worker*.log] }
    drop_on_abort: true               # "abort" in the VRL drops the event
    vrl: |
      .service  = "shop-worker"
      .log_type = "app"
      .stream   = "shop"              # Graylog stream rule: stream == shop
```

Inventory-Variablen lassen sich in `vrl:` wie gewohnt verwenden, z. B.
`if includes({{ vector_healthcheck_paths | to_json }}, path) { abort }`
(siehe `examples/host_vars/prod-sgtm-01.yml`). `{{`, `{%` und `{#` sind daher reserviert
(in VRL praktisch nie nötig; sonst mit `{% raw %} ... {% endraw %}` umschließen).

Es gibt bewusst keine Möglichkeit, ein Preset auf ein lokales Template oder eine lokale Datei zeigen
zu lassen, und das VRL eines eingebauten Presets kann nicht aus dem Inventory ersetzt werden: Projekte
konfigurieren diese eine Rolle über Variablen. Braucht ein eingebautes Preset anderes Parsing, gehört
die Änderung in das Repository der Rolle (auf einem Branch), damit jeder Host davon profitiert.

Felder an jedem Event: `customer`, `env`, `role`, `host` (in Graylog: `source`), `preset`, `service`, `log_type`,
optional `site` (Website, aus `/var/www/<site>/` oder dem Apache-VHost) und `stream`.

`customer`, `env` und `role` stammen aus `vector_customer`, `vector_env` und `vector_role` ([Rollenvariablen](#rollenvariablen)).

## Secrets maskieren

`enrich` verarbeitet **jedes Textfeld jedes Events** (Meldung, Pfad, Query, Referrer, auch
verschachtelte Felder), unabhängig vom Preset. Auch Formate, die kein Preset kennt, sind abgedeckt.
Was hier ersetzt wird, erreicht Graylog nie.

| Muster | Beispiel | wird zu |
|---|---|---|
| Query-Parameter (`vector_mask_query_params`) | `/login?token=abc&x=1` | `/login?token=***&x=1` |
| name=wert, JSON, PHP-Array | `DB_PASSWORD=x`, `"password":"x"`, `'secret' => 'x'`, `client_secret: x` | `...=***` |
| Zugangsdaten in URLs | `mysql://shop:secret@db` | `mysql://shop:***@db` |
| HTTP-Header | `Authorization: Bearer abc...` | `Authorization: Bearer ***` |
| Kommandozeilen (sudo, Journal) | `mysql -u root -pSecret` | `mysql -u root -p***` |
| Private Schlüssel | `-----BEGIN PRIVATE KEY----- ...` | `[PRIVATE KEY REMOVED]` |
| Token-Formate | JWT, AWS-Key-ID, GitHub/GitLab, Slack, Stripe | `[JWT REMOVED]` / `[TOKEN REMOVED]` |

Bewusst **nicht** maskiert: sudo `PWD=/root` (Verzeichnis), sshd `Failed password for ...`,
MariaDB `(using password: YES)`.

Abschalten: `vector_mask_secrets: false`. Eigene Muster: `vector_mask_patterns`
(`[{ regex: '(?i)(customer_no=)\d+', replace: '$1***' }]`).

## mTLS (Graylog akzeptiert nur eigene Hosts)

Ohne Client-Zertifikat nimmt ein GELF-Input Events von **jedem** an, der den Port erreicht.
Ein Angreifer könnte beispielsweise gefälschte Heartbeats für einen ausgefallenen Host senden. Mit mTLS authentifiziert sich Vector bei Graylog mit einem eigenen Client-Zertifikat.

### Automatische Zertifikatserstellung
Zertifikate und Schlüssel erstellt die Rolle [`betuxy.toolbox.graylog_setup`](graylog_setup.md#integrierte-pki-tls--mtls) vollautomatisch auf dem Controller in `files/cert/` und verschlüsselt sie mit Ansible Vault (`graylog_vault_encrypt_keys: true`):
* **Erstellen:** läuft automatisch mit `betuxy.toolbox.graylog_setup` (oder gezielt mit `ansible-playbook site.yml -t certs`)
* **Erneuerung erzwingen:** `ansible-playbook site.yml -t certs_renew` (oder `-e pki_force=true`)

### Konfiguration in Ansible

```yaml
# In group_vars/all/vector.yml:
vector_graylog_tls: true
vector_graylog_ca_src: "{{ playbook_dir }}/files/cert/graylog-ca.pem"

# Client certificates for mTLS (keys are stored ansible-vault encrypted in files/cert/):
vector_graylog_client_cert_src: "{{ playbook_dir }}/files/cert/vector-client.crt"
vector_graylog_client_key_src: "{{ playbook_dir }}/files/cert/vector-client.key"
```

Ansible entschlüsselt den mit Vault verschlüsselten privaten Schlüssel beim Kopieren auf den Zielhost und legt ihn unter `/etc/vector/tls/client.key` ab (Modus `0640`, Eigentümer `root:vector`).

Das serverseitige Gegenstück in Graylog verwaltet [`betuxy.toolbox.graylog_setup`](graylog_setup.md#integrierte-pki-tls--mtls) (GELF-TLS-Input mit `tls_client_auth: "required"`).

## Graylog-Cluster

Der `socket`-Sink von Vector verbindet sich mit **einer** Adresse. Die Rolle funktioniert mit einer
einzelnen Graylog-Instanz genauso wie mit einem Cluster ([`betuxy.toolbox.graylog_cluster`](graylog_cluster.md)),
nur `vector_graylog_host` unterscheidet sich:

| Graylog | `vector_graylog_host` |
|---|---|
| Einzelinstanz | der Graylog-Host |
| Cluster, Load Balancer (empfohlen) | der TCP-Load-Balancer (HAProxy, keepalived-VIP, ...) vor Port 12201 aller Nodes. **TCP-Modus** (Layer 4) verwenden, nicht HTTP: GELF TCP ist ein Bytestrom mit Nullbyte als Trenner. Bei TLS reicht der Load Balancer TLS durch (keine Terminierung), damit Graylog das Client-Zertifikat sieht. |
| Cluster, Round-Robin-DNS | ein DNS-Name mit einem A/AAAA-Record pro Node. Vector löst ihn bei jedem Neuaufbau der Verbindung erneut auf, ein ausgefallener Node wird also nach dem Verbindungsabbruch übersprungen. Keine Health-Checks: bis dahin liegen Events im Disk-Buffer. |

Von `betuxy.toolbox.graylog_setup` angelegte Inputs sind **global**, jeder Node lauscht also auf dem Port.
Bei TLS muss das Server-Zertifikat den Namen enthalten, mit dem sich Vector verbindet (Load-Balancer-
oder DNS-Name): `pki_server_sans` in `betuxy.toolbox.graylog_setup` setzen.

## Graylog

Zu diesen Feldern passende Streams, Index-Sets, Alerts und Dashboards: [Graylog-Konzept](../graylog-concept.md)

## Heartbeat

Jeder Host sendet jede Minute ein Event `event:heartbeat` (mit `uptime_seconds`), immer aktiv.
Graylog-Alert „Host verstummt“: eine Definition pro Host `event:heartbeat AND source:<host>`,
`count() < 1` in 5 min. Nicht „nach Host gruppiert“ - ein verstummter Host hat keine Gruppe, der Alert
würde also nie auslösen ([Graylog-Konzept](../graylog-concept.md#4-alerts-event-definitions-typ-filter--aggregation), Alert 1).

## Suchfelder für Graylog

| Feld | Werte | Beispielsuche |
|---|---|---|
| `severity` | `emerg alert crit error warning notice info debug` (aus Journal-PRIORITY, PHP-/TYPO3-/MariaDB-/Apache-Level, JSON `level`, HTTP-Status) | `severity:(error OR crit) AND env:prod` |
| `level` | dasselbe als Zahl 0-7 (von GELF verlangt) | `level:<4` |
| `category` | `security web database mail system app` | `category:security` |
| `event` | siehe Tabelle unten | `event:ssh_login_failed` |
| `status_class` | `2xx 3xx 4xx 5xx` (Access-Logs) | `status_class:5xx AND role:web` |
| aus Regeln | `user`, `client_ip` (gekürzt), `jail`, `target_user`, `sudo_command`, `unit_name`, `process`, `galera_to` ... | `event:f2b_ban AND jail:sshd` |

| `event` | Quelle |
|---|---|
| `ssh_login_success` `ssh_login_failed` `ssh_invalid_user` `ssh_max_auth` | sshd |
| `sudo_command` `sudo_auth_failed` `su_session` `login_session` | sudo, su, systemd-logind |
| `f2b_ban` `f2b_unban` `f2b_found` | fail2ban (Journal: `fail2ban-server`) |
| `db_access_denied` `galera_state_change` `galera_non_primary` `db_aborted_connection` `slow_query` | MariaDB |
| `php_fatal` `fpm_max_children` | Apache-Error, PHP-FPM |
| `oom_kill` `segfault` `unit_failed` `disk_full` | Kernel, systemd, alle |
| `mail_sent` `mail_deferred` `mail_bounced` `mail_rejected` `mail_auth_failed` | postfix (Empfänger nur als `mail_to_domain`) |
| `cert_renew_failed` `cert_renewed` | certbot |
| `backup_success` `backup_failed` | systemd-Units `backup*`, `restic*`, `borg*` |
| `pkg_upgrade` `pkg_install` `pkg_remove` `unattended_upgrade` `unattended_upgrade_error` | apt |
| `lb_backend_down` `lb_backend_up` `lb_no_backend` | haproxy (Web-VM fällt aus / kommt zurück) |
| `vpn_connect` `vpn_disconnect` `vpn_auth_failed` `vpn_tls_failed` | OpenVPN über das Journal (user = CN des Zertifikats) |
| `redis_save_failed` `redis_replication_lost` | redis |
| `gluster_command` `gluster_command_failed` `gluster_peer_disconnected` `gluster_brick_disconnected` `gluster_split_brain` `gluster_quorum_lost` | glusterfs |
| `icinga_notification_failed` `icinga_plugin_error` `icinga_config_error` `icinga_reload` | icinga2 (`icinga_notification_failed` = Alarme gehen nicht raus!) |
| `vector_file_unreadable` | Vector kann eine Logdatei nicht lesen -> diese Logs fehlen in Graylog |
| `heartbeat` | Vector selbst, jede Minute |

Graylog speichert Zusatzfelder als `keyword` -> exakte Werte, keine Wortsuche. Deshalb ein Wert
pro Feld statt einer Liste `tags`. Eigene Presets dürfen `event`/`category` selbst setzen.
Projektspezifische Event-Regeln gehören in `vector_tag_rules*` (in Ebenen wie die Presets); sie
werden vor den eingebauten Regeln geprüft:

```yaml
vector_tag_rules:
  - name: shop_payment_failed
    services: [shop-worker]
    regex: 'payment failed for order (?P<order_id>\d+)'
    event: shop_payment_failed
    category: app
    level: 3
```

Überall nützliche Regeln gehören in `rules` in `templates/vrl/tags.vrl.j2` im Repository der
Rolle (auf einem Branch).

## Validierung, Reload, Neustart

- `00-checks`: Preset-Namen, Preset-Struktur (`sources`, `vrl`), Überschreibungen, Zusatzfelder,
  Healthcheck-Pfade, Buffer, Kunde, Umgebung, CA.
- Danach `vector validate --no-environment` auf dem Host - bei **jedem** Lauf, nicht nur nach Änderungen.
  Das findet auch eine defekte Konfiguration aus einem früheren, abgebrochenen Lauf.
- Zusätzlich validiert die Unit vor jedem Start (`ExecStartPre`) und Reload (`ExecReload`).
- Konfiguration/VRL geändert (auch Healthcheck-Pfade, Kunde, Filter ...) -> `systemctl reload vector`.
- Paket, Drop-in oder `/etc/default/vector` geändert -> Neustart.
- Das Paket steht auf `hold`: `apt upgrade` rührt Vector nicht an, Updates nur über `vector_version`.

## Stolperfallen

- **Dateirechte:** Gruppen helfen nur, wenn die Datei für die Gruppe lesbar ist.
  Manche Logs werden als `0600 root` angelegt (z. B. PHP-FPM je nach Setup). Dann in logrotate
  `create 0640 root adm` setzen.
- **PHP-FPM** (`/var/log/php8.4-fpm.log`) wird als `root 0600` angelegt: einmalig
  `chgrp adm` + `chmod 0640` und `create 0640 root adm` in `/etc/logrotate.d/php8.4-fpm`.
  Vector meldet nicht lesbare Dateien als `event:vector_file_unreadable` - darauf alarmieren.
- **GlusterFS** legt alle Logs als `root:root 0600` an. Eine Default-ACL hilft NICHT
  (die ACL-Maske folgt dem Anlagemodus 0600 -> effektiv `---`). Nach dem Anlegen von
  Volumes/Mounts einmalig ausführen: `setfacl -R -m g:adm:rX,m::rX /var/log/glusterfs`. logrotate
  (`copytruncate`) behält die Datei und damit die ACL. Neue Logs (neuer Brick/Mount,
  glustershd) brauchen es erneut - wann, zeigt `event:vector_file_unreadable`.
- **MariaDB auf Debian** loggt oft nur ins Journal - dann genügt das Preset `journald`
  (die Galera-/DB-Regeln gelten auch dort, `mariadbd` wird zu `service:mariadb`).
- **MariaDB-Logverzeichnis:** Das Debian-Paket legt `/var/log/mysql` nicht an. Zeigt my.cnf mit
  `log_error`/`slow_query_log_file` dorthin, schreibt MariaDB **nichts, ohne Fehlermeldung**.
  Verzeichnis anlegen: `install -d -o mysql -g adm -m 2750 /var/log/mysql`.
- **HAProxy auf Debian** loggt ins Journal (der Socket wird vor dem chroot geöffnet), und rsyslog
  schreibt daraus `/var/log/haproxy.log`. Mit aktivem Preset `haproxy` überspringt das Preset
  `journald` deshalb `haproxy` (`journald_skip`). Ohne rsyslog: das Preset `haproxy` weglassen,
  dann kommt alles (ungeparst) über `journald`.
- **PHP-FPM `max_children`** wird pro Prozesslaufzeit nur EINMAL gemeldet
  (`event:fpm_max_children`) - ein einziger Treffer genügt für einen Alarm.
- **Graylog:** Das GELF-Feld `host` heißt in Graylog `source`. Also nach `source:prod-web-01`
  suchen, nicht `host:...` (ein Feld `host` gibt es nicht).
- **Podman-Container** müssen mit dem Log-Treiber `journald` laufen (Standard auf systemd-Hosts).

## Tests

Molecule mit Podman (systemd im Container). Das Szenario läuft auf Debian 13:

```bash
source ../../ansible-venv/bin/activate   # from roles/vector
molecule test   # converge, idempotence, verify
ansible-lint && yamllint .
```

`molecule/default/converge.yml` läuft mit `gather_facts: false` und einem Inline-Preset;
`verify.yml` prüft den laufenden Dienst, `vector validate`, genau die erwarteten Konfigurationsdateien und das Drop-in.
Die Container laufen `privileged`, weil die systemd-Härtung (Namespaces) in rootless Podman sonst nicht startet.

## Nützliche Befehle

```bash
systemctl cat vector                       # package unit + drop-in combined
systemctl status vector
journalctl -u vector -f                    # Vector's own output
sudo vector validate --no-environment --config-dir /etc/vector/conf.d
systemd-analyze security vector            # hardening assessment
```

## Beispielkonfiguration

`group_vars/prod_web.yml` - die Webserver eines Kunden mit mTLS zu Graylog:

```yaml
vector_customer: acme

# journald comes from vector_presets_default
vector_presets:
  - name: apache_access
    sources:
      apache_access_in:
        include:
          - /var/log/apache2/*access*.log
          - /srv/shop/logs/access.log
  - name: apache_error
  - name: php_fpm
  - name: typo3

vector_graylog_host: "graylog.example.org"   # single node, or load balancer of a cluster
vector_graylog_port: 12201
vector_graylog_tls: true
vector_graylog_ca_src: "{{ playbook_dir }}/files/cert/graylog-ca.pem"
vector_graylog_client_cert_src: "{{ playbook_dir }}/files/cert/{{ inventory_hostname }}.crt"
vector_graylog_client_key_src: "{{ playbook_dir }}/files/cert/{{ inventory_hostname }}.key"   # ansible-vault

vector_healthcheck_paths:
  - /healthcheck
  - /server-status

vector_extra_fields:
  - name: datacenter
    value: dc1

vector_drop_conditions:
  - '.preset == "apache_access" && .status == 404 && starts_with(string(.path) ?? "", "/wp-")'
```

`host_vars/prod-web-01.yml` - dieser Host hat kein TYPO3, dafür einen Shop-Worker:

```yaml
vector_presets_additional:
  - name: typo3
    enabled: false
  - name: shop_worker
    description: Shop worker (JSON lines)
    groups: [www-data]
    sources:
      shop_worker_in:
        type: file
        include: [/var/www/shop/var/log/worker*.log]
    vrl: |
      parsed, err = parse_json(.message)
      if err == null && is_object(parsed) {
        . = merge(., object!(parsed))
      }
      .service  = "shop-worker"
      .log_type = "app"
      .stream   = "shop"

vector_tag_rules_additional:
  - name: shop_payment_failed
    services: [shop-worker]
    regex: 'payment failed for order (?P<order_id>\d+)'
    event: shop_payment_failed
    category: app
    level: 3
```

Playbook:

```yaml
- name: Logging
  hosts: prod_web
  become: true
  roles:
    - betuxy.toolbox.vector
```

Weitere Beispiele (Podman-Host mit Preset pro Container, sGTM, Datenbankgruppe): [`examples/`](../../../roles/vector/examples/).

## Weiterführende Links

- [Vector-Dokumentation](https://vector.dev/docs/)
- [Sources](https://vector.dev/docs/reference/configuration/sources/) - alle Optionen für `sources` in `vector_presets*` (z. B. [file](https://vector.dev/docs/reference/configuration/sources/file/), [journald](https://vector.dev/docs/reference/configuration/sources/journald/), [docker_logs](https://vector.dev/docs/reference/configuration/sources/docker_logs/))
- [Remap-Transform](https://vector.dev/docs/reference/configuration/transforms/remap/) - Optionen für `transform`
- [VRL-Referenz](https://vector.dev/docs/reference/vrl/) und [VRL-Funktionen](https://vector.dev/docs/reference/vrl/functions/) - für `vrl`, `vector_tag_rules*` (Regex) und `vector_drop_conditions`
- [Socket-Sink](https://vector.dev/docs/reference/configuration/sinks/socket/) und [GELF-Codec](https://vector.dev/docs/reference/configuration/sinks/socket/#encoding.codec)
- [Buffering](https://vector.dev/docs/architecture/buffering-model/)
- [Graylog GELF](https://go2docs.graylog.org/current/getting_in_log_data/gelf.html)
- `man systemd.exec` - Härtungsoptionen im Drop-in

## Abhängigkeiten

Keine Rollenabhängigkeiten. Die Graylog-Seite (Inputs, Streams, Zertifikate) richtet [`betuxy.toolbox.graylog_setup`](graylog_setup.md) ein.

## Lizenz

MIT-0

## Autor

betuxy
