#==============================================================#
# File      :   aliyun-s3.tf
# Desc      :   1-node pigsty meta for Aliyun with MinIO/S3
# Ctime     :   2020-05-12
# Mtime     :   2026-11-07
# Path      :   terraform/spec/aliyun-s3.tf
# Docs      :   https://pigsty.io/docs/deploy/terraform
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#


#===========================================================#
# Architecture, Instance Type, OS Images
#===========================================================#
variable "architecture" {
  description = "The architecture type (amd64 or arm64), choose one from them"
  type        = string
  default     = "amd64" # comment this to use arm64
  #default     = "arm64"   # uncomment this to use arm64
}

variable "distro" {
  description = "The distro code (el8,el9,u22,u24,u26,d12,d13)"
  type        = string
  default     = "u26" # el7/el8/el9/el10/d11/d12/d13/u20/u22/u24/u26/an8/al3
}

variable "region" {
  description = "Aliyun region (e.g., cn-shanghai)"
  type        = string
  default     = "cn-shanghai"
}

variable "zone" {
  description = "Aliyun availability zone for VSwitch (e.g., cn-shanghai-l)"
  type        = string
  default     = "cn-shanghai-l"
}

locals {
  bandwidth        = 100                  # internet bandwidth in Mbps (100Mbps)
  disk_size        = 40                   # system disk size in GB (40GB)
  spot_policy      = "SpotWithPriceLimit" # NoSpot, SpotWithPriceLimit, SpotAsPriceGo
  spot_price_limit = 5                    # only valid when spot_policy is SpotWithPriceLimit
  instance_type_map = {
    amd64 = "ecs.c9i.xlarge"
    arm64 = "ecs.c8y.xlarge"
  }
  image_regex_map = {
    amd64 = {
      el7  = "^centos_7_9_x64"
      el8  = "^rockylinux_8_10_x64"
      el9  = "^rockylinux_9_8_x64"
      el10 = "^rockylinux_10_2_x64"
      d11  = "^debian_11_[0-9]+_x64_20G_alibase_[0-9]{8}\\.vhd$"
      d12  = "^debian_12_[0-9]+_x64_20G_alibase_[0-9]{8}\\.vhd$"
      d13  = "^debian_13_[0-9]+_x64_20G_alibase_[0-9]{8}\\.vhd$"
      u20  = "^ubuntu_20_04_x64"
      u22  = "^ubuntu_22_04_x64_20G"
      u24  = "^ubuntu_24_04_x64_20G"
      u26  = "^ubuntu_26_04_x64_20G"
      an8  = "^anolisos_8_10_x64"
      al3  = "^aliyun_3_x64_20G_alibase_[0-9]+\\.vhd$"
    }
    arm64 = {
      el8  = "^rockylinux_8_10_arm64"
      el9  = "^rockylinux_9_8_arm64"
      el10 = "^rockylinux_10_2_arm64"
      d12  = "^debian_12_[0-9]+_arm64_20G_alibase_[0-9]{8}\\.vhd$"
      d13  = "^debian_13_[0-9]+_arm64_20G_alibase_[0-9]{8}\\.vhd$"
      u22  = "^ubuntu_22_04_arm64_20G"
      u24  = "^ubuntu_24_04_arm64_20G"
      u26  = "^ubuntu_26_04_arm64_20G"
      an8  = "^anolisos_8_10_arm64"
      al3  = "^aliyun_3_arm64_20G_alibase_[0-9]+\\.vhd$"
    }
  }
  debian_distros   = ["d11", "d12", "d13"]
  selected_images  = local.image_regex_map[var.architecture]
  selected_instype = local.instance_type_map[var.architecture]
}

#===========================================================#
# Provider Requirements
#===========================================================#
terraform {
  required_version = ">= 1.0"
  required_providers {
    alicloud = {
      source  = "aliyun/alicloud"
      version = "~> 1.250.0"
    }
  }
}

data "alicloud_images" "os" {
  for_each      = toset([var.distro])
  owners        = "system"
  instance_type = local.selected_instype
  name_regex    = local.selected_images[each.key]
  most_recent   = !contains(local.debian_distros, each.key)
}

locals {
  # Standard Debian IDs encode the point release and end with the YYYYMMDD build date.
  # An older point release can have a newer rebuild, so compare the minor first.
  debian_images_by_version = {
    for distro, catalog in data.alicloud_images.os : distro => {
      for id in catalog.ids : format("%08d/%s", tonumber(split("_", id)[2]), id) => id
    } if contains(local.debian_distros, distro)
  }
  selected_image_ids = {
    for distro, catalog in data.alicloud_images.os : distro => (
      contains(local.debian_distros, distro) ? reverse(values(local.debian_images_by_version[distro]))[0] : catalog.images[0].id
    )
  }
}

#===========================================================#
# Credentials
#===========================================================#
# add your credentials here or pass them via env
# export ALICLOUD_ACCESS_KEY="????????????????????"
# export ALICLOUD_SECRET_KEY="????????????????????"
# e.g : ./aliyun-key.sh
provider "alicloud" {
  # access_key = "????????????????????"
  # secret_key = "????????????????????"
  region = var.region
}


