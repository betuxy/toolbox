# Ansible Role: betuxy.toolbox.proxmox

*[Deutsche Version](../../docs/de/roles/proxmox.md)*

Renders Proxmox VE resources defined in YAML, from datacenter options down to individual VMs and containers, to [OpenTofu](https://opentofu.org/) files for the [bpg/proxmox](https://registry.terraform.io/providers/bpg/proxmox) provider.

The role only writes files. It never runs `tofu` and never contacts Proxmox.

## Requirements

- OpenTofu >= 1.6 to deploy the generated files (>= 1.10 for write-only `*_wo` attributes).
- Proxmox VE 9.x. The provider supports 8.x with limitations.
- An API token with sufficient privileges for the resources you manage, see [Authentication](#authentication).

## How it works

Resources are grouped into 11 variables. Every variable has one template of the same name:

```
proxmox_vms  ->  templates/proxmox_vms.tf.j2  ->  terraform/proxmox_vms.tf
```

- **Change what is rendered:** edit that template. Optional keys are either a plain `{% if vm.x is defined %}` or listed in a loop, `{% for key in ['acpi', ...] %}`.
- **Change a default:** edit `defaults/main.yml` or set the variable in `group_vars`.
- **Support a new key of the provider:** add it to the list of keys in the template.

`templates/includes/` holds the parts shared by several templates: `links.j2` (turns names into references), `firewall.tf.j2`, `acls.tf.j2`, `guest_init.tf.j2` (DNS, IP), `guest_resources.tf.j2` (firewall, HA, replication, permissions of a guest) and `meta.tf.j2` (`depends_on`, `lifecycle`). Values go through `to_json`, which quotes and escapes them correctly for HCL.

When a variable becomes empty, its file is removed, so the next `tofu apply` **destroys** those resources. Always read the plan.

A misspelled key is ignored silently, because the templates only look for the keys they know. If a setting is missing from the plan, check its spelling first.

Your own `.tf` files (backend, outputs, data sources, `import` blocks) can live in the same directory. The role only touches the files it generated, plus `versions.tf`, `provider.tf`, `variables.tf` and `.gitignore`. Use a separate `proxmox_terraform_dir` for each Proxmox cluster.

## Role Variables

| Variable | type | default | required | description |
|---|---|---|---|---|
| `proxmox_endpoint` | String | `""` | yes | API URL, e.g. `https://pve.example.com:8006/`, without `/api2/json` |
| `proxmox_api_token_id` | String | `""` | yes | Token ID `<user>@<realm>!<token>`, without the secret |
| `proxmox_insecure` | Boolean | `false` | no | Skip TLS verification (self-signed certificates) |
| `proxmox_ssh` | Dict | `{}` | no | SSH access to the nodes, only needed for snippets and container idmaps |
| &emsp;`username` | String | `root` | no | SSH user |
| &emsp;`agent` | Boolean | `true` | no | Use the SSH agent. Set to `false` to use `PROXMOX_VE_SSH_PRIVATE_KEY` |
| &emsp;`root_ticket` | Boolean | - | no | Run `root@pam`-only API calls through a ticket created over SSH |
| &emsp;`nodes` | list(Dict) | `[]` | no | `name`, `address` and optional `port` per node |
| `proxmox_terraform_dir` | String | `{{ playbook_dir }}/terraform` | no | Output directory, by default next to the calling playbook |
| `proxmox_delegate_to` | String | `localhost` | no | Host the files are written to |
| `proxmox_directory_mode` | String | `"0750"` | no | Mode of the output directory |
| `proxmox_file_mode` | String | `"0640"` | no | Mode of the generated files |
| `proxmox_tofu_version` | String | `">= 1.6.0"` | no | OpenTofu version constraint |
| `proxmox_provider_version` | String | `"~> 0.127.0"` | no | Provider version constraint |
| `proxmox_tofu_variables` | list(Dict) | `[]` | no | Additional OpenTofu input variables, e.g. for secrets |
| &emsp;`name` | String | - | yes | Variable name, set its value with `TF_VAR_<name>` |
| &emsp;`description` | String | - | no | Description |
| &emsp;`type` | String | `string` | no | OpenTofu type expression |
| &emsp;`default` | any | - | no | Default value |
| &emsp;`sensitive` | Boolean | `true` | no | Hide the value in OpenTofu output |
| `proxmox_node_name` | String | `pve` | no | Node of every resource without its own `node` |
| `proxmox_file_datastore` | String | `local` | no | Storage for downloads, uploads and cloud-init seeds |

### Resources

| Variable | type | contains |
|---|---|---|
| `proxmox_cluster` | Dict | [Datacenter](#datacenter): options, firewall, ACME, metrics, backup jobs, CPU models, hardware mappings, HA |
| `proxmox_access` | Dict | [Permissions](#permissions): roles, groups, users with tokens, ACLs, realms |
| `proxmox_pools` | list(Dict) | Resource pools with their members |
| `proxmox_nodes` | list(Dict) | [Nodes](#nodes): DNS, time zone, certificates, repositories, ZFS, firewall, network |
| `proxmox_sdn` | Dict | [SDN](#sdn): zones with VNets and subnets, controllers, fabrics |
| `proxmox_storages` | list(Dict) | [Storage](#storage) of all types |
| `proxmox_ceph` | Dict | Ceph pools, filesystems, metadata servers |
| `proxmox_files` | Dict | Downloads, OCI images, uploads |
| `proxmox_vms` | list(Dict) | [Virtual machines](#virtual-machines) with firewall, HA, replication, ACLs |
| `proxmox_containers` | list(Dict) | [Containers](#containers), likewise |
| `proxmox_cloned_vms` | list(Dict) | Experimental `proxmox_cloned_vm`, under the provider's key names; prefer `clone` in `proxmox_vms` |

Together they cover every current resource type of the provider except `proxmox_vm`. In the tables below, `*` marks required keys; everything else is optional. Every named entry also accepts:

- `tf_name`: OpenTofu label, see [Names and labels](#names-and-labels).
- `depends_on`: list of OpenTofu addresses to create first. Rarely needed, see [Links between resources](#links-between-resources).
- `lifecycle`: `prevent_destroy`, `create_before_destroy`, `ignore_changes`, `replace_triggered_by`.

### Datacenter

`proxmox_cluster` (Dict, default `{}`):

| Variable | type | default | required | description |
|---|---|---|---|---|
| `options` | Dict | - | no | [Datacenter options](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/cluster_options) under their provider names, e.g. `keyboard`, `description`, `tag_style`, `migration_type` |
| `firewall` | Dict | - | no | Datacenter firewall, see [Firewall](#firewall) |
| `acme_accounts` | list(Dict) | - | no | `name`*, `contact`*, `directory`, `tos`, `eab_kid`, `eab_hmac_key` |
| `acme_dns_plugins` | list(Dict) | - | no | `name`*, `api`*, `data` or `data_wo` with `data_wo_version`, `validation_delay`, `disable`, `digest` |
| `metrics_servers` | list(Dict) | - | no | `name`*, `type`* (`graphite`, `influxdb`, `opentelemetry`), `server`*, `port`*, `disable`, `mtu`, `timeout`, and the `graphite_*`, `influx_*`, `opentelemetry_*` keys of the provider |
| `backup_jobs` | list(Dict) | - | no | `name`*, `schedule`*, `storage`*, and one of `guests` (names or IDs), `pool`, `all` (with `exclude`). Further keys as in the [provider](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/backup_job) |
| `cpu_models` | list(Dict) | - | no | `name`*, `reported_model`*, `flags`, `hidden`, `hv_vendor_id`, `level`, `phys_bits`, `guest_phys_bits` |
| `hardware_mappings` | Dict | - | no | Lists `dir`, `pci`, `usb`. Each entry: `name`*, `comment`, `mediated_devices` (pci), `map`* with `node`, `path`, `id`, `subsystem_id`, `iommu_group`, `comment` |
| `ha` | Dict | - | no | High availability. Guests join with their own `ha` key |
| &emsp;`rules` | list(Dict) | - | no | PVE 9. `name`*, `type`* (`node-affinity`, `resource-affinity`), `guests`* (names, or `vm:<id>`), `nodes`, `affinity`, `strict`, `disable`, `comment` |
| &emsp;`groups` | list(Dict) | - | no | PVE 8. `name`*, `nodes`*, `restricted`, `no_failback`, `comment` |

### Permissions

`proxmox_access` (Dict, default `{}`):

| Variable | type | default | required | description |
|---|---|---|---|---|
| `roles` | list(Dict) | - | no | `name`*, `privileges`* |
| `groups` | list(Dict) | - | no | `name`*, `comment`, `acls` |
| `users` | list(Dict) | - | no | `name`* (`<user>@<realm>`), `groups`, `password`, `enabled`, `expiration_date`, `email`, `first_name`, `last_name`, `keys`, `comment`, `acls` |
| &emsp;`tokens` | list(Dict) | - | no | `name`*, `privileges_separation`, `expiration_date`, `comment`, `acls` |
| `acls` | list(Dict) | - | no | `path`*, `role`*, `propagate`, and one of `user`, `group`, `token` |
| `realms` | list(Dict) | - | no | `name`*, `type`* (`ldap`, `openid`), the keys of the [LDAP](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/realm_ldap) or [OpenID](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/realm_openid) resource, and `sync` with `scope`, `enable_new`, `remove_vanished`, `dry_run` |

`acls` below a user, group, token, pool or guest leave out the part that is already known, e.g. `user` below a user or `path` below a pool.

`proxmox_pools` (list(Dict), default `[]`): `name`*, `comment`, `guests`, `storages`, `acls`. Guests can also join with their own `pool` key; use one of the two ways per guest.

### Nodes

`proxmox_nodes` (list(Dict), default `[]`):

| Variable | type | default | required | description |
|---|---|---|---|---|
| `name` | String | - | yes | Node name |
| `description` | String | - | no | Notes |
| `dns` | Dict | - | no | `domain`*, `servers`* |
| `hosts` | list(Dict) | - | no | `address`*, `hostnames`*. Replaces the whole `/etc/hosts` |
| `time_zone` | String | - | no | Time zone |
| `certificate` | Dict | - | no | Own TLS certificate: `certificate`*, `private_key`*, `certificate_chain`, `overwrite` |
| `acme` | Dict | - | no | ACME certificate: `account`*, `domains`* (names, or dicts with `domain`, `plugin`, `alias`), `force` |
| `repositories` | Dict | - | no | `standard`: list of handles such as `no-subscription`. `files`: `file_path`*, `index`, `enabled` |
| `zfs_pools` | list(Dict) | - | no | **Formats disks.** `name`*, `raidlevel`*, `devices`*, `ashift`, `compression`, `draid_config`, `add_storage`, `cleanup_config`, `cleanup_disks` |
| `firewall` | Dict | - | no | Node firewall, see [Firewall](#firewall) |
| `network` | Dict | - | no | Interfaces, see [Node network](#node-network) |
| &emsp;`apply_together` | Boolean | - | no | Apply all interface changes in one reload |
| &emsp;`timeout_reload`, `triggers` |  | - | no | Options of that reload |
| &emsp;`bonds` | list(Dict) | - | no | `name`*, `slaves`*, `bond_mode`, `bond_primary`, `bond_xmit_hash_policy` |
| &emsp;`bridges` | list(Dict) | - | no | `name`*, `ports`, `vlan_aware`, `vids` |
| &emsp;`vlans` | list(Dict) | - | no | `name`*, `interface`, `vlan` |
| &emsp;`ovs_bridges` | list(Dict) | - | no | `name`*, `ports`, `ovs_options` |
| &emsp;`ovs_bonds` | list(Dict) | - | no | `name`*, `ovs_bridge`*, `slaves`*, `bond_mode`, `ovs_tag`, `ovs_options` |
| &emsp;`ovs_intports` | list(Dict) | - | no | `name`*, `ovs_bridge`*, `ovs_tag`, `ovs_options` |

All interfaces also accept `mtu`, `comment`, `reload` and `timeout_reload`; all except `ovs_bonds` accept `address`, `gateway`, `address6`, `gateway6`; and Linux interfaces and `ovs_bridges` accept `autostart`.

### SDN

`proxmox_sdn` (Dict, default `{}`):

| Variable | type | default | required | description |
|---|---|---|---|---|
| `apply` | Boolean | - | no | Default `true`: activate SDN changes automatically |
| `zones` | list(Dict) | - | no | `name`*, `type` (`simple` by default, `vlan`, `qinq`, `vxlan`, `evpn`), `nodes`, `mtu`, `ipam`, `dns`, `dns_zone`, `reverse_dns` |
| &emsp;(per type) |  | - | no | simple: `dhcp`. vlan: `bridge`*. qinq: `bridge`*, `service_vlan`*, `service_vlan_protocol`. vxlan: `peers`*. evpn: `controller`*, `vrf_vxlan`*, `exit_nodes`, `primary_exit_node`, `exit_nodes_local_routing`, `advertise_subnets`, `disable_arp_nd_suppression`, `rt_import` |
| &emsp;`vnets` | list(Dict) | - | no | `name`*, `alias`, `tag`, `vlan_aware`, `isolate_ports` |
| &emsp;&emsp;`subnets` | list(Dict) | - | no | `cidr`*, `gateway`, `snat`, `dhcp_range` (`start_address`, `end_address`), `dhcp_dns_server`, `dns_zone_prefix` |
| `controllers` | list(Dict) | - | no | `name`*, `type`* (`evpn`, `bgp`), `asn`*, `peers`. evpn: `fabric`. bgp: `node`, `loopback`, `ebgp`, `ebgp_multihop`, `bgp_multipath_as_path_relax` |
| `fabrics` | list(Dict) | - | no | `name`*, `type`* (`openfabric`, `ospf`), `ip_prefix`. openfabric: `ip6_prefix`, `hello_interval`, `csnp_interval`. ospf: `area`* |
| &emsp;`nodes` | list(Dict) | - | no | `name`*, `interfaces`*, `ip`, `ip6` |

### Storage

`proxmox_storages` (list(Dict), default `[]`): every entry takes `name`*, `type`*, `content`, `nodes` and `disable`. All types except lvm, lvmthin, zfspool and rbd also take `backups` (`keep_all`, `keep_last`, `keep_hourly`, `keep_daily`, `keep_weekly`, `keep_monthly`, `keep_yearly`, `max_protected_backups`).

| type | keys |
|---|---|
| `directory` | `path`*, `shared` (default `false`), `preallocation`, `create_base_path`, `create_subdirs` |
| `lvm` | `volume_group`*, `shared` (default `false`), `wipe_removed_volumes` |
| `lvmthin` | `volume_group`*, `thin_pool`* |
| `zfspool` | `zfs_pool`*, `thin_provision`, `blocksize` |
| `nfs` | `server`*, `export`*, `options`, `preallocation`, `snapshot_as_volume_chain`, `create_base_path`, `create_subdirs` |
| `cifs` | `server`*, `share`*, `username`*, `password`*, `domain`, `subdirectory`, `options`, `preallocation`, `snapshot_as_volume_chain`, `create_base_path`, `create_subdirs` |
| `pbs` | `server`*, `datastore`*, `username`*, `password`*, `namespace`, `fingerprint`, `encryption_key` or `generate_encryption_key` |
| `cephfs` | `fs_name`, `subdir`, `fuse`, `options`, `create_base_path`, `create_subdirs` |
| `rbd` | `pool`*, `data_pool`, `namespace`, `krbd` |

`proxmox_ceph` (Dict, default `{}`) has the lists `pools`, `filesystems` and `mds`. Entries take `name`*, `node` and the keys of the provider.

`proxmox_files` (Dict, default `{}`). Every entry takes `name`*, `node` and `datastore` (default `proxmox_file_datastore`):

| Variable | type | default | required | description |
|---|---|---|---|---|
| `downloads` | list(Dict) | - | no | `url`*, `content_type` (default `import`, `vztmpl` for container templates, `iso`), `file_name`, `checksum`, `checksum_algorithm`, `decompression_algorithm`, `verify`, `overwrite`, `overwrite_unmanaged`, `upload_timeout` |
| `oci_images` | list(Dict) | - | no | `reference`*, `file_name`, `overwrite`, `overwrite_unmanaged`, `upload_timeout` |
| `uploads` | list(Dict) | - | no | `data` (inline, with `file_name`, `resize`) or `path` (file or URL, with `file_name`, `checksum`, `insecure`, `min_tls`, `changed`), `content_type` (default `snippets`), `file_mode`, `overwrite`, `upload_mode`, `timeout_upload` |

### Virtual machines

`proxmox_vms` covers every VM setting of the provider. Keys without a default are optional.

| Variable | type | default | required | description |
|---|---|---|---|---|
| `proxmox_vms` | list(Dict) | `[]` | no | Virtual machines |
| &emsp;`name` | String | - | yes | VM name |
| &emsp;`preset` | String | - | no | Entry of `proxmox_vm_presets` to start from |
| &emsp;`node`, `vm_id` | String, Integer | `proxmox_vm_node`, next free ID | no | Placement |
| &emsp;`description`, `tags`, `pool`, `protection`, `migrate` | | - | no | General options |
| &emsp;`template` | Boolean | - | no | Convert to a Proxmox template (not started) |
| &emsp;`started`, `on_boot`, `stop_on_destroy` | Boolean | `true` | no | Power behaviour |
| &emsp;`reboot`, `reboot_after_update`, `purge_on_destroy`, `delete_unreferenced_disks_on_destroy` | Boolean | - | no | Lifecycle details |
| &emsp;`startup` | Dict | - | no | `order`, `up_delay`, `down_delay` |
| &emsp;`timeouts` | Dict | - | no | Seconds for `clone`, `create`, `migrate`, `reboot`, `shutdown_vm`, `start_vm`, `stop_vm` |
| &emsp;`clone` | String / Integer | - | no | Name or ID of the VM or template to clone |
| &emsp;`clone_full`, `clone_datastore`, `clone_node`, `clone_retries` | | `true` for `clone_full` | no | Clone options |
| &emsp;`cpu_cores`, `cpu_sockets`, `cpu_type` | | `2`, `1`, `host` | no | CPU |
| &emsp;`cpu_flags`, `cpu_limit`, `cpu_units`, `cpu_affinity`, `cpu_architecture`, `cpu_hotplugged`, `cpu_numa` | | - | no | CPU details. `cpu_numa` is `true` if `numa` is set |
| &emsp;`numa` | list(Dict) | - | no | `cpus`, `memory`, `hostnodes`, `policy`, `device` |
| &emsp;`memory` | Integer | `2048` | no | Memory in MB |
| &emsp;`memory_balloon`, `memory_shared`, `memory_hugepages`, `memory_keep_hugepages` | | - | no | Memory details. `memory_balloon` is the minimum in MB |
| &emsp;`disks` | list(Dict) | `[]` | no | Disks |
| &emsp;&emsp;`size` | Integer | - | yes | Size in GB. Not smaller than the cloned or imported disk |
| &emsp;&emsp;`datastore`, `interface` | String | `proxmox_vm_datastore`; `scsi0`, `scsi1`, ... | no | Location and interface |
| &emsp;&emsp;`import_from`, `file_id`, `path_in_datastore` | String | - | no | Image to import (name from `proxmox_files` or file ID), or existing volume to attach |
| &emsp;&emsp;`discard`, `ssd`, `iothread` | | `"on"`, `true`, `true` | no | SSD behaviour |
| &emsp;&emsp;`file_format`, `cache`, `aio`, `queues`, `backup`, `replicate`, `serial` | | - | no | Further options |
| &emsp;&emsp;`speed` | Dict | - | no | Limits in MB/s and IOPS: `read`, `write`, `iops_read`, `iops_write`, each also with `_burstable` |
| &emsp;`networks` | list(Dict) | `[{bridge: vmbr0}]` | no | Network devices |
| &emsp;&emsp;`bridge`, `model` | String | `vmbr0`, `virtio` | no | Bridge and card |
| &emsp;&emsp;`vlan_id`, `trunks`, `mac_address`, `mtu`, `queues`, `rate_limit`, `disconnected`, `enabled` | | - | no | Further options. `trunks` is a list of VLAN IDs |
| &emsp;&emsp;`firewall` | Boolean | `true` if the VM has a `firewall` key | no | Apply firewall rules to this device |
| &emsp;`init` | Dict | - | no | Cloud-init drive |
| &emsp;&emsp;`dns_servers`, `dns_domain` | | - | no | DNS |
| &emsp;&emsp;`ip_config` | Dict / list(Dict) | - | no | `ipv4_addr` (CIDR or `dhcp`), `ipv4_gw`, `ipv6_addr`, `ipv6_gw`. One entry per network |
| &emsp;&emsp;`user` | Dict | - | no | `name`, `keys` (String or list), `password`. The provider supports one user |
| &emsp;&emsp;`user_data`, `vendor_data`, `network_data`, `meta_data` | String | - | no | Custom snippets (name from `proxmox_files` or file ID) |
| &emsp;&emsp;`datastore`, `interface`, `type`, `file_format`, `upgrade` | | - | no | Drive details |
| &emsp;`bootstrap` | Dict | - | no | Inline cloud-config, see [Inline cloud-config](#inline-cloud-config) |
| &emsp;`agent` | Boolean / Dict | `false` | no | QEMU guest agent: `enabled`, `timeout`, `trim`, `type`, `wait_for_ip`. Only enable it if it is installed in the guest |
| &emsp;`machine`, `bios`, `os_type`, `scsi_hardware` | String | `q35`, `seabios`, `l26`, `virtio-scsi-single` | no | Hardware. `bios: ovmf` adds an EFI disk |
| &emsp;`secure_boot`, `efi_type`, `efi_datastore`, `efi_file_format` | | `false`, `4m` | no | EFI disk |
| &emsp;`tpm`, `tpm_version`, `tpm_datastore` | | `false`, `v2.0` | no | TPM |
| &emsp;`serial` | Boolean / list(String) | `true` | no | Serial console, or a list of devices |
| &emsp;`vga` | String / Dict | - | no | Type, or `type`, `memory`, `clipboard` |
| &emsp;`cdrom` | String / Dict | - | no | ISO file ID, or `file_id`, `interface` |
| &emsp;`pci_devices` | list(Dict) | - | no | `mapping` or `id`, `device`, `mdev`, `pcie`, `rombar`, `rom_file`, `xvga` |
| &emsp;`usb_devices` | list(Dict) | - | no | `mapping` or `host`, `usb3` |
| &emsp;`virtiofs` | list(Dict) | - | no | `mapping`, `cache`, `direct_io`, `expose_acl`, `expose_xattr` |
| &emsp;`smbios` | Dict | - | no | `uuid`, `family`, `manufacturer`, `product`, `serial`, `sku`, `version` |
| &emsp;`rng` | Dict | - | no | `source`, `max_bytes`, `period` |
| &emsp;`watchdog` | Dict | - | no | `enabled`, `model`, `action` |
| &emsp;`audio_device` | Dict | - | no | `enabled`, `device`, `driver` |
| &emsp;`amd_sev` | Dict | - | no | `type`, `allow_smt`, `kernel_hashes`, `no_debug`, `no_key_sharing` |
| &emsp;`boot_order`, `acpi`, `hotplug`, `keyboard_layout`, `tablet_device`, `kvm_arguments`, `hook_script_file_id` | | - | no | Passed on unchanged |
| &emsp;`firewall`, `ha`, `replication`, `acls` | | - | no | See [Resources of a guest](#resources-of-a-guest) |
| `proxmox_vm_*` | | see `defaults/main.yml` | no | Defaults for the keys above, e.g. `proxmox_vm_cpu_cores` |
| `proxmox_vm_presets` | list(Dict) | `[]` | no | See [Presets](#presets) |

### Containers

`proxmox_containers` covers every container setting of the provider.

| Variable | type | default | required | description |
|---|---|---|---|---|
| `proxmox_containers` | list(Dict) | `[]` | no | LXC containers |
| &emsp;`name` | String | - | yes | Name and default `hostname` |
| &emsp;`preset` | String | - | no | Entry of `proxmox_container_presets` to start from |
| &emsp;`image`, `os_type` | String | see defaults, `debian` | no | OS template (name from `proxmox_files` or file ID) and matching type |
| &emsp;`datastore`, `disk_size` | | `local-lvm`, `8` | no | Root filesystem, size in GB |
| &emsp;`disk_acl`, `disk_mount_options`, `disk_quota`, `disk_replicate` | | - | no | Root filesystem options |
| &emsp;`cpu_cores`, `memory`, `swap` | Integer | `1`, `512`, `0` | no | Resources, memory in MB |
| &emsp;`cpu_limit`, `cpu_units`, `cpu_architecture` | | - | no | CPU details |
| &emsp;`unprivileged` | Boolean | `true` | no | Unprivileged container |
| &emsp;`features` | Dict | `{nesting: true}` | no | `nesting`, `keyctl`, `fuse`, `mknod`, `mount` |
| &emsp;`networks` | list(Dict) | `[{bridge: vmbr0}]` | no | `bridge`, `name` (default `eth0`, `eth1`, ...), `vlan_id`, `mac_address`, `mtu`, `rate_limit`, `enabled`, `host_managed`, `firewall` |
| &emsp;`mounts` | list(Dict) | - | no | `volume`, `path`, `size`, `read_only`, `backup`, `shared`, `replicate`, `acl`, `quota`, `mount_options` |
| &emsp;`devices` | list(Dict) | - | no | Device passthrough: `path`, `uid`, `gid`, `mode`, `deny_write` |
| &emsp;`idmaps` | list(Dict) | - | no | `type`, `container_id`, `host_id`, `size`. Needs SSH |
| &emsp;`init` | Dict | - | no | `dns_servers`, `dns_domain`, `ip_config` as for VMs, `root` with `keys` and `password`, `entrypoint` |
| &emsp;`environment_variables` | Dict | - | no | Environment of the init process |
| &emsp;`console` | Dict | - | no | `enabled`, `type`, `tty_count` |
| &emsp;`wait_for_ip` | Dict | - | no | `ipv4`, `ipv6`, `cidrs`, `interfaces`, `timeout` |
| &emsp;`timeouts` | Dict | - | no | Seconds for `clone`, `create`, `delete`, `migrate`, `update` |
| &emsp;`hostname`, `node`, `vm_id`, `description`, `tags`, `pool`, `protection`, `migrate`, `template`, `started`, `on_boot`, `startup`, `clone`, `clone_full`, `clone_datastore`, `clone_node`, `hook_script_file_id`, `purge_on_destroy`, `delete_unreferenced_disks_on_destroy` | | | no | As for VMs |
| &emsp;`firewall`, `ha`, `replication`, `acls` | | - | no | See [Resources of a guest](#resources-of-a-guest) |
| `proxmox_container_*` | | see `defaults/main.yml` | no | Defaults for the keys above |
| `proxmox_container_presets` | list(Dict) | `[]` | no | See [Presets](#presets) |

## Working with the role

### Presets

Presets hold settings shared by several guests. The guest's own keys win:

```yaml
proxmox_vm_presets:
  - name: debian13
    clone: 9000
    memory: 4096
    disks:
      - size: 40

proxmox_vms:
  - name: web01
    preset: debian13
  - name: db01
    preset: debian13
    memory: 8192
```

Dicts such as `init` are merged, lists such as `disks` are replaced. Changing a preset changes every guest that uses it, and changing `clone` recreates them.

### Resources of a guest

Resources that belong to one VM or container are written under it. The role creates the matching OpenTofu resources and links them to the guest's ID:

```yaml
proxmox_vms:
  - name: grafana
    firewall:                    # firewall_options, _alias, _ipset, _rules
      enabled: true              # default
      input_policy: DROP         # default
      output_policy: ACCEPT      # default
      aliases:
        - name: lan
          cidr: 192.0.2.0/24
      ipsets:
        - name: admins
          cidrs:
            - 192.0.2.5
            - name: 192.0.2.6
              comment: laptop
      security_groups: [web]
      rules:
        in:
          - proto: tcp
            dport: 22
            source: +guest/admins
          - macro: Ping
            source: guest/lan
        out: []
    ha:                          # proxmox_haresource
      state: started             # default
      max_restart: 2
    replication:                 # proxmox_replication
      - target: pve02
        schedule: "*/15"
    acls:                        # proxmox_acl
      - role: PVEVMUser
        user: ops@pve
```

### Firewall

The same format works for the datacenter (`proxmox_cluster.firewall`), nodes and guests:

| Key | datacenter | node | guest |
|---|---|---|---|
| `enabled` | yes, required to manage the options | yes | yes, default `true` |
| `input_policy`, `output_policy` | yes | | yes, default `DROP` and `ACCEPT` |
| `aliases`, `ipsets` | yes | | yes |
| `rules` with `in`, `out`, `forward` | yes | yes | `in`, `out` |
| `security_groups` | defines them: `name`, `comment`, `rules` | uses them by name | uses them by name |
| other | `forward_policy`, `ebtables`, `log_ratelimit` | `nftables`, `ndp`, `nosmurfs`, `tcpflags`, `log_level_*`, `nf_conntrack_*`, ... | `dhcp`, `ndp`, `radv`, `ipfilter`, `macfilter`, `log_level_in`, `log_level_out` |

A rule accepts `action` (default `ACCEPT`), `macro`, `proto`, `source`, `sport`, `dest`, `dport`, `iface`, `log`, `comment` and `enabled`. Refer to IP sets as `+dc/<name>` or `+guest/<name>`, and to aliases as `dc/<name>` or `guest/<name>`.

Proxmox only enforces node and guest rules while the datacenter firewall is on:

```yaml
proxmox_cluster:
  firewall:
    enabled: true
    input_policy: DROP
    ipsets:
      - name: admins
        cidrs: [192.0.2.0/24]
    rules:
      in:
        - proto: tcp
          dport: "22,8006"
          source: +dc/admins
```

> **Do not lock yourself out.** Allow access to the nodes (ports 22 and 8006) in the same change that enables the firewall. The role creates the rules first and enables the firewall last. Before you *remove* this section, set `enabled: false` and apply: destroying it deletes your rules but leaves the firewall on, with the `DROP` policy.

### Inline cloud-config

`bootstrap` passes a full cloud-config on the first boot, without snippets or SSH:

```yaml
proxmox_vms:
  - name: web01
    agent: true
    disks:
      - size: 10
        import_from: debian13
    bootstrap:
      datastore: local           # default, must allow ISO images
      user_data: |
        #cloud-config
        packages: [qemu-guest-agent, nginx]
        runcmd:
          - [systemctl, start, qemu-guest-agent]
```

It cannot be combined with `init`. The guest agent must be enabled and installed, as above, unless `wait_for: poweroff` is set. Other keys: `vendor_data`, `network_config`, `meta_data`, `file_name`, `interface`, `timeout`. Changing the data later requires replacing the VM.

### Links between resources

Use the plain `name` of anything else you define: pools, storages, files, users, groups, roles, guests, bridges, security groups, hardware mappings and so on. The role turns it into an OpenTofu reference, so everything is created in the right order. Names it does not manage, such as an existing `local-lvm`, are passed on unchanged.

For everything else, strings may contain OpenTofu expressions such as `"${var.db_password}"`. Write `$${` for a literal `${`, e.g. for shell variables in cloud-init data, and `%%{` for a literal `%{`. Expressions must not contain double quotes.

### Names and labels

Characters not allowed in a label are replaced by `_` (`ops@pve` becomes `ops_pve`). OpenTofu tracks a resource by its label, so changing `name` replaces the resource. To rename a VM in place, keep the old label:

```yaml
proxmox_vms:
  - name: web-new
    tf_name: web-old
```

Refer to such an entry by its new `name`. `tf_name` is also needed when two entries of the same type share a name, e.g. the same download on two nodes.

### Resource types and deprecations

The provider is moving its types from `proxmox_virtual_environment_*` to `proxmox_*`, and the two names are not always interchangeable. The templates use the new name wherever the old one is deprecated. VMs still use `proxmox_virtual_environment_vm`: only the *data source* of that name is deprecated, and upstream says the resource `proxmox_vm` "MUST NOT be used in production".

When a type is renamed in a template later, add a `moved` block to keep the existing resources.

### Existing resources

OpenTofu does not know about resources that already exist, such as `vmbr0` or the `local` storage. Import them before the first apply, e.g. with an `import` block in a file of your own. The import ID format is documented per resource type.

```hcl
# terraform/imports.tf
import {
  to = proxmox_storage_directory.local
  id = "local"
}
```

The plan then shows how your YAML differs from the server. Adjust the YAML until it shows no unwanted changes.

### Provider quirks

Seen with provider 0.127.0 on Proxmox VE 9.3:

- The provider marks directory and LVM storages as shared by default. The role sets `shared: false`, because a cluster would otherwise assume that every node sees the same files. Set `shared: true` yourself for directories on shared storage.
- `vlan_id` on a bridge without `ports` needs `vlan_aware: true` on the bridge, otherwise the guest does not start.
- `numa` entries of VMs need `hostnodes`. Without it, the provider does not read them back and every plan shows a change.
- `audio_device` with the `spice` driver needs a SPICE display, e.g. `vga: qxl`.
- Snippet uploads fail with "Process exited with status 142" if the node was built from a Debian cloud image, because it blocks root logins over SSH.

### Node network

By default every interface is applied on its own. With `apply_together: true` all changes are staged first and activated in one reload, which is safer when interfaces build on each other:

```yaml
proxmox_nodes:
  - name: pve01
    network:
      apply_together: true
      bonds:
        - name: bond0
          slaves: [eno1, eno2]
          bond_mode: 802.3ad
      bridges:
        - name: vmbr0
          ports: [bond0]
          address: 192.0.2.3/24
          gateway: 192.0.2.1
```

A faulty network change can cut off the node, so keep console access at hand. Import existing interfaces first.

### SDN networks

VNets and subnets live below their zone. Changes are activated automatically, and guests wait for them. A guest joins a VNet by using its name as bridge:

```yaml
proxmox_sdn:
  zones:
    - name: lab
      vnets:
        - name: vnet0
          subnets:
            - cidr: 10.98.0.0/24
              gateway: 10.98.0.1

proxmox_containers:
  - name: web
    networks:
      - bridge: vnet0
```

## Authentication

Only the token ID is written to `provider.tf`. OpenTofu reads the secret from the environment:

```bash
export TF_VAR_proxmox_token_secret="$PROXMOX_TOKEN_SECRET"
```

Handle other secrets the same way with `proxmox_tofu_variables`. Values still end up in the OpenTofu state, so protect it.

An API token cannot do everything:

- Some operations need `root@pam`, e.g. ACME accounts, container bind mounts, container features other than `nesting` and PCI/USB passthrough without a mapping.
- For most of these, `proxmox_ssh: {username: root, root_ticket: true}` works around the limit: the provider then runs calls to the node as `root@pam`, using a ticket it creates over SSH. This also bypasses the permissions of your token.
- Uploading snippets and container `idmap` entries need SSH access to the node, configured with `proxmox_ssh`.
- A token with privilege separation needs its own permissions, in addition to those of its user.

## Example Configuration

```yaml
proxmox_endpoint: https://pve.example.com:8006/
proxmox_api_token_id: ansible@pve!lab
proxmox_node_name: pve01

proxmox_tofu_variables:
  - name: dns01_password
    description: Root password of dns01

proxmox_access:
  users:
    - name: ops@pve
      acls:
        - path: /
          role: PVEAdmin

proxmox_pools:
  - name: prod
    comment: Production guests

proxmox_storages:
  - name: nas
    type: nfs
    server: 192.0.2.5
    export: /srv/proxmox
    content: [import, vztmpl, backup]

proxmox_cluster:
  backup_jobs:
    - name: nightly
      schedule: "02:00"
      storage: nas
      pool: prod
      prune_backups:
        keep-daily: "7"

proxmox_files:
  downloads:
    - name: debian13
      datastore: nas
      url: https://cloud.debian.org/images/cloud/trixie/latest/debian-13-genericcloud-amd64.qcow2

proxmox_vms:
  - name: grafana
    pool: prod
    cpu_cores: 4
    memory: 4096
    disks:
      - size: 32
        import_from: debian13
    firewall:
      input_policy: DROP
      rules:
        in:
          - proto: tcp
            dport: 22
            source: 192.0.2.0/24
            comment: SSH from LAN
    init:
      dns_servers: [1.1.1.1, 9.9.9.9]
      ip_config:
        ipv4_addr: 192.0.2.8/24
        ipv4_gw: 192.0.2.1
      user:
        name: admin
        keys: ssh-ed25519 AAAA... admin

proxmox_containers:
  - name: dns01
    init:
      ip_config:
        ipv4_addr: dhcp
      root:
        password: "${var.dns01_password}"
```

The playbook runs against a host that only carries the variables and is never contacted:

```yaml
# proxmox.yml
- name: Render Proxmox resources to OpenTofu files
  hosts: proxmox
  gather_facts: false
  roles:
    - betuxy.toolbox.proxmox
```

Render and deploy:

```bash
ansible-playbook -i inventory proxmox.yml
cd terraform
export TF_VAR_proxmox_token_secret="$PROXMOX_TOKEN_SECRET"
tofu init
tofu plan -out plan.tfplan
tofu apply plan.tfplan
```

## Further Reading

- [bpg/proxmox provider documentation](https://registry.terraform.io/providers/bpg/proxmox/latest/docs)
- [Provider guides](https://github.com/bpg/terraform-provider-proxmox/tree/main/docs/guides) and [resource type migration](https://github.com/bpg/terraform-provider-proxmox/blob/main/docs/adr/007-resource-type-name-migration.md)
- [Proxmox VE privileges](https://pve.proxmox.com/pve-docs/pveum.1.html#_privileges)
- [OpenTofu import blocks](https://opentofu.org/docs/language/import/)

## Dependencies

None.

## License

MIT-0

## Author Information

betuxy
