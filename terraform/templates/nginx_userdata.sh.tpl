#!/bin/bash
set -euo pipefail
exec > >(tee /var/log/user-data.log | logger -t user-data) 2>&1

echo "=== Installing NGINX ==="
dnf update -y
dnf install -y nginx

# ── NGINX config ──────────────────────────────────────────────────────────────
# Key settings for SSE streaming:
#   proxy_buffering off    — don't buffer, send chunks as they arrive
#   proxy_read_timeout     — long timeout for slow/long-running test runs
#   chunked_transfer_encoding on — required for SSE

cat > /etc/nginx/conf.d/qa-agent.conf << 'NGINXCONF'
upstream qa_agent {
    server ${agent_host}:${agent_port};
    keepalive 32;
}

server {
    listen 80;
    server_name _;

    # Health check endpoint — NGINX itself answers, no backend needed
    location /health {
        return 200 "ok\n";
        add_header Content-Type text/plain;
    }

    location / {
        proxy_pass         http://qa_agent;
        proxy_http_version 1.1;

        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   Connection        '';   # keepalive to upstream

        # SSE — must disable buffering or the event stream never reaches client
        proxy_buffering            off;
        proxy_cache                off;
        proxy_read_timeout         3600s;
        proxy_send_timeout         3600s;
        chunked_transfer_encoding  on;
    }
}
NGINXCONF

# Remove default config
rm -f /etc/nginx/conf.d/default.conf

# Test config then start
nginx -t
systemctl enable --now nginx

echo "=== NGINX ready — proxying to ${agent_host}:${agent_port} ==="
