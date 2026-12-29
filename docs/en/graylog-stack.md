# Graylog logging stack

*[Deutsche Version](../de/graylog-stack.md)*

Three Ansible roles that together give you a complete, self-hosted logging platform:

| Role | Runs on | Does |
|---|---|---|
| [`betuxy.toolbox.graylog_cluster`](../../roles/graylog_cluster/README.md) | the Graylog node(s) | Runs Graylog as a **single instance** or a **cluster** (MongoDB replica set, Graylog Data Node, Graylog server) in rootless Podman under the user `graylog`. Every Podman resource is a Quadlet file, networking is pasta. |
| [`betuxy.toolbox.graylog_setup`](../../roles/graylog_setup/README.md) | the controller (against the Graylog API) | Configures the running Graylog: inputs, index sets, streams, pipelines, alerts, dashboards (Terraform/OpenTofu + Views API). Creates the PKI for TLS/mTLS. |
| [`betuxy.toolbox.vector`](../../roles/vector/README.md) | every host whose logs you want | Installs Vector, parses logs with presets (journald, nginx, Apache, MariaDB, …), masks personal data and secrets, and ships everything as GELF over TCP (optionally TLS/mTLS) to Graylog. |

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

The defaults of the three roles are aligned with each other: GELF TCP on **12201**, certificates under **`/etc/graylog/tls/`** inside the Graylog container, the PKI in **`files/cert/`** of the playbook directory, and the field names Vector produces are the ones the streams, alerts and dashboards of `graylog_setup` use.

---

## Contents

