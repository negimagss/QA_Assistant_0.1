output "app_url" {
  description = "Public URL to access the QA agent UI"
  value       = "http://${aws_eip.nginx.public_ip}"
}

output "nginx_public_ip" {
  description = "Elastic IP of the NGINX instance"
  value       = aws_eip.nginx.public_ip
}

output "nginx_public_dns" {
  description = "Public DNS of the NGINX instance"
  value       = aws_eip.nginx.public_dns
}

output "agent_private_ip" {
  description = "Private IP of the agent instance (not reachable from internet)"
  value       = local.agent_instance.private_ip
}

output "ssm_session_agent" {
  description = "AWS CLI command to open a shell on the agent via SSM (no SSH key needed)"
  value       = "aws ssm start-session --region ${var.region} --target ${local.agent_instance.id}"
}

output "ssm_session_nginx" {
  description = "AWS CLI command to open a shell on NGINX via SSM"
  value       = "aws ssm start-session --region ${var.region} --target ${aws_instance.nginx.id}"
}

output "agent_logs" {
  description = "Command to tail agent startup logs via SSM"
  value       = "aws ssm start-session --region ${var.region} --target ${local.agent_instance.id} --document-name AWS-StartInteractiveCommand --parameters command='tail -f /var/log/user-data.log'"
}
