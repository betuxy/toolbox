# Ansible Role: betuxy.toolbox.graylog_cluster

*[Deutsche Version](../../docs/de/roles/graylog_cluster.md)*

Sets up and bootstraps Graylog as a **single instance** (one node) or a **cluster** (an odd number of nodes ≥ 3), depending only on the size of the inventory group. Each node runs Graylog server, Graylog Data Node and a MongoDB replica set member in a **rootless Podman pod** under the unprivileged user `graylog`. Every Podman resource is a **Quadlet** file, and networking is **pasta**, so no bridge, veth or nftables rules are created.

## Requirements

- Debian 13 (trixie) or later with systemd. Quadlet and pasta need Podman 5 or later.
- All nodes in one inventory group (`graylog_cluster_group`): **one node** for a single instance or an **odd number ≥ 3** for a cluster, and **all of them in the same play**. Two nodes are refused (no MongoDB majority if one fails). A single instance still runs a one-member replica set, so it can be grown into a cluster later (see [What the role does not do automatically](#what-the-role-does-not-do-automatically)). Don't use `--limit` to a subset: bootstrap and checks need the whole cluster.
- The play runs as root (`become: true`). `sudo` must be installed: tasks for the unprivileged user use `become_user`.
- Collections `containers.podman` (≥ 1.19) and `ansible.posix` (dependencies of this collection, both part of the `ansible` package).
- The nodes reach each other on the ports listed below. Use FQDNs as node addresses; they end up in the Data Node certificates.
- Secrets stored in Ansible Vault (see the variables marked *required*).

## Role Variables

| Variable | type | default | required | description |
|----------|------|---------|----------|-------------|
| `graylog_cluster_group` | String | `graylog_cluster` | no | Inventory group with all cluster nodes. |
| `graylog_cluster_bootstrap_node` | String | first host of the group | no | Node that initiates the replica set, creates the MongoDB users, is the static Graylog leader and creates the Data Node CA. |
| `graylog_cluster_node_address` | String | `ansible_host` or `inventory_hostname` | no | Address the *other* nodes use to reach this node (MongoDB member, Data Node hostname, Graylog publish URI). Set per host. |
| `graylog_cluster_node_name` | String | `inventory_hostname_short` | no | Unique node name (OpenSearch node name of the Data Node). |
| `graylog_cluster_user` | String | `graylog` | no | Unprivileged user that owns pod, containers and data. |
| `graylog_cluster_user_home` | String | `/var/home/graylog` | no | Its home directory, created with the user (missing parent directories too). Quadlets: `~/.config/containers/systemd`; images, volumes and secrets: `~/.local/share/containers`. |
| `graylog_cluster_user_shell` | String | `/bin/bash` | no | Login shell of the user. With bash, `~/.bashrc` gets the helpers `gl-status`, `gl-logs` and `gl-help` (use `sudo -iu graylog`). `/usr/sbin/nologin` forbids interactive use. |
| `graylog_cluster_user_tasks_max` | String | `infinity` | no | `TasksMax` of the user's slice (all its processes and threads). systemd's default of 33 % is too low for two JVMs on small hosts and causes `unable to create native thread`. Each container keeps its own pids limit (2048). |
| `graylog_cluster_version` | String | `7.2.3` | no | Graylog version, used for both server and Data Node (must be identical). |
| `graylog_cluster_server_image` | String | `docker.io/graylog/graylog:<version>` | no | Graylog server image. |
| `graylog_cluster_datanode_image` | String | `docker.io/graylog/graylog-datanode:<version>` | no | Graylog Data Node image. |
| `graylog_cluster_mongodb_image` | String | `docker.io/library/mongo:8.0.40` | no | MongoDB image. |
| `graylog_cluster_http_port` | Integer | `9000` | no | Graylog web interface / REST API. |
| `graylog_cluster_mongodb_port` | Integer | `27017` | no | MongoDB. |
| `graylog_cluster_datanode_api_port` | Integer | `8999` | no | Data Node REST API. |
| `graylog_cluster_datanode_http_port` | Integer | `9200` | no | OpenSearch HTTP (TLS). |
| `graylog_cluster_datanode_transport_port` | Integer | `9300` | no | OpenSearch transport (TLS). |
| `graylog_cluster_input_ports` | list(String) | `[1514/tcp, 1514/udp, 12201/tcp, 12201/udp]` | no | Extra ports for Graylog inputs, `"<port>/tcp"` or `"<port>/udp"`. The port must also be configured as an input in Graylog (`betuxy.toolbox.graylog_setup`). 12201/tcp is the GELF TCP input `betuxy.toolbox.vector` sends to. |
| `graylog_cluster_server_tls_files` | list(Dict) | `[]` | no | Files for the Graylog server container, e.g. the certificates of a GELF TLS input: `{name: <file name>, src: <path on the controller>}`. Each is stored as a Podman secret and mounted read-only (0400, container user `graylog`) at `<graylog_cluster_server_tls_dir>/<name>`. Vault-encrypted files are decrypted. A changed file restarts the server container. See [Working with betuxy.toolbox.graylog_setup and betuxy.toolbox.vector](#working-with-betuxytoolboxgraylog_setup-and-betuxytoolboxvector). |
| `graylog_cluster_server_tls_dir` | String | `/etc/graylog/tls` | no | Directory of these files inside the container. The default is the path `betuxy.toolbox.graylog_setup` uses in its inputs. |
| `graylog_cluster_unprivileged_port_start` | String | `""` | no | If set, sets `net.ipv4.ip_unprivileged_port_start` (e.g. `514` for a syslog input). Rootless pasta can't bind ports below it. |
| `graylog_cluster_manage_sysctl` | Boolean | `true` | no | Manage the kernel parameters. Set to `false` only where they can't be changed, such as test containers. |
| `graylog_cluster_vm_max_map_count` | Integer | `262144` | no | `vm.max_map_count`. OpenSearch refuses to start with less. |
| `graylog_cluster_password_secret` | String | `""` | **yes** | Shared secret of all servers and Data Nodes, ≥ 64 characters (`pwgen -N 1 -s 96`). |
| `graylog_cluster_root_username` | String | `admin` | no | Graylog admin login. |
| `graylog_cluster_root_password` | String | `""` | **yes** | Graylog admin password (stored as SHA-256 in a Podman secret). |
| `graylog_cluster_mongodb_admin_user` | String | `admin` | no | MongoDB user administrator (role `root`). |
| `graylog_cluster_mongodb_admin_password` | String | `""` | **yes** | Its password. Only set on creation: changing it later is a manual step (see below). |
| `graylog_cluster_mongodb_user` | String | `graylog` | no | MongoDB user for Graylog and the Data Nodes (`dbOwner` on the database). |
| `graylog_cluster_mongodb_password` | String | `""` | **yes** | Its password. Changes are applied on the next run. |
| `graylog_cluster_mongodb_database` | String | `graylog` | no | MongoDB database. |
| `graylog_cluster_mongodb_keyfile` | String | `""` | **yes** | Replica set keyfile, 6–1024 base64 characters (`openssl rand -base64 756`). |
| `graylog_cluster_mongodb_replset_name` | String | `graylog` | no | Replica set name. Don't change it after bootstrap. |
| `graylog_cluster_mongodb_cache_size_gb` | Float | `1` | no | WiredTiger cache (`--wiredTigerCacheSizeGB`), ≥ 0.25. |
| `graylog_cluster_server_heap` | String | `1g` | no | JVM heap of the Graylog server. |
| `graylog_cluster_datanode_heap` | String | `2g` | no | OpenSearch heap in the Data Node (about half the memory meant for it, ≤ 31g). |
| `graylog_cluster_http_external_uri` | String | `http://<node address>:9000/` | no | URI users or a load balancer use to reach the web interface. |
| `graylog_cluster_is_leader` | Boolean | `true` on the bootstrap node | no | Static leader election: exactly one leader. |
| `graylog_cluster_selfsigned_startup` | Boolean | `true` on the bootstrap node | no | Graylog creates a self-signed CA and provisions the Data Node certificates itself, skipping the preflight web interface. |
| `graylog_cluster_server_config_default` | Dict | `{}` | no | Extra `graylog.conf` settings for **all** hosts, base layer. |
| `graylog_cluster_server_config` | Dict | `{}` | no | Main layer (`group_vars`). Keys as in `graylog.conf`, passed as `GRAYLOG_<KEY>`. |
| `graylog_cluster_server_config_additional` | Dict | `{}` | no | Host layer (`host_vars`), merged last. |
| `graylog_cluster_datanode_config_default` | Dict | `{}` | no | Extra `datanode.conf` settings, base layer. |
| `graylog_cluster_datanode_config` | Dict | `{}` | no | Main layer. Keys as in `datanode.conf`, passed as `GRAYLOG_DATANODE_<KEY>`. |
| `graylog_cluster_datanode_config_additional` | Dict | `{}` | no | Host layer, merged last. |
| `graylog_cluster_wait_retries` | Integer | `60` | no | Retries × 5 s when waiting for MongoDB, Graylog and the Data Nodes. |
| `graylog_cluster_no_log` | Boolean | `true` | no | Hide output of tasks that handle credentials. Set to `false` only for debugging. |

The config dicts can't set `password_secret`, `root_password_sha2` or `mongodb_uri`. The role manages those as Podman secrets.

## What runs on a node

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

### Rootless Podman, Quadlet and pasta

- **Quadlet** turns the files in `~graylog/.config/containers/systemd` into systemd units when the user's systemd instance runs `daemon-reload`. You can't `systemctl enable` the generated units: the `[Install]` section in the Quadlet file wires them into `default.target`. With **linger** enabled, that user instance starts at boot without anyone logged in.
- A file the generator can't parse gets skipped with only a log line, so the role checks after `daemon-reload` that all units are `loaded`.
- Every rootless Quadlet unit waits for `podman-user-wait-network-online.service`, which polls the *system* `network-online.target` for up to 90 s on every start. If nothing ever pulls that target in (containers, minimal installs), every start or restart hangs 90 s. The role therefore starts `network-online.target` explicitly, which is a no-op on normal hosts.
- Podman has no Quadlet type for **secrets**. They live in the user's secret store and reach the containers as environment variables (`type=env`) or, for the MongoDB keyfile, as a file mount with uid 999 and mode 0400 (`type=mount`). No password appears in a unit file, in `podman inspect` or on a command line.
- **pasta** copies the host's addresses into the pod's network namespace and forwards the published ports from the host. Inside the pod, the node address is therefore the same as outside. A connection to the node's own address stays inside the pod, and a connection to another node leaves through pasta like a normal host connection. There's no bridge, no container IP range and no firewall rules from Podman. Your host firewall only sees the published ports on the host.
- Ports are published at the pod level, identical inside and outside (`9000:9000`). Ports below 1024 need `graylog_cluster_unprivileged_port_start`.
- Logs go to the journal: `journalctl --user -u graylog-server` as user graylog, or `journalctl _SYSTEMD_USER_UNIT=graylog-server.service` as root.

Handy commands (as root):

```bash
systemctl --user -M graylog@ status graylog-pod graylog-mongodb graylog-datanode graylog-server
sudo -u graylog XDG_RUNTIME_DIR=/run/user/$(id -u graylog) podman ps --pod
```

## Bootstrapping

On the first run (all nodes in one play), the role:

1. Starts the pod on every node. Data Node and server retry every 10 s until MongoDB is usable.
2. On the **bootstrap node**, runs `templates/mongodb-bootstrap.js.j2` inside the MongoDB container. The script is passed via stdin, so credentials never touch argv or disk. It:
   - initiates the replica set with all nodes (`replSetInitiate`),
   - creates the MongoDB admin user through the *localhost exception* (only possible while no user exists),
   - creates the Graylog user (`dbOwner`).
3. Starts the Graylog server on the bootstrap node with `selfsigned_startup = true` and `is_leader = true`. That server creates a self-signed CA and a 30-day automatic renewal policy in MongoDB. The Data Nodes then get their certificates automatically and form the OpenSearch cluster, with no preflight web interface.
4. Waits until every MongoDB member is PRIMARY or SECONDARY, every Graylog server reports `ALIVE`, all servers are listed in the cluster, every Data Node is `AVAILABLE`, and the indexer cluster is green or yellow.

Later runs are idempotent. The bootstrap script only acts when something is missing or differs, such as a changed `graylog_cluster_mongodb_password`. Configuration changes restart only the affected containers, one host at a time.

### What the role does not do automatically

- **Changing replica set membership** (adding or removing nodes, also growing a single instance into a cluster). The role warns if the replica set members differ from the inventory. Use `rs.add()` / `rs.remove()` manually and add the Data Node. It joins via MongoDB.
- **Changing the MongoDB admin password.** The role can't log in with the old one. Change it with `db.changeUserPassword()` and then update the variable.
- **Rolling upgrades with health gates between nodes.** Restarts are serialized per task (`throttle: 1`), but for major upgrades run the play with `serial: 1` and follow the Graylog upgrade notes.
- **TLS for the web interface.** Put a reverse proxy or load balancer in front and set `graylog_cluster_http_external_uri`, or use `graylog_cluster_server_config` (`http_enable_tls`, …).

## Example Configuration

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

## Working with betuxy.toolbox.graylog_setup and betuxy.toolbox.vector

The three roles split the work:

| Role | Does |
|---|---|
| `betuxy.toolbox.graylog_cluster` (this role) | Runs Graylog (single instance or cluster): Podman, user, MongoDB, Data Node, server, published ports, certificate files in the container. |
| [`betuxy.toolbox.graylog_setup`](../graylog_setup/README.md) | Configures the running Graylog through its API: inputs, index sets, streams, pipelines, alerts, dashboards. Creates the PKI for TLS/mTLS on the controller (`files/cert/`). |
| [`betuxy.toolbox.vector`](../vector/README.md) | Ships logs from every host as GELF over TCP (optionally TLS/mTLS) to `vector_graylog_host`:`vector_graylog_port`. |

What has to match, and the defaults that already do:

| | graylog_cluster | graylog_setup | vector |
|---|---|---|---|
| GELF TCP port | `12201/tcp` in `graylog_cluster_input_ports` | input `port: 12201` (default input) | `vector_graylog_port: 12201` |
| Target | every node listens (inputs are global) | – | `vector_graylog_host`: the single node, or a TCP load balancer / round-robin DNS name of the cluster |
| API | `graylog_cluster_http_port: 9000` on all interfaces | `graylog_api_url`: a node or the load balancer | – |
| TLS files | `graylog_cluster_server_tls_files` → `/etc/graylog/tls/` | creates `files/cert/*`, input `tls_*_file: /etc/graylog/tls/...`, `graylog_tls_deploy_to_host: false` | `vector_graylog_ca_src`, `vector_graylog_client_*_src` from `files/cert/` |

**Cluster target for Vector.** Vector's `socket` sink connects to one address. Put a TCP (layer 4) load balancer in front of port 12201 of all nodes, or use a DNS name with one record per node; Vector resolves it again on every reconnect. With TLS, pass it through (don't terminate it on the load balancer) and add the load balancer / DNS name to `pki_server_sans` of `betuxy.toolbox.graylog_setup`, because Vector checks it against the server certificate.

### Plain GELF (defaults)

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

### GELF with TLS / mTLS

The certificates must exist on the controller **before** this role runs, because it mounts them into the container. `betuxy.toolbox.graylog_setup` creates them in `tasks/certs.yml`, which needs no running Graylog:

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

## Testing

```bash
source ../../ansible-venv/bin/activate   # from roles/graylog_cluster
molecule test
```

The default scenario starts a real 3-node cluster on Debian 13 in Podman containers, with nested rootless Podman. It needs about 6 GB RAM, and `vm.max_map_count >= 262144` on the machine running Molecule, because the parameter isn't namespaced.

## Further Reading

- [Graylog Data Node](https://go2docs.graylog.org/current/downloading_and_installing_graylog/data_node_installation.htm) and [server configuration settings](https://go2docs.graylog.org/current/setting_up_graylog/server.conf.htm)
- [podman-systemd.unit(5)](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html) (Quadlet), [pasta(1)](https://passt.top/builds/latest/web/passt.1.html)
- [MongoDB: Deploy a self-managed replica set with keyfile authentication](https://www.mongodb.com/docs/manual/tutorial/deploy-replica-set-with-keyfile-access-control/)
- [containers.podman collection](https://docs.ansible.com/ansible/latest/collections/containers/podman/index.html)

## Dependencies

None.

## License

MIT-0

## Author Information

betuxy
