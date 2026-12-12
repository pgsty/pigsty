# OpenTofu Cloud Templates

[OpenTofu](https://opentofu.org/) templates for provisioning cloud VMs to run Pigsty. OpenTofu is the default CLI; the shared `.tf` configurations remain compatible with Terraform 1.x.

Docs: https://pigsty.io/docs/deploy/terraform

Most templates create a single-node `pg-meta` instance; the multi-node Aliyun templates are listed separately below. Common defaults include:
- **OS**: Debian 12 (most providers), Debian 13 (DigitalOcean), or Ubuntu 26.04 (Aliyun templates)
- **Arch**: amd64 (default) or arm64 (where supported)
- **Network**: VPC with `10.10.10.0/24` subnet, private IP `10.10.10.10`
- **Security**: All ports open (demo only - restrict in production!)

As of 2026-11-27, Pigsty recommends Rocky Linux 10.3 / 9.9, Debian 13.8 / 12.15, and Ubuntu Server 22.04.5 / 24.04.5 / 26.04.1 for new deployments. The Aliyun templates also support Rocky Linux 8.10. Cloud image availability varies by provider and region. [Rocky Linux releases](https://docs.rockylinux.org/latest/releases/) · [Debian releases](https://www.debian.org/News/2026/) · [Ubuntu releases](https://releases.ubuntu.com/)



## Supported Cloud Providers

There are lots of cloud providers out there. Choose one that fits your needs.

| Provider         | Template                                | Instance Type                   | Monthly Cost | ARM Support |
|------------------|-----------------------------------------|---------------------------------|--------------|-------------|
| **Aliyun**       | [aliyun.tf](spec/aliyun.tf)             | ecs.c9i.large / ecs.c8y.large   | ~$20         | Yes         |
| **AWS**          | [aws.tf](spec/aws.tf)                   | t3.medium / t4g.medium          | ~$30         | Yes         |
| **Azure**        | [azure.tf](spec/azure.tf)               | Standard_B2s / Standard_B2ps_v2 | ~$30         | Yes         |
| **GCP**          | [gcp.tf](spec/gcp.tf)                   | e2-medium / t2a-standard-2      | ~$25         | Yes         |
| **Qcloud**       | [qcloud.tf](spec/qcloud.tf)             | S5.MEDIUM4 / SR1.MEDIUM4        | ~$20         | Depends on regional Debian image availability         |
| **Hetzner**      | [hetzner.tf](spec/hetzner.tf)           | cx23 / cax21                    | **~$4.5**    | Yes         |
| **Vultr**        | [vultr.tf](spec/vultr.tf)               | vc2-2c-4gb                      | ~$20         | No          |
| **DigitalOcean** | [digitalocean.tf](spec/digitalocean.tf) | s-2vcpu-4gb                     | ~$24         | No          |
| **Linode**       | [linode.tf](spec/linode.tf)             | g6-standard-2                   | ~$24         | No          |

> **Best Value**: Hetzner offers the best price-performance ratio at ~$4.5/mo for 2 vCPU, 4GB RAM.

> Test & Build environment: pigsty is build with aliyun ECS x86/arm instances.


## Quick Start

### 1. Install OpenTofu

```bash
# macOS
brew install opentofu

# Verify the installed CLI
tofu version
```

For Debian, Ubuntu, RHEL, and other platforms, follow the [official OpenTofu installation guide](https://opentofu.org/docs/intro/install/). The package name is `tofu`; the command is also `tofu`.

### 2. Choose and Configure Template

```bash
cd ~/pigsty/terraform

# Copy your preferred template
cp spec/hetzner.tf terraform.tf      # Best value
# cp spec/aws.tf terraform.tf        # AWS Global
# cp spec/azure.tf terraform.tf      # Microsoft Azure
# cp spec/gcp.tf terraform.tf        # Google Cloud

# Edit variables if needed (distro, region, etc.)
vim terraform.tf
```

### 3. Set Credentials

```bash
# Example for Hetzner
export HCLOUD_TOKEN="your-api-token"

# See "Credentials" section below for other providers
```

### 4. Deploy

```bash
tofu init      # Download provider plugins (first time only)
tofu plan      # Preview changes
tofu apply     # Create resources (type 'yes' to confirm)
```

### 5. Get Server IP

```bash
tofu output meta_ip
# Or
tofu output ssh_command
```

### 6. Install Pigsty

```bash
# SSH into the server
ssh root@<server-ip>

# Install Pigsty
curl -fsSL https://repo.pigsty.io/get | bash
cd ~/pigsty
./bootstrap
./configure
./deploy.yml
```

### 7. Cleanup

```bash
tofu destroy   # Remove all resources (type 'yes' to confirm)
```



## CLI Shortcuts and Terraform Compatibility

The Makefile uses OpenTofu by default and keeps Terraform as an explicit compatibility option:

```bash
cd ~/pigsty/terraform

make init
make validate
make plan
make apply          # Interactive confirmation
make destroy        # Interactive confirmation
make out

# Use Terraform explicitly in the same commands
make IAC_CLI=terraform plan
```

The historical `make u` and `make d` aliases are interactive. Automatic confirmation is available only through the deliberately named `make up-auto`, `make apply-auto`, and `make destroy-auto` targets.

OpenTofu intentionally retains compatibility names such as `.tf`, `terraform {}`, `terraform.tfvars`, `.terraform/`, `.terraform.lock.hcl`, and `terraform.tfstate`. Do not rename these as part of the migration.

Use one CLI per working directory. OpenTofu and Terraform resolve unqualified provider addresses through different registries and may rewrite `.terraform.lock.hcl` during `init`. If you switch engines, back up state and rerun that engine's `init` before planning.



## Configuration Variables

Most templates support these variables:

| Variable       | Description                                               | Default |
|----------------|-----------------------------------------------------------|---------|
| `distro`       | OS distribution (`d12` = Debian 12, `el10` = EL 10, etc.) | `d12` (`u26` on Aliyun templates; `d13` on DigitalOcean) |
| `architecture` | CPU architecture (`amd64` or `arm64`)                     | `amd64` |
| `region`       | Cloud region/location                                     | Varies  |
| `zone`         | Availability zone / subnet zone (provider-specific)       | Varies  |

On 2026-12-09, the Aliyun selectors matched the following public ECS images in `cn-shanghai`. Each build number is the date suffix of the image ID. [ECS DescribeImages](https://help.aliyun.com/zh/ecs/developer-reference/api-ecs-2014-05-26-describeimages)

| Code   | OS in Shanghai                 | amd64 build | arm64 build |
|--------|--------------------------------|-------------|-------------|
| `el8`  | Rocky Linux 8.10               | `20261123`  | `20261123`  |
| `el9`  | Rocky Linux 9.9                | `20261126`  | `20261126`  |
| `el10` | Rocky Linux 10.3               | `20261126`  | `20261126`  |
| `d12`  | Debian 12.15                   | `20261123`  | `20261123`  |
| `d13`  | Debian 13.8                    | `20261126`  | `20261126`  |
| `u22`  | Ubuntu 22.04 LTS               | `20261123`  | `20261123`  |
| `u24`  | Ubuntu 24.04 LTS               | `20261123`  | `20261123`  |
| `u26`  | Ubuntu 26.04 LTS               | `20261126`  | `20261123`  |
| `an8`  | Anolis OS 8.10 RHCK            | `20260522`  | `20260522`  |
| `al3`  | Alibaba Cloud Linux 3.2104 LTS | `20261119`  | `20261119`  |

ECS filters public images by the selected instance type. For Debian, the templates select the highest point release for the requested major and architecture, then the newest standard 20 GB `alibase` build for that point release. Rocky selectors pin the minor release, and Ubuntu selectors follow each LTS series. [Rocky Linux images](https://help.aliyun.com/zh/ecs/rocky-linux) · [Debian images](https://help.aliyun.com/zh/ecs/debian) · [Ubuntu images](https://help.aliyun.com/zh/ecs/ubuntu-image) · [Anolis OS images](https://help.aliyun.com/zh/ecs/anolis-os)

Alibaba Cloud Linux 3.14 shipped on 2026-11-19 with build `20261105`. In Shanghai, `al3` selects the newer standard 20 GB `alibase` build `20261119` on both architectures. ECS reports its image version as `v2026.11.23`. [Alibaba Cloud Linux 3 release notes](https://help.aliyun.com/zh/alinux/product-overview/release-notes-for-alibaba-cloud-linux)

Other cloud templates select Debian images as follows.

| Provider | Image selection |
|----------|-----------------|
| AWS Global | Filters official Debian AMIs by release, HVM and the architectures supported by the selected EC2 instance type. Uses the most recent match. |
| Azure | The VM size determines the Debian Marketplace SKU suffix, `gen2` for x64 or `arm64` for Arm. Azure resolves `latest` for that SKU. [Debian Marketplace references](https://wiki.debian.org/Cloud/MicrosoftAzure) |
| GCP | The machine type determines the Debian 12 or 13 image family from `debian-cloud`. Arm families have the `-arm64` suffix. Availability can vary during a zonal rollout. [Supported families](https://docs.cloud.google.com/compute/docs/images/os-details) · [Image rollouts](https://docs.cloud.google.com/compute/docs/images/image-families-best-practices) |
| Tencent Cloud | Filters public Debian images by instance type, architecture and ready state. Selects the highest advertised point release, then the newest build of that release. |
| Hetzner | Looks up the server type's architecture and selects its latest `debian-12` or `debian-13` system image. Hetzner updates system images within two weeks of a minor release. [Hetzner image policy](https://docs.hetzner.com/cloud/technical-details/faq/) |
| DigitalOcean | The selected Droplet size uses the `debian-13-x64` image. |
| Linode / Vultr | The selected x86 plans use Linode's Debian 12/13 image IDs or Vultr's Debian 12/13 x64 OS labels. |

The Tencent Cloud public catalog lists Debian 12.11 and 13.5 for 64-bit x86. Its Debian ARM64 entry is 11.5. The catalog does not confirm Debian 12 or 13 for the SR1 instance in Guangzhou. When the region offers no compatible point release, the Tencent template reports the requested release, architecture, instance type and region during planning. This check requires OpenTofu or Terraform 1.2+. [CVM public image catalog](https://cloud.tencent.com/document/product/213/93093) · [CVM image fields](https://cloud.tencent.com/document/api/213/15753)

As of 2026-12-09, Debian lists AWS AMI builds `20261130-2678` for Debian 12 and `20261208-2686` for Debian 13 in `us-west-2`, each on amd64 and arm64. [Debian 12 AMIs](https://wiki.debian.org/Cloud/AmazonEC2Image/Bookworm) · [Debian 13 AMIs](https://wiki.debian.org/Cloud/AmazonEC2Image/Trixie)

Linode reports an update on 2026-11-23 for both `linode/debian12` and `linode/debian13`. Vultr lists OS ID `2136` for Debian 12 and `2625` for Debian 13 under the labels used by the template. [Linode Debian 12](https://api.linode.com/v4/images/linode/debian12) · [Linode Debian 13](https://api.linode.com/v4/images/linode/debian13) · [Vultr OS catalog](https://api.vultr.com/v2/os)

DigitalOcean's [release notes](https://docs.digitalocean.com/) announced the retirement of its Debian 12 image on 2026-06-10, with a 30-day API-only transition. Its [current image catalog](https://docs.digitalocean.com/products/droplets/details/images/) lists `debian-13-x64`. The DigitalOcean template defaults to `d13` and rejects `d12` with an explicit validation error; update any existing DigitalOcean `terraform.tfvars` to `distro = "d13"`.

The AWS China template pins `ami-01cb2ecea35798f3f` in `cn-northwest-1`. Debian publishes its official AMIs outside the China regions. Verify a replacement with `DescribeImages` in the target account and region. Tencent Cloud and Hetzner also require a regional lookup to confirm the selected image. [Debian AMI availability](https://wiki.debian.org/Cloud/AmazonEC2Image/Trixie)

Updated image selectors take effect when the configuration is next planned and applied; they do not patch existing guest operating systems in place. Review the plan for instance replacement before applying an image change to an existing deployment.

Override via command line:
```bash
tofu apply -var="distro=d13" -var="architecture=arm64"
```

Or create a `terraform.tfvars` file:
```hcl
distro       = "d13"
architecture = "arm64"
region       = "us-west-2"
```



## Credentials

### Aliyun

```bash
export ALICLOUD_ACCESS_KEY="<your_access_key>"
export ALICLOUD_SECRET_KEY="<your_secret_key>"
export ALICLOUD_REGION="cn-shanghai"
```

### AWS

```bash
# Option 1: Environment variables
export AWS_ACCESS_KEY_ID="<your_access_key>"
export AWS_SECRET_ACCESS_KEY="<your_secret_key>"
export AWS_REGION="us-west-2"

# Option 2: AWS credentials file (~/.aws/credentials)
[default]
aws_access_key_id = <YOUR_AWS_ACCESS_KEY>
aws_secret_access_key = <AWS_ACCESS_SECRET>
```

### Azure

```bash
# Option 1: Azure CLI (recommended)
az login

# Option 2: Service Principal
export ARM_CLIENT_ID="<your_client_id>"
export ARM_CLIENT_SECRET="<your_client_secret>"
export ARM_SUBSCRIPTION_ID="<your_subscription_id>"
export ARM_TENANT_ID="<your_tenant_id>"
```

### GCP

```bash
# Option 1: gcloud CLI (recommended)
gcloud auth application-default login

# Option 2: Service Account
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account-key.json"

# Note: GCP requires project ID - set in terraform.tf or:
tofu apply -var="project=your-project-id"
```

### Tencent Cloud

```bash
export TENCENTCLOUD_SECRET_ID="<your_secret_id>"
export TENCENTCLOUD_SECRET_KEY="<your_secret_key>"
```

### Hetzner

```bash
export HCLOUD_TOKEN="<your_api_token>"
```
Get token from: https://console.hetzner.cloud → Project → Security → API tokens

### Vultr

```bash
export VULTR_API_KEY="<your_api_key>"
```
Get API key from: https://my.vultr.com/settings/#settingsapi

### DigitalOcean

```bash
export DIGITALOCEAN_TOKEN="<your_api_token>"
```
Get token from: https://cloud.digitalocean.com/account/api/tokens

### Linode

```bash
export LINODE_TOKEN="<your_api_token>"
```
Get token from: https://cloud.linode.com/profile/tokens



## SSH Key Setup

Templates using SSH key authentication expect a public key at `~/.ssh/id_rsa.pub` (legacy `aws-cn.tf` uses `~/.aws/pigsty-key.pub`). RSA-4096 works across AWS EC2, Azure, GCP, and other cloud key-import APIs. Generate one if needed:

```bash
ssh-keygen -t rsa -b 4096 -f ~/.ssh/id_rsa -N ''
```

To use a different key, edit the template:
```hcl
public_key = file("~/.ssh/your-key.pub")
```



## Security Warning

**These templates are for demo/development only!**

All security groups/firewalls are configured to allow all traffic from anywhere (`0.0.0.0/0`). For production:

1. Restrict inbound rules to your IP or CIDR blocks
2. Use SSH keys only, disable password authentication
3. Enable cloud provider's security features (WAF, DDoS protection, etc.)
4. Review Pigsty's [security documentation](https://pigsty.io/docs/deploy/security/)

Apply the SSH restrictions during provisioning. In [a first-boot measurement on fresh Ubuntu VPSs with password login enabled](https://nocthost.com/blog/new-vps-attacked-first-hour), the first failed root login arrived about four to eight minutes after boot.



## Troubleshooting

### Migrating Existing Terraform State

OpenTofu can read Terraform 1.x state directly. Preserve the state and configuration before initializing OpenTofu:

```bash
cp -p terraform.tfstate "terraform.tfstate.pre-tofu.$(date +%Y%m%d%H%M%S)"
tofu init
tofu plan
```

Continue only when the OpenTofu plan matches the Terraform plan you expected. Do not run both CLIs concurrently against the same state, and never delete `terraform.tfstate` while reinitializing providers.

### SSH Connection Issues

```bash
# Check if server is reachable
ping $(tofu output -raw meta_ip)

# Check SSH with verbose output
ssh -v root@$(tofu output -raw meta_ip)

# Verify SSH key
ssh-add -l
```

### OpenTofu State Issues

```bash
# Review detected state-only changes before accepting them
tofu plan -refresh-only
tofu apply -refresh-only

# Review and force replacement of a degraded resource
tofu plan -replace=<resource_name>
tofu apply -replace=<resource_name>
```

### Provider Plugin Issues

```bash
# Keep recoverable copies and reinitialize
test ! -d .terraform || mv .terraform ".terraform.pre-tofu.$(date +%s)"
test ! -f .terraform.lock.hcl || mv .terraform.lock.hcl ".terraform.lock.hcl.pre-tofu.$(date +%s)"
tofu init
```



## All Templates

### Global Regions
* [spec/aws.tf](spec/aws.tf) - AWS Global regions
* [spec/azure.tf](spec/azure.tf) - Microsoft Azure
* [spec/gcp.tf](spec/gcp.tf) - Google Cloud Platform
* [spec/hetzner.tf](spec/hetzner.tf) - Hetzner Cloud (best value)
* [spec/vultr.tf](spec/vultr.tf) - Vultr
* [spec/digitalocean.tf](spec/digitalocean.tf) - DigitalOcean (Debian 13 only)
* [spec/linode.tf](spec/linode.tf) - Linode/Akamai

### China Regions
* [spec/aliyun.tf](spec/aliyun.tf) - Aliyun single node (all distros, amd64/arm64)
* [spec/aliyun-s3.tf](spec/aliyun-s3.tf) - Aliyun single node with OSS/S3 bucket for PITR
* [spec/aliyun-full.tf](spec/aliyun-full.tf) - Aliyun 4-node sandbox
* [spec/aliyun-oss.tf](spec/aliyun-oss.tf) - Aliyun 6-node open-source multi-distro build environment
* [spec/aliyun-pro.tf](spec/aliyun-pro.tf) - Aliyun 7-node PRO multi-distro build environment
* [spec/qcloud.tf](spec/qcloud.tf) - Tencent Cloud single node
* [spec/aws-cn.tf](spec/aws-cn.tf) - AWS China region
