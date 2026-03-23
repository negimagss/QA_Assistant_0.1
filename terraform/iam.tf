# ── Agent IAM role ────────────────────────────────────────────────────────────
# Grants the agent EC2 instance:
#   - SSM Session Manager access (SSH-less shell access)
#   - Read the Gemini API key from SSM Parameter Store
#   - Pull images from ECR

resource "aws_iam_role" "agent" {
  name = "${local.name_prefix}-agent-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# SSM Session Manager — access instance without opening port 22
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.agent.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# ECR — pull the Docker image
resource "aws_iam_role_policy_attachment" "ecr" {
  role       = aws_iam_role.agent.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly"
}

# SSM Parameter Store — read the Gemini API key (SecureString)
resource "aws_iam_role_policy" "ssm_params" {
  name = "${local.name_prefix}-ssm-params"
  role = aws_iam_role.agent.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ssm:GetParameter", "ssm:GetParameters"]
      Resource = "arn:aws:ssm:${var.region}:*:parameter${var.gemini_api_key_ssm_path}"
    }]
  })
}

resource "aws_iam_instance_profile" "agent" {
  name = "${local.name_prefix}-agent-profile"
  role = aws_iam_role.agent.name
}

# ── NGINX IAM role ────────────────────────────────────────────────────────────
# Minimal — just SSM access for shell access if needed

resource "aws_iam_role" "nginx" {
  name = "${local.name_prefix}-nginx-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "nginx_ssm" {
  role       = aws_iam_role.nginx.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "nginx" {
  name = "${local.name_prefix}-nginx-profile"
  role = aws_iam_role.nginx.name
}
