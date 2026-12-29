# Dokumentation betuxy.toolbox

*[English version](../en/README.md)*

Eine wachsende Sammlung von Ansible-Rollen und Plugins für den Betrieb selbst gehosteter
Linux-Infrastruktur. Jede Rolle lässt sich einzeln verwenden; zusammengehörige Rollen sind nach
Themen gruppiert.

## Logging

| Dokument | Inhalt |
|---|---|
| [Logging-Stack](graylog-stack.md) | Zusammenspiel der drei Logging-Rollen: Voraussetzungen, Ports, Einrichtung, Beispiele, Betrieb |
| [Graylog-Konzept](graylog-concept.md) | Felder, Index-Sets, Streams, Alerts und Dashboards samt Begründung |
| [Rolle `graylog_cluster`](roles/graylog_cluster.md) | Graylog, Data Node und MongoDB in rootless Podman |
| [Rolle `graylog_setup`](roles/graylog_setup.md) | Graylog-Konfiguration als Code, PKI |
| [Rolle `vector`](roles/vector.md) | Log-Versand mit Vector |

## Virtualisierung

| Dokument | Inhalt |
|---|---|
| [Rolle `proxmox`](roles/proxmox.md) | Proxmox-VE-Ressourcen als OpenTofu-Dateien |

## Installation

```bash
ansible-galaxy collection install git+https://github.com/betuxy/toolbox.git
```

## Zu dieser Dokumentation

Die Codebeispiele sind mit der englischen Fassung identisch, Kommentare darin sind deshalb englisch.
