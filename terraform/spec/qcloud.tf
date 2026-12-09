#==============================================================#
# File      :   qcloud.tf
# Desc      :   1-node pigsty meta for QCloud / Tencent Cloud (Debian 12/13)
# Ctime     :   2025-01-07
# Mtime     :   2026-08-24
# Path      :   terraform/spec/qcloud.tf
# Docs      :   https://pigsty.io/docs/deploy/terraform
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
# This OpenTofu-first spec creates a single-node Pigsty deployment
# on Tencent Cloud (QCloud) with the following resources:
#   - VPC with 10.10.10.0/24 CIDR
#   - Subnet in the specified availability zone
#   - Security group allowing all traffic (demo only)
#   - CVM instance (pg-meta) with public IP
#
# Usage:
#   export TENCENTCLOUD_SECRET_ID="your_secret_id"
#   export TENCENTCLOUD_SECRET_KEY="your_secret_key"
#   tofu init
#   tofu plan
#   tofu apply
#==============================================================#


#===========================================================#
# Architecture, Instance Type, OS Images
#===========================================================#
variable "architecture" {
  description = "The architecture type (amd64 or arm64)"
  type        = string
  default     = "amd64"    # comment this to use arm64
  #default     = "arm64"   # uncomment this to use arm64
}

variable "distro" {
  description = "The distro code (d12 or d13)"
  type        = string
  default     = "d12"      # d12 = Debian 12, d13 = Debian 13
}

variable "region" {
  description = "QCloud region (e.g., ap-guangzhou, ap-shanghai, ap-beijing)"
  type        = string
  default     = "ap-guangzhou"
}

variable "zone" {
  description = "QCloud availability zone"
  type        = string
  default     = "ap-guangzhou-7"
}

variable "password" {
  description = "Instance root password"
  type        = string
  default     = "PigstyDemo4"
}

locals {
  bandwidth = 100  # internet bandwidth in Mbps
  disk_size = 40   # system disk size in GB

  # Instance types for QCloud
  # S5: Standard 5th gen (amd64), SR1: Standard ARM (arm64)
  instance_type_map = {
    amd64 = "S5.MEDIUM4"    # 2 vCPU, 4 GiB
    arm64 = "SR1.MEDIUM4"   # 2 vCPU, 4 GiB (ARM)
  }

  selected_instype = local.instance_type_map[var.architecture]
  image_arch       = { amd64 = "x86_64", arm64 = "arm" }[var.architecture]
  debian_major     = { d12 = "12", d13 = "13" }[var.distro]
  version_pattern  = "(?i)\\bDebian\\s*(?:(?:GNU/Linux|Server)\\s+)?${local.debian_major}\\.([0-9]+)"
}


#===========================================================#
# Provider Requirements: QCloud (Tencent Cloud)
#===========================================================#
terraform {
  required_version = ">= 1.2"
  required_providers {
    tencentcloud = {
      source  = "tencentcloudstack/tencentcloud"
      version = "~> 1.81"
    }
  }
}


#===========================================================#
# QCloud Credentials
#===========================================================#
# Set credentials via environment variables:
#   export TENCENTCLOUD_SECRET_ID="your_secret_id"
#   export TENCENTCLOUD_SECRET_KEY="your_secret_key"
provider "tencentcloud" {
  region = var.region
}


#===========================================================#
# Data Sources
#===========================================================#
# Query available instance types in the specified zone
data "tencentcloud_instance_types" "default" {
  cpu_core_count   = 2
  memory_size      = 4
  exclude_sold_out = true

  filter {
    name   = "instance-charge-type"
    values = ["POSTPAID_BY_HOUR"]
  }
  filter {
    name   = "zone"
    values = [var.zone]
  }
}

# Query Debian public images
data "tencentcloud_images" "debian" {
  instance_type = local.selected_instype
  image_type    = ["PUBLIC_IMAGE"]
  os_name       = "Debian"
}

