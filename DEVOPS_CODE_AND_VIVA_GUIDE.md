# DevOps Self-Healing Project: Line-by-Line Code & Viva Guide (Terraform, Ansible, Nagios & Scripts)

> **Scope:** Complete line-by-line explanation (**Why & How**) of all Terraform, Ansible, Nagios, and Bash script files (excluding Python Flask backend), plus **12 Medium-to-Hard Scenario & Connection-Wiring Viva Questions with Answers**.

---

## PART 1: TERRAFORM FILES (`terraform/`)

### 1. `terraform/variables.tf` & `terraform/terraform.tfvars`

* **Why they exist:** Separate reusable infrastructure code (`main.tf`) from environment values (`region`, `CIDR`, `disk size`, `key paths`). `variables.tf` declares inputs and defaults; `terraform.tfvars` overrides those defaults for your deployment.

| File & Lines | Code | Why & How |
| :--- | :--- | :--- |
| `variables.tf` L1–5 | `variable "aws_region" { default = "ap-south-1" }` | Declares the AWS region input. |
| `tfvars` L6 | `aws_region = "us-east-1"` | Overrides `ap-south-1` so Terraform deploys into `us-east-1` (matching your AWS CLI login region). |
| `variables.tf` L19–35 | `vpc_cidr` (`10.0.0.0/16`), `public_subnet_cidr` (`10.0.1.0/24`), `availability_zone` (`""`) | Defines private IP address ranges. Empty `availability_zone` triggers auto-selection in `main.tf`. |
| `variables.tf` L37–41 / `tfvars` L15 | `admin_ip = "0.0.0.0/0"` | CIDR allowed for SSH (22) and Monitor HTTP (80). In production, restrict to `<YOUR_IP>/32`. |
| `variables.tf` L43–47 / `tfvars` L18 | `instance_type = "t2.micro"` | Picks AWS Free Tier compute size (1 vCPU, 1 GB RAM). |
| `tfvars` L21–22 | `ssh_public_key_path = "../keys/id_rsa.pub"`, `ssh_private_key_path = "../keys/id_rsa"` | Points to your project-local SSH keypair (`../` is relative to `terraform/`). |
| `tfvars` L25–26 | `monitor_disk_size = 20`, `app_disk_size = 10` | Total `30 GB` EBS stays within AWS Free Tier limit. |

---

### 2. `terraform/main.tf` (Lines 1–254)

#### Block A: Terraform & Provider Setup (Lines 6–26)
* **L6–14 (`terraform { ... }`):** Locks Terraform `>= 1.5.0` and pins `hashicorp/aws` to `~> 5.0` (any `5.x` version, preventing breaking v6 upgrades).
* **L16–26 (`provider "aws"`):** Sets AWS `region = var.aws_region`. `default_tags` automatically stamps `Project`, `Environment`, and `ManagedBy = "Terraform"` onto every created AWS resource so you can track/filter them in the AWS Console.

#### Block B: VPC Networking (Lines 32–81)
* **L32–34 (`data "aws_availability_zones" "available"`):** *Why:* Regions differ in available AZs. *How:* Queries AWS live for healthy AZs (`us-east-1a`, etc.).
* **L36–44 (`aws_vpc.main`):** Creates an isolated virtual network (`10.0.0.0/16` = 65,536 IPs). `enable_dns_hostnames` & `enable_dns_support = true` let EC2s resolve DNS internally.
* **L46–52 (`aws_internet_gateway.gw`):** Attaches an Internet Gateway (`igw`) to `aws_vpc.main.id`. Without an IGW, traffic cannot enter or leave the VPC from the internet.
* **L54–63 (`aws_subnet.public`):** Carves `10.0.1.0/24` (256 IPs) out of the VPC. Picks `var.availability_zone` if given, else `names[0]`. `map_public_ip_on_launch = true` guarantees both EC2s get public IPs on boot.
* **L65–76 (`aws_route_table.public`):** Adds route `0.0.0.0/0 -> aws_internet_gateway.gw.id`, telling the subnet to send all non-VPC internet traffic out through the IGW.
* **L78–81 (`aws_route_table_association.public`):** Binds that route table to `aws_subnet.public.id` — this is what technically makes it a **public** subnet.

