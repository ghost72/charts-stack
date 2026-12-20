# Docker-API-Proxy

[English](README.en.md)

Dieses Image erweitert `tecnativa/docker-socket-proxy:0.3.0` ausschließlich
um einen Unix-Socket statt des TCP-Listeners. Die vorhandenen API-Filter
bleiben unverändert; Compose setzt `CONTAINERS=1` und `POST=0`.

- Nur der Proxy mountet den echten Engine-Socket.
- Proxy: `network_mode: none`, kein TCP-Listener.
- Socket: `/run/docker-proxy/docker.sock`, Modus `0660`, Gruppe `SOCKET_GID`.
  Compose übernimmt dafür `PGID` (Standard 100).
- Nur Watchdog und Dashboard erhalten das Socket-Volume read-only.
  Sie nutzen `DOCKER_HOST=unix:///run/docker-proxy/docker.sock`.
- Das Volume enthält nur flüchtige IPC-Dateien, keine Anwendungsdaten.
  Nicht sichern, nicht in andere Dienste mounten und nicht durch einen
  Bind-Mount auf ein NAS-Datenverzeichnis ersetzen.

Der Build bricht ab, wenn das erwartete Upstream-Listener-Template nicht
gefunden wird oder HAProxy die angepasste Konfiguration ablehnt.
Inspect-Antworten können weiterhin Secrets enthalten; die beiden Clients
bleiben vertrauenswürdig. Zum Bauen, Testen und gezielten Rollout siehe
[Stack-README](../README.md).
