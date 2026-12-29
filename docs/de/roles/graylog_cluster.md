# Ansible-Rolle: betuxy.toolbox.graylog_cluster

*[English version](../../../roles/graylog_cluster/README.md)*

Installiert und initialisiert Graylog als **Einzelinstanz** (ein Node) oder **Cluster** (ungerade Anzahl Nodes ≥ 3), abhängig allein von der Größe der Inventory-Gruppe. Auf jedem Node laufen Graylog-Server, Graylog Data Node und ein Mitglied des MongoDB-Replica-Sets in einem **rootless Podman-Pod** unter dem unprivilegierten Benutzer `graylog`. Jede Podman-Ressource ist eine **Quadlet**-Datei, das Netzwerk läuft über **pasta**; es entstehen also weder Bridge noch veth oder nftables-Regeln.

## Voraussetzungen

- Debian 13 (trixie) oder neuer mit systemd. Quadlet und pasta benötigen Podman 5 oder neuer.
- Alle Nodes in einer Inventory-Gruppe (`graylog_cluster_group`): **ein Node** für eine Einzelinstanz oder eine **ungerade Anzahl ≥ 3** für einen Cluster, und **alle im selben Play**. Zwei Nodes werden abgelehnt (keine MongoDB-Mehrheit, wenn einer ausfällt). Auch eine Einzelinstanz betreibt ein Replica-Set mit einem Mitglied und kann so später zum Cluster ausgebaut werden (siehe [Was die Rolle nicht automatisch erledigt](#was-die-rolle-nicht-automatisch-erledigt)). Nicht mit `--limit` auf eine Teilmenge einschränken: Bootstrap und Prüfungen brauchen den ganzen Cluster.
- Das Play läuft als root (`become: true`). `sudo` muss installiert sein: Tasks für den unprivilegierten Benutzer verwenden `become_user`.
- Collections `containers.podman` (≥ 1.19) und `ansible.posix` (Abhängigkeiten dieser Collection, beide Teil des Pakets `ansible`).
- Die Nodes erreichen sich gegenseitig über die unten genannten Ports. Als Node-Adressen FQDNs verwenden; sie stehen in den Data-Node-Zertifikaten.
- Secrets liegen in Ansible Vault (siehe die als *Pflicht* markierten Variablen).

## Rollenvariablen

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `graylog_cluster_group` | String | `graylog_cluster` | nein | Inventory-Gruppe mit allen Cluster-Nodes. |
| `graylog_cluster_bootstrap_node` | String | erster Host der Gruppe | nein | Node, der das Replica-Set initialisiert, die MongoDB-Benutzer anlegt, statischer Graylog-Leader ist und die Data-Node-CA erstellt. |
| `graylog_cluster_node_address` | String | `ansible_host` oder `inventory_hostname` | nein | Adresse, unter der die *anderen* Nodes diesen Node erreichen (MongoDB-Mitglied, Data-Node-Hostname, Graylog-Publish-URI). Pro Host setzen. |
| `graylog_cluster_node_name` | String | `inventory_hostname_short` | nein | Eindeutiger Node-Name (OpenSearch-Node-Name des Data Node). |
| `graylog_cluster_user` | String | `graylog` | nein | Unprivilegierter Benutzer, dem Pod, Container und Daten gehören. |
| `graylog_cluster_user_home` | String | `/var/home/graylog` | nein | Sein Home-Verzeichnis, wird mit dem Benutzer angelegt (auch fehlende übergeordnete Verzeichnisse). Quadlets: `~/.config/containers/systemd`; Images, Volumes und Secrets: `~/.local/share/containers`. |
| `graylog_cluster_user_shell` | String | `/bin/bash` | nein | Login-Shell des Benutzers. Mit bash enthält `~/.bashrc` die Helfer `gl-status`, `gl-logs` und `gl-help` (Aufruf über `sudo -iu graylog`). `/usr/sbin/nologin` verbietet die interaktive Nutzung. |
| `graylog_cluster_user_tasks_max` | String | `infinity` | nein | `TasksMax` der Slice des Benutzers (alle seine Prozesse und Threads). Der systemd-Standard von 33 % ist auf kleinen Hosts für zwei JVMs zu niedrig und führt zu `unable to create native thread`. Jeder Container behält sein eigenes Pids-Limit (2048). |
| `graylog_cluster_version` | String | `7.2.3` | nein | Graylog-Version für Server und Data Node (müssen identisch sein). |
| `graylog_cluster_server_image` | String | `docker.io/graylog/graylog:<version>` | nein | Image des Graylog-Servers. |
| `graylog_cluster_datanode_image` | String | `docker.io/graylog/graylog-datanode:<version>` | nein | Image des Graylog Data Node. |
| `graylog_cluster_mongodb_image` | String | `docker.io/library/mongo:8.0.40` | nein | MongoDB-Image. |
| `graylog_cluster_http_port` | Integer | `9000` | nein | Graylog-Weboberfläche / REST-API. |
| `graylog_cluster_mongodb_port` | Integer | `27017` | nein | MongoDB. |
| `graylog_cluster_datanode_api_port` | Integer | `8999` | nein | REST-API des Data Node. |
| `graylog_cluster_datanode_http_port` | Integer | `9200` | nein | OpenSearch HTTP (TLS). |
| `graylog_cluster_datanode_transport_port` | Integer | `9300` | nein | OpenSearch Transport (TLS). |
| `graylog_cluster_input_ports` | list(String) | `[1514/tcp, 1514/udp, 12201/tcp, 12201/udp]` | nein | Zusätzliche Ports für Graylog-Inputs, `"<port>/tcp"` oder `"<port>/udp"`. Der Port muss auch in Graylog als Input konfiguriert sein (`betuxy.toolbox.graylog_setup`). 12201/tcp ist der GELF-TCP-Input, an den `betuxy.toolbox.vector` sendet. |
| `graylog_cluster_server_tls_files` | list(Dict) | `[]` | nein | Dateien für den Graylog-Server-Container, z. B. die Zertifikate eines GELF-TLS-Inputs: `{name: <Dateiname>, src: <Pfad auf dem Controller>}`. Jede wird als Podman-Secret gespeichert und schreibgeschützt (0400, Container-Benutzer `graylog`) unter `<graylog_cluster_server_tls_dir>/<name>` eingebunden. Mit Vault verschlüsselte Dateien werden entschlüsselt. Eine geänderte Datei startet den Server-Container neu. Siehe [Zusammenspiel mit graylog_setup und vector](#zusammenspiel-mit-graylog_setup-und-vector). |
| `graylog_cluster_server_tls_dir` | String | `/etc/graylog/tls` | nein | Verzeichnis dieser Dateien im Container. Der Standard ist der Pfad, den `betuxy.toolbox.graylog_setup` in seinen Inputs verwendet. |
| `graylog_cluster_unprivileged_port_start` | String | `""` | nein | Falls gesetzt, wird `net.ipv4.ip_unprivileged_port_start` gesetzt (z. B. `514` für einen Syslog-Input). Rootless pasta kann darunter liegende Ports nicht binden. |
| `graylog_cluster_manage_sysctl` | Boolean | `true` | nein | Kernel-Parameter verwalten. Nur auf `false` setzen, wo sie nicht geändert werden können, etwa in Test-Containern. |
| `graylog_cluster_vm_max_map_count` | Integer | `262144` | nein | `vm.max_map_count`. Mit einem kleineren Wert startet OpenSearch nicht. |
| `graylog_cluster_password_secret` | String | `""` | **ja** | Gemeinsames Secret aller Server und Data Nodes, ≥ 64 Zeichen (`pwgen -N 1 -s 96`). |
| `graylog_cluster_root_username` | String | `admin` | nein | Admin-Login von Graylog. |
| `graylog_cluster_root_password` | String | `""` | **ja** | Admin-Passwort von Graylog (als SHA-256 in einem Podman-Secret gespeichert). |
| `graylog_cluster_mongodb_admin_user` | String | `admin` | nein | MongoDB-Benutzeradministrator (Rolle `root`). |
| `graylog_cluster_mongodb_admin_password` | String | `""` | **ja** | Dessen Passwort. Wird nur beim Anlegen gesetzt: eine spätere Änderung ist ein manueller Schritt (siehe unten). |
| `graylog_cluster_mongodb_user` | String | `graylog` | nein | MongoDB-Benutzer für Graylog und die Data Nodes (`dbOwner` der Datenbank). |
| `graylog_cluster_mongodb_password` | String | `""` | **ja** | Dessen Passwort. Änderungen werden beim nächsten Lauf übernommen. |
| `graylog_cluster_mongodb_database` | String | `graylog` | nein | MongoDB-Datenbank. |
| `graylog_cluster_mongodb_keyfile` | String | `""` | **ja** | Keyfile des Replica-Sets, 6–1024 Base64-Zeichen (`openssl rand -base64 756`). |
| `graylog_cluster_mongodb_replset_name` | String | `graylog` | nein | Name des Replica-Sets. Nach dem Bootstrap nicht mehr ändern. |
| `graylog_cluster_mongodb_cache_size_gb` | Float | `1` | nein | WiredTiger-Cache (`--wiredTigerCacheSizeGB`), ≥ 0.25. |
| `graylog_cluster_server_heap` | String | `1g` | nein | JVM-Heap des Graylog-Servers. |
| `graylog_cluster_datanode_heap` | String | `2g` | nein | OpenSearch-Heap im Data Node (etwa die Hälfte des dafür vorgesehenen Speichers, ≤ 31g). |
| `graylog_cluster_http_external_uri` | String | `http://<Node-Adresse>:9000/` | nein | URI, unter der Benutzer oder ein Load Balancer die Weboberfläche erreichen. |
| `graylog_cluster_is_leader` | Boolean | `true` auf dem Bootstrap-Node | nein | Statische Leader-Wahl: genau ein Leader. |
| `graylog_cluster_selfsigned_startup` | Boolean | `true` auf dem Bootstrap-Node | nein | Graylog erstellt eine selbstsignierte CA und stellt die Data-Node-Zertifikate selbst aus; die Preflight-Weboberfläche entfällt. |
| `graylog_cluster_server_config_default` | Dict | `{}` | nein | Zusätzliche `graylog.conf`-Einstellungen für **alle** Hosts, Basisebene. |
| `graylog_cluster_server_config` | Dict | `{}` | nein | Hauptebene (`group_vars`). Schlüssel wie in `graylog.conf`, übergeben als `GRAYLOG_<KEY>`. |
| `graylog_cluster_server_config_additional` | Dict | `{}` | nein | Host-Ebene (`host_vars`), wird zuletzt eingemischt. |
| `graylog_cluster_datanode_config_default` | Dict | `{}` | nein | Zusätzliche `datanode.conf`-Einstellungen, Basisebene. |
| `graylog_cluster_datanode_config` | Dict | `{}` | nein | Hauptebene. Schlüssel wie in `datanode.conf`, übergeben als `GRAYLOG_DATANODE_<KEY>`. |
| `graylog_cluster_datanode_config_additional` | Dict | `{}` | nein | Host-Ebene, wird zuletzt eingemischt. |
| `graylog_cluster_wait_retries` | Integer | `60` | nein | Wiederholungen × 5 s beim Warten auf MongoDB, Graylog und die Data Nodes. |
| `graylog_cluster_no_log` | Boolean | `true` | nein | Ausgabe von Tasks mit Zugangsdaten verbergen. Nur zur Fehlersuche auf `false` setzen. |

Die Konfigurations-Dicts können `password_secret`, `root_password_sha2` und `mongodb_uri` nicht setzen. Diese verwaltet die Rolle als Podman-Secrets.

## Was auf einem Node läuft

```
user graylog (linger) ── systemd --user
  graylog.pod                 -> graylog-pod.service      network namespace, pasta, published ports
  ├─ graylog-mongodb.container  -> graylog-mongodb.service  replica set member, keyfile auth, Notify=healthy
  ├─ graylog-datanode.container -> graylog-datanode.service OpenSearch managed by Graylog, TLS
  └─ graylog-server.container   -> graylog-server.service   Graylog server
  graylog-{mongodb,datanode,server}.image   -> *-image.service   pull
  graylog-{mongodb,datanode,server}-data.volume -> *-volume.service named volumes
Podman secrets: graylog-password-secret, graylog-root-password-sha2, graylog-mongodb-uri, graylog-mongodb-keyfile
```

### Rootless Podman, Quadlet und pasta

- **Quadlet** erzeugt aus den Dateien in `~graylog/.config/containers/systemd` systemd-Units, sobald die systemd-Instanz des Benutzers `daemon-reload` ausführt. Die erzeugten Units lassen sich nicht mit `systemctl enable` aktivieren: Der Abschnitt `[Install]` in der Quadlet-Datei hängt sie an `default.target`. Mit aktiviertem **Linger** startet diese Benutzerinstanz beim Booten, ohne dass jemand angemeldet ist.
- Eine Datei, die der Generator nicht parsen kann, wird mit nur einer Logzeile übersprungen. Deshalb prüft die Rolle nach `daemon-reload`, ob alle Units `loaded` sind.
- Jede rootless Quadlet-Unit wartet auf `podman-user-wait-network-online.service`, das bei jedem Start bis zu 90 s lang das `network-online.target` des *Systems* abfragt. Wird dieses Target nie angefordert (Container, Minimalinstallationen), hängt jeder Start oder Neustart 90 s. Die Rolle startet `network-online.target` daher explizit, was auf normalen Hosts nichts bewirkt.
- Podman hat keinen Quadlet-Typ für **Secrets**. Sie liegen im Secret-Store des Benutzers und gelangen als Umgebungsvariablen (`type=env`) in die Container, das MongoDB-Keyfile als eingebundene Datei mit UID 999 und Modus 0400 (`type=mount`). Kein Passwort erscheint in einer Unit-Datei, in `podman inspect` oder auf einer Kommandozeile.
- **pasta** kopiert die Adressen des Hosts in den Netzwerk-Namespace des Pods und leitet die veröffentlichten Ports vom Host weiter. Im Pod ist die Node-Adresse daher dieselbe wie außerhalb. Eine Verbindung zur eigenen Adresse bleibt im Pod, eine Verbindung zu einem anderen Node verlässt ihn über pasta wie eine normale Host-Verbindung. Es gibt keine Bridge, keinen Container-IP-Bereich und keine Firewall-Regeln von Podman. Die Host-Firewall sieht nur die veröffentlichten Ports des Hosts.
- Ports werden auf Pod-Ebene veröffentlicht, innen und außen identisch (`9000:9000`). Ports unter 1024 benötigen `graylog_cluster_unprivileged_port_start`.
- Logs landen im Journal: `journalctl --user -u graylog-server` als Benutzer graylog oder `journalctl _SYSTEMD_USER_UNIT=graylog-server.service` als root.

Nützliche Befehle (als root):

```bash
systemctl --user -M graylog@ status graylog-pod graylog-mongodb graylog-datanode graylog-server
sudo -u graylog XDG_RUNTIME_DIR=/run/user/$(id -u graylog) podman ps --pod
```

## Bootstrap

Beim ersten Lauf (alle Nodes in einem Play) führt die Rolle folgende Schritte aus:

1. Sie startet den Pod auf jedem Node. Data Node und Server versuchen es alle 10 s erneut, bis MongoDB nutzbar ist.
2. Auf dem **Bootstrap-Node** führt sie `templates/mongodb-bootstrap.js.j2` im MongoDB-Container aus. Das Skript wird über stdin übergeben, Zugangsdaten erscheinen also weder in argv noch auf der Platte. Es
   - initialisiert das Replica-Set mit allen Nodes (`replSetInitiate`),
   - legt den MongoDB-Admin über die *Localhost Exception* an (nur möglich, solange kein Benutzer existiert),
   - legt den Graylog-Benutzer an (`dbOwner`).
3. Sie startet den Graylog-Server auf dem Bootstrap-Node mit `selfsigned_startup = true` und `is_leader = true`. Dieser Server erstellt eine selbstsignierte CA und eine Richtlinie zur automatischen Erneuerung nach 30 Tagen in MongoDB. Die Data Nodes erhalten ihre Zertifikate dann automatisch und bilden den OpenSearch-Cluster, ohne Preflight-Weboberfläche.
4. Sie wartet, bis jedes MongoDB-Mitglied PRIMARY oder SECONDARY ist, jeder Graylog-Server `ALIVE` meldet, alle Server im Cluster aufgeführt sind, jeder Data Node `AVAILABLE` ist und der Indexer-Cluster grün oder gelb ist.

Weitere Läufe sind idempotent. Das Bootstrap-Skript greift nur ein, wenn etwas fehlt oder abweicht, etwa ein geändertes `graylog_cluster_mongodb_password`. Konfigurationsänderungen starten nur die betroffenen Container neu, einen Host nach dem anderen.

### Was die Rolle nicht automatisch erledigt

- **Mitgliedschaft im Replica-Set ändern** (Nodes hinzufügen oder entfernen, auch der Ausbau einer Einzelinstanz zum Cluster). Die Rolle warnt, wenn die Mitglieder vom Inventory abweichen. `rs.add()` / `rs.remove()` manuell ausführen und den Data Node hinzufügen. Er tritt über MongoDB bei.
- **Das MongoDB-Admin-Passwort ändern.** Die Rolle kann sich mit dem alten nicht anmelden. Mit `db.changeUserPassword()` ändern und danach die Variable anpassen.
- **Rolling Upgrades mit Zustandsprüfung zwischen den Nodes.** Neustarts laufen pro Task nacheinander (`throttle: 1`); bei Major-Upgrades das Play mit `serial: 1` ausführen und die Upgrade-Hinweise von Graylog beachten.
- **TLS für die Weboberfläche.** Einen Reverse Proxy oder Load Balancer davorschalten und `graylog_cluster_http_external_uri` setzen oder `graylog_cluster_server_config` verwenden (`http_enable_tls`, …).

## Beispielkonfiguration

```yaml
# inventory/hosts.yml - a single instance has exactly one host here
all:
  children:
    graylog_cluster:
      hosts:
        gl-01.example.net:
        gl-02.example.net:
        gl-03.example.net:
```

```yaml
# group_vars/graylog_cluster/main.yml
graylog_cluster_version: "7.2.3"
graylog_cluster_server_heap: 4g
graylog_cluster_datanode_heap: 8g
graylog_cluster_mongodb_cache_size_gb: 2
graylog_cluster_http_external_uri: https://graylog.example.net/
graylog_cluster_input_ports:
  - 12201/udp   # GELF UDP
  - 12201/tcp   # GELF TCP
  - 514/udp     # Syslog
graylog_cluster_unprivileged_port_start: 514
graylog_cluster_server_config:
  root_timezone: Europe/Berlin
  trusted_proxies: 10.0.0.10/32

# group_vars/graylog_cluster/vault.yml (ansible-vault encrypted)
graylog_cluster_password_secret: "<pwgen -N 1 -s 96>"
graylog_cluster_root_password: "<admin password>"
graylog_cluster_mongodb_admin_password: "<random>"
graylog_cluster_mongodb_password: "<random>"
graylog_cluster_mongodb_keyfile: "<openssl rand -base64 756>"
```

```yaml
# host_vars/gl-03.example.net.yml - bigger journal on this node only
graylog_cluster_server_config_additional:
  message_journal_max_size: 20gb
```

```yaml
# site.yml
- name: Graylog cluster
  hosts: graylog_cluster
  become: true
  roles:
    - betuxy.toolbox.graylog_cluster
```

## Zusammenspiel mit graylog_setup und vector

Die drei Rollen teilen sich die Arbeit:

| Rolle | Aufgabe |
|---|---|
| `betuxy.toolbox.graylog_cluster` (diese Rolle) | Betreibt Graylog (Einzelinstanz oder Cluster): Podman, Benutzer, MongoDB, Data Node, Server, veröffentlichte Ports, Zertifikatsdateien im Container. |
| [`betuxy.toolbox.graylog_setup`](graylog_setup.md) | Konfiguriert das laufende Graylog über seine API: Inputs, Index-Sets, Streams, Pipelines, Alerts, Dashboards. Erstellt die PKI für TLS/mTLS auf dem Controller (`files/cert/`). |
| [`betuxy.toolbox.vector`](vector.md) | Sendet die Logs jedes Hosts als GELF über TCP (optional TLS/mTLS) an `vector_graylog_host`:`vector_graylog_port`. |

Was übereinstimmen muss, und die Standardwerte, die das bereits tun:

| | graylog_cluster | graylog_setup | vector |
|---|---|---|---|
| GELF-TCP-Port | `12201/tcp` in `graylog_cluster_input_ports` | Input `port: 12201` (Standard-Input) | `vector_graylog_port: 12201` |
| Ziel | jeder Node lauscht (Inputs sind global) | – | `vector_graylog_host`: der einzelne Node oder ein TCP-Load-Balancer / Round-Robin-DNS-Name des Clusters |
| API | `graylog_cluster_http_port: 9000` auf allen Interfaces | `graylog_api_url`: ein Node oder der Load Balancer | – |
| TLS-Dateien | `graylog_cluster_server_tls_files` → `/etc/graylog/tls/` | erstellt `files/cert/*`, Input `tls_*_file: /etc/graylog/tls/...`, `graylog_tls_deploy_to_host: false` | `vector_graylog_ca_src`, `vector_graylog_client_*_src` aus `files/cert/` |

**Cluster-Ziel für Vector.** Der `socket`-Sink von Vector verbindet sich mit einer Adresse. Entweder einen TCP-Load-Balancer (Layer 4) vor Port 12201 aller Nodes setzen oder einen DNS-Namen mit einem Record pro Node verwenden; Vector löst ihn bei jedem Neuaufbau der Verbindung erneut auf. TLS durchreichen (nicht am Load Balancer terminieren) und den Load-Balancer-/DNS-Namen in `pki_server_sans` von `betuxy.toolbox.graylog_setup` aufnehmen, weil Vector ihn gegen das Server-Zertifikat prüft.

### GELF ohne TLS (Standard)

```yaml
# site.yml
- name: Graylog
  hosts: graylog_cluster
  become: true
  roles:
    - betuxy.toolbox.graylog_cluster

# graylog_setup runs its tasks on the controller (delegate_to: localhost):
# no become, or Ansible would sudo on the controller.
- name: Graylog configuration
  hosts: graylog_cluster
  roles:
    - betuxy.toolbox.graylog_setup        # default input: GELF TCP 12201

- name: Log shipping
  hosts: all:!graylog_cluster
  become: true
  roles:
    - betuxy.toolbox.vector               # vector_graylog_host: graylog.example.net
```

### GELF mit TLS / mTLS

Die Zertifikate müssen auf dem Controller liegen, **bevor** diese Rolle läuft, weil sie sie in den Container einbindet. `betuxy.toolbox.graylog_setup` erstellt sie in `tasks/certs.yml`, wofür kein laufendes Graylog nötig ist:

```yaml
# group_vars/graylog_cluster/tls.yml
graylog_tls_deploy_to_host: false          # graylog_setup: nothing to copy to the host
pki_server_sans:                           # graylog_setup: names Vector connects to
  - DNS:graylog.example.net                # load balancer / round-robin DNS
  - DNS:gl-01.example.net
  - DNS:gl-02.example.net
  - DNS:gl-03.example.net
graylog_cluster_server_tls_files:
  - { name: server.pem, src: "{{ playbook_dir }}/files/cert/graylog-server.crt" }
  - { name: server.key, src: "{{ playbook_dir }}/files/cert/graylog-server.key" }
  - { name: ca.pem,     src: "{{ playbook_dir }}/files/cert/graylog-ca.pem" }
graylog_inputs:
  - title: "Vector GELF TLS"
    port: 12201
    tls_cert_file: /etc/graylog/tls/server.pem
    tls_key_file: /etc/graylog/tls/server.key
    tls_client_ca_file: /etc/graylog/tls/ca.pem   # omit for TLS without client certificates
```

```yaml
# site.yml
- name: Graylog PKI (controller, no Graylog needed)
  hosts: graylog_cluster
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
  roles:
    - betuxy.toolbox.graylog_setup

- name: Log shipping
  hosts: all:!graylog_cluster
  become: true
  vars:
    vector_graylog_host: graylog.example.net
    vector_graylog_tls: true
    vector_graylog_ca_src: "{{ playbook_dir }}/files/cert/graylog-ca.pem"
    vector_graylog_client_cert_src: "{{ playbook_dir }}/files/cert/vector-client.crt"
    vector_graylog_client_key_src: "{{ playbook_dir }}/files/cert/vector-client.key"
  roles:
    - betuxy.toolbox.vector
```

## Tests

```bash
source ../../ansible-venv/bin/activate   # from roles/graylog_cluster
molecule test
```

Das Standardszenario startet einen echten 3-Node-Cluster auf Debian 13 in Podman-Containern, mit verschachteltem rootless Podman. Es benötigt etwa 6 GB RAM und `vm.max_map_count >= 262144` auf dem Rechner, auf dem Molecule läuft, weil der Parameter keinem Namespace zugeordnet ist.

## Weiterführende Links

- [Graylog Data Node](https://go2docs.graylog.org/current/downloading_and_installing_graylog/data_node_installation.htm) und [Server-Konfiguration](https://go2docs.graylog.org/current/setting_up_graylog/server.conf.htm)
- [podman-systemd.unit(5)](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html) (Quadlet), [pasta(1)](https://passt.top/builds/latest/web/passt.1.html)
- [MongoDB: Replica-Set mit Keyfile-Authentifizierung](https://www.mongodb.com/docs/manual/tutorial/deploy-replica-set-with-keyfile-access-control/)
- [Collection containers.podman](https://docs.ansible.com/ansible/latest/collections/containers/podman/index.html)

## Abhängigkeiten

Keine.

## Lizenz

MIT-0

## Autor

betuxy
