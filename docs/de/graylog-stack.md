# Graylog-Logging-Stack

*[English version](../en/graylog-stack.md)*

Drei Ansible-Rollen, die zusammen eine vollständige, selbst betriebene Logging-Plattform ergeben:

| Rolle | Läuft auf | Aufgabe |
|---|---|---|
| [`betuxy.toolbox.graylog_cluster`](roles/graylog_cluster.md) | dem/den Graylog-Node(s) | Betreibt Graylog als **Einzelinstanz** oder **Cluster** (MongoDB-Replica-Set, Graylog Data Node, Graylog-Server) in rootless Podman unter dem Benutzer `graylog`. Jede Podman-Ressource ist eine Quadlet-Datei, das Netzwerk läuft über pasta. |
| [`betuxy.toolbox.graylog_setup`](roles/graylog_setup.md) | dem Controller (gegen die Graylog-API) | Konfiguriert das laufende Graylog: Inputs, Index-Sets, Streams, Pipelines, Alerts, Dashboards (Terraform/OpenTofu + Views-API). Erstellt die PKI für TLS/mTLS. |
| [`betuxy.toolbox.vector`](roles/vector.md) | jedem Host, dessen Logs gesammelt werden | Installiert Vector, parst Logs mit Presets (journald, nginx, Apache, MariaDB, …), maskiert personenbezogene Daten und Secrets und sendet alles als GELF über TCP (optional TLS/mTLS) an Graylog. |

```
 log hosts (Debian 13+)                       Graylog node(s) (Debian 13+)
┌────────────────────────┐                   ┌──────────────────────────────────────────┐
│ vector                 │  GELF TCP 12201   │ graylog_cluster                          │
│  presets -> enrich     │ ───────────────►  │  pod "graylog" (rootless, user graylog)  │
│  -> disk buffer        │  (TLS / mTLS)     │   ├─ graylog-server   :9000 :12201 …     │
│  heartbeat every 60 s  │   via LB or DNS   │   ├─ graylog-datanode :8999 :9200 :9300  │
└────────────────────────┘   for a cluster   │   └─ graylog-mongodb  :27017             │
                                             └──────────────────▲───────────────────────┘
 controller                                                     │ REST API :9000
┌─────────────────────────────────────────────────┐             │
│ graylog_setup                                   │ ────────────┘
│  files/cert/   PKI (CA, server, client cert)    │
│  files/terraform/  .tf + state (tofu/terraform) │
└─────────────────────────────────────────────────┘
```

Die Standardwerte der drei Rollen sind aufeinander abgestimmt: GELF TCP auf **12201**, Zertifikate unter **`/etc/graylog/tls/`** im Graylog-Container, die PKI in **`files/cert/`** des Playbook-Verzeichnisses. Die Feldnamen, die Vector erzeugt, sind genau die, die Streams, Alerts und Dashboards von `graylog_setup` verwenden.

---

## Inhalt