locals {
  # Rank point releases numerically, then use the creation time for rebuilds.
  compatible_images = {
    for image in data.tencentcloud_images.debian.images : image.image_id => {
      version      = regexall(local.version_pattern, "${image.os_name} ${image.image_name}")
      created_time = image.created_time
    } if image.architecture == local.image_arch && image.image_state == "NORMAL"
  }
  ranked_images = {
    for id, image in local.compatible_images :
    format("%08d/%s/%s", tonumber(image.version[0][0]), image.created_time, id) => id
    if length(image.version) > 0
  }
  selected_image_id = try(reverse(values(local.ranked_images))[0], null)
}


#===========================================================#
# VPC: Pigsty Virtual Private Cloud
#===========================================================#
resource "tencentcloud_vpc" "pigsty_vpc" {
  name       = "pigsty-vpc"
  cidr_block = "10.10.10.0/24"
  tags = {
    Project   = "pigsty"
    ManagedBy = "terraform"
  }
}


#===========================================================#
# Route Table
#===========================================================#
resource "tencentcloud_route_table" "pigsty_rt" {
  name   = "pigsty-rt"
  vpc_id = tencentcloud_vpc.pigsty_vpc.id
}


#===========================================================#
# Subnet
#===========================================================#
resource "tencentcloud_subnet" "pigsty_subnet" {
  name              = "pigsty-subnet"
  cidr_block        = "10.10.10.0/24"
  availability_zone = var.zone
  vpc_id            = tencentcloud_vpc.pigsty_vpc.id
  route_table_id    = tencentcloud_route_table.pigsty_rt.id
}


#===========================================================#
# Security Group: Allow all traffic (demo only)
#===========================================================#
# WARNING: This security group allows all inbound/outbound traffic.
# For production use, restrict to necessary ports only.
resource "tencentcloud_security_group" "pigsty_sg" {
  name        = "pigsty-sg"
  description = "Pigsty Security Group - Allow all traffic (demo only)"
}

resource "tencentcloud_security_group_lite_rule" "pigsty_sg_rule" {
  security_group_id = tencentcloud_security_group.pigsty_sg.id

  ingress = [
    "ACCEPT#0.0.0.0/0#ALL#ALL"
  ]

  egress = [
    "ACCEPT#0.0.0.0/0#ALL#ALL"
  ]
}


#===========================================================#
# CVM Instance: pg-meta (Pigsty Meta Node)
#===========================================================#
resource "tencentcloud_instance" "pg-meta" {
  instance_name              = "pg-meta"
  hostname                   = "pg-meta"
  instance_type              = local.selected_instype
  availability_zone          = var.zone
  vpc_id                     = tencentcloud_vpc.pigsty_vpc.id
  subnet_id                  = tencentcloud_subnet.pigsty_subnet.id
  orderly_security_groups    = [tencentcloud_security_group.pigsty_sg.id]
  image_id                   = local.selected_image_id
  password                   = var.password
  private_ip                 = "10.10.10.10"
  allocate_public_ip         = true
  internet_max_bandwidth_out = local.bandwidth

  system_disk_type = "CLOUD_PREMIUM"
  system_disk_size = local.disk_size

  lifecycle {
    precondition {
      condition     = local.selected_image_id != null
      error_message = "No available Debian ${local.debian_major}.x ${var.architecture} public image matches ${local.selected_instype} in ${var.region}."
    }
  }

  tags = {
    Name      = "pg-meta"
    Project   = "pigsty"
    ManagedBy = "terraform"
  }
}


#===========================================================#
# Output
#===========================================================#
output "meta_ip" {
  description = "Public IP of pg-meta instance"
  value       = tencentcloud_instance.pg-meta.public_ip
}

output "ssh_command" {
  description = "SSH command to connect (use sshpass or ssh key)"
  value       = "sshpass -p ${var.password} ssh root@${tencentcloud_instance.pg-meta.public_ip}"
}
