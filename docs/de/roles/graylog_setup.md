# Ansible-Rolle: betuxy.toolbox.graylog_setup

*[English version](../../../roles/graylog_setup/README.md)*

**Graylog 7.x als Code** mit dem Terraform-/OpenTofu-Provider [**`Ultrafenrir/graylog`**](https://registry.terraform.io/providers/Ultrafenrir/graylog/latest/docs).

Diese Rolle konfiguriert ein laufendes Graylog (Einzelinstanz oder Cluster) über seine API.

* **Kein eigener REST-Code für die Kernobjekte:** verwendet den von der Community gepflegten Go-Provider von Ultrafenrir (kompatibel mit **Graylog 5.x, 6.x und 7.2**). Dashboards nutzen weiterhin das mitgelieferte Modul `graylog_object` (Views-API).
* **Deklarativ, mit State:** vollständige Zustandsverfolgung (`terraform.tfstate`), Erkennung von Abweichungen und saubere Löschungen.
* **Gegenstück zu [`betuxy.toolbox.vector`](vector.md)**, der Rolle für den Logging-Agenten.

---

## Voraussetzungen

* Auf dem Controller: **Terraform oder OpenTofu** (`terraform` hat Vorrang, wenn beide im `PATH` liegen), Collections `community.general` (Terraform-Modul) und `community.crypto` (PKI).
* **OpenTofu:** Der Provider ist nur in der Terraform-Registry veröffentlicht, nicht in `registry.opentofu.org` (und die Nutzungsbedingungen der Terraform-Registry beschränken sie auf Terraform). Mit `tofu` lädt die Rolle den Provider daher aus seinem [GitHub-Release](https://github.com/Ultrafenrir/terraform-provider-graylog/releases), prüft ihn gegen die `SHA256SUMS` des Releases und führt `tofu init -plugin-dir` aus. Plattformen des Controllers: linux/darwin, amd64/arm64.
* Die Graylog-API ist vom Controller aus erreichbar (`graylog_api_url`), und ein Admin-Login ist vorhanden.

---

## Funktionsweise

```
Ansible variables (group_vars/defaults)
         │
         ▼
Templates (.tf.j2) in {{ graylog_tf_dir }}
   ├── main.tf           (provider Ultrafenrir/graylog)
   ├── inputs.tf         (GELF TCP, optionally TLS / mTLS, for betuxy.toolbox.vector)
   ├── index_sets.tf     (security, web-access, apps, heartbeat)
   ├── streams.tf        (Security, Web, DB, Mail, System ...)
   ├── pipelines.tf      (anti-spoofing: sender IP against host name)
   ├── notifications.tf  (webhooks, mail, Slack)
   └── alerts.tf         (29 standard alerts + heartbeat alert per host)
         │
         ▼
terraform apply (community.general.terraform, terraform or tofu)
         │
         ▼
Graylog 7.2 REST API
```

---

## Zusammenspiel mit `graylog_cluster` und `vector`

| Rolle | Aufgabe |
|---|---|
| [`betuxy.toolbox.graylog_cluster`](graylog_cluster.md) | Betreibt Graylog (Einzelinstanz oder Cluster) in rootless Podman, veröffentlicht die Ports und bindet die Zertifikate in den Container ein. |
| `betuxy.toolbox.graylog_setup` (diese Rolle) | Konfiguriert das laufende Graylog über die API und erstellt die PKI auf dem Controller. |
| [`betuxy.toolbox.vector`](vector.md) | Sendet die Logs jedes Hosts als GELF über TCP an `vector_graylog_host`:`vector_graylog_port`. |

Die Standardwerte passen ohne Änderung zusammen: GELF TCP auf **12201** (der Standard-Input hier, `12201/tcp` in `graylog_cluster_input_ports`, `vector_graylog_port: 12201`). Inputs sind **global**, laufen also auf jedem Cluster-Node.

* **API:** Die Tasks laufen auf dem Controller (`delegate_to: localhost`). `graylog_api_url` zeigt deshalb standardmäßig auf den `ansible_host` des ersten Hosts im Play (die Einzelinstanz oder ein Cluster-Node); ein Load Balancer funktioniert ebenfalls. Die Rolle in einem **eigenen Play ohne `become`** ausführen, sonst versucht Ansible `sudo` auf dem Controller.
* **Cluster:** Standardmäßig enthalten die SANs des Server-Zertifikats alle Hosts des Plays. Verbindet sich Vector mit einem Load Balancer oder Round-Robin-DNS-Namen, muss `pki_server_sans` die vollständige Liste einschließlich dieses Namens enthalten.
* **Zertifikate im Container:** Mit `betuxy.toolbox.graylog_cluster` gehört `graylog_tls_deploy_to_host: false` dazu. Die Cluster-Rolle bindet die Dateien aus `files/cert/` im Container unter `/etc/graylog/tls/` ein (`graylog_cluster_server_tls_files`), die Input-Pfade unten bleiben also gleich. Die Zertifikate müssen existieren, **bevor** `betuxy.toolbox.graylog_cluster` läuft: `tasks_from: certs.yml` braucht kein laufendes Graylog. Vollständiges Beispiel: [Dokumentation von graylog_cluster](graylog_cluster.md#zusammenspiel-mit-graylog_setup-und-vector).

Was diese Rolle für die Logs von [`betuxy.toolbox.vector`](vector.md) einrichtet:

* **Inputs:** GELF TCP (Port 12201, Standard-Input ohne TLS), optional mit TLS / mTLS-Prüfung der Client-Zertifikate.
* **Streams:** 10 Standard-Streams für Web (Apache, nginx), Datenbank (MariaDB), System (journald, fail2ban), Mail, Docker/Podman und Security.
* **Alarmierung:** 29 fertige Alert-Bedingungen (z. B. OOM-Kills, SSH-Brute-Force, 5xx-Häufungen, Galera nicht synchron, Platte voll).
* **Dashboards:** 6 Standard-Dashboards (Web, Security, Datenbank, System und Wartung, Mail, Apps und Container) über die native Views-API von Graylog 7.
* **Heartbeat-Überwachung:** ein Alert pro Host, wenn der Heartbeat ausbleibt, den `betuxy.toolbox.vector` jede Minute sendet.

Die Titel der Streams, Alerts und Dashboards sind deutsch (z. B. `Datenbank`, `Host verstummt: <host>`). Sie sind Daten in Graylog, keine Dokumentation: Terraform-Ressourcennamen werden daraus abgeleitet und alte Dashboards anhand des Titels entfernt. Umbenennen legt die Objekte also neu an (Stream-IDs und Alert-Historie gehen verloren). Wer in einer neuen Installation andere Titel möchte, überschreibt die Listen im Inventory.

---

## Integrierte PKI (TLS / mTLS)

Die Rolle enthält einen PKI-Generator (`tasks/certs.yml`), der vor Terraform läuft:

* **Auf dem Controller (`graylog_pki_dir`, Standard `files/cert/`):** erstellt eine interne Root-CA (`graylog-ca.pem`), das Server-Zertifikat (`graylog-server.crt` mit SANs) und das Client-Zertifikat (`vector-client.crt` für mTLS).
* **Schutz durch Vault (optional):** Mit `graylog_vault_encrypt_keys: true` werden alle privaten Schlüssel (`.key`) auf dem Controller mit Ansible Vault verschlüsselt. Bereits verschlüsselte Schlüssel werden für den Lauf entschlüsselt und danach wieder verschlüsselt.
* **Verteilung auf den Graylog-Host:** kopiert die Server-Zertifikate nach `/etc/graylog/tls/` auf dem Graylog-Host (`graylog_tls_deploy_to_host`; aus bei `betuxy.toolbox.graylog_cluster`, das sie in den Container einbindet).
* **Für `betuxy.toolbox.vector`:** CA und Client-Zertifikat in `files/cert/` nutzt [`betuxy.toolbox.vector`](vector.md) für mTLS.

### Befehle und Erneuerung

* **Normaler Lauf (idempotent, erstellt nur Fehlendes):**
  läuft automatisch mit `ansible-playbook site.yml` (oder nur dieser Teil mit `-t certs`).
* **Neue Zertifikate erzwingen (auch wenn sie existieren):**
  ```bash
  # by tag:
  ansible-playbook site.yml -t certs_renew

  # OR by extra var:
  ansible-playbook site.yml -t certs -e pki_force=true
  ```

### GELF-Input mit TLS

In `host_vars/<graylog-host>/graylog.yml` (oder den `group_vars` des Clusters):
```yaml
graylog_inputs:
  - title: "Vector GELF TLS"
    type: "org.graylog2.inputs.gelf.tcp.GELFTCPInput"   # default
    port: 12201
    tls_cert_file: "/etc/graylog/tls/server.pem"   # TLS is enabled when set
    tls_key_file: "/etc/graylog/tls/server.key"
    tls_client_ca_file: "/etc/graylog/tls/ca.pem"  # mTLS: Vector must present a client certificate
```

---

## Verwendung

### Minimales Playbook

```yaml
- name: Configure Graylog 7.2 with Terraform
  hosts: graylog_cluster
  gather_facts: false
  vars:
    graylog_api_url: "http://log-01.example.net:9000/api"
    graylog_api_user: "admin"
    graylog_api_password: "{{ vault_graylog_admin_password }}"

    # GELF input with mTLS for betuxy.toolbox.vector
    graylog_inputs:
      - title: "Vector GELF TLS"
        port: 12201
        tls_cert_file: "/etc/graylog/tls/server.pem"
        tls_key_file: "/etc/graylog/tls/server.key"
        tls_client_ca_file: "/etc/graylog/tls/ca.pem"

    # daily backup monitoring
    graylog_backup_hosts: "{{ groups['db'] | default([]) }}"
  roles:
    - betuxy.toolbox.graylog_setup
```

---

## Konfiguration

| Variable | Standard | Beschreibung |
|---|---|---|
| `graylog_api_url` | `http://<ansible_host>:9000/api` | REST-API-Endpunkt, vom Controller aus erreichbar (Node oder Load Balancer) |
| `graylog_api_user` | `""` | Admin-Benutzer oder API-Token |
| `graylog_api_password` | `""` | Passwort / `token` |
| `graylog_api_validate_certs` | `true` | Zertifikat der API prüfen (https) |
| `graylog_api_ca_path` | `""` | Eigene CA für die API (https) |
| `graylog_tf_dir` | `{{ playbook_dir }}/files/terraform` | Verzeichnis für die erzeugten `.tf`-Dateien und den State |
| `graylog_tf_provider_source` | `Ultrafenrir/graylog` | Quelle des Terraform-Providers |
| `graylog_tf_provider_version` | `~> 0.5` | Version des Providers |
| `graylog_tf_binary_path` | `""` | Binary `terraform` / `tofu`; leer = Suche im `PATH` (erst terraform, dann tofu) |
| `graylog_tf_provider_from_github` | `auto` | Provider aus dem GitHub-Release installieren (`auto` = nur mit tofu, `true`, `false`) |
| `graylog_tf_provider_github_repo` | `Ultrafenrir/terraform-provider-graylog` | GitHub-Repository des Providers |
| `graylog_tf_provider_github_version` | `0.5.11` | Von GitHub verwendetes Release (muss zu `graylog_tf_provider_version` passen) |
| `graylog_inputs` | GELF TCP 12201 | Anzulegende Inputs (Standard: ein globaler GELF-TCP-Input ohne TLS) |
| `graylog_generate_certs` | `true` | PKI-Generator ausführen (`tasks/certs.yml`) |
| `graylog_vault_encrypt_keys` | `false` | Private Schlüssel auf dem Controller mit Ansible Vault verschlüsseln |
| `graylog_pki_dir` | `{{ playbook_dir }}/files/cert` | PKI-Verzeichnis auf dem Controller |
| `graylog_tls_dir_host` | `/etc/graylog/tls` | Zertifikatsverzeichnis auf dem Graylog-Host |
| `graylog_tls_deploy_to_host` | `true` | Zertifikate nach `graylog_tls_dir_host` kopieren. Mit `betuxy.toolbox.graylog_cluster`: `false` |
| `pki_server_sans` | `[]` | SANs des Server-Zertifikats; leer = alle Hosts des Plays + `localhost`/`127.0.0.1` |
| `graylog_notifications` | `[]` | Benachrichtigungen: `{title, type, config, description}`. `type`: `email`, `http`, `slack` (wird auf `*-notification-v1` von Graylog abgebildet) oder ein vollständiger Graylog-Typname; `config`: die Graylog-Notification-Konfiguration, z. B. `{url: "https://hooks.example.net/graylog"}` |
| `graylog_notify` | `{high: [], medium: [], low: []}` | Titel der Benachrichtigungen je Alert-Priorität; ein Alert kann sie mit einer eigenen Liste `notifications` überschreiben |
| `graylog_index_sets` | *(4 Sets)* | `security`, `web-access`, `apps`, `heartbeat` |
| `graylog_streams` | *(10 Streams)* | Vordefinierte Streams passend zu [`betuxy.toolbox.vector`](vector.md) |
| `graylog_alerts` | *(29 Alerts)* | OOM, 5xx, Platte voll, Galera, SSH-Brute-Force usw. |
| `graylog_dashboards` | *(6 Dashboards)* | Web, Security, Datenbank, System und Wartung, Mail, Apps |
| `graylog_sender_ips` | `{}` | Zuordnung von IP zu Hostname für die Anti-Spoofing-Prüfung |
| `pki_organization` | `Graylog` | Organisation (O) im CA- und Client-Zertifikat. Eine Änderung stellt bestehende Zertifikate neu aus |

## Abhängigkeiten

Keine Rollenabhängigkeiten. Collections: `community.general`, `community.crypto`.

## Lizenz

MIT-0

## Autor

betuxy