#### Block C: Security Groups — The Firewall Wiring (Lines 88–179)
* **L88–123 (`aws_security_group.monitor_sg`):** Firewall for **monitor-server**:
  * **L94–100:** Allows SSH (`TCP 22`) from `var.admin_ip` (so your laptop/Ansible can log in).
  * **L103–109:** Allows HTTP (`TCP 80`) from `var.admin_ip` (for Apache/Nagios Web UI).
  * **L112–118:** `egress` (`from_port = 0`, `protocol = "-1"`, `0.0.0.0/0`) allows all outbound connections (for `apt`, Nagios probes to `app-server`, and SSH recovery).
* **L126–179 (`aws_security_group.app_sg`):** Firewall for **app-server**:
  * **L132–138:** SSH (`TCP 22`) from `var.admin_ip` (for initial Ansible deployment from your laptop).
  * **L141–147:** **Critical Self-Healing Rule!** Allows SSH (`TCP 22`) using `security_groups = [aws_security_group.monitor_sg.id]` instead of an IP! *Why:* Even if `monitor-server`'s IP changes, AWS dynamically trusts any instance attached to `monitor_sg` so Nagios -> Ansible can SSH in to restart failed services.
  * **L150–156:** Allows public HTTP (`TCP 80`, `0.0.0.0/0`) so users open Nginx/Flask UI AND `monitor-server` can poll `/healthz`.
  * **L159–165:** Allows NRPE (`TCP 5666`) **strictly** from `monitor_sg.id` (blocks public access to system resource metrics).
  * **L168–174:** Full outbound egress for `apt` / `pip`.

#### Block D: Key Pair, AMI Lookup & EC2 Compute (Lines 186–254)
* **L186–200 (`data "aws_ami" "ubuntu"`):** *Why:* Ubuntu AMI IDs differ by region and update monthly. *How:* Searches Canonical's official owner ID (`099720109477`) for the `most_recent` `ubuntu-jammy-22.04-amd64-server-*` HVM SSD image.
* **L203–210 (`aws_key_pair.deployer`):** Reads `../keys/id_rsa.pub` and registers it in AWS EC2 under `devops-self-healing-key`. AWS injects this public key into `/home/ubuntu/.ssh/authorized_keys` on both servers.
* **L213–232 (`aws_instance.monitor_server`):** Creates EC2 #1 inside `aws_subnet.public.id` with `monitor_sg`, `devops-self-healing-key`, public IP, and encrypted `20 GB` `gp3` root disk (`delete_on_termination = true` prevents orphaned billed disks after `destroy`).
* **L235–254 (`aws_instance.app_server`):** Creates EC2 #2 inside the **same subnet** with `app_sg`, same key, public IP, and encrypted `10 GB` `gp3` disk.

---

### 3. `terraform/outputs.tf` (Lines 1–58)

* **L1–39:** Prints human-readable values (`monitor_public_ip`, `monitor_private_ip`, `app_public_ip`, `app_private_ip`, URLs, and SSH commands) right after `terraform apply`.
* **L41–58 (`output "ansible_inventory"`):** **The bridge from Terraform to Ansible.** Uses heredoc `<<-EOT ... EOT` to render a valid Ansible INI file directly from AWS attributes:
  * **L44–45:** Puts `monitor-server` in `[monitoring]` with `ansible_host=<public_ip>` (for your laptop to SSH in).
  * **L47–48:** Puts `app-server` in `[webservers]` with `ansible_host=<public_ip>`.
  * **L50–56 (`[all:vars]`):** Sets `ansible_user=ubuntu`, uses `${abspath(pathexpand(var.ssh_private_key_path))}` (**L52**, so Ansible finds `keys/id_rsa` from any working directory), disables interactive SSH host-key prompts (`StrictHostKeyChecking=no`), and exports `app_server_private_ip` + `monitor_server_private_ip` as Ansible global variables.

---

## PART 2: ANSIBLE FILES (`ansible/`)

