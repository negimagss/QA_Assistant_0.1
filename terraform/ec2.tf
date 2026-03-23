# ── NGINX EC2 (public subnet) ─────────────────────────────────────────────────

resource "aws_instance" "nginx" {
  ami                    = data.aws_ami.al2023.id
  instance_type          = var.nginx_instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.nginx.id]
  iam_instance_profile   = aws_iam_instance_profile.nginx.name
  key_name               = var.key_name != "" ? var.key_name : null

  user_data = base64encode(templatefile("${path.module}/templates/nginx_userdata.sh.tpl", {
    agent_host = aws_instance.agent.private_ip   # or spot if enabled
    agent_port = var.agent_port
  }))

  # Replace instance on user_data change
  user_data_replace_on_change = true

  tags = { Name = "${local.name_prefix}-nginx" }

  # NGINX depends on agent being up first so it has a private IP to proxy to
  depends_on = [aws_instance.agent]
}

resource "aws_eip" "nginx" {
  instance = aws_instance.nginx.id
  domain   = "vpc"
  tags     = { Name = "${local.name_prefix}-nginx-eip" }
}

# ── Agent EC2 (private subnet) — spot or on-demand ───────────────────────────

locals {
  agent_userdata = base64encode(templatefile("${path.module}/templates/agent_userdata.sh.tpl", {
    region                  = var.region
    agent_image             = var.agent_image
    agent_port              = var.agent_port
    gemini_api_key_ssm_path = var.gemini_api_key_ssm_path
  }))
}

# On-demand path (used when agent_use_spot = false)
resource "aws_instance" "agent" {
  count = var.agent_use_spot ? 0 : 1

  ami                    = data.aws_ami.al2023.id
  instance_type          = var.agent_instance_type
  subnet_id              = aws_subnet.private.id
  vpc_security_group_ids = [aws_security_group.agent.id]
  iam_instance_profile   = aws_iam_instance_profile.agent.name
  key_name               = var.key_name != "" ? var.key_name : null

  user_data                   = local.agent_userdata
  user_data_replace_on_change = true

  root_block_device {
    volume_size           = 30
    volume_type           = "gp3"
    delete_on_termination = true
  }

  tags = { Name = "${local.name_prefix}-agent" }
}

# Spot path (used when agent_use_spot = true)
resource "aws_spot_instance_request" "agent" {
  count = var.agent_use_spot ? 1 : 0

  ami                    = data.aws_ami.al2023.id
  instance_type          = var.agent_instance_type
  subnet_id              = aws_subnet.private.id
  vpc_security_group_ids = [aws_security_group.agent.id]
  iam_instance_profile   = aws_iam_instance_profile.agent.name
  key_name               = var.key_name != "" ? var.key_name : null
  spot_type              = "persistent"
  wait_for_fulfillment   = true

  # Leave empty to use on-demand price as cap (safest)
  spot_price = var.agent_spot_max_price != "" ? var.agent_spot_max_price : null

  user_data                   = local.agent_userdata
  user_data_replace_on_change = true

  root_block_device {
    volume_size           = 30
    volume_type           = "gp3"
    delete_on_termination = true
  }

  tags = { Name = "${local.name_prefix}-agent-spot" }
}

# Unified local — whichever was created (spot or on-demand)
locals {
  agent_instance = (
    var.agent_use_spot
    ? aws_spot_instance_request.agent[0]
    : aws_instance.agent[0]
  )
}
