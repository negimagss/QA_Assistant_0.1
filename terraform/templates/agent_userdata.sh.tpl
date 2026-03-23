#!/bin/bash
set -euo pipefail
exec > >(tee /var/log/user-data.log | logger -t user-data) 2>&1

echo "=== Installing dependencies ==="
dnf update -y
dnf install -y docker aws-cli

systemctl enable --now docker

# ── Pull Gemini API key from SSM Parameter Store ──────────────────────────────
# Key is stored as a SecureString — never hardcoded, never in env files on disk
echo "=== Fetching secrets from SSM ==="
GEMINI_API_KEY=$(aws ssm get-parameter \
  --region ${region} \
  --name "${gemini_api_key_ssm_path}" \
  --with-decryption \
  --query "Parameter.Value" \
  --output text)

# ── ECR login (if image is from ECR) ─────────────────────────────────────────
REGISTRY=$(echo "${agent_image}" | cut -d/ -f1)
if [[ "$REGISTRY" == *.amazonaws.com ]]; then
  echo "=== Logging in to ECR ==="
  aws ecr get-login-password --region ${region} \
    | docker login --username AWS --password-stdin "$REGISTRY"
fi

# ── Pull latest image ─────────────────────────────────────────────────────────
echo "=== Pulling image: ${agent_image} ==="
docker pull ${agent_image}

# ── Run the QA agent container ────────────────────────────────────────────────
echo "=== Starting QA agent container ==="
docker run -d \
  --name qa-agent \
  --restart unless-stopped \
  -p ${agent_port}:${agent_port} \
  -e GEMINI_API_KEY="$GEMINI_API_KEY" \
  -v /tmp/runs:/tmp/runs \
  ${agent_image}

# ── Systemd unit — restart container on reboot ────────────────────────────────
cat > /etc/systemd/system/qa-agent.service << 'UNIT'
[Unit]
Description=QA Agent Docker Container
After=docker.service
Requires=docker.service

[Service]
Restart=always
ExecStart=/usr/bin/docker start -a qa-agent
ExecStop=/usr/bin/docker stop qa-agent

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable qa-agent

echo "=== Agent ready on port ${agent_port} ==="