### 4. `ansible/ansible.cfg` (Lines 1–17)
* **L2:** Sets default inventory `inventory/hosts.ini`.
* **L3–7:** `remote_user = ubuntu`, disables SSH host-key verification prompt (`host_key_checking = False`), disables `.retry` clutter (`retry_files_enabled = False`), runs up to 5 hosts in parallel (`forks = 5`), `timeout = 30`.
* **L9–13:** `become = False` by default (only plays/tasks with `become: yes` escalate with `sudo` to `root`).
* **L15–17:** `pipelining = True` + SSH ControlMaster (`ControlPersist=60s`) reuses a single TCP SSH connection across tasks to speed up execution.

### 5. `ansible/inventory/hosts.ini` (Lines 1–13)
* Auto-generated by `scripts/generate_inventory.sh`. Groups servers into `[monitoring]` and `[webservers]` and passes `app_server_private_ip` so Play 2 (`monitor-server`) knows the private VPC IP of `app-server` without querying AWS again.

---

### 6. `ansible/playbooks/setup.yml` (Lines 1–212)

#### Play 1: Configure Application Server (Lines 8–97)
* **L8–10:** Targets `hosts: webservers` (`app-server`) with `become: yes` (`root`).
* **L12–17:** Updates apt cache (valid 1 hour) and installs `python3`, `python3-pip`, `python3-venv`, `nginx`, `nagios-nrpe-server`, `nagios-plugins`.
* **L19–24:** Creates locked-down non-root service user `flaskapp` (`system: yes`, `shell: /usr/sbin/nologin`, `create_home: no`) so even if Flask is compromised, the attacker does not get `root` or a login shell.
* **L26–43:** Creates `/opt/flask-backend` owned by `flaskapp` (`0755`) and copies `backend/app.py` and `backend/requirements.txt`.
* **L45–49:** Creates isolated Python virtualenv `/opt/flask-backend/venv` and installs Flask/Gunicorn from `requirements.txt`.
* **L51–55:** Renders `../templates/flask-backend.service.j2` to `/etc/systemd/system/flask-backend.service`.
* **L57–62:** Runs `systemctl daemon-reload`, enables startup on boot (`enabled: yes`), and starts/restarts `flask-backend`.
* **L64–79:** Renders `../templates/flask-app.conf.j2` to `/etc/nginx/sites-available/flask-app.conf`, removes Nginx's `default` site symlink, and creates symlink in `sites-enabled`.
* **L81–87:** Copies `frontend/` (`index.html`, `css/`, `js/`) into `/var/www/html/` owned by `www-data`.
* **L89–97:** Runs `nginx -t` first (fails safely before restarting if config has a syntax error), then enables & restarts `nginx`.

#### Play 2: Configure Monitoring & Self-Healing Server (Lines 100–212)
* **L100–102:** Targets `hosts: monitoring` (`monitor-server`) as `root`.
* **L104–109:** Installs `nagios4`, `nagios4-cgi`, `nagios-plugins`, `nagios-nrpe-plugin`, `apache2`, `apache2-utils`, and **`ansible`** (`monitor-server` runs Ansible locally during self-healing).
* **L111–115:** Edits `/etc/nagios4/nagios.cfg` to set **`enable_event_handlers=1`**. *Why:* Without it Nagios ignores `event_handler` directives.
* **L117–126:** Renders Jinja2 templates into `/etc/nagios4/conf.d/`:
  * `custom_commands.cfg.j2` -> `/etc/nagios4/conf.d/custom_commands.cfg`
  * `app-server.cfg.j2` -> `/etc/nagios4/conf.d/app-server.cfg` (substituting `{{ app_server_private_ip }}`).
