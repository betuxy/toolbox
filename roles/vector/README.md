# Ansible Role: betuxy.toolbox.vector

*[Deutsche Version](../../docs/de/roles/vector.md)*

Installs [Vector](https://vector.dev/) from the official APT repository as a systemd service and ships selected logs (presets) to Graylog via GELF over TCP/TLS.

The entire configuration is rendered from **Jinja2 templates**: selectable log presets, GDPR masking (IPs, secrets, query parameters) and VRL parsing. The counterpart for Graylog inputs, streams, index sets and alerts is the role [**`betuxy.toolbox.graylog_setup`**](../graylog_setup/README.md).

## Requirements

- **Debian 13 (trixie) or later** with systemd, architecture amd64, arm64 or armhf. `00-checks` aborts on other systems.
- **Outbound HTTPS access** from the host to `apt.vector.dev` (packages) and `install.datadoghq.com` (signing key).
- **A GELF TCP input in Graylog**, reachable at `vector_graylog_host`:`vector_graylog_port` (created by `betuxy.toolbox.graylog_setup`, port published by `betuxy.toolbox.graylog_cluster`).
- **`vector_customer`** and **`vector_graylog_host`** must be set in the inventory (required).
- **With TLS/mTLS:** CA, client certificate and key exist as files on the controller (key encrypted with ansible-vault).
- **Read access:** log files must be readable by the preset's group (see [Pitfalls](#pitfalls)).
- `gather_facts` is not required; the role gathers the facts it needs itself.

## Role Variables

| Variable | type | default | required | description |
|---|---|---|---|---|
| `vector_version` | String | `"0.61.0"` | no | Vector version (upstream) |
| `vector_package_version` | String | `"{{ vector_version }}-1"` | no | Exact Debian package version to install (downgrades included) |
| `vector_package_hold` | Boolean | `true` | no | Put the package on `hold` so `apt upgrade` does not update Vector |
| `vector_apt_repo_uri` | String | `https://apt.vector.dev/` | no | URI of the APT repository (e.g. an own mirror) |
| `vector_apt_key_url` | String | `https://install.datadoghq.com/vector/keys/vector-packages.asc` | no | Signing key of the repository ("Vector Package Signing (COSE)", fingerprint `FBC83025C7F26E39DBCCDCD9ED518768DAA61968`) |
| `vector_presets_default` | list(Dict) | `[{name: journald}]` | no | Base preset layer for every host |
| `vector_presets` | list(Dict) | `[]` | no | Preset layer for group_vars |
| `vector_presets_additional` | list(Dict) | `[]` | no | Preset layer for host_vars, merged last. All three layers share the sub-fields below and are merged by `name` (see [Presets](#presets)) |
| &emsp;`name` | String | - | yes | Built-in preset name, or a new name (`a-z0-9_`) for a custom preset |
| &emsp;`enabled` | Boolean | `true` | no | `false` disables a preset enabled in an earlier layer |
| &emsp;`description` | String | built-in | no | Header line of the rendered config file |
| &emsp;`groups` | list(String) | built-in / `[]` | no | Unix groups Vector needs for reading (-> `SupplementaryGroups=`) |
| &emsp;`containers` | list(String) | built-in / `[]` | no | Containers with their own preset; `podman`/`docker` skip them (`name-*` = prefix) |
| &emsp;`journald_skip` | list(String) | built-in / `[]` | no | `SYSLOG_IDENTIFIER`s the `journald` preset then skips |
| &emsp;`sources` | Dict | built-in | custom: yes | Vector sources (name -> source config); for built-ins merged recursively over the defaults |
| &emsp;`vrl` | String | built-in | custom: yes | VRL program of a custom preset (not allowed for built-in presets) |
| &emsp;`drop_on_abort` | Boolean | built-in / `false` | no | `abort` in the VRL drops the event |
| &emsp;`transform` | Dict | `{}` | no | Additional options for the remap transform (e.g. `timezone`) |
| `vector_customer` | String | `""` | **yes** | Customer, field `customer` on every event (`a-z0-9-_`) |
| `vector_env` | String | hostname part before the first `-` | no | Environment, field `env`; must be in `vector_env_allowed` |
| `vector_role` | String | hostname part after the first `-` | no | Server role, field `role` (`prod-web-01` -> `web`) |
| `vector_env_allowed` | list(String) | `[prod, test, dev, int, internal]` | no | Allowed values for `vector_env` |
| `vector_extra_fields_default` / `vector_extra_fields` / `vector_extra_fields_additional` | list(Dict) | `[]` | no | Fixed extra fields on every event, layered and merged by `name` |
| &emsp;`name` | String | - | yes | Field name (`a-z0-9_`, not a reserved field like `host`, `env`, `customer`) |
| &emsp;`value` | String / Number / Boolean | - | yes | Field value |
| `vector_healthcheck_paths` | list(String) | `[/healthcheck]` | no | Drop access log lines (apache, nginx, haproxy) with these paths |
| `vector_drop_conditions` | list(String) | `[]` | no | Custom VRL conditions; `true` -> the event is dropped (runs in `enrich`) |
| `vector_journald_drop_ansible` | Boolean | `true` | no | Drop `ansible-<module> Invoked with ...` from the journal |
| `vector_journald_audit_identifiers` | list(String) | `[sshd, sudo, su, systemd-logind]` | no | These programs get `log_type: audit` (security stream) |
| `vector_mask_query_params` | list(String) | password, token, session, email ... | no | Values of these query parameters in all text fields -> `***` (regex fragments, without `'`) |
| `vector_mask_secrets` | Boolean | `true` | no | Mask passwords, tokens, keys (see [Masking secrets](#masking-secrets)) |
| `vector_mask_patterns` | list(Dict) | `[]` | no | Additional custom mask patterns |
| &emsp;`regex` | String | - | yes | Regular expression (without `'`) |
| &emsp;`replace` | String | `***` | no | Replacement, `$1` ... allowed |
| `vector_anonymize_ip` | Boolean | `true` | no | Truncate client IPs (GDPR) |
| `vector_anonymize_ipv4_prefix` | Integer | `24` | no | Truncate IPv4 to this network |
| `vector_anonymize_ipv6_prefix` | Integer | `48` | no | Truncate IPv6 to this network |
| `vector_tag_rules_default` / `vector_tag_rules` / `vector_tag_rules_additional` | list(Dict) | `[]` | no | Custom event rules, layered and merged by `name`, checked before the built-in rules (see [Search fields](#search-fields-for-graylog)) |
| &emsp;`name` | String | - | yes | Unique rule name (`a-z0-9_`) |
| &emsp;`services` | list(String) | - | yes | `.service` values the rule applies to (`"*"` = all) |
| &emsp;`regex` | String | - | yes | Regex on the message (without `'`); named groups `(?P<field>...)` become fields |
| &emsp;`event` | String | - | yes | Value for `.event` (`a-z0-9_`) |
| &emsp;`category` | String | - | yes | `security`, `web`, `database`, `mail`, `system` or `app` |
| &emsp;`level` | Integer | `6` | no | Minimum severity 0 (emerg) .. 7 (debug); can only raise the severity |
| `vector_heartbeat_interval_secs` | Integer | `60` | no | Interval of the heartbeat event (Graylog alert "host went silent") |
| `vector_log_level` | String | `info` | no | Log level of Vector itself (`VECTOR_LOG`) |
| `vector_graylog_host` | String | `""` | **yes** | Host name or IP of the GELF TCP input: a single Graylog node, or the load balancer / round-robin DNS name of a cluster (see [Graylog cluster](#graylog-cluster)) |
| `vector_graylog_port` | Integer | `12201` | no | Port of the GELF TCP input (GELF standard, published by `betuxy.toolbox.graylog_cluster`) |
| `vector_graylog_tls` | Boolean | `false` | no | TLS to Graylog |
| `vector_graylog_ca_src` | String | `""` | with TLS | CA file on the controller |
| `vector_graylog_client_cert_src` | String | `""` | no | Client certificate for mTLS (only together with key and TLS) |
| `vector_graylog_client_key_src` | String | `""` | no | Client key for mTLS (ansible-vault) |
| `vector_buffer_max_size_mb` | Integer | `512` | no | Disk buffer while Graylog is unreachable (> 256) |
| `vector_buffer_when_full` | String | `block` | no | `block` (drop nothing) or `drop_newest` |
| `vector_systemd_hardening` | Boolean | `true` | no | Hardening in the systemd drop-in (`ProtectSystem=strict`, no capabilities, ...) |
| `vector_render_root` | String | `""` | no | Tests only: render files below this directory instead of `/` |

## How it fits together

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

A preset is an entry like this (`vars/main.yml`):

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

From this, `preset.yaml.j2` builds the sources + exactly one remap transform `preset_<name>`
(inputs = all sources, `file: /etc/vector/vrl/<name>.vrl`) and outputs everything with
`to_nice_yaml` - which rules out indentation errors. The VRL templates get values like
hostname, customer, health check paths or skip lists inserted as VRL literals
(`| to_json`).

The drop-in only changes the following in the package unit:
- `ExecStart` / `ExecStartPre` / `ExecReload` -> `--config-dir /etc/vector/conf.d`
- `SupplementaryGroups=` -> read access for the active presets
- Hardening (`ProtectSystem=strict`, no capabilities, ...), can be disabled with
  `vector_systemd_hardening: false`

Inside Vector:

```
<preset>_in (source) -> preset_<preset> (remap) -> tag (remap) -> enrich (remap) -> graylog (gelf)
```

## Presets

Presets are configured in three layers with the same shape - a list of objects with a `name`:

| Variable                    | typical location | purpose                                  |
|-----------------------------|------------------|------------------------------------------|
| `vector_presets_default`    | role default     | base for every host (`journald`)         |
| `vector_presets`            | group_vars       | presets of the group                     |
| `vector_presets_additional` | host_vars        | host-specific additions, changes, disables |

The layers are merged by `name` in this order (`plugins/filter/vector.py`): a later entry is
merged **recursively** into an earlier one with the same name (dicts merge, lists and scalars
are replaced), new names are appended. So a host can add a preset, change one from its group,
or switch it off with `enabled: false` - without repeating the group's list.

An entry with the name of a [built-in preset](#built-in-presets) enables it; every other key
overrides the built-in definition. Everything Vector supports for the source works
(`include`, `exclude`, `multiline`, `include_matches`, `exclude_containers`, `read_from`, ...):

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

The role deletes disabled presets from `conf.d`/`vrl`, and their groups disappear from the
drop-in. Malformed entries (missing `name`, unknown keys such as a misspelled `sorces`, a
custom preset without `sources`/`vrl`) fail in `00-checks` with a clear message; wrong
source options at the latest in `vector validate` before the reload (the running Vector
then keeps the old config).

## Filters and fields

All switches and defaults: [Role Variables](#role-variables). Example of custom drop rules:

```yaml
vector_drop_conditions:
  - '.preset == "apache_access" && .status == 404 && starts_with(string(.path) ?? "", "/wp-")'
  - '.service == "CRON" && .level == 6'
```

Conditions must be **error-free** (VRL): for fields of unknown type use
`string(.field) ?? ""` instead of `.field` in functions. Comparisons with `==` always work.

## Built-in presets

| Preset         | Source                              | Group           | log_type       |
|----------------|-------------------------------------|-----------------|----------------|
| `journald`     | journal (without containers)        | systemd-journal | system / audit |
| `podman`       | journal, Podman containers only     | systemd-journal | app            |
| `apache_access`| `/var/log/apache2/*access*.log`     | adm             | access         |
| `apache_error` | `/var/log/apache2/*error*.log`      | adm             | error          |
| `php_fpm`      | `/var/log/php*-fpm.log`             | adm             | error          |
| `php_fpm_slow` | `/var/log/php-fpm/8.*/*.log`        | adm             | slow           |
| `typo3`        | `/var/www/*/var/log/typo3_*.log`    | www-data        | error          |
| `mariadb`      | `/var/log/mysql/*.log` (without slow log) | adm       | error          |
| `mariadb_slow` | `/var/log/mysql/mariadb-slow.log`   | adm             | slowquery      |
| `galera`       | `/var/lib/mysql/innobackup.*.log`   | adm             | error          |
| `haproxy`      | `/var/log/haproxy.log` (httplog: status, path, backend, duration_ms) | adm | access / error |
| `nginx_access` | `/var/log/nginx/*access*.log`       | adm             | access         |
| `nginx_error`  | `/var/log/nginx/*error*.log`        | adm             | error          |
| `docker`       | Docker API (all containers)         | docker (!)      | app            |
| `fail2ban`     | `/var/log/fail2ban.log`             | adm             | audit          |
| `apt`          | apt `history.log`, `unattended-upgrades.log` | adm    | system         |
| `redis`        | `/var/log/redis/*.log`              | adm             | error          |
| `glusterfs`    | `/var/log/glusterfs/` (glusterd, bricks, mounts, `cmd_history.log`) | adm (permissions!) | system / audit |
| `icinga2`      | `/var/log/icinga2/icinga2.log`      | adm             | system         |
| `sentry`       | Docker API, containers `sentry-self-hosted-*` | docker | app / access   |
| `firewall`     | `/var/log/firewall`                 | adm             | firewall       |
| `mail`         | `/var/log/mail.log` (rsyslog systems) | adm           | mail           |

### What gets dropped (filters)

| Preset | dropped |
|---|---|
| `apache_access`, `nginx_access`, `haproxy` | health checks (`vector_healthcheck_paths`, path without query string) |
| `journald` | container lines (-> podman), Vector's own INFO output (WARN/ERROR stay), Ansible module calls (`Invoked with ...`), programs an active file preset already reads (`journald_skip`, e.g. haproxy), HAProxy stderr copies |
| `podman`, `docker` | containers with their own preset (`containers:`, also `prefix-*`), Vector itself |
| `apt` | unattended-upgrades INFO/DEBUG routine |
| `mariadb_slow` | fragments without `Query_time` |
| `redis` | debug/verbose |
| `glusterfs` | trace/debug, read-only CLI commands (`volume status/info`, `peer status` ... - called by monitoring every minute), related glusterd info |
| `icinga2` | debug/notice |
| `sentry` | debug/trace, INFO from kafka/zookeeper/clickhouse/snuba/postgres/..., SDK nginx ingest (`/api/<id>/envelope\|store/...`) with 2xx/3xx, `sentry.access.api` INFO with response < 400 |

The `journald` preset (no separate file needed) additionally recognizes:
postfix (`mail_*`), certbot (`cert_renew_failed`, `cert_renewed`), backups as systemd units
`backup*.service`/`restic*`/`borg*` (`backup_success`, `backup_failed`), fail2ban with
`logtarget = SYSTEMD-JOURNAL`, Node/app services with JSON output.

JSON lines (Node/pino/winston, Monolog ...) are parsed automatically in **every** preset
(`tags.vrl`, section 0). So simply run Node apps via systemd (-> `journald`) or as
containers (-> `podman`/`docker`) and let them log JSON.

### Recommended access log formats (response time + website per line)

Apache (`site`, `duration_ms`):
```
LogFormat "%a %l %u %t \"%r\" %>s %O \"%{Referer}i\" \"%{User-Agent}i\" %v %D" vector
CustomLog ${APACHE_LOG_DIR}/access.log vector
```
`%a` instead of `%h`: behind haproxy/CDN, `%h` contains the load balancer's IP, `%a` is the
client IP determined by `mod_remoteip` (`RemoteIPHeader X-Forwarded-For`,
`RemoteIPInternalProxy <LB network>`). Verified in a lab cluster: Debian's `combined` (`%h`)
only yields the LB IP behind haproxy.
nginx:
```
log_format vector '$remote_addr - $remote_user [$time_local] "$request" '
                  '$status $body_bytes_sent "$http_referer" "$http_user_agent" '
                  '$host $request_time';
access_log /var/log/nginx/access.log vector;
```
The old `combined` and Debian's `other_vhosts_access.log` are still understood.

A **JSON LogFormat** (e.g. `json_custom`) is detected automatically (line starts with `{`). These
keys are mapped to the standard fields, all others are ignored:

| JSON key | Apache | -> field |
|---|---|---|
| `remote_ip` | `%a` | `client_ip` (truncated) |
| `connection_ip` | `%{c}a` | `proxy_ip` (LB/CDN) |
| `host` | `%v` | `site`, `vhost` |
| `method`, `uri`, `protocol` | `%m %U %H` | `method`, `path`, `protocol`, `message` (`GET /path HTTP/1.1`) |
| `query` | `%q` | `query`, **values of sensitive parameters masked** (`token=***`, `pw=***`, `session=***`, `email=***` ...) |
| `status`, `bytes_sent` | `%>s %B` | `status`, `size` |
| `referer`, `user_agent` | | `referrer`, `agent` |
| `request_time_us` | `%D` | `duration_ms` |
| `time` | `%t` | event timestamp |
| `request_handler` | `%R` | `request_handler` (php-fpm / static) |
| `xf_host`, `xf_proto`, `xf_port` | `X-Forwarded-*` | `forwarded_host`, `forwarded_proto`, `forwarded_port` |
| `health_check` | `%{HEALTH_CHECKER}e` | set -> the line is **dropped** |

`proxy_ip_list` and `request_duration` (duplicate of `request_time_us`) are not taken over.
Health check via environment variable: `SetEnvIf Request_URI "^/healthcheck$" HEALTH_CHECKER=1`
(`vector_healthcheck_paths` still applies in addition).
Note: Apache writes non-printable characters as `\xhh` - that is not valid JSON. Such
(rare) lines arrive unparsed.

## Custom presets (for dedicated streams)

Any preset name that is not built-in defines a custom preset. It needs `sources` and `vrl`
(example: `examples/host_vars/prod-web-01.yml`):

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

Inventory variables can be used inside `vrl:` as usual, e.g.
`if includes({{ vector_healthcheck_paths | to_json }}, path) { abort }`
(see `examples/host_vars/prod-sgtm-01.yml`). `{{`, `{%` and `{#` are therefore reserved
(practically never needed in VRL; otherwise wrap in `{% raw %} ... {% endraw %}`).

There is deliberately no way to point a preset at a local template or file, and the VRL of
a built-in preset cannot be replaced from the inventory: projects configure this one role
through variables. If a built-in preset needs different parsing, change it in the role
repository (on a branch) so every host benefits.

Fields on every event: `customer`, `env`, `role`, `host` (in Graylog: `source`), `preset`, `service`, `log_type`,
optionally `site` (website, from `/var/www/<site>/` or the Apache vhost) and `stream`.

`customer`, `env` and `role` come from `vector_customer`, `vector_env` and `vector_role` ([Role Variables](#role-variables)).

## Masking secrets

`enrich` processes **every text field of every event** (message, path, query, referrer, including
nested fields), regardless of the preset. Formats no preset knows are covered as well.
Whatever is replaced here never reaches Graylog.

| Pattern | Example | becomes |
|---|---|---|
| Query parameters (`vector_mask_query_params`) | `/login?token=abc&x=1` | `/login?token=***&x=1` |
| name=value, JSON, PHP array | `DB_PASSWORD=x`, `"password":"x"`, `'secret' => 'x'`, `client_secret: x` | `...=***` |
| Credentials in URLs | `mysql://shop:secret@db` | `mysql://shop:***@db` |
| HTTP headers | `Authorization: Bearer abc...` | `Authorization: Bearer ***` |
| Command lines (sudo, journal) | `mysql -u root -pSecret` | `mysql -u root -p***` |
| Private keys | `-----BEGIN PRIVATE KEY----- ...` | `[PRIVATE KEY REMOVED]` |
| Token formats | JWT, AWS key ID, GitHub/GitLab, Slack, Stripe | `[JWT REMOVED]` / `[TOKEN REMOVED]` |

Deliberately **not** masked: sudo `PWD=/root` (directory), sshd `Failed password for ...`,
MariaDB `(using password: YES)`.

Disable: `vector_mask_secrets: false`. Custom patterns: `vector_mask_patterns`
(`[{ regex: '(?i)(customer_no=)\d+', replace: '$1***' }]`).

## mTLS (Graylog only accepts own hosts)

Without a client certificate, a GELF input accepts events from **anyone** who can reach the port.
An attacker could, for example, send forged heartbeats for a failed host. With mTLS, Vector authenticates to Graylog with its own client certificate.

### Automatic certificate creation
Certificates and keys are created fully automatically on the controller in `files/cert/` by the role [`betuxy.toolbox.graylog_setup`](../graylog_setup/README.md#built-in-pki-tls--mtls) and encrypted with Ansible Vault (`graylog_vault_encrypt_keys: true`):
* **Create:** runs automatically with `betuxy.toolbox.graylog_setup` (or specifically `ansible-playbook site.yml -t certs`)
* **Force renewal:** `ansible-playbook site.yml -t certs_renew` (or `-e pki_force=true`)

### Configuration in Ansible

```yaml
# In group_vars/all/vector.yml:
vector_graylog_tls: true
vector_graylog_ca_src: "{{ playbook_dir }}/files/cert/graylog-ca.pem"

# Client certificates for mTLS (keys are stored ansible-vault encrypted in files/cert/):
vector_graylog_client_cert_src: "{{ playbook_dir }}/files/cert/vector-client.crt"
vector_graylog_client_key_src: "{{ playbook_dir }}/files/cert/vector-client.key"
```

Ansible decrypts the vault-encrypted private key on the fly while copying it to the target host and stores it at `/etc/vector/tls/client.key` (mode `0640`, owner `root:vector`).

The server-side counterpart in Graylog is managed by [`betuxy.toolbox.graylog_setup`](../graylog_setup/README.md#built-in-pki-tls--mtls) (GELF TLS input with `tls_client_auth: "required"`).

## Graylog cluster

Vector's `socket` sink connects to **one** address. The role works the same with a single
Graylog instance and with a cluster ([`betuxy.toolbox.graylog_cluster`](../graylog_cluster/README.md)),
only `vector_graylog_host` differs:

| Graylog | `vector_graylog_host` |
|---|---|
| single instance | the Graylog host |
| cluster, load balancer (recommended) | the TCP load balancer (HAProxy, keepalived VIP, ...) in front of port 12201 of all nodes. Use **TCP mode** (layer 4), not HTTP: GELF TCP is a byte stream with null-byte delimiters. With TLS the load balancer passes TLS through (no termination), so Graylog sees the client certificate. |
| cluster, round-robin DNS | a DNS name with one A/AAAA record per node. Vector resolves it again on every reconnect, so a failed node is skipped after the connection breaks. No health checks: until then events sit in the disk buffer. |

Inputs created by `betuxy.toolbox.graylog_setup` are **global**, so every node listens on the port.
With TLS the server certificate must contain the name Vector connects to (load balancer or
DNS name): set `pki_server_sans` in `betuxy.toolbox.graylog_setup`.

## Graylog

Streams, index sets, alerts and dashboards matching these fields: [Graylog concept](../../docs/en/graylog-concept.md)

## Heartbeat

Every host sends an event `event:heartbeat` (with `uptime_seconds`) every minute, always active.
Graylog alert "host went silent": one definition per host `event:heartbeat AND source:<host>`,
`count() < 1` in 5 min. Not "grouped by host" - a silent host has no group, so the alert
would never fire ([Graylog concept](../../docs/en/graylog-concept.md#4-alerts-event-definitions-type-filter--aggregation), alert 1).

## Search fields for Graylog

| Field | Values | Example search |
|---|---|---|
| `severity` | `emerg alert crit error warning notice info debug` (from journal PRIORITY, PHP/TYPO3/MariaDB/Apache level, JSON `level`, HTTP status) | `severity:(error OR crit) AND env:prod` |
| `level` | the same as a number 0-7 (required by GELF) | `level:<4` |
| `category` | `security web database mail system app` | `category:security` |
| `event` | see table below | `event:ssh_login_failed` |
| `status_class` | `2xx 3xx 4xx 5xx` (access logs) | `status_class:5xx AND role:web` |
| from rules | `user`, `client_ip` (truncated), `jail`, `target_user`, `sudo_command`, `unit_name`, `process`, `galera_to` ... | `event:f2b_ban AND jail:sshd` |

| `event` | Source |
|---|---|
| `ssh_login_success` `ssh_login_failed` `ssh_invalid_user` `ssh_max_auth` | sshd |
| `sudo_command` `sudo_auth_failed` `su_session` `login_session` | sudo, su, systemd-logind |
| `f2b_ban` `f2b_unban` `f2b_found` | fail2ban (journal: `fail2ban-server`) |
| `db_access_denied` `galera_state_change` `galera_non_primary` `db_aborted_connection` `slow_query` | MariaDB |
| `php_fatal` `fpm_max_children` | Apache error, PHP-FPM |
| `oom_kill` `segfault` `unit_failed` `disk_full` | kernel, systemd, all |
| `mail_sent` `mail_deferred` `mail_bounced` `mail_rejected` `mail_auth_failed` | postfix (recipient only as `mail_to_domain`) |
| `cert_renew_failed` `cert_renewed` | certbot |
| `backup_success` `backup_failed` | systemd units `backup*`, `restic*`, `borg*` |
| `pkg_upgrade` `pkg_install` `pkg_remove` `unattended_upgrade` `unattended_upgrade_error` | apt |
| `lb_backend_down` `lb_backend_up` `lb_no_backend` | haproxy (web VM fails / comes back) |
| `vpn_connect` `vpn_disconnect` `vpn_auth_failed` `vpn_tls_failed` | OpenVPN via the journal (user = certificate CN) |
| `redis_save_failed` `redis_replication_lost` | redis |
| `gluster_command` `gluster_command_failed` `gluster_peer_disconnected` `gluster_brick_disconnected` `gluster_split_brain` `gluster_quorum_lost` | glusterfs |
| `icinga_notification_failed` `icinga_plugin_error` `icinga_config_error` `icinga_reload` | icinga2 (`icinga_notification_failed` = alerts are not going out!) |
| `vector_file_unreadable` | Vector cannot read a log file -> these logs are missing in Graylog |
| `heartbeat` | Vector itself, every minute |

Graylog stores extra fields as `keyword` -> exact values, no word search. Hence one value
per field instead of a `tags` list. Custom presets may set `event`/`category` themselves.
Project-specific event rules go into `vector_tag_rules*` (layered like the presets); they are
checked before the built-in rules:

```yaml
vector_tag_rules:
  - name: shop_payment_failed
    services: [shop-worker]
    regex: 'payment failed for order (?P<order_id>\d+)'
    event: shop_payment_failed
    category: app
    level: 3
```

Rules that are useful everywhere belong into `rules` in `templates/vrl/tags.vrl.j2` in the
role repository (on a branch).

## Validation, reload, restart

- `00-checks`: preset names, preset structure (`sources`, `vrl`), overrides, extra fields,
  health check paths, buffer, customer, environment, CA.
- Then `vector validate --no-environment` on the host - on **every** run, not only after changes.
  This also catches a broken config left behind by an earlier, aborted run.
- The unit additionally validates before every start (`ExecStartPre`) and reload (`ExecReload`).
- Config/VRL changed (including health check paths, customer, filters ...) -> `systemctl reload vector`.
- Package, drop-in or `/etc/default/vector` changed -> restart.
- Package is on `hold`: `apt upgrade` does not touch Vector, updates only via `vector_version`.

## Pitfalls

- **File permissions:** groups only help if the file is readable by the group.
  Some logs are created as `0600 root` (e.g. PHP-FPM depending on the setup). Then set
  `create 0640 root adm` in logrotate.
- **PHP-FPM** (`/var/log/php8.4-fpm.log`) is created as `root 0600`: once
  `chgrp adm` + `chmod 0640`, and `create 0640 root adm` in `/etc/logrotate.d/php8.4-fpm`.
  Vector reports unreadable files as `event:vector_file_unreadable` - alert on it.
- **GlusterFS** creates all logs as `root:root 0600`. A default ACL does NOT help
  (the ACL mask follows the creation mode 0600 -> effectively `---`). After creating
  volumes/mounts run once: `setfacl -R -m g:adm:rX,m::rX /var/log/glusterfs`. logrotate
  (`copytruncate`) keeps the file and thus the ACL. New logs (new brick/mount,
  glustershd) need it again - `event:vector_file_unreadable` shows when.
- **MariaDB on Debian** often logs only to the journal - then the `journald` preset is enough
  (the Galera/DB rules apply there too, `mariadbd` becomes `service:mariadb`).
- **MariaDB log directory:** the Debian package does not create `/var/log/mysql`. If my.cnf points
  `log_error`/`slow_query_log_file` there, MariaDB writes **nothing, without an error message**.
  Create the directory: `install -d -o mysql -g adm -m 2750 /var/log/mysql`.
- **HAProxy on Debian** logs to the journal (the socket is opened before the chroot) and rsyslog
  writes `/var/log/haproxy.log` from it. With the `haproxy` preset active, the journald
  preset therefore skips `haproxy` (`journald_skip`). Without rsyslog: leave out the `haproxy`
  preset, then everything arrives (unparsed) via `journald`.
- **PHP-FPM `max_children`** is warned about only ONCE per process lifetime
  (`event:fpm_max_children`) - a single hit is enough to alert.
- **Graylog:** the GELF `host` is called `source` in Graylog. So search `source:prod-web-01`,
  not `host:...` (there is no field `host`).
- **Podman containers** must run with log driver `journald` (default on systemd hosts).

## Testing

Molecule with Podman (systemd in the container). The scenario runs on Debian 13:

```bash
source ../../ansible-venv/bin/activate   # from roles/vector
molecule test   # converge, idempotence, verify
ansible-lint && yamllint .
```

`molecule/default/converge.yml` runs with `gather_facts: false` and an inline preset;
`verify.yml` checks the running service, `vector validate`, exactly the expected config files and the drop-in.
The containers run `privileged`, because otherwise the systemd hardening (namespaces) does not start in rootless Podman.

## Useful commands

```bash
systemctl cat vector                       # package unit + drop-in combined
systemctl status vector
journalctl -u vector -f                    # Vector's own output
sudo vector validate --no-environment --config-dir /etc/vector/conf.d
systemd-analyze security vector            # hardening assessment
```

## Example Configuration

`group_vars/prod_web.yml` - a customer's web servers with mTLS to Graylog:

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

`host_vars/prod-web-01.yml` - this host has no TYPO3, but a shop worker instead:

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

More examples (Podman host with a per-container preset, sGTM, database group): [`examples/`](examples/).

## Further Reading

- [Vector documentation](https://vector.dev/docs/)
- [Sources](https://vector.dev/docs/reference/configuration/sources/) - all options for `sources` in `vector_presets*` (e.g. [file](https://vector.dev/docs/reference/configuration/sources/file/), [journald](https://vector.dev/docs/reference/configuration/sources/journald/), [docker_logs](https://vector.dev/docs/reference/configuration/sources/docker_logs/))
- [remap transform](https://vector.dev/docs/reference/configuration/transforms/remap/) - options for `transform`
- [VRL reference](https://vector.dev/docs/reference/vrl/) and [VRL functions](https://vector.dev/docs/reference/vrl/functions/) - for `vrl`, `vector_tag_rules*` (regex) and `vector_drop_conditions`
- [socket sink](https://vector.dev/docs/reference/configuration/sinks/socket/) and [GELF codec](https://vector.dev/docs/reference/configuration/sinks/socket/#encoding.codec)
- [Buffering](https://vector.dev/docs/architecture/buffering-model/)
- [Graylog GELF](https://go2docs.graylog.org/current/getting_in_log_data/gelf.html)
- `man systemd.exec` - hardening options in the drop-in

## Dependencies

No role dependencies. The Graylog side (inputs, streams, certificates) is set up by [`betuxy.toolbox.graylog_setup`](../graylog_setup/README.md).

## License

MIT-0

## Author Information

betuxy
