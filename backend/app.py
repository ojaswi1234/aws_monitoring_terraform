import os
import json
import time
import subprocess
from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))
FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")
TFSTATE_PATH = os.path.join(PROJECT_ROOT, "terraform", "terraform.tfstate")
CRASH_FLAG = "/tmp/devops_simulated_crash"

START_TIME = time.time()
TOTAL_REQUESTS = 0

app = Flask(__name__)


@app.before_request
def count_request():
    global TOTAL_REQUESTS
    TOTAL_REQUESTS += 1


def get_aws_infrastructure():
    """Read EC2 IPs and IDs from terraform.tfstate (falls back to default metadata)."""
    if os.path.exists(TFSTATE_PATH):
        try:
            with open(TFSTATE_PATH, "r") as f:
                state = json.load(f)
            instances = []
            vpc_id = "vpc-0406f052d9dbad5a3"
            for res in state.get("resources", []):
                if res.get("type") == "aws_vpc":
                    vpc_id = res["instances"][0]["attributes"].get("id", vpc_id)
                elif res.get("type") == "aws_instance":
                    name = res.get("name", "")
                    attrs = res["instances"][0].get("attributes", {})
                    is_monitor = "monitor" in name
                    instances.append({
                        "id": attrs.get("id"),
                        "name": attrs.get("tags", {}).get("Name", name),
                        "role": "Nagios Core 4.x & Ansible Engine" if is_monitor else "Nginx + Gunicorn + Flask REST API",
                        "type": attrs.get("instance_type", "t2.micro"),
                        "private_ip": attrs.get("private_ip"),
                        "public_ip": attrs.get("public_ip"),
                        "security_group": (attrs.get("vpc_security_group_ids") or ["sg-default"])[0],
                        "status": attrs.get("instance_state", "running"),
                    })
            if instances:
                instances.sort(key=lambda x: 0 if "monitor" in x["name"] else 1)
                return {"region": "us-east-1", "vpc_id": vpc_id, "instances": instances}
        except Exception:
            pass

    return {
        "region": "us-east-1",
        "vpc_id": "vpc-0406f052d9dbad5a3",
        "instances": [
            {
                "id": "i-0839b0eeb087d3e45",
                "name": "devops-self-healing-monitor-server",
                "role": "Nagios Core 4.x & Ansible Engine",
                "type": "t2.micro",
                "private_ip": "10.0.1.28",
                "public_ip": "44.223.101.208",
                "security_group": "sg-0db558370655a1ea2",
                "status": "running",
            },
            {
                "id": "i-00f3e3f270983d9a5",
                "name": "devops-self-healing-app-server",
                "role": "Nginx + Gunicorn + Flask REST API",
                "type": "t2.micro",
                "private_ip": "10.0.1.45",
                "public_ip": "98.84.41.102",
                "security_group": "sg-0f351010186238c49",
                "status": "running",
            },
        ],
    }


@app.route("/", methods=["GET"])
def index():
    accept = request.headers.get("Accept", "")
    if "text/html" in accept and "application/json" not in accept and os.path.exists(os.path.join(FRONTEND_DIR, "index.html")):
        return send_from_directory(FRONTEND_DIR, "index.html")
    return jsonify({
        "project": "DevOps Self-Healing System",
        "version": "1.0.0",
        "framework": "Python Flask (WSGI)",
        "server": "Gunicorn",
        "reverse_proxy": "Nginx",
        "monitoring": "Nagios Core with Ansible Self-Healing",
        "endpoints": ["/", "/healthz", "/readyz", "/api/v1/status", "/api/v1/info", "/api/v1/metrics", "/api/v1/infrastructure"],
    }), 200


@app.route("/css/<path:filename>")
def serve_css(filename):
    return send_from_directory(os.path.join(FRONTEND_DIR, "css"), filename)


@app.route("/js/<path:filename>")
def serve_js(filename):
    return send_from_directory(os.path.join(FRONTEND_DIR, "js"), filename)


@app.route("/healthz", methods=["GET"])
def healthz():
    if os.path.exists(CRASH_FLAG):
        return jsonify({"status": "CRITICAL", "service": "python-backend", "nagios_state": "CRITICAL"}), 503
    return jsonify({"status": "ok", "service": "python-backend", "nagios_state": "OK"}), 200


@app.route("/readyz", methods=["GET"])
def readyz():
    if os.path.exists(CRASH_FLAG):
        return jsonify({"status": "UNREADY", "service": "python-backend", "ready": False}), 503
    return jsonify({"status": "ready", "service": "python-backend", "ready": True}), 200


@app.route("/api/v1/status", methods=["GET"])
def status():
    return jsonify({
        "application": "DevOps Self-Healing System",
        "status": "running",
        "backend": "Flask",
        "version": "1.0.0",
        "uptime_seconds": round(time.time() - START_TIME, 2),
    }), 200


@app.route("/api/v1/info", methods=["GET"])
def info():
    return jsonify({
        "service": "python-backend",
        "application": "DevOps Self-Healing System",
        "environment": os.environ.get("FLASK_ENV", "production"),
        "version": "1.0.0",
        "self_healing_enabled": True,
    }), 200


@app.route("/api/v1/metrics", methods=["GET"])
def metrics():
    return jsonify({
        "uptime_seconds": round(time.time() - START_TIME, 2),
        "total_requests": TOTAL_REQUESTS,
    }), 200


@app.route("/api/v1/infrastructure", methods=["GET"])
def infrastructure():
    return jsonify(get_aws_infrastructure()), 200


@app.route("/api/v1/simulate/crash", methods=["POST", "GET"])
def simulate_crash():
    with open(CRASH_FLAG, "w") as f:
        f.write("CRASHED")
    return jsonify({
        "action": "simulate_crash",
        "status": "CRITICAL",
        "message": "Simulated service crash initiated. Backend marked UNHEALTHY (503).",
    }), 200


@app.route("/api/v1/simulate/recover", methods=["POST", "GET"])
def simulate_recover():
    if os.path.exists(CRASH_FLAG):
        os.remove(CRASH_FLAG)

    run_ansible = request.args.get("ansible", "").lower() == "true"
    ansible_output = None
    if run_ansible:
        playbook = os.path.join(PROJECT_ROOT, "ansible", "playbooks", "recover_flask.yml")
        inventory = os.path.join(PROJECT_ROOT, "ansible", "inventory", "hosts.ini")
        if os.path.exists(playbook) and os.path.exists(inventory):
            try:
                res = subprocess.run(["ansible-playbook", "-i", inventory, playbook], capture_output=True, text=True, timeout=30)
                ansible_output = (res.stdout or res.stderr)[-300:].strip()
            except Exception as e:
                ansible_output = f"Ansible note: {e}"

    return jsonify({
        "action": "simulate_recover",
        "status": "OK",
        "message": "Self-healing recovery completed! Backend restored to 200 OK.",
        "ansible_executed": run_ansible,
        "ansible_summary": ansible_output or "Crash flag cleared and /healthz restored to 200 OK.",
    }), 200


@app.errorhandler(404)
def not_found(_):
    return jsonify({"error": "Not Found"}), 404


@app.errorhandler(405)
def method_not_allowed(_):
    return jsonify({"error": "Method Not Allowed"}), 405


@app.errorhandler(500)
def server_error(_):
    return jsonify({"error": "Internal Server Error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)