* **L128–135:** Creates `/opt/self-healing/playbooks` and `/opt/self-healing/inventory` owned by `nagios:nagios` (`0750`).
* **L137–154:** Copies `recover_flask.yml` & `recover_nginx.yml` into `/opt/self-healing/playbooks/` and renders `recovery_hosts.ini.j2` to `/opt/self-healing/inventory/hosts.ini` (`app-server ansible_host={{ app_server_private_ip }}`).
* **L156–170:** Creates `/var/lib/nagios/.ssh` (`0700`) and copies `keys/id_rsa` to `/var/lib/nagios/.ssh/id_rsa` (`0600`, `nagios:nagios`). *Why:* Nagios executes as user `nagios`, NOT `ubuntu` — SSH rejects private keys not owned by the caller or looser than `0600`.
* **L172–178:** Creates `/var/log/nagios_recovery.log` owned by `nagios:nagios` (`0664`) so `recover_flask.sh` can append audit logs without permission errors.
* **L180–187:** Copies `monitoring/scripts/recover_flask.sh` and `recover_nginx.sh` to `/usr/local/bin/` with execute permission (`0755`).
* **L189–194:** Writes `/etc/sudoers.d/nagios_recovery` (`nagios ALL=(ALL) NOPASSWD: /usr/local/bin/recover_flask.sh, /usr/local/bin/recover_nginx.sh`) validated with `visudo -cf`.
* **L196–205:** Enables Apache `cgi` module (so Nagios `.cgi` binaries execute in Apache) and updates `/etc/nagios4/apache2.conf` replacing `Require ip ...` with `Require all granted` (because Ubuntu 22.04 blocks public IPs from `/nagios4` by default).
* **L207–212:** Enables & restarts `nagios4` and `apache2`.

---

### 7. Templates & Recovery Playbooks

#### `ansible/templates/flask-backend.service.j2` (Lines 1–16)
* **L1–3:** `After=network.target` ensures networking is up before Flask starts.
* **L5–11:** Runs Gunicorn as unprivileged `User=flaskapp` inside `/opt/flask-backend` using venv PATH, launching 2 worker processes bound to **`127.0.0.1:8000`** (`app:app`). Binding loopback prevents bypassing Nginx.
* **L12–13:** `Restart=on-failure` (restarts after 3s on unhandled process crash, while deliberate `systemctl stop` stays stopped so Nagios demonstrates remote self-healing).

#### `ansible/templates/flask-app.conf.j2` (Lines 1–25)
* **L1–5:** Nginx listens on port `80` and serves static files from `/var/www/html`.
* **L8–12 (`/nginx-health`):** Returns `200 "nginx-ok\n"` directly from Nginx (no backend call) so Nagios can tell whether **Nginx** died vs **Flask** died.
* **L15–20 (`location ~ ^/(api/|healthz|readyz)`):** Regex match forwarding API and health probe requests to Gunicorn on `http://127.0.0.1:8000` with `Host`, `X-Real-IP`, `X-Forwarded-For` headers.
* **L22–24 (`location /`):** Serves static UI (`index.html`).

#### `ansible/templates/recovery_hosts.ini.j2` (Lines 1–8)
* **L1–2:** Sets `app-server ansible_host={{ app_server_private_ip | default('127.0.0.1') }}` — uses the **private VPC IP**, NOT the public IP, so recovery traffic stays inside AWS's internal VPC network.
* **L4–8:** Connects as `ubuntu` using `/var/lib/nagios/.ssh/id_rsa` with `StrictHostKeyChecking=no` (critical because user `nagios` runs non-interactively and cannot answer `yes/no` to an SSH fingerprint prompt).

#### `ansible/playbooks/recover_flask.yml` (Lines 1–36)
* **L6–8:** Targets `[webservers]` (`app-server`) with `become: yes`.
* **L11–15:** `stat` checks `/opt/flask-backend/app.py` exists (`failed_when: not app_stat.stat.exists`). Fails early if code was deleted.
* **L17–20:** `systemd: name: flask-backend state: restarted` recovers the dead Gunicorn/Flask process.
* **L22–27:** `wait_for` pauses until `127.0.0.1:8000` accepts TCP connections (`timeout: 20`).
* **L29–36:** `uri` hits `http://127.0.0.1:8000/healthz` up to `5` retries (`delay: 2`s) asserting `status_code: 200`. Playbook only succeeds if Flask serves healthy HTTP `200 OK`.

#### `ansible/playbooks/recover_nginx.yml` (Lines 1–53)
* **L11–15:** **Safety Guard:** Runs `nginx -t` *before* touching the service (`failed_when: nginx_syntax_check.rc != 0`). If someone broke `flask-app.conf`, Ansible aborts safely instead of causing a restart crash-loop.
* **L17–27:** Restarts `nginx` and waits for `127.0.0.1:80`.
* **L29–49:** Verifies BOTH `/nginx-health` (Nginx itself) and `/healthz` (proxy -> Flask) return `200 OK`.

