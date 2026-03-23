variable "region" {
  description = "AWS region"
  type        = string
  default     = "us-east-1"
}

variable "project" {
  description = "Project name — used as prefix for all resource names"
  type        = string
  default     = "qa-agent"
}

variable "env" {
  description = "Environment tag (dev / staging / prod)"
  type        = string
  default     = "dev"
}

variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.10.0.0/16"
}

# ── EC2 ──────────────────────────────────────────────────────────────────────

variable "nginx_instance_type" {
  description = "Instance type for the NGINX proxy (public subnet)"
  type        = string
  default     = "t3.micro"   # ~$7/month, just proxying traffic
}

variable "agent_instance_type" {
  description = "Instance type for the QA agent (private subnet)"
  type        = string
  default     = "t3.medium"  # CPU-only; swap to g5.xlarge for GPU/Qwen-VL
}

variable "agent_use_spot" {
  description = "Run agent on a spot instance (saves ~70% vs on-demand)"
  type        = bool
  default     = true
}

variable "agent_spot_max_price" {
  description = "Max spot price in USD/hr (leave empty = on-demand price cap)"
  type        = string
  default     = ""
}

variable "key_name" {
  description = "EC2 key pair name for SSH access (leave empty to disable SSH)"
  type        = string
  default     = ""
}

# ── App config ────────────────────────────────────────────────────────────────

variable "gemini_api_key_ssm_path" {
  description = "SSM Parameter Store path holding the Gemini API key (SecureString)"
  type        = string
  default     = "/qa-agent/GEMINI_API_KEY"
}

variable "agent_image" {
  description = "Docker image for the QA agent (ECR URI or Docker Hub image)"
  type        = string
  # e.g. "123456789012.dkr.ecr.us-east-1.amazonaws.com/qa-agent:latest"
}

variable "agent_port" {
  description = "Port the FastAPI server listens on inside the container"
  type        = number
  default     = 8080
}
