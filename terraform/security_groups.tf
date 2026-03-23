# ── NGINX (public) ────────────────────────────────────────────────────────────
# Accepts HTTP from the internet.
# Talks to the agent only on the agent port.

resource "aws_security_group" "nginx" {
  name        = "${local.name_prefix}-nginx"
  description = "NGINX reverse proxy — public internet ingress"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTP from internet"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "HTTPS from internet (when you add TLS)"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  # Optional SSH — only if key_name is set
  dynamic "ingress" {
    for_each = var.key_name != "" ? [1] : []
    content {
      description = "SSH"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = ["0.0.0.0/0"]   # lock down to your IP in prod
    }
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${local.name_prefix}-nginx-sg" }
}

# ── Agent (private) ───────────────────────────────────────────────────────────
# Only accepts traffic from NGINX on the agent port.
# No direct internet ingress — all access goes through NGINX.

resource "aws_security_group" "agent" {
  name        = "${local.name_prefix}-agent"
  description = "QA agent — only reachable from NGINX"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "FastAPI from NGINX only"
    from_port       = var.agent_port
    to_port         = var.agent_port
    protocol        = "tcp"
    security_groups = [aws_security_group.nginx.id]
  }

  # Optional SSH via Session Manager (no port 22 needed with SSM)
  # Add aws:ssm:* to IAM role instead.

  egress {
    description = "Outbound via NAT (Docker pulls, Gemini API, etc.)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${local.name_prefix}-agent-sg" }
}