---

## PART 3: NAGIOS CONFIGS & EVENT HANDLERS

### 8. `ansible/templates/app-server.cfg.j2` (Lines 1–53)
* **L2–10 (`define host`):** Registers `app-server` in Nagios with `address {{ app_server_private_ip | default('127.0.0.1') }}` (private IP `10.0.1.x`). Uses `check-host-alive` (ICMP ping). If the host is `DOWN`, Nagios suppresses service event handlers so it doesn't waste time SSHing to a dead VM.
* **L12–22 (`Nginx Web Service`):** Calls `check_http_custom!80!/nginx-health!200!nginx-ok`. On `3/3 HARD`, triggers `recover_nginx_event_handler`.
* **L24–34 (`Flask Backend Health`):**
  * **L28:** `check_http_custom!80!/healthz!200!python-backend` (hits `http://<app_private_ip>:80/healthz`, expects HTTP `200` and JSON containing `"python-backend"`).
  * **L29–31:** `max_check_attempts 3`, `check_interval 1` (1 min when healthy), `retry_interval 1` (1 min between retries when unhealthy).
  * **L32–33:** `event_handler recover_flask_event_handler` + `event_handler_enabled 1` runs on **every** state transition (`SOFT 1/3`, `SOFT 2/3`, `HARD 3/3`, `RECOVERY OK`).
* **L36–44 (`Flask Backend Readiness`):** Monitors `/readyz` (`200`, `"ready"`) for visibility without triggering restarts.
* **L46–53 (`SSH Access`):** Checks TCP port 22 every 5 minutes (`check_ssh`) so Nagios knows remote SSH recovery is reachable.

### 9. `ansible/templates/custom_commands.cfg.j2` (Lines 1–20)
* **L2–5 (`check_http_custom`):** Maps Nagios `!` arguments (`$ARG1$`=`80`, `$ARG2$`=`/healthz`, `$ARG3$`=`200`, `$ARG4$`=`python-backend`) into `$USER1$/check_http -H $HOSTADDRESS$ -p $ARG1$ -u "$ARG2$" -e "$ARG3$" -s "$ARG4$" -t 10`.
* **L7–10 (`check_nrpe_1arg`):** Template command to query NRPE agent (`5666`) on `app-server`.
* **L12–15 (`recover_flask_event_handler`):** Calls `/usr/local/bin/recover_flask.sh` passing Nagios built-in runtime macros:
  * `$1` = `"$SERVICESTATE$"` (`OK`, `WARNING`, `CRITICAL`)
  * `$2` = `"$SERVICESTATETYPE$"` (`SOFT` or `HARD`)
  * `$3` = `"$SERVICEATTEMPT$"` (`1`, `2`, `3`)
* **L17–20 (`recover_nginx_event_handler`):** Same pattern calling `/usr/local/bin/recover_nginx.sh`.

### 10. `monitoring/scripts/recover_flask.sh` (Lines 1–26) & `recover_nginx.sh` (Lines 1–25)
* **L7–10:** Reads `$1`, `$2`, `$3` with safe defaults (`${1:-UNKNOWN}`) and sets `LOG_FILE="/var/log/nagios_recovery.log"`.
* **L12:** Logs every event invocation with timestamp (proves Nagios fired `SOFT 1/3`, `SOFT 2/3`, and `HARD 3/3`).
* **L16:** `if [ "$SERVICE_STATE" = "CRITICAL" ] && [ "$SERVICE_STATE_TYPE" = "HARD" ]; then` — **Anti-flapping gate!** Ignores `SOFT` states (attempt 1 & 2) and `RECOVERY` (`OK` `HARD`) calls so Ansible ONLY runs when a true failure is confirmed (`3/3 HARD`).
* **L19:** Runs `ansible-playbook -i /opt/self-healing/inventory/hosts.ini /opt/self-healing/playbooks/recover_flask.yml >> "$LOG_FILE" 2>&1` (uses the local inventory & private SSH key on `monitor-server`).
* **L21–25:** Checks `$? -eq 0` to log `SUCCESS` or `FAILED`. (`recover_nginx.sh` is identical, running `recover_nginx.yml`).

---