- [Requirements](#requirements)
- [Directory layout and installation](#directory-layout-and-installation)
- [Ports and firewall](#ports-and-firewall)
- [Fresh setup, step by step](#fresh-setup-step-by-step)
- [Variables for a fresh setup](#variables-for-a-fresh-setup)
- [Example 1: single instance, plain GELF](#example-1-single-instance-plain-gelf)
- [Example 2: three-node cluster, load balancer, mTLS](#example-2-three-node-cluster-load-balancer-mtls)
- [Day-2 operations](#day-2-operations)
- [Things to know](#things-to-know)
- [Testing](#testing)

---

## Requirements

**Controller** (where you run `ansible-playbook`)

- ansible-core 2.20 (`requirements.txt` of the collection pins it, together with ansible-lint and Molecule).
- Collections: `containers.podman` ≥ 1.19, `ansible.posix`, `community.general` (terraform module), `community.crypto` (PKI). They are installed with this collection.
- **OpenTofu or Terraform** for `betuxy.toolbox.graylog_setup`. With OpenTofu the role fetches the Graylog provider from its GitHub release, because it is not in the OpenTofu registry (see the role's README).
- Network access to the Graylog API (port 9000) of a node or the load balancer.

**Graylog nodes**

- **Debian 13 (trixie) or later** with systemd.
- **1 node** (single instance) or an **odd number ≥ 3** (cluster). Two nodes are refused: MongoDB would have no majority if one fails.
- Memory: about **8 GB RAM per node** with the default heaps (Graylog server 1 GB, OpenSearch in the Data Node 2 GB, MongoDB cache 1 GB, plus page cache). Increase the heaps for real log volume.
- Outbound access to `docker.io` (images).
- Names the nodes use to reach each other (FQDNs recommended: they end up in the Data Node certificates).

**Log hosts**

- Debian 13 (trixie) or later with systemd, amd64/arm64/armhf.
- Outbound HTTPS to `apt.vector.dev` and `install.datadoghq.com` (packages and signing key).
- Host names in the form `<env>-<role>-<nn>` (e.g. `prod-web-01`), or set `vector_env` / `vector_role` explicitly.

---

## Directory layout and installation

The roles are part of the collection `betuxy.toolbox`:

```
betuxy/toolbox/
├── docs/{en,de}/                documentation (this file)
├── plugins/                     module graylog_object, filters of the vector role
└── roles/
    ├── graylog_cluster/
    ├── graylog_setup/
    └── vector/
```

Install it on the controller:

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

A playbook project then typically looks like this:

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

`files/terraform/terraform.tfstate` is the memory of `graylog_setup`: without it, the next run tries to create every object again. Keep it in version control (it contains no secrets beyond what is in the inventory, but treat it as sensitive) or back it up.

---

## Ports and firewall

| Port | Proto | From | To | Purpose |
|---|---|---|---|---|
| 12201 | TCP | log hosts / load balancer | every Graylog node | GELF TCP input (Vector) |
| 9000 | TCP | users, load balancer, controller, **other Graylog nodes** | every Graylog node | web interface and REST API (nodes talk to each other here) |
| 27017 | TCP | other Graylog nodes | every Graylog node | MongoDB replica set |
| 8999 | TCP | other Graylog nodes | every Graylog node | Data Node REST API |
| 9200, 9300 | TCP | other Graylog nodes | every Graylog node | OpenSearch HTTP / transport (TLS) |
| 1514, 12201 | TCP/UDP | optional senders | every Graylog node | additional default input ports (syslog, GELF UDP), only used if you create inputs for them |

All ports are published on all interfaces of the nodes (rootless pasta, no Podman bridge). Restrict them with a host or network firewall. Port 9000 must stay reachable between the nodes: each Graylog server publishes `http://<node address>:9000/` to the others.

---

## Fresh setup, step by step

1. **Inventory/GroupVars:** put the Graylog node(s) in the group `graylog_cluster` via inventory **OR** a group_vars file and all log hosts anywhere (they get `betuxy.toolbox.vector` through `all`).
2. **Secrets:** create `group_vars/graylog_cluster/vault.yml` with the five secrets of `graylog_cluster` (see [Variables](#variables-for-a-fresh-setup)) and encrypt it with `ansible-vault encrypt`.
3. **Graylog settings:** `group_vars/graylog_cluster/main.yml` with sizing, external URI, and the API login for `graylog_setup` (the same admin as `graylog_cluster_root_password`).
4. **Vector settings:** `group_vars/all/vector.yml` with `vector_customer` and the Graylog target (`vector_graylog_host`: the single node, or the load balancer / DNS name of the cluster).
5. **TLS (optional, recommended):** set the TLS variables of all three roles (example 2). The certificates are created in the first play of `site.yml`.
6. **Run:** `ansible-playbook site.yml --ask-vault-pass`. The plays run in this order:
   1. *(TLS only)* PKI on the controller: `graylog_setup` `tasks_from: certs.yml` - needs no running Graylog.
   2. `graylog_cluster` on the Graylog node(s), with `become`. Bootstraps MongoDB, the Data Node CA and the Graylog cluster on the first run.
   3. `graylog_setup` in **its own play without `become`** (its tasks run on the controller).
   4. `vector` on the log hosts, with `become`.
7. **Check:** log in at `graylog_cluster_http_external_uri` as `admin`, open *System → Inputs* (input running on every node), *Streams → Heartbeat* (one heartbeat per host per minute), and the dashboards.

Later runs are idempotent: `graylog_cluster` restarts only what changed, one node at a time; `graylog_setup` only applies Terraform changes; `vector` validates its configuration before it reloads.

---

## Variables for a fresh setup

Only what you have to (or almost always want to) set. Everything else has defaults that fit together; see each role's README for the full list.

### betuxy.toolbox.graylog_cluster (group `graylog_cluster`)

| Variable | Required | Example / how to create | Notes |
|---|---|---|---|
| `graylog_cluster_password_secret` | **yes** (vault) | `pwgen -N 1 -s 96` | ≥ 64 characters, shared by all nodes |
| `graylog_cluster_root_password` | **yes** (vault) | `pwgen -N 1 -s 24` | password of the `admin` login |
| `graylog_cluster_mongodb_admin_password` | **yes** (vault) | `pwgen -N 1 -s 32` | MongoDB `root` user; can't be changed by the role later |
| `graylog_cluster_mongodb_password` | **yes** (vault) | `pwgen -N 1 -s 32` | MongoDB user of Graylog |
| `graylog_cluster_mongodb_keyfile` | **yes** (vault) | `openssl rand -base64 756` | replica set member authentication |
| `graylog_cluster_node_address` | recommended (host_vars) | `gl-01.example.net` | how the *other* nodes reach this one; default `ansible_host` |
| `graylog_cluster_http_external_uri` | recommended | `https://graylog.example.net/` | URL users open (reverse proxy / load balancer) |
| `graylog_cluster_server_heap` / `graylog_cluster_datanode_heap` / `graylog_cluster_mongodb_cache_size_gb` | recommended | `4g` / `8g` / `2` | sizing; Data Node heap = half its memory, ≤ 31g |
| `graylog_cluster_server_tls_files` | with TLS | see example 2 | mounts `files/cert/*` to `/etc/graylog/tls/` in the container |

### betuxy.toolbox.graylog_setup (same hosts, own play)

| Variable | Required | Example | Notes |
|---|---|---|---|
| `graylog_api_user` | **yes** | `admin` | |
| `graylog_api_password` | **yes** | `"{{ graylog_cluster_root_password }}"` | reuse the vaulted admin password |
| `graylog_api_url` | no | `http://gl-01.example.net:9000/api` | default: first host of the play |
| `graylog_heartbeat_hosts` | recommended | `"{{ groups['all'] \| difference(['localhost']) }}"` | one "host went silent" alert per host; default **every host in the inventory**, so limit it to the hosts that run Vector |
| `graylog_inputs` | no | see example 2 | default: one global GELF TCP input on 12201 without TLS |
| `graylog_tls_deploy_to_host` | with TLS | `false` | the cluster role mounts the files instead |
| `pki_server_sans` | with TLS + LB/DNS | `[DNS:graylog.example.net, DNS:gl-01…]` | names Vector connects to; default: all hosts of the play |
| `graylog_vault_encrypt_keys` | recommended with TLS | `true` | vault-encrypts the private keys in `files/cert/` |
| `graylog_notifications`, `graylog_notify` | recommended | see example 2 | where alerts go, per priority (empty = alerts only visible in Graylog). `config` is the Graylog notification config, e.g. `{url: ...}` for `http`, `{email_recipients: [...], sender: ...}` for `email` |
| `graylog_backup_hosts`, `graylog_sender_ips` | optional | | backup alerts, anti-spoofing pipeline |

### betuxy.toolbox.vector (log hosts)

| Variable | Required | Example | Notes |
|---|---|---|---|
| `vector_customer` | **yes** | `acme` | field `customer` on every event |
| `vector_graylog_host` | **yes** | `graylog.example.net` | single node, or load balancer / round-robin DNS name of the cluster |
| `vector_graylog_port` | no | `12201` | default matches the other roles |
| `vector_env`, `vector_role` | if host names don't follow `<env>-<role>-<nn>` | `prod`, `web` | `vector_env` must be one of `prod, test, dev, int, internal` |
| `vector_presets` | recommended | `[{name: nginx_access}, {name: php_fpm}]` | `journald` is always on |
| `vector_graylog_tls`, `vector_graylog_ca_src` | with TLS | `true`, `files/cert/graylog-ca.pem` | |
| `vector_graylog_client_cert_src`, `vector_graylog_client_key_src` | with mTLS | `files/cert/vector-client.crt` / `.key` | the input then only accepts hosts with this certificate |

---

## Example 1: single instance, plain GELF

One Graylog host, logs without TLS (internal network).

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

## Example 2: three-node cluster, load balancer, mTLS

Three Graylog nodes behind a TCP load balancer `graylog.example.net` (port 12201 for GELF, 443 → 9000 for the web interface). Vector authenticates with a client certificate; the input rejects every connection without one.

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

Load balancer (HAProxy). GELF must be **TCP mode** and TLS must be **passed through**, so Graylog sees the client certificate:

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

Without a load balancer, give `graylog.example.net` one A/AAAA record per node (round-robin DNS). Vector resolves the name again on every reconnect, so a failed node is skipped after its connection breaks; until then events wait in Vector's disk buffer.

---

## Day-2 operations

| Task | How |
|---|---|
| Add a log host | add it to the inventory (and to `graylog_heartbeat_hosts`), run `site.yml --limit <host>,graylog_cluster` or just the Vector play for that host and `graylog_setup` once for its heartbeat alert |
| Change streams, alerts, dashboards | edit the `graylog_setup` variables, run the "Graylog configuration" play; Terraform shows and applies only the difference |
| Renew certificates | `ansible-playbook site.yml -t certs_renew`, then run the whole `site.yml`: the cluster role restarts the server containers with the new files, Vector gets the new CA/client certificate |
| Graylog upgrade | set `graylog_cluster_version` (server and Data Node must match); for major versions run the Graylog play with `serial: 1` and follow the Graylog upgrade notes |
| Vector upgrade | set `vector_version`; the package is on `hold` otherwise |
| Read logs on a Graylog node | `sudo -iu graylog`, then `gl-status`, `gl-logs server -f`, `gl-logs datanode --since '1 hour ago'`, `gl-help` |
| Grow a single instance into a cluster | not automatic: add the nodes, `rs.add()` them in MongoDB, then run the role with all nodes (see the cluster role's README) |

---

## Things to know

- **`graylog_setup` needs its own play without `become`.** Its tasks run on the controller (`delegate_to: localhost`); with `become` Ansible would try `sudo` there.
- **Keep `files/terraform/`.** It holds the Terraform state; losing it means duplicate objects on the next run.
- **Graylog object titles are German** (`Datenbank`, `Host verstummt: <host>`, …). They are data in Graylog: renaming them recreates the objects (stream IDs and alert history are lost). Override the lists before the first run if you want other titles.
- **Heartbeat alerts:** by default `graylog_heartbeat_hosts` is every host in the inventory, including hosts without Vector, which would alert forever. Set it to the Vector hosts.
- **Vector on the Graylog nodes themselves** works, but Graylog records `169.254.1.2` as sender IP (`gl2_remote_ip`) for connections a node makes to itself (rootless pasta networking). Leave those nodes out of `graylog_sender_ips` checks.
- **mTLS client certificate:** `graylog_setup` creates one shared `vector-client.crt`. Every host with it can send as any host name; combine it with `graylog_sender_ips` (anti-spoofing pipeline) if that matters to you.
- **Two Graylog nodes are refused** by `graylog_cluster`, and replica set membership is never changed automatically.
- **OpenTofu:** the Graylog provider is fetched from GitHub releases (`graylog_tf_provider_github_version`, default 0.5.11) and verified against its `SHA256SUMS`. Keep that version within `graylog_tf_provider_version` (`~> 0.5`).

---

## Testing

- **`betuxy.toolbox.graylog_cluster`:** `molecule test` starts a real 3-node cluster in Podman containers (about 6 GB RAM, `vm.max_map_count ≥ 262144` on the host). `tests/proxmox/` contains a lab on Proxmox VMs that runs the **whole stack** in the order of example 2 (PKI, cluster, `graylog_setup` with OpenTofu, Vector with mTLS, verification), for the cluster (`inventory.yml`) and a single instance (`inventory-single.yml`):
  Adapt the IP addresses and Proxmox settings (`inventory*.yml`, `group_vars/`), create an SSH key `.ssh/lab_ed25519` and put the five vault variables of `graylog_cluster` into `secrets.yml` first. The lab also needs the collection `community.proxmox`.
  ```bash
  cd roles/graylog_cluster/tests/proxmox
  export PROXMOX_TOKEN_SECRET=...
  ansible-playbook provision.yml      # clone VMs, cloud-init, snapshot "clean"
  ansible-playbook pki.yml site.yml setup.yml vector.yml verify.yml
  ansible-playbook rollback.yml       # back to "clean"
  ansible-playbook teardown.yml       # delete the VMs
  ```
- **`betuxy.toolbox.vector`:** `molecule test` (Debian 13).
- **`betuxy.toolbox.graylog_setup`:** no Molecule scenario; tested through the Proxmox lab above.
