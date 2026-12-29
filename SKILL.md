---
name: betuxy-toolbox
description: Conventions for the Ansible collection betuxy.toolbox. Use whenever creating, extending, refactoring or reviewing a role, plugin, module, playbook, Jinja2 template, role variables, molecule tests or documentation in this repository, even for small changes. Covers the collection layout, environment and tooling, task and variable naming, layered variables, templates, testing, and the English and German documentation.
---

# betuxy.toolbox

Guidance for coding agents such as Claude Code or OpenCode when working on this Ansible collection.
All paths and commands are relative to the collection root, the directory that contains `galaxy.yml`.

Some existing roles predate these conventions and differ in places. Follow the conventions in new
code, but do not refactor existing roles unless asked.

## Guiding principle: simple beats complicated

Someone who knows Ansible, but not this role, must be able to open a file, understand it and change it.

- Prefer the plain, slightly longer solution over the clever, generic one.
- Keep things where people look for them: values in `defaults/`, output in `templates/`, steps in `tasks/`.
- Use what Ansible and its collections already offer before writing code.
- Build only what was asked for. Delete empty files and unused scaffolding.

## Environment

All tooling runs inside the local virtual environment. Activate it before running any command:

```bash
source ansible-venv/bin/activate
```

The venv is excluded from git (`ansible-venv/.gitignore` contains `*`). To recreate it:

```bash
uv venv --python 3.12 ansible-venv
source ansible-venv/bin/activate
uv pip install -r requirements.txt
```

If `uv` is not available, install it first (macOS and Linux):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Key tools

`requirements.txt` pins the versions of all tools: `ansible-core`, `ansible` (the full collection bundle), `ansible-lint`, `molecule`, `yamllint` and `black`.

### Project ansible.cfg

A minimal `ansible.cfg` must exist at the collection root. Ansible reads exactly one config file, so it keeps settings from `~/.ansible.cfg`, such as `vault_password_file`, from applying:

```ini
[defaults]
```

### Common commands

Run these from the collection root:

```bash
ansible-lint                                # lint the whole collection
ansible-lint roles/<role-name>/             # lint one role
yamllint roles/<role-name>/                 # check YAML style
black plugins/                              # format Python files
ansible-doc -t module betuxy.toolbox.<name> # check module documentation
ansible-galaxy collection build --output-path /tmp   # test build
```

Molecule looks for its scenarios in the current directory, so it runs inside the role. The subshell keeps you in the collection root:

```bash
(cd roles/<role-name> && molecule test)                      # full test
(cd roles/<role-name> && molecule test -s <scenario-name>)   # one scenario
(cd roles/<role-name> && molecule converge)                  # create and apply, keep the instance
(cd roles/<role-name> && molecule verify)                    # run only the checks
```

### Using the working copy

Ansible finds `betuxy.toolbox` only below a directory named `ansible_collections`. To run playbooks against the working copy, link it into one:

```bash
mkdir -p ~/dev/ansible_collections/betuxy
ln -s "$PWD" ~/dev/ansible_collections/betuxy/toolbox
export ANSIBLE_COLLECTIONS_PATH=~/dev
```

- Molecule installs a copy of the collection into `~/.ansible/collections`. Other playbooks may pick up that copy, which gets outdated.
- Parallel Molecule runs overwrite each other's copy and fail. Give each run its own `ANSIBLE_HOME`.
- Before running Molecule, check with `podman ps -a` and `podman volume ls` that no existing container or volume uses the names in `molecule.yml`. Molecule destroys them.

## Role or playbook?

- Write a role only when the logic is substantial. If a task occurs rarely or once, or the role would contain only three or four tasks, write a playbook or a standalone task file.
- Roles are developed on a branch, never directly on `main`.
- Scaffold new roles with `ansible-galaxy role init --init-path roles <role-name>`, then delete what stays empty.
- Role names contain only lowercase letters, digits and underscores.

### Scope and dependencies

- A role contains only tasks for its own concern: `cron` configures only cron jobs, `openvpn` does not configure the network stack.
- Declare dependencies on other roles under `dependencies` in `meta/main.yml`, with their full name, instead of embedding their tasks.
- Declare collections a role needs under `dependencies` in `galaxy.yml`, not per role.
- When a new edge case arises, adapt the role instead of writing a workaround in a project.