## PART 4: ORCHESTRATION SCRIPTS (`scripts/`)

| Script | Lines & Key Logic | Why & How |
| :--- | :--- | :--- |
| **`scripts/generate_inventory.sh`** | **L8:** `set -euo pipefail` (exit on error/unset var).<br>**L17–26:** Verifies `.terraform` & `output ansible_inventory` exist.<br>**L29–31:** Extracts raw INI via `terraform -chdir=... output -raw`, pipes through `sed` to turn `../keys/` into full `$PROJECT_ROOT/keys/`, writes `hosts.ini`.<br>**L38:** Tests SSH via `ansible all -m ping`. | Eliminates manual IP copying between Terraform and Ansible and prevents relative-path SSH key errors. |
| **`scripts/deploy.sh`** | **L17–20:** Auto-runs `generate_inventory.sh` if `hosts.ini` is missing.<br>**L23:** Runs `--syntax-check` on `setup.yml`.<br>**L26:** Executes `setup.yml`.<br>**L30:** Calls `validate.sh`. | One-command setup + post-deploy verification. |
| **`scripts/validate.sh`** | **L20:** Runs `pytest` in `backend/`.<br>**L26:** Runs `terraform validate`.<br>**L32–40:** Falls back to `hosts.ini.example` if `hosts.ini` doesn't exist, runs `--syntax-check` on all 3 playbooks.<br>**L48–79:** Probes local `:8000`/`:8085` and parses AWS IPs from `hosts.ini` to probe `/healthz` and `/nagios4/`. | Pre-flight health check covering code, IaC, playbooks, and live endpoints. |
| **`scripts/test_failure.sh`** | **L52–62 (Opt 1):** Runs `ansible webservers -b -m systemd -a "name=flask-backend state=stopped"`.<br>**L64–74 (Opt 2):** Stops `nginx`.<br>**L76–86 (Opt 3):** Writes invalid syntax `/etc/nginx/conf.d/corrupt_test.conf`, runs `recover_nginx.yml` to prove `nginx -t` aborts safely, then cleans up.<br>**L88–91 (Opt 4):** Tails `/var/log/nagios_recovery.log` on `monitor-server`.<br>**L34–50 (Opt 5):** Curls live AWS endpoints. | Interactive AWS failure injection menu for live viva demos without SSHing manually. |
| **`scripts/destroy.sh`** | **L25–30:** Requires typing exact word `DESTROY`.<br>**L34:** Runs `terraform destroy -auto-approve`.<br>**L37:** Deletes stale `ansible/inventory/hosts.ini`. | Guardrail against accidental cloud deletion + cleans non-Terraform local inventory files. |

---

## PART 5: MEDIUM-TO-HARD VIVA QUESTIONS & ANSWERS (WIRING, SCENARIOS & LOGIC)

### Q1. Walk me through the exact network & file chain that connects the Nagios EC2 to the App EC2 in AWS.
**Answer:**
1. Terraform creates both EC2s in the same AWS VPC (`10.0.0.0/16`) and subnet (`10.0.1.0/24`) in `terraform/main.tf`.
2. `terraform/outputs.tf` exports `app_server_private_ip` into `ansible/inventory/hosts.ini` via `scripts/generate_inventory.sh`.
3. `ansible/playbooks/setup.yml` (Play 2) renders `app-server.cfg.j2` onto `monitor-server` at `/etc/nagios4/conf.d/app-server.cfg` setting `address <app_private_ip>`, and renders `recovery_hosts.ini.j2` to `/opt/self-healing/inventory/hosts.ini`.
4. Nagios probes `app-server` over private IP HTTP (`port 80`, permitted in `app_sg`), and when recovery triggers, Ansible SSHs over private IP (`port 22`, permitted in `app_sg` strictly from `monitor_sg.id`).

---

### Q2. Why did you open SSH (port 22) in `app_sg` using `security_groups = [aws_security_group.monitor_sg.id]` instead of `cidr_blocks` with `monitor-server`'s IP?
**Answer:** Cloud EC2 IP addresses are dynamic — if `monitor-server` is replaced or its IP changes, a hardcoded `/32` CIDR rule breaks SSH self-healing. Referencing `monitor_sg.id` tells AWS VPC to dynamically permit SSH from *whichever* EC2 belongs to the monitoring security group, and because it stays inside the VPC, private IP routing never exposes that trust publicly.

