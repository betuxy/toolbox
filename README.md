# Ansible Collection: betuxy.toolbox

*[Deutsche Dokumentation](docs/de/README.md)*

A collection of Ansible roles and plugins for running self-hosted Linux infrastructure.
Each role can be used on its own. Roles that belong together are grouped by topic and have
defaults that fit each other.

## Contents

### Logging

A complete logging platform with Graylog and Vector.
Start with the [logging stack guide](docs/en/graylog-stack.md).

| Role | Description | Target systems |
|---|---|---|
| [`graylog_cluster`](roles/graylog_cluster/README.md) | Graylog as a single instance or cluster in rootless Podman | Debian 13+ |
| [`graylog_setup`](roles/graylog_setup/README.md) | Graylog configuration as code: inputs, streams, alerts, dashboards, PKI for TLS/mTLS | runs on the controller |
| [`vector`](roles/vector/README.md) | Log shipping with Vector: parses and masks logs, sends them to Graylog | Debian 13+ |

### Virtualization

Proxmox VE as code.

| Role | Description | Target systems |
|---|---|---|
| [`proxmox`](roles/proxmox/README.md) | Renders Proxmox VE resources defined in YAML to OpenTofu files: datacenter, permissions, nodes, SDN, storage, VMs, containers | runs on the controller |

### Plugins

| Plugin | Type | Description | Used by |
|---|---|---|---|
| `graylog_object` | Module | Manages Graylog objects through the REST API | `graylog_setup` |
| `vector_merge_by_name` | Filter | Merges layered lists of objects by their `name` | `vector` |
| `vector_resolve_presets` | Filter | Resolves and validates log presets | `vector` |

## Installation

Requires ansible-core 2.20 or later. Collections this one depends on are installed automatically.

```bash
ansible-galaxy collection install git+https://github.com/betuxy/toolbox.git
```

Or in a `requirements.yml`:

```yaml
collections:
  - name: https://github.com/betuxy/toolbox.git
    type: git
    version: main
```

## Usage

Address roles and plugins by their full name, `betuxy.toolbox.<name>`:

```yaml
- name: Ship logs to Graylog
  hosts: all
  become: true
  roles:
    - role: betuxy.toolbox.vector
      vars:
        vector_customer: acme
        vector_graylog_host: graylog.example.net
```

Requirements, variables and examples are described in the README of each role.

## Documentation

All documentation is available in [English](docs/en/README.md) and [German](docs/de/README.md).
Changes are listed in the [changelog](CHANGELOG.md).

## Development

```bash
uv venv --python 3.12 ansible-venv
source ansible-venv/bin/activate
uv pip install -r requirements.txt

ansible-lint
yamllint .
cd roles/<role-name> && molecule test   # roles with a molecule/ directory
```

Conventions for roles, plugins, tests and documentation, including the steps for adding a role, are in
[SKILL.md](SKILL.md). Coding agents load it through `CLAUDE.md` or `AGENTS.md`.

## License

[MIT-0](LICENSE)