## Structure

```
galaxy.yml                version, collection dependencies, build_ignore
README.md                 contents of the collection
CHANGELOG.md
SKILL.md                  this file, loaded through CLAUDE.md and AGENTS.md
requirements.txt          pinned tools
meta/runtime.yml          supported ansible-core versions
plugins/filter/           filter plugins of all roles
plugins/modules/          modules of all roles
docs/en/  docs/de/        documentation
roles/<role-name>/
  README.md
  defaults/main.yml       every configurable variable
  vars/main.yml           internal values
  tasks/main.yml
  tasks/00-checks.yml
  tasks/01-install.yml
  tasks/02-configure.yml
  handlers/main.yml
  templates/
  files/
  meta/main.yml
  molecule/default/       molecule.yml, converge.yml, verify.yml
```

- Collections ignore `library/` and `filter_plugins/` inside a role. Plugins always go into `plugins/`.
- Always use the full name `betuxy.toolbox.<name>` for roles, modules and filters, also within the collection.
- There is one `.gitignore`, `.yamllint`, `.ansible-lint` and `requirements.txt`, at the collection root.
- `ansible-galaxy collection build` does not read `.gitignore`. Whatever must not be published, such as generated keys, secrets or state files, has to be in `.gitignore` **and** in `build_ignore` in `galaxy.yml`.

### Adding a role