---

### Q3. What happens if Nginx is healthy (`200 OK`) on `app-server`, while Flask/Gunicorn (`127.0.0.1:8000`) dies? How does Nagios behave?
**Answer:**
1. Nagios's `Nginx Web Service` check hits `/nginx-health`, which returns `200 nginx-ok` directly from Nginx (`flask-app.conf.j2` L8–12) -> stays green **`OK`**.
2. Nagios's `Flask Backend Health` check hits `/healthz`, which Nginx proxies to `127.0.0.1:8000` (`flask-app.conf.j2` L15–20). Because Gunicorn is dead, Nginx returns **HTTP `502 Bad Gateway`**.
3. `check_http_custom` expects `200` and `"python-backend"`, so `Flask Backend Health` fails 3 checks (`SOFT 1/3` -> `SOFT 2/3` -> `HARD 3/3`) and triggers `recover_flask.sh` -> `recover_flask.yml`, restarting *only* `flask-backend` without touching Nginx.

---

### Q4. Suppose there is a 2-second network blip on `/healthz`. Does Ansible restart Flask? Why or why not?
**Answer:** **No.** Two protections prevent unnecessary restarts:
1. In `app-server.cfg.j2`, `max_check_attempts` is `3`. On attempt 1 (and 2), `$SERVICESTATETYPE$` is **`SOFT`**.
2. Nagios still calls `recover_flask.sh` on `SOFT` transitions, **but** line 16 of `recover_flask.sh` checks: `if [ "$SERVICE_STATE" = "CRITICAL" ] && [ "$SERVICE_STATE_TYPE" = "HARD" ]`. Since it is `SOFT`, the script only logs the event and exits without invoking `ansible-playbook`. If the 2nd check succeeds, Nagios goes back to `OK` with zero disruption.

---

### Q5. In `flask-backend.service.j2`, `Restart=on-failure` is already set. If `systemd` can restart Flask locally, why do we need Nagios + Ansible self-healing?
**Answer:** `systemd` only knows if the **OS process exited** (`PID` died). It cannot detect **application-level or external failures**:
* If Gunicorn hangs/deadlocks (process still alive, HTTP 503/timeout), `systemd` thinks everything is fine — Nagios HTTP probes catch it immediately.
* If Nginx stops, `systemd` on `flask-backend` won't notice — Nagios catches `/nginx-health` failing and runs `recover_nginx.yml`.
* Centralized monitoring (`monitor-server`) gives cross-server visibility, `nginx -t` config validation before restarts, and centralized audit logs in `/var/log/nagios_recovery.log`.

---

### Q6. Scenario: You ran `recover_flask.sh` manually as `ubuntu` and it worked, but when Nagios triggers it automatically, it fails with SSH `Permission denied`. What are the exact causes in our setup?
**Answer:** Nagios runs as Linux user **`nagios`**, NOT `ubuntu`. Three exact things must be right on `monitor-server` (handled in `setup.yml` L156–194):
1. `/etc/sudoers.d/nagios_recovery` must allow `nagios` passwordless access to `/usr/local/bin/recover_flask.sh` (or Nagios must have execute rights + permission to write `/var/log/nagios_recovery.log`).
2. `recovery_hosts.ini.j2` uses `ansible_ssh_private_key_file=/var/lib/nagios/.ssh/id_rsa`, which **must** be owned by `nagios:nagios` with `0600` permissions (otherwise SSH ignores it).
3. `StrictHostKeyChecking=no` must be set (it is in `recovery_hosts.ini.j2` L7) so non-interactive SSH doesn't hang waiting to accept the host key.

---

### Q7. Scenario: Someone breaks Nginx syntax in `/etc/nginx/sites-available/flask-app.conf` and stops Nginx. What happens when Nagios tries to self-heal?
**Answer:** Nagios detects `Nginx Web Service` `HARD CRITICAL` and triggers `recover_nginx.sh` -> `recover_nginx.yml`. Line 12 of `recover_nginx.yml` runs `nginx -t` first with `failed_when: nginx_syntax_check.rc != 0`. Because syntax is broken, the playbook **aborts immediately before running `systemctl restart nginx`**, `recover_nginx.sh` logs `FAILED`, and the service remains `CRITICAL` on the dashboard so an engineer is alerted rather than causing a blind restart loop. *(Tested directly by Option 3 in `scripts/test_failure.sh`.)*

