# Ansible Role: betuxy.toolbox.graylog_setup

*[Deutsche Version](../../docs/de/roles/graylog_setup.md)*

**Graylog 7.x as code** with the Terraform/OpenTofu provider [**`Ultrafenrir/graylog`**](https://registry.terraform.io/providers/Ultrafenrir/graylog/latest/docs).

This role configures a running Graylog (single instance or cluster) through its API.

* **No custom REST code for the core objects:** uses the community-maintained Go provider by Ultrafenrir (compatible with **Graylog 5.x, 6.x and 7.2**). Dashboards still use the bundled `graylog_object` module (Views API).
* **Declarative, with state:** full state tracking (`terraform.tfstate`), drift detection and clean deletions.
* **Counterpart of [`betuxy.toolbox.vector`](../vector/README.md)**, the logging agent role.

---

## Requirements

* On the controller: **Terraform or OpenTofu** (`terraform` is used if both are in `PATH`), collections `community.general` (terraform module) and `community.crypto` (PKI).
* **OpenTofu:** the provider is only published in the Terraform registry, not in `registry.opentofu.org` (and the Terraform registry's terms limit it to Terraform). With `tofu` the role therefore downloads the provider from its [GitHub release](https://github.com/Ultrafenrir/terraform-provider-graylog/releases), verifies it against the release's `SHA256SUMS` and runs `tofu init -plugin-dir`. Controller platforms: linux/darwin, amd64/arm64.
* The Graylog API reachable from the controller (`graylog_api_url`) and an admin login.

---

## How it works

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

## Working with `betuxy.toolbox.graylog_cluster` and `betuxy.toolbox.vector`

| Role | Does |
|---|---|
| [`betuxy.toolbox.graylog_cluster`](../graylog_cluster/README.md) | Runs Graylog (single instance or cluster) in rootless Podman, publishes the ports and mounts the certificates into the container. |
| `betuxy.toolbox.graylog_setup` (this role) | Configures the running Graylog through the API and creates the PKI on the controller. |
| [`betuxy.toolbox.vector`](../vector/README.md) | Ships the logs of every host as GELF over TCP to `vector_graylog_host`:`vector_graylog_port`. |

The defaults fit together without changes: GELF TCP on **12201** (the default input here, `12201/tcp` in `graylog_cluster_input_ports`, `vector_graylog_port: 12201`). Inputs are **global**, so they run on every cluster node.

* **API:** the tasks run on the controller (`delegate_to: localhost`). `graylog_api_url` therefore defaults to the `ansible_host` of the first host in the play (the single instance or a cluster node); a load balancer works too. Run the role in **its own play without `become`**, otherwise Ansible tries to `sudo` on the controller.
* **Cluster:** by default the server certificate's SANs contain all hosts of the play. If Vector connects to a load balancer or round-robin DNS name, set `pki_server_sans` to the full list including that name.
* **Certificates in the container:** with `betuxy.toolbox.graylog_cluster` set `graylog_tls_deploy_to_host: false`. The cluster role mounts the files from `files/cert/` into the container at `/etc/graylog/tls/` (`graylog_cluster_server_tls_files`), so the input paths below stay the same. The certificates must exist **before** `betuxy.toolbox.graylog_cluster` runs: `tasks_from: certs.yml` needs no running Graylog. Full example: [betuxy.toolbox.graylog_cluster README](../graylog_cluster/README.md#working-with-betuxytoolboxgraylog_setup-and-betuxytoolboxvector).

What this role sets up for the logs [`betuxy.toolbox.vector`](../vector/README.md) delivers:

* **Inputs:** GELF TCP (port 12201, default input without TLS), optionally with TLS / mTLS client certificate checks.
* **Streams:** 10 standard streams for web (Apache, nginx), DB (MariaDB), system (journald, fail2ban), mail, Docker/Podman and security.
* **Alerting:** 29 ready-made alert conditions (e.g. OOM kills, SSH brute force, 5xx peaks, Galera desync, disk full).
* **Dashboards:** 6 standard dashboards (Web, Security, DB, System & maintenance, Mail, Apps & containers) through the native Graylog 7 Views API.
* **Heartbeat monitoring:** an alert per host when the heartbeat `betuxy.toolbox.vector` sends every minute stops.

The titles of streams, alerts and dashboards are German (e.g. `Datenbank`, `Host verstummt: <host>`). They are data in Graylog, not documentation: Terraform resource names are derived from them and old dashboards are pruned by title, so renaming them recreates the objects (stream IDs and alert history are lost). Override the lists in your inventory if you want other titles on a new installation.

---

## Built-in PKI (TLS / mTLS)

The role contains a PKI generator (`tasks/certs.yml`) that runs before Terraform:

* **On the controller (`graylog_pki_dir`, default `files/cert/`):** creates an internal root CA (`graylog-ca.pem`), the server certificate (`graylog-server.crt` with SANs) and the client certificate (`vector-client.crt` for mTLS).
* **Vault protection (optional):** with `graylog_vault_encrypt_keys: true` all private keys (`.key`) on the controller are encrypted with Ansible Vault. Keys that are already encrypted are decrypted for the run and encrypted again.
* **Deploy to the Graylog host:** copies the server certificates to `/etc/graylog/tls/` on the Graylog host (`graylog_tls_deploy_to_host`; off with `betuxy.toolbox.graylog_cluster`, which puts them into the container).
* **For `betuxy.toolbox.vector`:** CA and client certificate in `files/cert/` are used by [`betuxy.toolbox.vector`](../vector/README.md) for mTLS.

### Commands and renewal (force / renew)

* **Normal run (idempotent, creates only what is missing):**
  runs automatically with `ansible-playbook site.yml` (or only this part with `-t certs`).
* **Force new certificates (even if they exist):**
  ```bash
  # by tag:
  ansible-playbook site.yml -t certs_renew

  # OR by extra var:
  ansible-playbook site.yml -t certs -e pki_force=true
  ```

### GELF input with TLS

In `host_vars/<graylog-host>/graylog.yml` (or `group_vars` of the cluster):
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

## Usage

### Minimal playbook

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

## Configuration

| Variable | Default | Description |
|---|---|---|
| `graylog_api_url` | `http://<ansible_host>:9000/api` | REST API endpoint, reachable from the controller (node or load balancer) |
| `graylog_api_user` | `""` | Admin user or API token |
| `graylog_api_password` | `""` | Password / `token` |
| `graylog_api_validate_certs` | `true` | Verify the API certificate (https) |
| `graylog_api_ca_path` | `""` | Own CA for the API (https) |
| `graylog_tf_dir` | `{{ playbook_dir }}/files/terraform` | Directory for the generated `.tf` files and the state |
| `graylog_tf_provider_source` | `Ultrafenrir/graylog` | Terraform provider source |
| `graylog_tf_provider_version` | `~> 0.5` | Provider version |
| `graylog_tf_binary_path` | `""` | `terraform` / `tofu` binary; empty = search `PATH` (terraform first, then tofu) |
| `graylog_tf_provider_from_github` | `auto` | Install the provider from its GitHub release (`auto` = only with tofu, `true`, `false`) |
| `graylog_tf_provider_github_repo` | `Ultrafenrir/terraform-provider-graylog` | GitHub repository of the provider |
| `graylog_tf_provider_github_version` | `0.5.11` | Release used from GitHub (must match `graylog_tf_provider_version`) |
| `graylog_inputs` | GELF TCP 12201 | Inputs to create (default: one global GELF TCP input without TLS) |
| `graylog_generate_certs` | `true` | Run the PKI generator (`tasks/certs.yml`) |
| `graylog_vault_encrypt_keys` | `false` | Encrypt the private keys on the controller with Ansible Vault |
| `graylog_pki_dir` | `{{ playbook_dir }}/files/cert` | PKI directory on the controller |
| `graylog_tls_dir_host` | `/etc/graylog/tls` | Certificate directory on the Graylog host |
| `graylog_tls_deploy_to_host` | `true` | Copy the certificates to `graylog_tls_dir_host`. With `betuxy.toolbox.graylog_cluster`: `false` |
| `pki_server_sans` | `[]` | SANs of the server certificate; empty = all hosts of the play + `localhost`/`127.0.0.1` |
| `graylog_notifications` | `[]` | Notifications: `{title, type, config, description}`. `type`: `email`, `http`, `slack` (mapped to Graylog's `*-notification-v1`) or a full Graylog type name; `config`: the Graylog notification config, e.g. `{url: "https://hooks.example.net/graylog"}` |
| `graylog_notify` | `{high: [], medium: [], low: []}` | Notification titles per alert priority; an alert can override them with its own `notifications` list |
| `graylog_index_sets` | *(4 sets)* | `security`, `web-access`, `apps`, `heartbeat` |
| `graylog_streams` | *(10 streams)* | Predefined streams matching [`betuxy.toolbox.vector`](../vector/README.md) |
| `graylog_alerts` | *(29 alerts)* | OOM, 5xx, disk full, Galera, SSH brute force etc. |
| `graylog_dashboards` | *(6 dashboards)* | Web, Security, DB, System & maintenance, Mail, Apps |
| `graylog_sender_ips` | `{}` | IP-to-host-name mapping for the anti-spoofing check |
| `pki_organization` | `Graylog` | Organization (O) in the CA and client certificate. Changing it reissues existing certificates |

## Dependencies

No role dependencies. Collections: `community.general`, `community.crypto`.

## License

MIT-0

## Author Information

betuxy
