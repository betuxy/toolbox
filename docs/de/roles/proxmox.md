# Ansible-Rolle: betuxy.toolbox.proxmox

*[English version](../../../roles/proxmox/README.md)*

Rendert in YAML definierte Proxmox-VE-Ressourcen, von den Datacenter-Optionen bis zu einzelnen VMs und Containern, als [OpenTofu](https://opentofu.org/)-Dateien für den Provider [bpg/proxmox](https://registry.terraform.io/providers/bpg/proxmox).

Die Rolle schreibt nur Dateien. Sie führt nie `tofu` aus und greift nie auf Proxmox zu.

## Voraussetzungen

- OpenTofu >= 1.6, um die erzeugten Dateien anzuwenden (>= 1.10 für Write-only-Attribute `*_wo`).
- Proxmox VE 9.x. Der Provider unterstützt 8.x mit Einschränkungen.
- Ein API-Token mit ausreichenden Rechten für die verwalteten Ressourcen, siehe [Authentifizierung](#authentifizierung).

## Funktionsweise

Die Ressourcen sind in 11 Variablen gruppiert. Zu jeder Variable gehört ein Template gleichen Namens:

```
proxmox_vms  ->  templates/proxmox_vms.tf.j2  ->  terraform/proxmox_vms.tf
```

- **Ändern, was gerendert wird:** dieses Template bearbeiten. Optionale Schlüssel stehen entweder in einem einfachen `{% if vm.x is defined %}` oder in einer Schleife, `{% for key in ['acpi', ...] %}`.
- **Einen Standardwert ändern:** `defaults/main.yml` bearbeiten oder die Variable in `group_vars` setzen.
- **Einen neuen Schlüssel des Providers unterstützen:** ihn im Template in die Liste der Schlüssel aufnehmen.

`templates/includes/` enthält die Teile, die sich mehrere Templates teilen: `links.j2` (macht aus Namen Referenzen), `firewall.tf.j2`, `acls.tf.j2`, `guest_init.tf.j2` (DNS, IP), `guest_resources.tf.j2` (Firewall, HA, Replikation, Berechtigungen eines Gasts) und `meta.tf.j2` (`depends_on`, `lifecycle`). Werte laufen durch `to_json`, das sie für HCL korrekt quotet und maskiert.

Wird eine Variable leer, entfernt die Rolle die zugehörige Datei, und das nächste `tofu apply` **zerstört** diese Ressourcen. Immer den Plan lesen.

Ein falsch geschriebener Schlüssel wird stillschweigend ignoriert, weil die Templates nur nach bekannten Schlüsseln suchen. Fehlt eine Einstellung im Plan, zuerst die Schreibweise prüfen.

Eigene `.tf`-Dateien (Backend, Outputs, Data Sources, `import`-Blöcke) können im selben Verzeichnis liegen. Die Rolle fasst nur die von ihr erzeugten Dateien an sowie `versions.tf`, `provider.tf`, `variables.tf` und `.gitignore`. Für jeden Proxmox-Cluster ein eigenes `proxmox_terraform_dir` verwenden.

## Rollenvariablen

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `proxmox_endpoint` | String | `""` | ja | API-URL, z. B. `https://pve.example.com:8006/`, ohne `/api2/json` |
| `proxmox_api_token_id` | String | `""` | ja | Token-ID `<user>@<realm>!<token>`, ohne das Secret |
| `proxmox_insecure` | Boolean | `false` | nein | TLS-Prüfung überspringen (selbstsignierte Zertifikate) |
| `proxmox_ssh` | Dict | `{}` | nein | SSH-Zugriff auf die Nodes, nur für Snippets und Container-Idmaps nötig |
| &emsp;`username` | String | `root` | nein | SSH-Benutzer |
| &emsp;`agent` | Boolean | `true` | nein | SSH-Agent verwenden. Auf `false` setzen, um `PROXMOX_VE_SSH_PRIVATE_KEY` zu verwenden |
| &emsp;`root_ticket` | Boolean | - | nein | API-Aufrufe, die `root@pam` erfordern, über ein per SSH erstelltes Ticket ausführen |
| &emsp;`nodes` | list(Dict) | `[]` | nein | `name`, `address` und optional `port` je Node |
| `proxmox_terraform_dir` | String | `{{ playbook_dir }}/terraform` | nein | Ausgabeverzeichnis, standardmäßig neben dem aufrufenden Playbook |
| `proxmox_delegate_to` | String | `localhost` | nein | Host, auf den die Dateien geschrieben werden |
| `proxmox_directory_mode` | String | `"0750"` | nein | Modus des Ausgabeverzeichnisses |
| `proxmox_file_mode` | String | `"0640"` | nein | Modus der erzeugten Dateien |
| `proxmox_tofu_version` | String | `">= 1.6.0"` | nein | Versionsvorgabe für OpenTofu |
| `proxmox_provider_version` | String | `"~> 0.127.0"` | nein | Versionsvorgabe für den Provider |
| `proxmox_tofu_variables` | list(Dict) | `[]` | nein | Zusätzliche OpenTofu-Eingabevariablen, z. B. für Secrets |
| &emsp;`name` | String | - | ja | Variablenname, den Wert über `TF_VAR_<name>` setzen |
| &emsp;`description` | String | - | nein | Beschreibung |
| &emsp;`type` | String | `string` | nein | OpenTofu-Typausdruck |
| &emsp;`default` | beliebig | - | nein | Standardwert |
| &emsp;`sensitive` | Boolean | `true` | nein | Wert in der OpenTofu-Ausgabe verbergen |
| `proxmox_node_name` | String | `pve` | nein | Node jeder Ressource ohne eigenes `node` |
| `proxmox_file_datastore` | String | `local` | nein | Storage für Downloads, Uploads und Cloud-Init-Seeds |

### Ressourcen

| Variable | Typ | enthält |
|---|---|---|
| `proxmox_cluster` | Dict | [Datacenter](#datacenter): Optionen, Firewall, ACME, Metriken, Backup-Jobs, CPU-Modelle, Hardware-Mappings, HA |
| `proxmox_access` | Dict | [Berechtigungen](#berechtigungen): Rollen, Gruppen, Benutzer mit Tokens, ACLs, Realms |
| `proxmox_pools` | list(Dict) | Ressourcen-Pools mit ihren Mitgliedern |
| `proxmox_nodes` | list(Dict) | [Nodes](#nodes): DNS, Zeitzone, Zertifikate, Repositorys, ZFS, Firewall, Netzwerk |
| `proxmox_sdn` | Dict | [SDN](#sdn): Zonen mit VNets und Subnetzen, Controller, Fabrics |
| `proxmox_storages` | list(Dict) | [Storage](#storage) aller Typen |
| `proxmox_ceph` | Dict | Ceph-Pools, Dateisysteme, Metadatenserver |
| `proxmox_files` | Dict | Downloads, OCI-Images, Uploads |
| `proxmox_vms` | list(Dict) | [Virtuelle Maschinen](#virtuelle-maschinen) mit Firewall, HA, Replikation, ACLs |
| `proxmox_containers` | list(Dict) | [Container](#container), ebenso |
| `proxmox_cloned_vms` | list(Dict) | Experimentelles `proxmox_cloned_vm`, mit den Schlüsselnamen des Providers; besser `clone` in `proxmox_vms` verwenden |

Zusammen decken sie jeden aktuellen Ressourcentyp des Providers außer `proxmox_vm` ab. In den folgenden Tabellen kennzeichnet `*` Pflichtschlüssel, alles andere ist optional. Jeder benannte Eintrag akzeptiert außerdem:

- `tf_name`: OpenTofu-Label, siehe [Namen und Labels](#namen-und-labels).
- `depends_on`: Liste von OpenTofu-Adressen, die zuerst angelegt werden. Selten nötig, siehe [Verknüpfungen zwischen Ressourcen](#verknüpfungen-zwischen-ressourcen).
- `lifecycle`: `prevent_destroy`, `create_before_destroy`, `ignore_changes`, `replace_triggered_by`.

### Datacenter

`proxmox_cluster` (Dict, Standard `{}`):

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `options` | Dict | - | nein | [Datacenter-Optionen](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/cluster_options) unter ihren Provider-Namen, z. B. `keyboard`, `description`, `tag_style`, `migration_type` |
| `firewall` | Dict | - | nein | Datacenter-Firewall, siehe [Firewall](#firewall) |
| `acme_accounts` | list(Dict) | - | nein | `name`*, `contact`*, `directory`, `tos`, `eab_kid`, `eab_hmac_key` |
| `acme_dns_plugins` | list(Dict) | - | nein | `name`*, `api`*, `data` oder `data_wo` mit `data_wo_version`, `validation_delay`, `disable`, `digest` |
| `metrics_servers` | list(Dict) | - | nein | `name`*, `type`* (`graphite`, `influxdb`, `opentelemetry`), `server`*, `port`*, `disable`, `mtu`, `timeout` und die Schlüssel `graphite_*`, `influx_*`, `opentelemetry_*` des Providers |
| `backup_jobs` | list(Dict) | - | nein | `name`*, `schedule`*, `storage`* und eines von `guests` (Namen oder IDs), `pool`, `all` (mit `exclude`). Weitere Schlüssel wie beim [Provider](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/backup_job) |
| `cpu_models` | list(Dict) | - | nein | `name`*, `reported_model`*, `flags`, `hidden`, `hv_vendor_id`, `level`, `phys_bits`, `guest_phys_bits` |
| `hardware_mappings` | Dict | - | nein | Listen `dir`, `pci`, `usb`. Jeder Eintrag: `name`*, `comment`, `mediated_devices` (pci), `map`* mit `node`, `path`, `id`, `subsystem_id`, `iommu_group`, `comment` |
| `ha` | Dict | - | nein | Hochverfügbarkeit. Gäste treten über ihren eigenen Schlüssel `ha` bei |
| &emsp;`rules` | list(Dict) | - | nein | PVE 9. `name`*, `type`* (`node-affinity`, `resource-affinity`), `guests`* (Namen oder `vm:<id>`), `nodes`, `affinity`, `strict`, `disable`, `comment` |
| &emsp;`groups` | list(Dict) | - | nein | PVE 8. `name`*, `nodes`*, `restricted`, `no_failback`, `comment` |

### Berechtigungen

`proxmox_access` (Dict, Standard `{}`):

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `roles` | list(Dict) | - | nein | `name`*, `privileges`* |
| `groups` | list(Dict) | - | nein | `name`*, `comment`, `acls` |
| `users` | list(Dict) | - | nein | `name`* (`<user>@<realm>`), `groups`, `password`, `enabled`, `expiration_date`, `email`, `first_name`, `last_name`, `keys`, `comment`, `acls` |
| &emsp;`tokens` | list(Dict) | - | nein | `name`*, `privileges_separation`, `expiration_date`, `comment`, `acls` |
| `acls` | list(Dict) | - | nein | `path`*, `role`*, `propagate` und eines von `user`, `group`, `token` |
| `realms` | list(Dict) | - | nein | `name`*, `type`* (`ldap`, `openid`), die Schlüssel der Ressource [LDAP](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/realm_ldap) oder [OpenID](https://registry.terraform.io/providers/bpg/proxmox/latest/docs/resources/realm_openid) und `sync` mit `scope`, `enable_new`, `remove_vanished`, `dry_run` |

Bei `acls` unter einem Benutzer, einer Gruppe, einem Token, einem Pool oder einem Gast entfällt der bereits bekannte Teil, z. B. `user` unter einem Benutzer oder `path` unter einem Pool.

`proxmox_pools` (list(Dict), Standard `[]`): `name`*, `comment`, `guests`, `storages`, `acls`. Gäste können auch über ihren eigenen Schlüssel `pool` beitreten; pro Gast nur einen der beiden Wege verwenden.

### Nodes

`proxmox_nodes` (list(Dict), Standard `[]`):

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `name` | String | - | ja | Name des Nodes |
| `description` | String | - | nein | Notizen |
| `dns` | Dict | - | nein | `domain`*, `servers`* |
| `hosts` | list(Dict) | - | nein | `address`*, `hostnames`*. Ersetzt die gesamte `/etc/hosts` |
| `time_zone` | String | - | nein | Zeitzone |
| `certificate` | Dict | - | nein | Eigenes TLS-Zertifikat: `certificate`*, `private_key`*, `certificate_chain`, `overwrite` |
| `acme` | Dict | - | nein | ACME-Zertifikat: `account`*, `domains`* (Namen oder Dicts mit `domain`, `plugin`, `alias`), `force` |
| `repositories` | Dict | - | nein | `standard`: Liste von Handles wie `no-subscription`. `files`: `file_path`*, `index`, `enabled` |
| `zfs_pools` | list(Dict) | - | nein | **Formatiert Festplatten.** `name`*, `raidlevel`*, `devices`*, `ashift`, `compression`, `draid_config`, `add_storage`, `cleanup_config`, `cleanup_disks` |
| `firewall` | Dict | - | nein | Node-Firewall, siehe [Firewall](#firewall) |
| `network` | Dict | - | nein | Interfaces, siehe [Node-Netzwerk](#node-netzwerk) |
| &emsp;`apply_together` | Boolean | - | nein | Alle Interface-Änderungen in einem Reload anwenden |
| &emsp;`timeout_reload`, `triggers` |  | - | nein | Optionen dieses Reloads |
| &emsp;`bonds` | list(Dict) | - | nein | `name`*, `slaves`*, `bond_mode`, `bond_primary`, `bond_xmit_hash_policy` |
| &emsp;`bridges` | list(Dict) | - | nein | `name`*, `ports`, `vlan_aware`, `vids` |
| &emsp;`vlans` | list(Dict) | - | nein | `name`*, `interface`, `vlan` |
| &emsp;`ovs_bridges` | list(Dict) | - | nein | `name`*, `ports`, `ovs_options` |
| &emsp;`ovs_bonds` | list(Dict) | - | nein | `name`*, `ovs_bridge`*, `slaves`*, `bond_mode`, `ovs_tag`, `ovs_options` |
| &emsp;`ovs_intports` | list(Dict) | - | nein | `name`*, `ovs_bridge`*, `ovs_tag`, `ovs_options` |

Alle Interfaces akzeptieren außerdem `mtu`, `comment`, `reload` und `timeout_reload`; alle außer `ovs_bonds` akzeptieren `address`, `gateway`, `address6`, `gateway6`; Linux-Interfaces und `ovs_bridges` akzeptieren `autostart`.

### SDN

`proxmox_sdn` (Dict, Standard `{}`):

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `apply` | Boolean | - | nein | Standard `true`: SDN-Änderungen automatisch aktivieren |
| `zones` | list(Dict) | - | nein | `name`*, `type` (Standard `simple`, `vlan`, `qinq`, `vxlan`, `evpn`), `nodes`, `mtu`, `ipam`, `dns`, `dns_zone`, `reverse_dns` |
| &emsp;(je Typ) |  | - | nein | simple: `dhcp`. vlan: `bridge`*. qinq: `bridge`*, `service_vlan`*, `service_vlan_protocol`. vxlan: `peers`*. evpn: `controller`*, `vrf_vxlan`*, `exit_nodes`, `primary_exit_node`, `exit_nodes_local_routing`, `advertise_subnets`, `disable_arp_nd_suppression`, `rt_import` |
| &emsp;`vnets` | list(Dict) | - | nein | `name`*, `alias`, `tag`, `vlan_aware`, `isolate_ports` |
| &emsp;&emsp;`subnets` | list(Dict) | - | nein | `cidr`*, `gateway`, `snat`, `dhcp_range` (`start_address`, `end_address`), `dhcp_dns_server`, `dns_zone_prefix` |
| `controllers` | list(Dict) | - | nein | `name`*, `type`* (`evpn`, `bgp`), `asn`*, `peers`. evpn: `fabric`. bgp: `node`, `loopback`, `ebgp`, `ebgp_multihop`, `bgp_multipath_as_path_relax` |
| `fabrics` | list(Dict) | - | nein | `name`*, `type`* (`openfabric`, `ospf`), `ip_prefix`. openfabric: `ip6_prefix`, `hello_interval`, `csnp_interval`. ospf: `area`* |
| &emsp;`nodes` | list(Dict) | - | nein | `name`*, `interfaces`*, `ip`, `ip6` |

### Storage

`proxmox_storages` (list(Dict), Standard `[]`): Jeder Eintrag akzeptiert `name`*, `type`*, `content`, `nodes` und `disable`. Alle Typen außer lvm, lvmthin, zfspool und rbd akzeptieren außerdem `backups` (`keep_all`, `keep_last`, `keep_hourly`, `keep_daily`, `keep_weekly`, `keep_monthly`, `keep_yearly`, `max_protected_backups`).

| Typ | Schlüssel |
|---|---|
| `directory` | `path`*, `shared` (Standard `false`), `preallocation`, `create_base_path`, `create_subdirs` |
| `lvm` | `volume_group`*, `shared` (Standard `false`), `wipe_removed_volumes` |
| `lvmthin` | `volume_group`*, `thin_pool`* |
| `zfspool` | `zfs_pool`*, `thin_provision`, `blocksize` |
| `nfs` | `server`*, `export`*, `options`, `preallocation`, `snapshot_as_volume_chain`, `create_base_path`, `create_subdirs` |
| `cifs` | `server`*, `share`*, `username`*, `password`*, `domain`, `subdirectory`, `options`, `preallocation`, `snapshot_as_volume_chain`, `create_base_path`, `create_subdirs` |
| `pbs` | `server`*, `datastore`*, `username`*, `password`*, `namespace`, `fingerprint`, `encryption_key` oder `generate_encryption_key` |
| `cephfs` | `fs_name`, `subdir`, `fuse`, `options`, `create_base_path`, `create_subdirs` |
| `rbd` | `pool`*, `data_pool`, `namespace`, `krbd` |

`proxmox_ceph` (Dict, Standard `{}`) enthält die Listen `pools`, `filesystems` und `mds`. Einträge akzeptieren `name`*, `node` und die Schlüssel des Providers.

`proxmox_files` (Dict, Standard `{}`). Jeder Eintrag akzeptiert `name`*, `node` und `datastore` (Standard `proxmox_file_datastore`):

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `downloads` | list(Dict) | - | nein | `url`*, `content_type` (Standard `import`, `vztmpl` für Container-Templates, `iso`), `file_name`, `checksum`, `checksum_algorithm`, `decompression_algorithm`, `verify`, `overwrite`, `overwrite_unmanaged`, `upload_timeout` |
| `oci_images` | list(Dict) | - | nein | `reference`*, `file_name`, `overwrite`, `overwrite_unmanaged`, `upload_timeout` |
| `uploads` | list(Dict) | - | nein | `data` (eingebettet, mit `file_name`, `resize`) oder `path` (Datei oder URL, mit `file_name`, `checksum`, `insecure`, `min_tls`, `changed`), `content_type` (Standard `snippets`), `file_mode`, `overwrite`, `upload_mode`, `timeout_upload` |

### Virtuelle Maschinen

`proxmox_vms` deckt jede VM-Einstellung des Providers ab. Schlüssel ohne Standardwert sind optional.

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `proxmox_vms` | list(Dict) | `[]` | nein | Virtuelle Maschinen |
| &emsp;`name` | String | - | ja | Name der VM |
| &emsp;`preset` | String | - | nein | Eintrag aus `proxmox_vm_presets` als Grundlage |
| &emsp;`node`, `vm_id` | String, Integer | `proxmox_vm_node`, nächste freie ID | nein | Platzierung |
| &emsp;`description`, `tags`, `pool`, `protection`, `migrate` |  | - | nein | Allgemeine Optionen |
| &emsp;`template` | Boolean | - | nein | In ein Proxmox-Template umwandeln (wird nicht gestartet) |
| &emsp;`started`, `on_boot`, `stop_on_destroy` | Boolean | `true` | nein | Start- und Stoppverhalten |
| &emsp;`reboot`, `reboot_after_update`, `purge_on_destroy`, `delete_unreferenced_disks_on_destroy` | Boolean | - | nein | Details zum Lebenszyklus |
| &emsp;`startup` | Dict | - | nein | `order`, `up_delay`, `down_delay` |
| &emsp;`timeouts` | Dict | - | nein | Sekunden für `clone`, `create`, `migrate`, `reboot`, `shutdown_vm`, `start_vm`, `stop_vm` |
| &emsp;`clone` | String / Integer | - | nein | Name oder ID der zu klonenden VM oder des Templates |
| &emsp;`clone_full`, `clone_datastore`, `clone_node`, `clone_retries` |  | `true` für `clone_full` | nein | Klon-Optionen |
| &emsp;`cpu_cores`, `cpu_sockets`, `cpu_type` |  | `2`, `1`, `host` | nein | CPU |
| &emsp;`cpu_flags`, `cpu_limit`, `cpu_units`, `cpu_affinity`, `cpu_architecture`, `cpu_hotplugged`, `cpu_numa` |  | - | nein | CPU-Details. `cpu_numa` ist `true`, wenn `numa` gesetzt ist |
| &emsp;`numa` | list(Dict) | - | nein | `cpus`, `memory`, `hostnodes`, `policy`, `device` |
| &emsp;`memory` | Integer | `2048` | nein | Arbeitsspeicher in MB |
| &emsp;`memory_balloon`, `memory_shared`, `memory_hugepages`, `memory_keep_hugepages` |  | - | nein | Speicherdetails. `memory_balloon` ist das Minimum in MB |
| &emsp;`disks` | list(Dict) | `[]` | nein | Disks |
| &emsp;&emsp;`size` | Integer | - | ja | Größe in GB. Nicht kleiner als die geklonte oder importierte Disk |
| &emsp;&emsp;`datastore`, `interface` | String | `proxmox_vm_datastore`; `scsi0`, `scsi1`, ... | nein | Speicherort und Schnittstelle |
| &emsp;&emsp;`import_from`, `file_id`, `path_in_datastore` | String | - | nein | Zu importierendes Image (Name aus `proxmox_files` oder Datei-ID) oder vorhandenes Volume zum Anhängen |
| &emsp;&emsp;`discard`, `ssd`, `iothread` |  | `"on"`, `true`, `true` | nein | SSD-Verhalten |
| &emsp;&emsp;`file_format`, `cache`, `aio`, `queues`, `backup`, `replicate`, `serial` |  | - | nein | Weitere Optionen |
| &emsp;&emsp;`speed` | Dict | - | nein | Limits in MB/s und IOPS: `read`, `write`, `iops_read`, `iops_write`, jeweils auch mit `_burstable` |
| &emsp;`networks` | list(Dict) | `[{bridge: vmbr0}]` | nein | Netzwerkgeräte |
| &emsp;&emsp;`bridge`, `model` | String | `vmbr0`, `virtio` | nein | Bridge und Karte |
| &emsp;&emsp;`vlan_id`, `trunks`, `mac_address`, `mtu`, `queues`, `rate_limit`, `disconnected`, `enabled` |  | - | nein | Weitere Optionen. `trunks` ist eine Liste von VLAN-IDs |
| &emsp;&emsp;`firewall` | Boolean | `true`, wenn die VM einen Schlüssel `firewall` hat | nein | Firewall-Regeln auf dieses Gerät anwenden |
| &emsp;`init` | Dict | - | nein | Cloud-Init-Laufwerk |
| &emsp;&emsp;`dns_servers`, `dns_domain` |  | - | nein | DNS |
| &emsp;&emsp;`ip_config` | Dict / list(Dict) | - | nein | `ipv4_addr` (CIDR oder `dhcp`), `ipv4_gw`, `ipv6_addr`, `ipv6_gw`. Ein Eintrag je Netzwerk |
| &emsp;&emsp;`user` | Dict | - | nein | `name`, `keys` (String oder Liste), `password`. Der Provider unterstützt einen Benutzer |
| &emsp;&emsp;`user_data`, `vendor_data`, `network_data`, `meta_data` | String | - | nein | Eigene Snippets (Name aus `proxmox_files` oder Datei-ID) |
| &emsp;&emsp;`datastore`, `interface`, `type`, `file_format`, `upgrade` |  | - | nein | Details zum Laufwerk |
| &emsp;`bootstrap` | Dict | - | nein | Eingebettete Cloud-Config, siehe [Eingebettete Cloud-Config](#eingebettete-cloud-config) |
| &emsp;`agent` | Boolean / Dict | `false` | nein | QEMU Guest Agent: `enabled`, `timeout`, `trim`, `type`, `wait_for_ip`. Nur aktivieren, wenn er im Gast installiert ist |
| &emsp;`machine`, `bios`, `os_type`, `scsi_hardware` | String | `q35`, `seabios`, `l26`, `virtio-scsi-single` | nein | Hardware. `bios: ovmf` ergänzt eine EFI-Disk |
| &emsp;`secure_boot`, `efi_type`, `efi_datastore`, `efi_file_format` |  | `false`, `4m` | nein | EFI-Disk |
| &emsp;`tpm`, `tpm_version`, `tpm_datastore` |  | `false`, `v2.0` | nein | TPM |
| &emsp;`serial` | Boolean / list(String) | `true` | nein | Serielle Konsole oder eine Liste von Geräten |
| &emsp;`vga` | String / Dict | - | nein | Typ oder `type`, `memory`, `clipboard` |
| &emsp;`cdrom` | String / Dict | - | nein | ISO-Datei-ID oder `file_id`, `interface` |
| &emsp;`pci_devices` | list(Dict) | - | nein | `mapping` oder `id`, `device`, `mdev`, `pcie`, `rombar`, `rom_file`, `xvga` |
| &emsp;`usb_devices` | list(Dict) | - | nein | `mapping` oder `host`, `usb3` |
| &emsp;`virtiofs` | list(Dict) | - | nein | `mapping`, `cache`, `direct_io`, `expose_acl`, `expose_xattr` |
| &emsp;`smbios` | Dict | - | nein | `uuid`, `family`, `manufacturer`, `product`, `serial`, `sku`, `version` |
| &emsp;`rng` | Dict | - | nein | `source`, `max_bytes`, `period` |
| &emsp;`watchdog` | Dict | - | nein | `enabled`, `model`, `action` |
| &emsp;`audio_device` | Dict | - | nein | `enabled`, `device`, `driver` |
| &emsp;`amd_sev` | Dict | - | nein | `type`, `allow_smt`, `kernel_hashes`, `no_debug`, `no_key_sharing` |
| &emsp;`boot_order`, `acpi`, `hotplug`, `keyboard_layout`, `tablet_device`, `kvm_arguments`, `hook_script_file_id` |  | - | nein | Werden unverändert übernommen |
| &emsp;`firewall`, `ha`, `replication`, `acls` |  | - | nein | Siehe [Ressourcen eines Gasts](#ressourcen-eines-gasts) |
| `proxmox_vm_*` |  | siehe `defaults/main.yml` | nein | Standardwerte für die Schlüssel oben, z. B. `proxmox_vm_cpu_cores` |
| `proxmox_vm_presets` | list(Dict) | `[]` | nein | Siehe [Presets](#presets) |

### Container

`proxmox_containers` deckt jede Container-Einstellung des Providers ab.

| Variable | Typ | Standard | Pflicht | Beschreibung |
|---|---|---|---|---|
| `proxmox_containers` | list(Dict) | `[]` | nein | LXC-Container |
| &emsp;`name` | String | - | ja | Name und Standard für `hostname` |
| &emsp;`preset` | String | - | nein | Eintrag aus `proxmox_container_presets` als Grundlage |
| &emsp;`image`, `os_type` | String | siehe Defaults, `debian` | nein | OS-Template (Name aus `proxmox_files` oder Datei-ID) und passender Typ |
| &emsp;`datastore`, `disk_size` |  | `local-lvm`, `8` | nein | Root-Dateisystem, Größe in GB |
| &emsp;`disk_acl`, `disk_mount_options`, `disk_quota`, `disk_replicate` |  | - | nein | Optionen des Root-Dateisystems |
| &emsp;`cpu_cores`, `memory`, `swap` | Integer | `1`, `512`, `0` | nein | Ressourcen, Speicher in MB |
| &emsp;`cpu_limit`, `cpu_units`, `cpu_architecture` |  | - | nein | CPU-Details |
| &emsp;`unprivileged` | Boolean | `true` | nein | Unprivilegierter Container |
| &emsp;`features` | Dict | `{nesting: true}` | nein | `nesting`, `keyctl`, `fuse`, `mknod`, `mount` |
| &emsp;`networks` | list(Dict) | `[{bridge: vmbr0}]` | nein | `bridge`, `name` (Standard `eth0`, `eth1`, ...), `vlan_id`, `mac_address`, `mtu`, `rate_limit`, `enabled`, `host_managed`, `firewall` |
| &emsp;`mounts` | list(Dict) | - | nein | `volume`, `path`, `size`, `read_only`, `backup`, `shared`, `replicate`, `acl`, `quota`, `mount_options` |
| &emsp;`devices` | list(Dict) | - | nein | Geräte-Durchreichung: `path`, `uid`, `gid`, `mode`, `deny_write` |
| &emsp;`idmaps` | list(Dict) | - | nein | `type`, `container_id`, `host_id`, `size`. Benötigt SSH |
| &emsp;`init` | Dict | - | nein | `dns_servers`, `dns_domain`, `ip_config` wie bei VMs, `root` mit `keys` und `password`, `entrypoint` |
| &emsp;`environment_variables` | Dict | - | nein | Umgebung des Init-Prozesses |
| &emsp;`console` | Dict | - | nein | `enabled`, `type`, `tty_count` |
| &emsp;`wait_for_ip` | Dict | - | nein | `ipv4`, `ipv6`, `cidrs`, `interfaces`, `timeout` |
| &emsp;`timeouts` | Dict | - | nein | Sekunden für `clone`, `create`, `delete`, `migrate`, `update` |
| &emsp;`hostname`, `node`, `vm_id`, `description`, `tags`, `pool`, `protection`, `migrate`, `template`, `started`, `on_boot`, `startup`, `clone`, `clone_full`, `clone_datastore`, `clone_node`, `hook_script_file_id`, `purge_on_destroy`, `delete_unreferenced_disks_on_destroy` |  |  | nein | Wie bei VMs |
| &emsp;`firewall`, `ha`, `replication`, `acls` |  | - | nein | Siehe [Ressourcen eines Gasts](#ressourcen-eines-gasts) |
| `proxmox_container_*` |  | siehe `defaults/main.yml` | nein | Standardwerte für die Schlüssel oben |
| `proxmox_container_presets` | list(Dict) | `[]` | nein | Siehe [Presets](#presets) |

## Arbeiten mit der Rolle

### Presets

Presets enthalten Einstellungen, die sich mehrere Gäste teilen. Die eigenen Schlüssel des Gasts haben Vorrang:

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

Dicts wie `init` werden zusammengeführt, Listen wie `disks` ersetzt. Eine Änderung am Preset ändert jeden Gast, der es verwendet; eine Änderung an `clone` legt diese Gäste neu an.

### Ressourcen eines Gasts

Ressourcen, die zu einer VM oder einem Container gehören, stehen unter diesem Eintrag. Die Rolle erzeugt die passenden OpenTofu-Ressourcen und verknüpft sie mit der ID des Gasts:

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

Dasselbe Format gilt für das Datacenter (`proxmox_cluster.firewall`), Nodes und Gäste:

| Schlüssel | Datacenter | Node | Gast |
|---|---|---|---|
| `enabled` | ja, nötig zum Verwalten der Optionen | ja | ja, Standard `true` |
| `input_policy`, `output_policy` | ja |  | ja, Standard `DROP` und `ACCEPT` |
| `aliases`, `ipsets` | ja |  | ja |
| `rules` mit `in`, `out`, `forward` | ja | ja | `in`, `out` |
| `security_groups` | definiert sie: `name`, `comment`, `rules` | verwendet sie über den Namen | verwendet sie über den Namen |
| weitere | `forward_policy`, `ebtables`, `log_ratelimit` | `nftables`, `ndp`, `nosmurfs`, `tcpflags`, `log_level_*`, `nf_conntrack_*`, ... | `dhcp`, `ndp`, `radv`, `ipfilter`, `macfilter`, `log_level_in`, `log_level_out` |

Eine Regel akzeptiert `action` (Standard `ACCEPT`), `macro`, `proto`, `source`, `sport`, `dest`, `dport`, `iface`, `log`, `comment` und `enabled`. IP-Sets werden als `+dc/<name>` oder `+guest/<name>` angegeben, Aliase als `dc/<name>` oder `guest/<name>`.

Proxmox setzt Regeln für Nodes und Gäste nur durch, solange die Datacenter-Firewall aktiv ist:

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

> **Nicht selbst aussperren.** Den Zugriff auf die Nodes (Ports 22 und 8006) in derselben Änderung erlauben, die die Firewall aktiviert. Die Rolle legt zuerst die Regeln an und aktiviert die Firewall zuletzt. Bevor dieser Abschnitt *entfernt* wird, `enabled: false` setzen und anwenden: Beim Zerstören werden die Regeln gelöscht, die Firewall bleibt aber mit der Policy `DROP` aktiv.

### Eingebettete Cloud-Config

`bootstrap` übergibt beim ersten Start eine vollständige Cloud-Config, ohne Snippets oder SSH:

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

Es lässt sich nicht mit `init` kombinieren. Der Guest Agent muss wie oben aktiviert und installiert sein, außer `wait_for: poweroff` ist gesetzt. Weitere Schlüssel: `vendor_data`, `network_config`, `meta_data`, `file_name`, `interface`, `timeout`. Um die Daten später zu ändern, muss die VM ersetzt werden.

### Verknüpfungen zwischen Ressourcen

Für alles andere, was ebenfalls definiert ist, genügt der einfache `name`: Pools, Storages, Dateien, Benutzer, Gruppen, Rollen, Gäste, Bridges, Security Groups, Hardware-Mappings und so weiter. Die Rolle macht daraus eine OpenTofu-Referenz, sodass alles in der richtigen Reihenfolge angelegt wird. Namen, die sie nicht verwaltet, etwa ein vorhandenes `local-lvm`, werden unverändert übernommen.

Für alles Weitere dürfen Strings OpenTofu-Ausdrücke wie `"${var.db_password}"` enthalten. `$${` steht für ein wörtliches `${`, z. B. für Shell-Variablen in Cloud-Init-Daten, und `%%{` für ein wörtliches `%{`. Ausdrücke dürfen keine doppelten Anführungszeichen enthalten.

### Namen und Labels

In einem Label nicht erlaubte Zeichen werden durch `_` ersetzt (`ops@pve` wird zu `ops_pve`). OpenTofu verfolgt eine Ressource über ihr Label, eine Änderung von `name` ersetzt sie also. Um eine VM ohne Ersetzen umzubenennen, das alte Label behalten:

```yaml
proxmox_vms:
  - name: web-new
    tf_name: web-old
```

Auf einen solchen Eintrag mit seinem neuen `name` verweisen. `tf_name` ist auch nötig, wenn zwei Einträge desselben Typs denselben Namen haben, z. B. derselbe Download auf zwei Nodes.

### Ressourcentypen und Abkündigungen

Der Provider stellt seine Typen von `proxmox_virtual_environment_*` auf `proxmox_*` um, und die beiden Namen sind nicht immer austauschbar. Die Templates verwenden den neuen Namen überall dort, wo der alte abgekündigt ist. VMs nutzen weiterhin `proxmox_virtual_environment_vm`: Nur die *Data Source* dieses Namens ist abgekündigt, und laut Upstream darf die Ressource `proxmox_vm` nicht produktiv eingesetzt werden ("MUST NOT be used in production").

Wird ein Typ später in einem Template umbenannt, einen `moved`-Block ergänzen, um die vorhandenen Ressourcen zu behalten.

### Vorhandene Ressourcen

OpenTofu kennt bereits vorhandene Ressourcen wie `vmbr0` oder den Storage `local` nicht. Sie müssen vor dem ersten Apply importiert werden, z. B. mit einem `import`-Block in einer eigenen Datei. Das Format der Import-ID ist je Ressourcentyp dokumentiert.

```hcl
# terraform/imports.tf
import {
  to = proxmox_storage_directory.local
  id = "local"
}
```

Der Plan zeigt dann, worin sich das YAML vom Server unterscheidet. Das YAML anpassen, bis keine ungewollten Änderungen mehr erscheinen.

### Eigenheiten des Providers

Beobachtet mit Provider 0.127.0 auf Proxmox VE 9.3:

- Der Provider markiert Directory- und LVM-Storages standardmäßig als gemeinsam genutzt. Die Rolle setzt `shared: false`, weil ein Cluster sonst annimmt, dass jeder Node dieselben Dateien sieht. Für Verzeichnisse auf gemeinsamem Storage selbst `shared: true` setzen.
- `vlan_id` an einer Bridge ohne `ports` benötigt `vlan_aware: true` an der Bridge, sonst startet der Gast nicht.
- `numa`-Einträge von VMs benötigen `hostnodes`. Ohne diese Angabe liest der Provider sie nicht zurück, und jeder Plan zeigt eine Änderung.
- `audio_device` mit dem Treiber `spice` benötigt eine SPICE-Anzeige, z. B. `vga: qxl`.
- Snippet-Uploads scheitern mit "Process exited with status 142", wenn der Node aus einem Debian-Cloud-Image erstellt wurde, weil dieses root-Logins über SSH blockiert.

### Node-Netzwerk

Standardmäßig wird jedes Interface einzeln angewendet. Mit `apply_together: true` werden alle Änderungen erst vorbereitet und dann in einem Reload aktiviert. Das ist sicherer, wenn Interfaces aufeinander aufbauen:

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

Eine fehlerhafte Netzwerkänderung kann den Node vom Netz trennen, daher Konsolenzugriff bereithalten. Vorhandene Interfaces zuerst importieren.

### SDN-Netzwerke

VNets und Subnetze stehen unter ihrer Zone. Änderungen werden automatisch aktiviert, und Gäste warten darauf. Ein Gast tritt einem VNet bei, indem er dessen Namen als Bridge verwendet:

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

## Authentifizierung

Nur die Token-ID wird in `provider.tf` geschrieben. OpenTofu liest das Secret aus der Umgebung:

```bash
export TF_VAR_proxmox_token_secret="$PROXMOX_TOKEN_SECRET"
```

Andere Secrets genauso mit `proxmox_tofu_variables` behandeln. Die Werte landen trotzdem im OpenTofu-State, dieser muss also geschützt werden.

Ein API-Token kann nicht alles:

- Manche Operationen erfordern `root@pam`, z. B. ACME-Konten, Bind-Mounts in Containern, andere Container-Features als `nesting` und PCI-/USB-Durchreichung ohne Mapping.
- In den meisten dieser Fälle umgeht `proxmox_ssh: {username: root, root_ticket: true}` die Einschränkung: Der Provider führt Aufrufe an den Node dann als `root@pam` aus, mit einem über SSH erstellten Ticket. Das umgeht auch die Berechtigungen des Tokens.
- Snippet-Uploads und `idmap`-Einträge von Containern erfordern SSH-Zugriff auf den Node, konfiguriert mit `proxmox_ssh`.
- Ein Token mit Privilege Separation benötigt eigene Berechtigungen, zusätzlich zu denen seines Benutzers.

## Beispielkonfiguration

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

Das Playbook läuft gegen einen Host, der nur die Variablen trägt und nie kontaktiert wird:

```yaml
# proxmox.yml
- name: Render Proxmox resources to OpenTofu files
  hosts: proxmox
  gather_facts: false
  roles:
    - betuxy.toolbox.proxmox
```

Rendern und anwenden:

```bash
ansible-playbook -i inventory proxmox.yml
cd terraform
export TF_VAR_proxmox_token_secret="$PROXMOX_TOKEN_SECRET"
tofu init
tofu plan -out plan.tfplan
tofu apply plan.tfplan
```

## Weiterführende Links

- [Dokumentation des Providers bpg/proxmox](https://registry.terraform.io/providers/bpg/proxmox/latest/docs)
- [Anleitungen zum Provider](https://github.com/bpg/terraform-provider-proxmox/tree/main/docs/guides) und [Umstellung der Ressourcentypen](https://github.com/bpg/terraform-provider-proxmox/blob/main/docs/adr/007-resource-type-name-migration.md)
- [Berechtigungen in Proxmox VE](https://pve.proxmox.com/pve-docs/pveum.1.html#_privileges)
- [Import-Blöcke in OpenTofu](https://opentofu.org/docs/language/import/)

## Abhängigkeiten

Keine.

## Lizenz

MIT-0

## Autor

betuxy