---

### Q8. Scenario: The `app-server` EC2 instance itself stops (`instance-state = stopped`) or loses its network interface. Will `recover_flask.yml` bring it back?
**Answer:** **No — and Nagios intentionally avoids trying.** On `app-server` in `app-server.cfg.j2`, `check_command check-host-alive` (ICMP ping) runs whenever services fail. Once Nagios detects the **host** is `DOWN` (`HARD`), it suppresses service event handlers because SSH (`recover_flask.yml`) cannot reach a stopped EC2. Recovering a stopped/terminated EC2 VM is Infrastructure layer (`aws ec2 start-instances` or `terraform apply`), whereas Nagios+Ansible handles OS/Service-layer self-healing.

---

### Q9. Scenario: You hit `Simulate Backend Crash` on the web dashboard, Nagios goes `CRITICAL`, and Nagios runs `recover_flask.yml`. Why might Nagios STILL stay `CRITICAL` afterward in UI-simulation mode?
**Answer:** In UI simulation (`POST /api/v1/simulate/crash` in `backend/app.py`), Flask writes `/tmp/devops_simulated_crash`, causing `/healthz` to return `503`. When `recover_flask.yml` runs `systemctl restart flask-backend`, Gunicorn restarts cleanly, **but `/tmp/devops_simulated_crash` remains on disk** — so `/healthz` continues returning `503` until `Trigger Self-Healing Recovery` is clicked (which deletes the flag). That's why real AWS self-healing is demonstrated with `scripts/test_failure.sh` Option 1 (`systemctl stop flask-backend`).

---

### Q10. Why does `terraform plan` fail with `No valid credential sources found` even right after `aws login` succeeded?
**Answer:** `aws login` (AWS CLI `2.42.1`) writes a `login_session` block in `~/.aws/config`, which AWS CLI v2 reads natively, but Terraform's `hashicorp/aws v5.100.0` provider does not support `login_session` directly and falls back to EC2 Instance Metadata (`ec2imds`), which fails outside EC2. Exporting the session tokens via `eval "$(aws configure export-credentials --format env)"` populates standard `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_SESSION_TOKEN` variables that Terraform reads immediately.

---

### Q11. What happens if you run `terraform destroy` manually instead of `./scripts/destroy.sh`?
**Answer:** `terraform destroy` deletes all AWS resources tracked in `terraform.tfstate` (VPC, EC2s, SGs, EBS), **but leaves `ansible/inventory/hosts.ini` behind** with dead EC2 IP addresses. Any subsequent run of `deploy.sh` or `test_failure.sh` would try to SSH to stale/reassigned IPs (`deploy.sh` only calls `generate_inventory.sh` when `hosts.ini` does not exist). `destroy.sh` adds a `DESTROY` confirmation prompt AND deletes `hosts.ini`.

---

### Q12. Scenario: During a live viva, your professor says: *"What if your `app-server` gets restarted/replaced by Terraform and gets a brand-new private IP (`10.0.1.99`)? Which files break and how do you re-sync everything?"*
**Answer:**
1. **What breaks:**
   * Local `ansible/inventory/hosts.ini` still has the old `app-server` public & private IPs.
   * On `monitor-server`, `/etc/nagios4/conf.d/app-server.cfg` and `/opt/self-healing/inventory/hosts.ini` still point to the old `10.0.1.x` IP, so Nagios monitors/SSHs to the wrong host.
2. **How to re-sync cleanly (2 commands):**
   * Run `./scripts/generate_inventory.sh` (regenerates local `hosts.ini` from the updated `terraform.tfstate`).
   * Run `./scripts/deploy.sh` (runs `setup.yml`, which re-renders `app-server.cfg.j2` and `recovery_hosts.ini.j2` with the new `app_server_private_ip` and restarts `nagios4`). Because Ansible tasks are idempotent, it updates only those changed config files.
