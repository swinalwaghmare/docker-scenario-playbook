# Problem 10: EXPOSE and port mapping

This problem tests the difference between `EXPOSE` (documentation) and `-p` (actually opening a port), and why "I mapped the port but still can't connect" happens so often.

## WHY: a container has its own network

Each container gets its own **network namespace**: its own `localhost`, its own ports, and a private IP on Docker's bridge network. Your app listening on port 5000 *inside* the container is invisible to your host unless you connect the two sides.

- **`EXPOSE`** is metadata only. It documents "this app listens on 5000", for humans and tools. It opens nothing.
- **`-p hostPort:containerPort`** (publish) is what creates the forwarding rule from the host to the container.

Think of the container as a building with its own internal phone numbers. `EXPOSE` is a note in the directory, and `-p` is the call-forwarding rule from the outside line.

| Flag | Meaning |
|---|---|
| `-p 8080:5000` | Host port 8080 → container port 5000, on **all** host interfaces (`0.0.0.0`) |
| `-p 127.0.0.1:8080:5000` | Same, but reachable **only from the host itself** |
| `-P` (capital) | Publish **every EXPOSEd port** to a **random** high host port |
| (no flag) | Reachable from other containers on the same Docker network, but not from the host |

A related rule: **the app must listen on `0.0.0.0` inside the container**, not `127.0.0.1`. Otherwise the forwarded traffic reaches the container but the app refuses it. This is the most common real-world version of this problem.

## The solution

Your Dockerfile is fine as a reference, with two notes. The two `EXPOSE` lines in your paste are *alternatives* (multiple `EXPOSE` lines simply accumulate), and `COPY . .` before `pip install` busts the cache on every code change (recall the cache gotcha from the COPY problem). A cleaner version:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir flask

COPY app.py .

# Metadata only: documents the ports the app uses
EXPOSE 5000 9090

CMD ["python", "app.py"]
```

**Run commands, line by line:**

```bash
docker run -d --name web -p 8080:5000 myapp
```
Host 8080 → container 5000. The **left** number is the host and the **right** number is the container. People mix this up constantly.

```bash
docker run -d --name web -p 127.0.0.1:8080:5000 myapp
```
Same, but only your own machine can connect. Use this for dev databases or anything you don't want exposed on your network.

```bash
docker run -d --name web -P myapp
docker port web
```
`-P` picks random host ports for every `EXPOSE`d port, and `docker port web` shows which ones it picked. This is where `EXPOSE` actually has an effect.

**The "already running" variant** (likely follow-up): you **can't add a port mapping to a running container**. You must stop it, remove it, and re-run with the new `-p` (or define ports in Docker Compose and recreate). Data on a volume survives this (see Problem 9).

## The lab

Work in WSL2 on the Linux filesystem (`~/`).

**`lab.sh`:**

```bash
#!/usr/bin/env bash
set -e
docker rm -f web web2 web3 2>/dev/null || true

cat > app.py <<'EOF'
import sys, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "Hello from port 5000\n"

class Metrics(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b"metrics ok\n")

def run_metrics():
    HTTPServer(("0.0.0.0", 9090), Metrics).serve_forever()

if __name__ == "__main__":
    # Switch to 127.0.0.1 in experiment 3 to see the classic failure
    host = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
    threading.Thread(target=run_metrics, daemon=True).start()
    app.run(host=host, port=5000)
EOF

cat > Dockerfile <<'EOF'
FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir flask
COPY app.py .
EXPOSE 5000 9090
CMD ["python", "app.py"]
EOF

docker build -t myapp .
echo "Ready."
```

**Experiments**

| # | Experiment | Expected result |
|---|---|---|
| 1 | `docker run -d --name web myapp`, then `curl -m 3 localhost:5000` | **Fails** (connection refused or timeout). `EXPOSE` did not publish anything |
| 2 | `docker rm -f web`, then `docker run -d --name web -p 8080:5000 -p 9090:9090 myapp`, then `curl localhost:8080` and `curl localhost:9090` | Both succeed. Check `docker port web` |
| 3 | Reproduce the classic failure: `docker rm -f web`, then `docker run -d --name web -p 8080:5000 myapp python app.py 127.0.0.1`, then `curl -m 3 localhost:8080` | **Fails** (usually "connection reset" or "empty reply"). Port is mapped but the app only listens on the container's own loopback. Fix: use `0.0.0.0` |
| 4 | `docker rm -f web`, then `docker run -d --name web -P myapp`, then `docker port web` | Random host ports (typically in the 32768+ range) for 5000 and 9090. Curl one of them |
| 5 | Start a second container on a port already in use: `docker run -d --name web2 -p 8080:5000 myapp` while another container holds 8080 | Fails with "port is already allocated". Fix: pick another host port |
| 6 | Bind to localhost only: `docker run -d --name web3 -p 127.0.0.1:8081:5000 myapp`, then `docker ps` and look at the PORTS column | Shows `127.0.0.1:8081->5000/tcp` instead of `0.0.0.0:...` |

Clean up:

```bash
docker rm -f web web2 web3 2>/dev/null
```

## Gotchas

1. **App bound to `127.0.0.1`.** Flask's default `app.run()` listens on `127.0.0.1`. Always use `host="0.0.0.0"` in a container (or `flask run --host=0.0.0.0`). Same idea for Node, Spring Boot, and others.
2. **`-p 8080:5000` is host:container**, not the reverse. If your app listens on 5000 and you write `-p 5000:8080`, nothing answers.
3. **Default publishing is open to your whole network.** `-p 8080:5000` binds to `0.0.0.0`, and Docker's rules can bypass some host firewalls (e.g. `ufw`). Use `127.0.0.1:` for anything private. This is a real production security trap, so verify the behavior on your own setup.
4. **UDP needs an explicit suffix**: `-p 5353:5353/udp`. A plain `-p` only publishes TCP.
5. **Container-to-container traffic doesn't need `-p`.** Containers on the same user-defined network talk directly by name and container port. Publishing is only for traffic from outside Docker.

## NOTES.md template

```markdown
# Problem 10: EXPOSE and Port Mapping
## Scenario
## Core concept
## Commands / config I used and why
## What broke and what the error looked like
## Gotchas
## Interview answer (30 seconds)
```

**Likely interview question:** *"I ran my container with `-p 8080:5000` but I can't reach the app. What do you check?"*
**Model answer:** "First, I confirm the mapping with `docker ps` or `docker port`, and that host:container are the right way around. Then I check that the app inside listens on `0.0.0.0`, not `127.0.0.1`, because otherwise forwarded traffic is refused. Then I check for port conflicts on the host and whether a firewall or security group blocks the port. `EXPOSE` alone never opens a port."

## Hand-off

Run the lab and paste me:

1. The output of `curl localhost:5000` from experiment 1
2. The output of `docker port web` from experiment 4
3. The error you got in experiment 3 (what exactly did `curl` say?)

I'll review the results and give you the next problem.