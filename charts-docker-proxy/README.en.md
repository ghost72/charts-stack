# Docker API proxy

[Deutsch](README.md)

This image extends `tecnativa/docker-socket-proxy:0.3.0` only to replace its
TCP listener with a Unix socket. Existing API filters are unchanged;
Compose sets `CONTAINERS=1` and `POST=0`.

- Only the proxy mounts the real engine socket.
- Proxy: `network_mode: none`, no TCP listener.
- Socket: `/run/docker-proxy/docker.sock`, mode `0660`, group `SOCKET_GID`.
  Compose uses `PGID` (default 100) for this group.
- Only Watchdog and Dashboard receive the socket volume, mounted read-only.
  They use `DOCKER_HOST=unix:///run/docker-proxy/docker.sock`.
- The volume contains transient IPC files only, not application data.
  Do not back it up, mount it into other services or replace it with a
  bind mount into a NAS data directory.

The build fails if the expected upstream listener template is absent or
HAProxy rejects the modified configuration. Inspect responses may still
contain secrets; both clients remain trusted. For building, testing and
targeted deployment, see the [stack README](../README.md).
