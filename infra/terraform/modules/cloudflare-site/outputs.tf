output "hostname" {
  value = var.hostname != "" ? var.hostname : "${var.worker_name}.<account>.workers.dev"
}
