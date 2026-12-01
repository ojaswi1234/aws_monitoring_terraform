# Automated DevOps Infrastructure & Self-Healing System

[![GitHub Repository](https://img.shields.io/badge/GitHub-aws__monitoring__terraform-blue?logo=github)](https://github.com/ojaswi1234/aws_monitoring_terraform.git)

> **Student:** Ojaswi Bhardwaj (Reg: 12319444 | Roll: 55 | Section: K302316 | Sem: 7)  
> **Faculty Guide:** Mr. Rakesh Gaganeja, Department of CSE, Lovely Professional University  

A clean, production-style closed-loop DevOps system combining **Terraform** (AWS IaC), **Ansible** (Configuration & Recovery), **Python Flask + Gunicorn + Nginx** (Application), and **Nagios Core 4.x** (Monitoring & Self-Healing).

---

## How It Works (4-Step Flow)

1. **Provision (`terraform/`)**: Creates an AWS VPC, subnet, security groups, and two Ubuntu EC2 instances (`monitor-server` and `app-server`). `scripts/generate_inventory.sh` exports their IPs into `ansible/inventory/hosts.ini`.
2. **Configure (`ansible/playbooks/setup.yml`)**: Installs Flask + Gunicorn + Nginx on `app-server` and Nagios Core 4.x + Ansible on `monitor-server`.
3. **Monitor (`ansible/templates/app-server.cfg.j2`)**: Nagios actively probes `http://10.0.1.45:80/healthz`.
4. **Self-Heal (`monitoring/scripts/` + `ansible/playbooks/recover_*.yml`)**: After 3 consecutive failures (`HARD CRITICAL`), Nagios fires `recover_flask.sh` $\rightarrow$ runs `recover_flask.yml` over SSH $\rightarrow$ restarts `flask-backend` via `systemd` and verifies HTTP `200 OK`.

---

## Clean Project Structure

```text
devops-self-healing-project/
├── terraform/                  # AWS VPC, security groups, and 2 EC2 instances
├── ansible/
│   ├── ansible.cfg
│   ├── inventory/              # Dynamic hosts.ini generated from Terraform outputs
│   ├── templates/              # Nginx, systemd, and Nagios Jinja2 templates
│   └── playbooks/              # setup.yml, recover_flask.yml, recover_nginx.yml
├── backend/
│   ├── app.py                  # Single-file Flask REST API & health probes
│   ├── requirements.txt
│   └── tests/test_app.py       # Pytest verification suite
├── frontend/                   # Web management & crash simulation dashboard
├── monitoring/scripts/         # Nagios event handlers (recover_flask.sh, recover_nginx.sh)
└── scripts/                    # deploy.sh, validate.sh, destroy.sh, start_local.sh, test_failure.sh
```

---

## Quick Commands

```bash
# Run validation tests (pytest + terraform validate + ansible syntax-check)
./scripts/validate.sh

# Run locally on WSL (Web Console at :8000, Nagios Dashboard at :8085)
./scripts/start_local.sh
./scripts/stop_local.sh

# Provision & deploy on AWS
cd terraform && terraform apply
cd .. && ./scripts/deploy.sh

# Clean teardown of AWS resources
./scripts/destroy.sh
```