#===========================================================#
# VPC, SWITCH, SECURITY GROUP
#===========================================================#
# use 10.10.10.0/24 cidr block as demo network
resource "alicloud_vpc" "vpc" {
  vpc_name   = "pigsty-net"
  cidr_block = "10.10.10.0/24"
}

# add virtual switch for pigsty demo network
resource "alicloud_vswitch" "vsw" {
  vpc_id     = alicloud_vpc.vpc.id
  cidr_block = "10.10.10.0/24"
  zone_id    = var.zone
}

# add default security group and allow all tcp traffic
resource "alicloud_security_group" "default" {
  security_group_name = "default"
  vpc_id              = alicloud_vpc.vpc.id
}
resource "alicloud_security_group_rule" "allow_all_tcp" {
  ip_protocol       = "tcp"
  type              = "ingress"
  nic_type          = "intranet"
  policy            = "accept"
  port_range        = "1/65535"
  priority          = 1
  security_group_id = alicloud_security_group.default.id
  cidr_ip           = "0.0.0.0/0"
}

#===========================================================#
# The meta node: pg-meta instance
#===========================================================#
resource "alicloud_instance" "pg-meta" {
  instance_name                 = "pg-meta"
  host_name                     = "pg-meta"
  private_ip                    = "10.10.10.10"
  instance_type                 = local.selected_instype
  image_id                      = local.selected_image_ids[var.distro]
  vswitch_id                    = alicloud_vswitch.vsw.id
  security_groups               = ["${alicloud_security_group.default.id}"]
  password                      = "PigstyDemo4"
  instance_charge_type          = "PostPaid"
  internet_charge_type          = "PayByTraffic"
  spot_strategy                 = local.spot_policy
  spot_price_limit              = local.spot_price_limit
  internet_max_bandwidth_out    = local.bandwidth
  system_disk_size              = local.disk_size
  system_disk_category          = "cloud_essd"
  system_disk_performance_level = "PL1"
}

# print the meta IP address after provisioning
output "meta_ip" {
  value = alicloud_instance.pg-meta.public_ip
}

#resource "alicloud_instance" "pg-test-groups" {
#  for_each                      = toset(["1", "2", "3"])
#  instance_name                 = "pg-test-${each.key}"
#  host_name                     = "pg-test-${each.key}"
#  private_ip                    = "10.10.10.1${each.key}"
#  instance_type                 = local.selected_instype
#  image_id                      = "${data.alicloud_images.img.images.0.id}"
#  vswitch_id                    = "${alicloud_vswitch.vsw.id}"
#  security_groups               = ["${alicloud_security_group.default.id}"]
#  password                      = "PigstyDemo4"
#  instance_charge_type          = "PostPaid"
#  internet_charge_type          = "PayByTraffic"
#  spot_strategy                 = "SpotAsPriceGo"
#  system_disk_category          = "cloud_essd"
#  system_disk_performance_level = "PL1"
#  system_disk_size              = 40
#  #internet_max_bandwidth_out    = 100 # no public ip
#}

#===========================================================#
# The OSS bucket for PITR
#===========================================================#
resource "alicloud_oss_bucket" "pigsty-oss" {
  bucket = "pigsty-oss"
}

resource "alicloud_oss_bucket_acl" "pigsty-oss-acl" {
  bucket = alicloud_oss_bucket.pigsty-oss.bucket
  acl    = "private"
}

resource "alicloud_ram_user" "pigsty-oss-user" {
  name         = "pigsty-oss-user"
  display_name = "pigsty-oss-rw-user"
}

resource "alicloud_ram_access_key" "pigsty-oss-key" {
  user_name   = alicloud_ram_user.pigsty-oss-user.name
  secret_file = "~/pigsty.sk"
}
data "alicloud_caller_identity" "current" {}
resource "alicloud_ram_policy" "pigsty-oss-policy" {
  policy_name     = "pigsty-oss-policy"
  description     = "Policy for read/write access to Pigsty S3 bucket"
  policy_document = <<EOF
{
  "Version": "1",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "oss:*",
      "Resource": [
        "acs:oss:*:${data.alicloud_caller_identity.current.account_id}:${alicloud_oss_bucket.pigsty-oss.bucket}",
        "acs:oss:*:${data.alicloud_caller_identity.current.account_id}:${alicloud_oss_bucket.pigsty-oss.bucket}/*"
      ]
    }
  ]
}
EOF
}

resource "alicloud_ram_user_policy_attachment" "pigsty-oss-user-policy-bind" {
  user_name   = alicloud_ram_user.pigsty-oss-user.name
  policy_name = alicloud_ram_policy.pigsty-oss-policy.policy_name
  policy_type = "Custom" #alicloud_ram_policy.pigsty-oss-policy.type
}

output "pigsty-oss-ak" {
  value = alicloud_ram_access_key.pigsty-oss-key.user_name
}