1. Create the role with tests and its `README.md`.
2. Add it to the contents table in the root `README.md`, under a fitting topic. Create a new topic if none fits.
3. Write the German documentation and update both indexes (see [Documentation](#documentation)).
4. Add new collection dependencies to `galaxy.yml` and an entry to `CHANGELOG.md`.

### This repository is public

- No names of companies, customers or people, and no internal host names or addresses, not even in examples, comments or tests.
- Use `example.net`, `example.com`, `192.0.2.0/24` and `acme` as placeholders.
- Never commit keys, certificates, state files or real inventories.

## Tasks

Task files have a numeric prefix that sets the execution order. `tasks/main.yml` only imports them, with `ansible.builtin.import_tasks`:

| File | Purpose |
|---|---|
| `00-checks.yml` | Pre-flight assertions, loading of OS variables, merging of variable layers |
| `01-install.yml` | Package installation. Leave it out if nothing is installed |
| `02-configure.yml` | Service configuration and all other setup after the installation |

- Every task has a name, imports included. It starts with the file name: `01-install | Install packages`. In `main.yml` write `Main | ...`, because ansible-lint expects a capital letter there.
- Separate tasks with a blank line.
- Use fully qualified names and the most specific modern module: `ansible.builtin.systemd_service`, not `ansible.builtin.service`.
- Tasks with `ansible.builtin.apt` always set `update_cache: true` and `cache_valid_time: 3600`.
- Tasks are idempotent: running the role again changes nothing.
- If the role also removes what is no longer configured, it only touches files it created itself.
- Validate configuration files before they go live, where the software supports it (`validate:` in `ansible.builtin.template`). Restart or reload services through handlers.
- Failed checks tell the user how to fix the problem (`fail_msg`).
- Never assume the playbook ran `gather_facts: true`. Gather a needed fact first, guarded so that it does nothing if the fact is already there:

```yaml
- name: 00-checks | Gather service_mgr fact if not already present
  ansible.builtin.setup:
    gather_subset: service_mgr
  when: ansible_facts['service_mgr'] is not defined
```

- Access facts through `ansible_facts['...']`, not as top-level variables like `ansible_distribution`.

### Supported systems

Debian 13 and newer. Do not add support, tests or variables for older releases or other distributions unless asked.

```yaml
- name: 00-checks | Assert supported OS
  ansible.builtin.assert:
    that:
      - ansible_facts['distribution'] == "Debian"
      - ansible_facts['distribution_major_version'] | int >= 13
    fail_msg: "This role supports Debian 13 and later only."
```

If major versions need different values, put them in one `vars/` file per version and load it in `00-checks.yml`. Do not spread version conditions over tasks and templates.

## Variables

- Do not hardcode values in tasks or templates. Use variables with sensible defaults in `defaults/main.yml`, grouped and with short comments.
- Prefix every variable with the role name (`nginx_port`, `nginx_user`). Pick a role name that keeps the prefix short: `systemd`, not `systemd_units`, so that variables read `systemd_services`.
- Prefix internal variables, such as registered results, with an underscore: `register: _nginx_config_test`.
- Use `snake_case`: descriptive enough to be unambiguous, concise enough to avoid noise.
- Never write secrets to the repository. Use Ansible Vault or the environment, set `no_log: true` where they could be printed, and document it.

### Make the YAML easy to write

The YAML is edited far more often than the role, so optimise it for the person writing it.

- An entry needs only its name and what differs from the defaults.
- Use short, clear keys. Do not copy an awkward structure of the target software.
- Split distinct kinds of things into separate, typed variables (`systemd_services`, `systemd_timers`) instead of one catch-all variable.
- Nest what belongs to a single entry below that entry, instead of repeating its name in another variable.
- Where entries refer to each other, use the plain `name`.

### Lists of objects, not dicts keyed by name

Lists are easier to loop over and avoid surprises when Ansible merges dicts. Every entry has a `name` or a similar identifying field:

```yaml
systemd_services:
  - name: myapp
    sections:
      Service:
        ExecStart: /usr/bin/myapp
```

not:

```yaml
systemd_services:
  myapp:
    sections:
      Service:
        ExecStart: /usr/bin/myapp
```

### Layered variables

When a variable has to be combined from `group_vars` and `host_vars` without one replacing the other, define three layers of the same shape:

- `<var>_default`: base layer, normally empty. Only for values that apply to every host with the role.
- `<var>`: main layer, for `group_vars`.
- `<var>_additional`: additional layer, for `host_vars`, merged last.

Merge them in this order in `00-checks.yml` into an internal `_<var>`, so that later layers override matching entries. Tasks and templates only use `_<var>`. Add layers where they are needed, not to every variable by habit.

For dicts, use `combine(recursive=True)`. For lists of objects, use `community.general.lists_mergeby`, which is part of the `ansible` bundle. It silently drops entries without the key, so check for that first:

```yaml
- name: 00-checks | Assert every service has a name
  ansible.builtin.assert:
    that: item.name is defined
    fail_msg: "Every entry in systemd_services needs a name."
  loop: "{{ systemd_services_default + systemd_services + systemd_services_additional }}"

- name: 00-checks | Merge service layers
  ansible.builtin.set_fact:
    _systemd_services: >-
      {{ [systemd_services_default, systemd_services, systemd_services_additional]
         | community.general.lists_mergeby('name', recursive=true) }}
```

The result is sorted by name. If the order of the entries matters, use `betuxy.toolbox.vector_merge_by_name`, which keeps it and fails on entries without a valid name (`a-z0-9_`).

### Custom plugins

Write a plugin only when built-in and collection plugins cannot do the job, or when the same complicated Jinja would be repeated in several places. Filters belong in `plugins/filter/`, modules in `plugins/modules/`. All roles share these directories, so prefix the plugin name with the name of the role it was written for: `vector_merge_by_name`.

- Use a filter to **merge, normalise or validate data**, never to produce the content of a file. What ends up in a file must be visible in the template.
- Keep it small, with one purpose and a docstring.
- Fail loudly with `raise AnsibleFilterError(...)` on malformed input, such as an entry without `name`. Never drop it silently.
- Modules have `DOCUMENTATION` and `EXAMPLES` that `ansible-doc` can read.
- Add the plugin to the plugins table in the root `README.md`.
- Format it with `black`.

## Templates

A template should look like the file it produces. Reading it must be enough to know what will be written.

- One template per file or kind of object, named after what it creates: `nginx.conf.j2`, `site.conf.j2`.
- Write the syntax of the target file literally and fill in the values. Do not assemble it from strings, generic loops over arbitrary data, or a function call.
- Take defaults from a variable in `defaults/main.yml`, not from a literal hidden in the template.
- Wrap optional settings in a plain `if`.
- Start every file with a header saying that Ansible manages it.
- Comment only what is not obvious, for example why a workaround is needed.

```jinja
{{ ansible_managed | comment }}
{% for site in nginx_sites %}

server {
    listen      {{ site.port | d(nginx_site_port) }};
    server_name {{ site.name }};
{% if site.root is defined %}
    root        {{ site.root }};
{% endif %}
}
{% endfor %}
```

If a block has many optional keys that are written unchanged, list them once in a loop. The list also shows what is supported:

```jinja
{% for key in ['client_max_body_size', 'keepalive_timeout', 'send_timeout'] if key in site %}
    {{ key }} {{ site[key] }};
{% endfor %}
```

Software with an open-ended set of directives, such as systemd units, may pass through a `sections`-style dict. Keep the loop simple and link to the official list of directives in the README.

If a template gets hard to read:

1. Simplify the YAML it is fed with.
2. Move calculations out of expressions into `{% set %}` lines at the top.
3. Split it into several templates. Use `templates/includes/` only for parts that several templates share.

Pitfalls:

- Check dict keys with `'x' in d`. `d.keys`, `d.items` or `d['update']` can return Python methods instead of a value.
- ansible-core 2.19 and later is strict about undefined values. Give a variable a default before testing its type.
- Quote and escape values the way the target format needs. For JSON-like strings, `to_json` does this.

## Check the facts first

Do not write modules, options or configuration keys from memory.

- Read the current official documentation for the version in use.
- Look for deprecation notices and check what exactly is deprecated, and whether the suggested replacement is ready for use.
- If a source cannot be reached or something stays unclear, say so and ask.

## Testing

Every role has its own `molecule/` directory. The `default` scenario runs on Debian 13; add a scenario for each newer release the role supports.

1. `ansible-lint` passes and new code adds no warnings. `yamllint` reports nothing for the files you changed; some older files still contain long lines.
2. `molecule test` passes, including the idempotence step.
3. `verify.yml` checks results, not just that tasks ran: file contents, running services, open ports, or the software's own config check (`nginx -t`, `sshd -t`, `visudo -c`).
4. The collection still builds, and the archive contains no secrets or generated files.
5. For roles that containers cannot test properly, such as kernel, network or storage, use a disposable VM. Never test on production systems.

Say clearly what was tested and what was not.

## Documentation

All documentation exists in English and German. Update both languages in the same change.

| | English | German |
|---|---|---|
| Role | `roles/<role-name>/README.md` | `docs/de/roles/<role-name>.md` |
| Guides across roles | `docs/en/<topic>.md` | `docs/de/<topic>.md` |
| Index | `docs/en/README.md` | `docs/de/README.md` |

- English is the original. The English role documentation stays in the role, because Ansible Galaxy shows it there.
- Each document links to its other language directly below the title.
- Code blocks are identical in both languages, including their comments.
- Use relative links and check that files and heading anchors exist. German headings have different anchors.

### Role README

Write for someone who wants to use the role today: short sentences, no filler. Every role's `README.md` has this structure:

- `# Ansible Role: <name>` and one line on what it manages.
- `## Requirements`: anything Ansible does not cover itself, such as external files or existing accounts.
- `## Role Variables`: a table of every configurable variable. Show the fields of a list or dict of objects as indented rows directly below it, with one `&emsp;` per level:

  | Variable | type | default | required | description |
  |---|---|---|---|---|
  | `nginx_sites` | list(Dict) | `[]` | no | Sites to configure |
  | &emsp;`name` | String | - | yes | Server name |
  | &emsp;`port` | Integer | `nginx_site_port` | no | Port to listen on |

- One or more `##` sections with background on the software: concepts, terminology and pitfalls (e.g. "System-scoped vs. user-scoped units"). Warn clearly where someone could lose data or lock themselves out.
- `## Example Configuration`: a realistic, complete example that has been tested, not a toy one-liner.
- `## Further Reading`: official documentation or man pages, especially for anything the role does not list completely.
- `## Dependencies`, `## License`, `## Author Information`.
