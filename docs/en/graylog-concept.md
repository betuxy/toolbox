# Graylog setup for betuxy.toolbox.vector

*[Deutsche Version](../de/graylog-concept.md)*

**Automated:** the role [`betuxy.toolbox.graylog_setup`](../../roles/graylog_setup/README.md) creates everything in this
document (index sets, streams, alerts 1-31, dashboards) via the API. This document explains the
why; please keep both in sync when making changes (`roles/graylog_setup/defaults/main.yml`).

Matches the fields the role attaches to every event. In Graylog the GELF additional fields
appear without the leading underscore (`_customer` -> `customer`).

## 1. Fields everything relies on

| Field | Values | Note |
|---|---|---|
| `customer` | e.g. `acme`, `internal` | one server per customer |
| `env` | `prod test dev int internal` | |
| `source`, `role` | `prod-web-01`, `web` | Hostname: Vector sends it as GELF `host`, Graylog stores it as **`source`** (there is no field `host`) |
| `site` | `www.example.com` / directory under `/var/www` | only where detectable |
| `category` | `security web database mail system app` | basis for streams |
| `log_type` | `access error audit slowquery system app heartbeat` | |
| `severity` / `level` | `emerg`..`debug` / 0..7 | `level:<=3` = error and worse |
| `event` | `ssh_login_failed`, `f2b_ban`, `oom_kill`, `backup_success`, ... | list: [role README](../../roles/vector/README.md#search-fields-for-graylog) |
| `service` | `apache`, `nginx`, `mariadb`, `sshd`, container name, ... | |
| Numbers | `status`, `duration_ms`, `query_time`, `rows_examined`, `uptime_seconds`, `apt_packages_count` | for charts / avg / max |

## 2. Index sets (retention)

Retention is tied to the index set, not the stream. Suggestion:

| Index set | Streams | Retention | Reason |
|---|---|---|---|
| `security` | Security | 365 days | evidence, incident analysis |
| `web-access` | Web Access | 14 days | high volume, personal data (IP truncated, but paths/UA) |
| `apps` | Apps | 30 days | applications' own field types (see 6.) |
| `default` | Web Errors, Database, Mail, System | 90 days | |
| `heartbeat` | Heartbeat | 7 days | only for "is the host alive" |

GDPR: longer retention for access logs only with a justification in the record of processing activities.

## 3. Streams

For all of them: enable **"Remove matches from 'Default Stream'"**, otherwise everything is stored twice.

| Stream | Rules (all must match) | Index set |
|---|---|---|
| Security | `category` = `security` | security |
| Web Access | `log_type` = `access` | web-access |
| Web Errors | `category` = `web`; `log_type` != `access` (inverted) | default |
| Database | `category` = `database` | default |
| Mail | `category` = `mail` | default |
| System | `category` = `system`; `event` != `heartbeat` (inverted) | default |
| Apps | `category` = `app` | apps |
| Heartbeat | `event` = `heartbeat` | heartbeat |
| Sentry | `stream` = `sentry` (preset `sentry`) | apps |
| sGTM | `stream` = `sgtm` (custom preset, `roles/vector/examples/host_vars/prod-sgtm-01.yml`) | web-access |
| (custom) | `stream` = `<name>` (from a custom preset, e.g. `shop`) | as needed |

Do not create customers as separate streams; filter via `customer:` instead. Exception:
a customer should look into Graylog themselves -> dedicated stream `customer = <name>` + permissions.

## 4. Alerts (event definitions, type "Filter & Aggregation")

Notification: `prod`/`int`/`internal` to on-call (Teams/mail/pager),
`test`/`dev` at most as a digest mail. That is why almost all of them contain `env:prod`.

| # | Name | Search | Condition | Group by | Time range | Prio |
|---|---|---|---|---|---|---|
| 1 | Host went silent | `event:heartbeat AND source:<host>` | `count() < 1` | - | 5 min | high |
| 2 | Backup missing | `event:backup_success AND source:<host>` | `count() < 1` | - | 26 h | high |
| 3 | Backup failed | `event:backup_failed` | `count() > 0` | source, unit_name | 5 min | high |
| 4 | OOM killer | `event:oom_kill` | `count() > 0` | source, process | 5 min | high |
| 5 | Disk full | `event:disk_full` | `count() > 0` | source | 5 min | high |
| 6 | Service failed | `event:unit_failed AND env:prod` | `count() > 0` | source, unit_name | 5 min | high |
| 7 | Galera not primary | `event:galera_non_primary` | `count() > 0` | source | 1 min | high |
| 8 | Certificate not renewed | `event:cert_renew_failed` | `count() > 0` | source, cert_name | 1 h | medium |
| 9 | 5xx spike | `status_class:5xx AND env:prod` | `count() > 50` | site | 5 min | high |
| 10 | Website slow | `log_type:access AND env:prod` | `avg(duration_ms) > 2000` | site | 10 min | medium |
| 11 | PHP fatal | `event:php_fatal AND env:prod` | `count() > 5` | source | 10 min | medium |
| 12 | PHP-FPM at limit | `event:fpm_max_children` | `count() > 0` | source | 15 min | medium |
| 13 | TYPO3 errors | `service:typo3 AND level:<=3 AND env:prod` | `count() > 20` | source, site | 10 min | medium |
| 14 | SSH brute force | `event:(ssh_login_failed OR ssh_invalid_user)` | `count() > 30` | source | 10 min | medium |
| 15 | Root login via SSH | `event:ssh_login_success AND user:root` | `count() > 0` | source, client_ip | 5 min | medium |
| 16 | sudo failed attempts | `event:sudo_auth_failed` | `count() > 3` | source, user | 10 min | medium |
| 17 | DB access denied | `event:db_access_denied` | `count() > 10` | source, user | 10 min | medium |
| 18 | Mails stuck | `event:mail_deferred` | `count() > 50` | source | 1 h | medium |
| 19 | Mails bouncing | `event:mail_bounced` | `count() > 20` | source | 1 h | low |
| 20 | SMTP login attack | `event:mail_auth_failed` | `count() > 20` | source | 10 min | medium |
| 21 | Auto-update broken | `event:unattended_upgrade_error` | `count() > 0` | source | 1 h | low |
| 22 | Critical, catch-all alert | `level:<=2 AND env:prod` | `count() > 0` | source, service | 5 min | high |
| 23 | Logs are being lost | `event:vector_file_unreadable` | `count() > 0` | source, unreadable_file | 15 min | high |
| 24 | Web VM out of the LB | `event:lb_backend_down AND env:prod` | `count() > 0` | source, server | 1 min | high |
| 25 | No web VM left | `event:lb_no_backend` | `count() > 0` | source, backend | 1 min | high |
| 26 | Monitoring cannot alert | `event:icinga_notification_failed` | `count() > 0` | source | 15 min | high |
| 27 | Gluster: split brain / quorum | `event:(gluster_split_brain OR gluster_quorum_lost)` | `count() > 0` | source | 5 min | high |
| 28 | Gluster: peer/brick gone | `event:(gluster_peer_disconnected OR gluster_brick_disconnected) AND env:prod` | `count() > 0` | source | 5 min | medium |
| 29 | Redis cannot save | `event:redis_save_failed` | `count() > 0` | source | 15 min | medium |
| 30 | VPN brute force | `event:(vpn_auth_failed OR vpn_tls_failed)` | `count() > 20` | client_ip | 10 min | medium |
| 31 | Sentry itself broken | `service:sentry AND level:<=3` | `count() > 20` | sentry_component | 10 min | low |

**Important for 1 and 2:** Graylog cannot alert on a *missing group*. A definition
"grouped by source, count() < 1" never fires for a silent host, because there is no
group for it at all. Hence one separate definition per host (without grouping).
With many hosts: generate these definitions via the Graylog API from the Ansible inventory
(every host in the inventory = one alert) - then none gets forgotten.

## 5. Dashboards

Use the search bar at the top of every dashboard for `customer:` / `env:`.

**MSP overview**
- Table: `customer`, `env`, count of `level:<=3` in the last 24 h
- Heartbeat table (search `event:heartbeat`, last 10 min): `source`, `count()`, `latest(uptime_seconds)`
  -> hosts with few hits or a small uptime stand out
- Bar chart: `event` (without heartbeat), top 15, last 24 h
- Line chart: `severity` over time, stacked

**Web (per site)**
- Line chart: requests over time by `status_class`
- Table: `site`, `count()`, `avg(duration_ms)`, `percentile(duration_ms, 95)`
- Table: top `path` with `status_class:5xx`
- Table: top `path` with `status:404` (scanners/broken links)
- Table: top `agent` (spot bots)
- List: `category:web AND log_type:error` latest messages

**Security**
- Line chart: `event:(ssh_login_failed OR ssh_invalid_user OR mail_auth_failed)` over time
- Table: top `user` for `ssh_login_failed` (which names are being tried)
- Bar chart: `f2b_ban` by `jail`
- Table: `client_ip` (truncated) top 20 for bans
- Table: `event:ssh_login_success` -> `source`, `user`, `client_ip`, time
- Table: `event:sudo_command` -> `source`, `user`, `target_user`, `sudo_command`

**Database**
- Line chart: `event:slow_query` count and `max(query_time)`
- Table: `db_schema`, `db_user`, `count()`, `avg(query_time)`, `max(rows_examined)`
- List: `event:(galera_state_change OR galera_non_primary)`

**System & maintenance**
- Table: `event:(oom_kill OR unit_failed OR disk_full OR segfault)` -> `source`, `event`, details
- Patch level table: `event:(pkg_upgrade OR unattended_upgrade)` -> `source`, `latest(timestamp)`, `sum(apt_packages_count)`
- Backups table: `event:(backup_success OR backup_failed)` -> `source`, `unit_name`, `event`, last time
- List: `event:cert_renew_failed`

**Mail**
- Line chart: `event` (mail_sent / mail_deferred / mail_bounced) over time
- Table: top `mail_to_domain` for `mail_bounced`

**Apps & containers**
- Table: `service`, `container_image`, `count()` for `level:<=3`
- List: latest errors `category:app AND level:<=3`

## 6. Pitfalls

- **Field types:** Graylog fixes a field's type with the first value per index.
  If `status` arrives as text once, later numbers fail. The role always delivers
  `status`, `level`, `duration_ms`, `query_time` as numbers.
- **JSON from applications** (parsed automatically) brings arbitrary field names and types.
  Two apps with `id` once as a number, once as text -> indexing errors.
  Hence put apps into their own index set; if there are problems, set a field type profile there.
- **Time zone:** Graylog displays in the user's time zone; the role sends UTC.
- **New fields** only show up in Graylog's field list with the correct type after the next
  index rotation - don't be surprised if they say "unknown" at first.
