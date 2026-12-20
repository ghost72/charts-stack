FROM tecnativa/docker-socket-proxy:0.3.0

ENV SOCKET_GID=100

RUN test "$(grep -Fxc '    bind ${BIND_CONFIG}' /usr/local/etc/haproxy/haproxy.cfg.template)" -eq 1 \
    && sed -i 's|^    bind ${BIND_CONFIG}$|    bind /run/docker-proxy/docker.sock mode 660 gid "${SOCKET_GID}"|' /usr/local/etc/haproxy/haproxy.cfg.template \
    && mkdir -p /run/docker-proxy \
    && haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg.template