- [Voraussetzungen](#voraussetzungen)
- [Verzeichnisstruktur und Installation](#verzeichnisstruktur-und-installation)
- [Ports und Firewall](#ports-und-firewall)
- [Neueinrichtung Schritt für Schritt](#neueinrichtung-schritt-für-schritt)
- [Variablen für eine Neueinrichtung](#variablen-für-eine-neueinrichtung)
- [Beispiel 1: Einzelinstanz, GELF ohne TLS](#beispiel-1-einzelinstanz-gelf-ohne-tls)
- [Beispiel 2: Drei-Node-Cluster, Load Balancer, mTLS](#beispiel-2-drei-node-cluster-load-balancer-mtls)
- [Laufender Betrieb](#laufender-betrieb)
- [Wissenswertes](#wissenswertes)
- [Tests](#tests)

---

## Voraussetzungen

**Controller** (dort läuft `ansible-playbook`)

- ansible-core 2.20 (in der `requirements.txt` der Collection festgelegt, zusammen mit ansible-lint und Molecule).
- Collections: `containers.podman` ≥ 1.19, `ansible.posix`, `community.general` (Terraform-Modul), `community.crypto` (PKI). Sie werden mit dieser Collection installiert.
- **OpenTofu oder Terraform** für `betuxy.toolbox.graylog_setup`. Mit OpenTofu lädt die Rolle den Graylog-Provider aus seinem GitHub-Release, weil er nicht in der OpenTofu-Registry liegt (siehe [Rollendokumentation](roles/graylog_setup.md)).
- Netzwerkzugriff auf die Graylog-API (Port 9000) eines Nodes oder des Load Balancers.

**Graylog-Nodes**

- **Debian 13 (trixie) oder neuer** mit systemd.
- **1 Node** (Einzelinstanz) oder eine **ungerade Anzahl ≥ 3** (Cluster). Zwei Nodes werden abgelehnt: Fällt einer aus, hätte MongoDB keine Mehrheit.
- Arbeitsspeicher: etwa **8 GB RAM pro Node** mit den Standard-Heaps (Graylog-Server 1 GB, OpenSearch im Data Node 2 GB, MongoDB-Cache 1 GB, dazu Page Cache). Für echtes Logvolumen die Heaps erhöhen.
- Ausgehender Zugriff auf `docker.io` (Images).
- Namen, unter denen sich die Nodes gegenseitig erreichen (FQDNs empfohlen: sie stehen in den Data-Node-Zertifikaten).

**Log-Hosts**

- Debian 13 (trixie) oder neuer mit systemd, amd64/arm64/armhf.
- Ausgehendes HTTPS zu `apt.vector.dev` und `install.datadoghq.com` (Pakete und Signaturschlüssel).
- Hostnamen nach dem Schema `<env>-<rolle>-<nn>` (z. B. `prod-web-01`), sonst `vector_env` / `vector_role` explizit setzen.

---

## Verzeichnisstruktur und Installation

Die Rollen sind Teil der Collection `betuxy.toolbox`:

```
betuxy/toolbox/
├── docs/{en,de}/                documentation (this file)
├── plugins/                     module graylog_object, filters of the vector role
└── roles/
    ├── graylog_cluster/
    ├── graylog_setup/
    └── vector/
```

Installation auf dem Controller:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install "ansible-core~=2.20.0"
ansible-galaxy collection install git+https://github.com/betuxy/toolbox.git
```

```ini
# ansible.cfg of your playbook project
[defaults]
inventory = inventory/hosts.yml
```

Ein Playbook-Projekt sieht dann typischerweise so aus:

```
customer/
├── group_vars/
│   ├── all/vector.yml               # every log host
│   ├── graylog_cluster/main.yml     # graylog_cluster + graylog_setup
│   └── graylog_cluster/vault.yml    # secrets (ansible-vault)
├── files/
│   ├── cert/                        # created by graylog_setup (PKI)
│   └── terraform/                   # created by graylog_setup (.tf + state) - keep it!
└── site.yml
```

`files/terraform/terraform.tfstate` ist das Gedächtnis von `graylog_setup`: Ohne diese Datei versucht der nächste Lauf, jedes Objekt neu anzulegen. Die Datei versionieren (sie enthält keine Secrets, die nicht auch im Inventory stehen, ist aber trotzdem vertraulich zu behandeln) oder sichern.

---

## Ports und Firewall

| Port | Proto | Von | Nach | Zweck |
|---|---|---|---|---|
| 12201 | TCP | Log-Hosts / Load Balancer | jeder Graylog-Node | GELF-TCP-Input (Vector) |
| 9000 | TCP | Benutzer, Load Balancer, Controller, **andere Graylog-Nodes** | jeder Graylog-Node | Weboberfläche und REST-API (darüber sprechen auch die Nodes miteinander) |
| 27017 | TCP | andere Graylog-Nodes | jeder Graylog-Node | MongoDB-Replica-Set |
| 8999 | TCP | andere Graylog-Nodes | jeder Graylog-Node | Data-Node-REST-API |
| 9200, 9300 | TCP | andere Graylog-Nodes | jeder Graylog-Node | OpenSearch HTTP / Transport (TLS) |
| 1514, 12201 | TCP/UDP | optionale Sender | jeder Graylog-Node | weitere Standard-Input-Ports (Syslog, GELF UDP), nur genutzt, wenn dafür Inputs angelegt werden |

Alle Ports werden auf allen Interfaces der Nodes veröffentlicht (rootless pasta, keine Podman-Bridge). Sie sollten mit einer Host- oder Netzwerk-Firewall eingeschränkt werden. Port 9000 muss zwischen den Nodes erreichbar bleiben: Jeder Graylog-Server gibt den anderen `http://<Node-Adresse>:9000/` bekannt.

---

## Neueinrichtung Schritt für Schritt

1. **Inventory/group_vars:** die Graylog-Nodes über das Inventory **oder** eine group_vars-Datei in die Gruppe `graylog_cluster` aufnehmen, alle Log-Hosts an beliebiger Stelle (sie erhalten `betuxy.toolbox.vector` über `all`).
2. **Secrets:** `group_vars/graylog_cluster/vault.yml` mit den fünf Secrets von `graylog_cluster` anlegen (siehe [Variablen](#variablen-für-eine-neueinrichtung)) und mit `ansible-vault encrypt` verschlüsseln.
3. **Graylog-Einstellungen:** `group_vars/graylog_cluster/main.yml` mit Dimensionierung, externer URI und dem API-Login für `graylog_setup` (derselbe Admin wie bei `graylog_cluster_root_password`).
4. **Vector-Einstellungen:** `group_vars/all/vector.yml` mit `vector_customer` und dem Graylog-Ziel (`vector_graylog_host`: der einzelne Node oder der Load-Balancer-/DNS-Name des Clusters).
5. **TLS (optional, empfohlen):** die TLS-Variablen aller drei Rollen setzen (Beispiel 2). Die Zertifikate entstehen im ersten Play von `site.yml`.
6. **Ausführen:** `ansible-playbook site.yml --ask-vault-pass`. Die Plays laufen in dieser Reihenfolge:
   1. *(nur TLS)* PKI auf dem Controller: `graylog_setup` mit `tasks_from: certs.yml` - benötigt kein laufendes Graylog.
   2. `graylog_cluster` auf den Graylog-Nodes, mit `become`. Richtet beim ersten Lauf MongoDB, die Data-Node-CA und den Graylog-Cluster ein.
   3. `graylog_setup` in einem **eigenen Play ohne `become`** (die Tasks laufen auf dem Controller).
   4. `vector` auf den Log-Hosts, mit `become`.
7. **Prüfen:** unter `graylog_cluster_http_external_uri` als `admin` anmelden und *System → Inputs* (Input läuft auf jedem Node), *Streams → Heartbeat* (ein Heartbeat pro Host und Minute) sowie die Dashboards ansehen.

Weitere Läufe sind idempotent: `graylog_cluster` startet nur neu, was sich geändert hat, und zwar einen Node nach dem anderen; `graylog_setup` wendet nur Terraform-Änderungen an; `vector` validiert seine Konfiguration vor dem Reload.

---

## Variablen für eine Neueinrichtung

Nur das, was gesetzt werden muss oder fast immer gesetzt werden sollte. Alles andere hat aufeinander abgestimmte Standardwerte; die vollständigen Listen stehen in der Dokumentation der Rollen.

### betuxy.toolbox.graylog_cluster (Gruppe `graylog_cluster`)

| Variable | Pflicht | Beispiel / Erzeugung | Hinweise |
|---|---|---|---|
| `graylog_cluster_password_secret` | **ja** (Vault) | `pwgen -N 1 -s 96` | ≥ 64 Zeichen, gemeinsam für alle Nodes |
| `graylog_cluster_root_password` | **ja** (Vault) | `pwgen -N 1 -s 24` | Passwort des Logins `admin` |
| `graylog_cluster_mongodb_admin_password` | **ja** (Vault) | `pwgen -N 1 -s 32` | MongoDB-Benutzer mit Rolle `root`; kann später nicht durch die Rolle geändert werden |
| `graylog_cluster_mongodb_password` | **ja** (Vault) | `pwgen -N 1 -s 32` | MongoDB-Benutzer von Graylog |
| `graylog_cluster_mongodb_keyfile` | **ja** (Vault) | `openssl rand -base64 756` | Authentifizierung der Replica-Set-Mitglieder |
| `graylog_cluster_node_address` | empfohlen (host_vars) | `gl-01.example.net` | Adresse, unter der die *anderen* Nodes diesen erreichen; Standard `ansible_host` |
| `graylog_cluster_http_external_uri` | empfohlen | `https://graylog.example.net/` | URL, die Benutzer aufrufen (Reverse Proxy / Load Balancer) |
| `graylog_cluster_server_heap` / `graylog_cluster_datanode_heap` / `graylog_cluster_mongodb_cache_size_gb` | empfohlen | `4g` / `8g` / `2` | Dimensionierung; Data-Node-Heap = Hälfte seines Speichers, ≤ 31g |
| `graylog_cluster_server_tls_files` | mit TLS | siehe Beispiel 2 | bindet `files/cert/*` im Container unter `/etc/graylog/tls/` ein |

### betuxy.toolbox.graylog_setup (dieselben Hosts, eigenes Play)

| Variable | Pflicht | Beispiel | Hinweise |
|---|---|---|---|
| `graylog_api_user` | **ja** | `admin` | |
| `graylog_api_password` | **ja** | `"{{ graylog_cluster_root_password }}"` | das Admin-Passwort aus dem Vault wiederverwenden |
| `graylog_api_url` | nein | `http://gl-01.example.net:9000/api` | Standard: erster Host des Plays |
| `graylog_heartbeat_hosts` | empfohlen | `"{{ groups['all'] \| difference(['localhost']) }}"` | ein Alert „Host verstummt“ pro Host; Standard ist **jeder Host im Inventory**, daher auf die Hosts mit Vector begrenzen |
| `graylog_inputs` | nein | siehe Beispiel 2 | Standard: ein globaler GELF-TCP-Input auf 12201 ohne TLS |
| `graylog_tls_deploy_to_host` | mit TLS | `false` | stattdessen bindet die Cluster-Rolle die Dateien ein |
| `pki_server_sans` | mit TLS + LB/DNS | `[DNS:graylog.example.net, DNS:gl-01…]` | Namen, zu denen sich Vector verbindet; Standard: alle Hosts des Plays |
| `graylog_vault_encrypt_keys` | mit TLS empfohlen | `true` | verschlüsselt die privaten Schlüssel in `files/cert/` mit Vault |
| `graylog_notifications`, `graylog_notify` | empfohlen | siehe Beispiel 2 | Ziel der Alerts je Priorität (leer = Alerts nur in Graylog sichtbar). `config` ist die Graylog-Notification-Konfiguration, z. B. `{url: ...}` für `http`, `{email_recipients: [...], sender: ...}` für `email` |
| `graylog_backup_hosts`, `graylog_sender_ips` | optional | | Backup-Alerts, Anti-Spoofing-Pipeline |

### betuxy.toolbox.vector (Log-Hosts)

| Variable | Pflicht | Beispiel | Hinweise |
|---|---|---|---|
| `vector_customer` | **ja** | `acme` | Feld `customer` an jedem Event |
| `vector_graylog_host` | **ja** | `graylog.example.net` | einzelner Node oder Load-Balancer-/Round-Robin-DNS-Name des Clusters |
| `vector_graylog_port` | nein | `12201` | Standard passt zu den anderen Rollen |
| `vector_env`, `vector_role` | wenn Hostnamen nicht `<env>-<rolle>-<nn>` folgen | `prod`, `web` | `vector_env` muss eines von `prod, test, dev, int, internal` sein |
| `vector_presets` | empfohlen | `[{name: nginx_access}, {name: php_fpm}]` | `journald` ist immer aktiv |
| `vector_graylog_tls`, `vector_graylog_ca_src` | mit TLS | `true`, `files/cert/graylog-ca.pem` | |
| `vector_graylog_client_cert_src`, `vector_graylog_client_key_src` | mit mTLS | `files/cert/vector-client.crt` / `.key` | der Input akzeptiert dann nur Hosts mit diesem Zertifikat |

---

## Beispiel 1: Einzelinstanz, GELF ohne TLS

Ein Graylog-Host, Logs ohne TLS (internes Netz).

```yaml
# inventory/hosts.yml
all:
  children:
    graylog_cluster:
      hosts:
        log-01.example.net:
    web:
      hosts:
        prod-web-01.example.net:
        prod-web-02.example.net:
```

```yaml
# group_vars/graylog_cluster/main.yml
graylog_cluster_http_external_uri: http://log-01.example.net:9000/
graylog_cluster_server_heap: 2g
graylog_cluster_datanode_heap: 4g

# betuxy.toolbox.graylog_setup
graylog_api_user: admin
graylog_api_password: "{{ graylog_cluster_root_password }}"
graylog_heartbeat_hosts: "{{ groups['web'] }}"
```

```yaml
# group_vars/graylog_cluster/vault.yml  (ansible-vault encrypt ...)
graylog_cluster_password_secret: "<pwgen -N 1 -s 96>"
graylog_cluster_root_password: "<admin password>"
graylog_cluster_mongodb_admin_password: "<random>"
graylog_cluster_mongodb_password: "<random>"
graylog_cluster_mongodb_keyfile: "<openssl rand -base64 756>"
```

```yaml
# group_vars/all/vector.yml
vector_customer: acme
vector_graylog_host: log-01.example.net
vector_presets:
  - name: nginx_access
  - name: nginx_error
  - name: php_fpm
```

```yaml
# site.yml
- name: Graylog
  hosts: graylog_cluster
  become: true
  roles:
    - betuxy.toolbox.graylog_cluster

- name: Graylog configuration
  hosts: graylog_cluster
  gather_facts: false
  roles:
    - betuxy.toolbox.graylog_setup

- name: Log shipping
  hosts: web
  become: true
  roles:
    - betuxy.toolbox.vector
```

```bash
ansible-playbook site.yml --ask-vault-pass
```

---

## Beispiel 2: Drei-Node-Cluster, Load Balancer, mTLS

Drei Graylog-Nodes hinter einem TCP-Load-Balancer `graylog.example.net` (Port 12201 für GELF, 443 → 9000 für die Weboberfläche). Vector authentifiziert sich mit einem Client-Zertifikat; der Input weist jede Verbindung ohne Zertifikat ab.

```yaml
# inventory/hosts.yml
all:
  children:
    graylog_cluster:
      hosts:
        gl-01.example.net:
        gl-02.example.net:
        gl-03.example.net:
    web:
      hosts:
        prod-web-01.example.net:
        prod-web-02.example.net:
    db:
      hosts:
        prod-db-01.example.net:
```

```yaml
# group_vars/graylog_cluster/main.yml
graylog_cluster_http_external_uri: https://graylog.example.net/
graylog_cluster_server_heap: 4g
graylog_cluster_datanode_heap: 8g
graylog_cluster_mongodb_cache_size_gb: 2
graylog_cluster_server_config:
  root_timezone: Europe/Berlin
  trusted_proxies: 10.0.0.10/32          # the load balancer

# Certificates from betuxy.toolbox.graylog_setup, mounted into the server container
graylog_cluster_server_tls_files:
  - { name: server.pem, src: "{{ playbook_dir }}/files/cert/graylog-server.crt" }
  - { name: server.key, src: "{{ playbook_dir }}/files/cert/graylog-server.key" }
  - { name: ca.pem, src: "{{ playbook_dir }}/files/cert/graylog-ca.pem" }

# betuxy.toolbox.graylog_setup
graylog_api_url: http://gl-01.example.net:9000/api
graylog_api_user: admin
graylog_api_password: "{{ graylog_cluster_root_password }}"
graylog_heartbeat_hosts: "{{ groups['web'] + groups['db'] }}"
graylog_backup_hosts: "{{ groups['db'] }}"
graylog_tls_deploy_to_host: false
graylog_vault_encrypt_keys: true
pki_server_sans:
  - DNS:graylog.example.net               # what Vector connects to
  - DNS:gl-01.example.net
  - DNS:gl-02.example.net
  - DNS:gl-03.example.net
graylog_inputs:
  - title: "Vector GELF TLS"
    port: 12201
    tls_cert_file: /etc/graylog/tls/server.pem
    tls_key_file: /etc/graylog/tls/server.key
    tls_client_ca_file: /etc/graylog/tls/ca.pem   # mTLS
graylog_notifications:
  - title: ops-webhook
    type: http                            # email | http | slack, or a full Graylog type
    config:
      url: https://hooks.example.net/graylog
graylog_notify:                           # notifications per alert priority

  high: [ops-webhook]
  medium: [ops-webhook]
  low: []
```

```yaml
# group_vars/graylog_cluster/vault.yml  (ansible-vault encrypt ...)
graylog_cluster_password_secret: "<pwgen -N 1 -s 96>"
graylog_cluster_root_password: "<admin password>"
graylog_cluster_mongodb_admin_password: "<random>"
graylog_cluster_mongodb_password: "<random>"
graylog_cluster_mongodb_keyfile: "<openssl rand -base64 756>"
```

```yaml
# group_vars/all/vector.yml
vector_customer: acme
vector_graylog_host: graylog.example.net
vector_graylog_port: 12201
vector_graylog_tls: true
vector_graylog_ca_src: "{{ playbook_dir }}/files/cert/graylog-ca.pem"
vector_graylog_client_cert_src: "{{ playbook_dir }}/files/cert/vector-client.crt"
vector_graylog_client_key_src: "{{ playbook_dir }}/files/cert/vector-client.key"   # vault-encrypted
```

```yaml
# group_vars/web.yml
vector_presets:
  - name: nginx_access
  - name: nginx_error
  - name: php_fpm

# group_vars/db.yml
vector_presets:
  - name: mariadb
  - name: mariadb_slow
```

```yaml
# site.yml
- name: Graylog PKI (controller, no Graylog needed)
  hosts: graylog_cluster
  gather_facts: false
  tasks:
    - name: Create certificates in files/cert
      ansible.builtin.include_role:
        name: betuxy.toolbox.graylog_setup
        tasks_from: certs.yml

- name: Graylog
  hosts: graylog_cluster
  become: true
  roles:
    - betuxy.toolbox.graylog_cluster

- name: Graylog configuration
  hosts: graylog_cluster
  gather_facts: false
  roles:
    - betuxy.toolbox.graylog_setup

- name: Log shipping
  hosts: web:db
  become: true
  roles:
    - betuxy.toolbox.vector
```

Load Balancer (HAProxy). GELF muss im **TCP-Modus** laufen und TLS **durchgereicht** werden, damit Graylog das Client-Zertifikat sieht:

```
# /etc/haproxy/haproxy.cfg (excerpt)
frontend gelf
    bind :12201
    mode tcp
    default_backend graylog_gelf

backend graylog_gelf
    mode tcp
    balance leastconn
    server gl-01 gl-01.example.net:12201 check
    server gl-02 gl-02.example.net:12201 check
    server gl-03 gl-03.example.net:12201 check

frontend graylog_web
    bind :443 ssl crt /etc/haproxy/graylog.example.net.pem
    mode http
    default_backend graylog_web

backend graylog_web
    mode http
    option httpchk GET /api/system/lbstatus
    http-request set-header X-Graylog-Server-URL https://graylog.example.net/
    server gl-01 gl-01.example.net:9000 check
    server gl-02 gl-02.example.net:9000 check
    server gl-03 gl-03.example.net:9000 check
```

Ohne Load Balancer erhält `graylog.example.net` einen A/AAAA-Record pro Node (Round-Robin-DNS). Vector löst den Namen bei jedem Neuaufbau der Verbindung erneut auf, ein ausgefallener Node wird also nach dem Verbindungsabbruch übersprungen; bis dahin warten Events im Disk-Buffer von Vector.

---

## Laufender Betrieb

| Aufgabe | Vorgehen |
|---|---|
| Log-Host hinzufügen | in das Inventory (und in `graylog_heartbeat_hosts`) aufnehmen, dann `site.yml --limit <host>,graylog_cluster` ausführen oder nur das Vector-Play für diesen Host und einmal `graylog_setup` für den Heartbeat-Alert |
| Streams, Alerts, Dashboards ändern | Variablen von `graylog_setup` anpassen und das Play „Graylog configuration“ ausführen; Terraform zeigt und ändert nur die Differenz |
| Zertifikate erneuern | `ansible-playbook site.yml -t certs_renew`, danach die komplette `site.yml`: Die Cluster-Rolle startet die Server-Container mit den neuen Dateien neu, Vector erhält die neue CA und das neue Client-Zertifikat |
| Graylog aktualisieren | `graylog_cluster_version` setzen (Server und Data Node müssen übereinstimmen); bei Major-Versionen das Graylog-Play mit `serial: 1` ausführen und die Upgrade-Hinweise von Graylog beachten |
| Vector aktualisieren | `vector_version` setzen; ansonsten steht das Paket auf `hold` |
| Logs auf einem Graylog-Node lesen | `sudo -iu graylog`, dann `gl-status`, `gl-logs server -f`, `gl-logs datanode --since '1 hour ago'`, `gl-help` |
| Einzelinstanz zum Cluster ausbauen | nicht automatisch: Nodes hinzufügen, in MongoDB mit `rs.add()` aufnehmen, dann die Rolle mit allen Nodes ausführen (siehe [Dokumentation der Cluster-Rolle](roles/graylog_cluster.md)) |

---

## Wissenswertes

- **`graylog_setup` braucht ein eigenes Play ohne `become`.** Die Tasks laufen auf dem Controller (`delegate_to: localhost`); mit `become` würde Ansible dort `sudo` versuchen.
- **`files/terraform/` aufbewahren.** Dort liegt der Terraform-State; geht er verloren, entstehen beim nächsten Lauf doppelte Objekte.
- **Die Titel der Graylog-Objekte sind deutsch** (`Datenbank`, `Host verstummt: <host>`, …). Es sind Daten in Graylog: Umbenennen legt die Objekte neu an (Stream-IDs und Alert-Historie gehen verloren). Wer andere Titel möchte, überschreibt die Listen vor dem ersten Lauf.
- **Heartbeat-Alerts:** `graylog_heartbeat_hosts` enthält standardmäßig jeden Host im Inventory, auch solche ohne Vector, die dann dauerhaft alarmieren würden. Auf die Vector-Hosts begrenzen.
- **Vector auf den Graylog-Nodes selbst** funktioniert, Graylog protokolliert dann aber `169.254.1.2` als Absender-IP (`gl2_remote_ip`) für Verbindungen eines Nodes zu sich selbst (rootless pasta). Diese Nodes nicht in die Prüfung über `graylog_sender_ips` aufnehmen.
- **mTLS-Client-Zertifikat:** `graylog_setup` erstellt ein gemeinsames `vector-client.crt`. Jeder Host, der es besitzt, kann unter beliebigem Hostnamen senden; wenn das relevant ist, zusätzlich `graylog_sender_ips` (Anti-Spoofing-Pipeline) nutzen.
- **Zwei Graylog-Nodes lehnt** `graylog_cluster` ab, und die Mitgliedschaft im Replica-Set wird nie automatisch geändert.
- **OpenTofu:** Der Graylog-Provider wird aus den GitHub-Releases geladen (`graylog_tf_provider_github_version`, Standard 0.5.11) und gegen die zugehörigen `SHA256SUMS` geprüft. Diese Version muss zu `graylog_tf_provider_version` (`~> 0.5`) passen.

---

## Tests

- **`betuxy.toolbox.graylog_cluster`:** `molecule test` startet einen echten 3-Node-Cluster in Podman-Containern (etwa 6 GB RAM, `vm.max_map_count ≥ 262144` auf dem Host). `tests/proxmox/` enthält ein Lab auf Proxmox-VMs, das den **gesamten Stack** in der Reihenfolge von Beispiel 2 durchläuft (PKI, Cluster, `graylog_setup` mit OpenTofu, Vector mit mTLS, Prüfung), für den Cluster (`inventory.yml`) und eine Einzelinstanz (`inventory-single.yml`).
  Vorher die IP-Adressen und Proxmox-Einstellungen anpassen (`inventory*.yml`, `group_vars/`), einen SSH-Schlüssel `.ssh/lab_ed25519` erzeugen und die fünf Vault-Variablen von `graylog_cluster` in `secrets.yml` eintragen. Das Lab benötigt zusätzlich die Collection `community.proxmox`.
  ```bash
  cd roles/graylog_cluster/tests/proxmox
  export PROXMOX_TOKEN_SECRET=...
  ansible-playbook provision.yml      # clone VMs, cloud-init, snapshot "clean"
  ansible-playbook pki.yml site.yml setup.yml vector.yml verify.yml
  ansible-playbook rollback.yml       # back to "clean"
  ansible-playbook teardown.yml       # delete the VMs
  ```
- **`betuxy.toolbox.vector`:** `molecule test` (Debian 13).
- **`betuxy.toolbox.graylog_setup`:** kein Molecule-Szenario; wird über das Proxmox-Lab getestet.
