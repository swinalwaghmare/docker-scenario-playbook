# Problem 17: Shell scripts as entrypoints

This problem tests how `ENTRYPOINT`, `CMD`, and `exec "$@"` work together, and why wrapping an *existing* image's startup (like Postgres) with your own script can silently break it.

## WHY: ENTRYPOINT is the fixed part, CMD is the default arguments

When a container starts, Docker runs `ENTRYPOINT` + `CMD` joined together:

| You write | Docker runs |
|---|---|
| `ENTRYPOINT ["/entrypoint.sh"]` + `CMD ["postgres"]` | `/entrypoint.sh postgres` |
| `docker run myimg postgres -c max_connections=50` | `/entrypoint.sh postgres -c max_connections=50` (CMD replaced) |
| `docker run --entrypoint sh myimg` | `sh` (ENTRYPOINT replaced) |

Inside the script, `"$@"` means "all the arguments I was given", which is the CMD. So `exec "$@"` means "after my setup is done, **replace this shell with the real program**".

**Why `exec` matters:** without it, your shell stays as PID 1 and the real program runs as its child. Docker sends `SIGTERM` (from `docker stop`) to PID 1, and a plain `sh` doesn't forward it. Docker then waits 10 seconds and force-kills the container. With `exec`, the real program becomes PID 1 and shuts down gracefully.

**The trap in your scenario:** the official `postgres` image **already has an ENTRYPOINT**, `docker-entrypoint.sh`. That script does the important work:

1. Runs `initdb` the first time (empty data directory)
2. Applies `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`
3. Runs everything in `/docker-entrypoint-initdb.d/`
4. Drops from root to the `postgres` user

When your Dockerfile sets `ENTRYPOINT ["/entrypoint.sh"]`, it **replaces** that script. Your script ends with `exec "$@"`, which runs plain `postgres` directly, as **root**, with none of the steps above. Postgres refuses to run as root, so the container exits immediately.

## The solution

Your pattern is right (setup, then `exec "$@"`), but for this base image the script must **hand off to the official entrypoint** instead of calling `postgres` directly. Also, `envsubst` isn't installed in Alpine images by default (it's in the `gettext` package), and `/app/config.template.yaml` doesn't exist in this image. Here is a corrected version:

**`Dockerfile`**

```dockerfile
FROM postgres:15-alpine

# envsubst lives in the gettext package on Alpine
RUN apk add --no-cache gettext

# Initialization scripts run by the official entrypoint (only on first init)
COPY docker-entrypoint-initdb.d/ /docker-entrypoint-initdb.d/

COPY config.template.yaml /config/config.template.yaml
COPY --chmod=755 entrypoint.sh /entrypoint.sh

VOLUME ["/var/lib/postgresql/data"]
EXPOSE 5432

ENTRYPOINT ["/entrypoint.sh"]
CMD ["postgres"]
```

**`entrypoint.sh`**

```sh
#!/bin/sh
set -e

# Pre-start logic: runs as root, before Postgres exists
echo "Starting with environment: ${APP_ENV:-dev}"

# Render config from a template; list variables explicitly so other $ signs survive
APP_ENV="${APP_ENV:-dev}" envsubst '$APP_ENV' \
  < /config/config.template.yaml > /tmp/config.yaml

# Hand off to the ORIGINAL entrypoint, which runs init scripts and starts Postgres
exec docker-entrypoint.sh "$@"
```

**Line-by-line**

- `#!/bin/sh`: Alpine has no `bash` by default, so use `sh`.
- `set -e`: abort the script on the first failing command, so a failed setup step doesn't lead to a half-configured server.
- `${APP_ENV:-dev}`: use `dev` if `APP_ENV` is unset or empty.
- `envsubst '$APP_ENV'`: only replaces the listed variable. Without the list it replaces **every** `$VAR`, and unset ones become empty strings.
- `exec docker-entrypoint.sh "$@"`: replaces this script with the official entrypoint and passes along the CMD (`postgres`). That script then becomes PID 1, does initialization, drops privileges, and in turn `exec`s `postgres`. (The path is `/usr/local/bin/docker-entrypoint.sh` in the official image. Verify with `docker inspect postgres:15-alpine --format '{{json .Config.Entrypoint}}'`.)
- `COPY --chmod=755`: sets permissions during the copy, replacing the separate `RUN chmod +x` layer. This needs BuildKit, which is the default in current Docker Desktop.

**The "already running in production" variant** (likely follow-up): you can't change `ENTRYPOINT` on a running container. For debugging, start a throwaway container from the same image with `docker run --rm -it --entrypoint sh myimage`, and use `docker exec -it <container> sh` to look inside a running one.

## The lab

Work in WSL2 on the Linux filesystem (`~/`), since line endings matter here (gotcha 1).

**`lab.sh`:**

```bash
#!/usr/bin/env bash
set -e
docker rm -f pg 2>/dev/null || true
docker volume rm pgdata17 2>/dev/null || true

mkdir -p docker-entrypoint-initdb.d

cat > docker-entrypoint-initdb.d/01-init.sql <<'EOF'
CREATE TABLE greetings (id serial PRIMARY KEY, msg text);
INSERT INTO greetings (msg) VALUES ('hello from init script');
EOF

cat > docker-entrypoint-initdb.d/02-hello.sh <<'EOF'
#!/bin/sh
echo ">>> 02-hello.sh ran as user: $(whoami)"
EOF
chmod +x docker-entrypoint-initdb.d/02-hello.sh

cat > config.template.yaml <<'EOF'
environment: ${APP_ENV}
db_note: "price is $5, not a variable"
EOF

# BROKEN: calls postgres directly (bypasses the official entrypoint)
cat > entrypoint-broken.sh <<'EOF'
#!/bin/sh
set -e
echo "Starting with environment: ${APP_ENV:-dev}"
exec "$@"
EOF

# FIXED: hands off to the official entrypoint
cat > entrypoint-fixed.sh <<'EOF'
#!/bin/sh
set -e
echo "Starting with environment: ${APP_ENV:-dev}"
APP_ENV="${APP_ENV:-dev}" envsubst '$APP_ENV' < /config/config.template.yaml > /tmp/config.yaml
exec docker-entrypoint.sh "$@"
EOF

cat > Dockerfile <<'EOF'
FROM postgres:15-alpine
ARG SCRIPT=entrypoint-fixed.sh
RUN apk add --no-cache gettext
COPY docker-entrypoint-initdb.d/ /docker-entrypoint-initdb.d/
COPY config.template.yaml /config/config.template.yaml
COPY --chmod=755 ${SCRIPT} /entrypoint.sh
VOLUME ["/var/lib/postgresql/data"]
EXPOSE 5432
ENTRYPOINT ["/entrypoint.sh"]
CMD ["postgres"]
EOF

echo "Ready."
```

**Experiments**

| # | Experiment | Expected result |
|---|---|---|
| 1 | **Reproduce the failure.** `docker build --build-arg SCRIPT=entrypoint-broken.sh -t pgentry:broken .` then `docker run --name pg -e POSTGRES_PASSWORD=x pgentry:broken` | Container exits at once. Logs say Postgres can't run as root. The init scripts never run |
| 2 | **Fix it.** `docker rm -f pg`, then `docker build -t pgentry:fixed .` and `docker run -d --name pg -e POSTGRES_PASSWORD=x -e APP_ENV=staging -v pgdata17:/var/lib/postgresql/data pgentry:fixed`, then `docker logs pg` | Logs show your `Starting with environment: staging` line, then `running /docker-entrypoint-initdb.d/01-init.sql` and `02-hello.sh` (user `root` or `postgres`; note which) |
| 3 | **Check the results.** `docker exec pg psql -U postgres -c "SELECT * FROM greetings;"` and `docker exec pg cat /tmp/config.yaml` | The row exists. The config shows `environment: staging` and `$5` untouched, because only `$APP_ENV` was substituted |
| 4 | **Init runs once.** `docker rm -f pg`, start again with the **same** volume, then `docker logs pg` | Init scripts are skipped; the logs say the database directory already contains a database (ties back to Problem 9) |
| 5 | **Override CMD.** `docker rm -f pg`, then `docker run -d --name pg -e POSTGRES_PASSWORD=x pgentry:fixed postgres -c max_connections=50`, then `docker exec pg psql -U postgres -c "SHOW max_connections;"` | Shows `50`, because the extra arguments replaced CMD and flowed through `"$@"` |
| 6 | **Test `exec`.** Remove the word `exec` from the last line of `entrypoint-fixed.sh`, rebuild, run, then `time docker stop pg`. Repeat with `exec` restored | Without `exec`, `stop` takes about 10 seconds (SIGKILL after timeout). With `exec`, it stops in about a second |

Bonus: add Windows line endings with `sed -i 's/$/\r/' entrypoint-fixed.sh`, rebuild, and run. You'll see `exec /entrypoint.sh: no such file or directory` even though the file exists. Fix it with `sed -i 's/\r$//' entrypoint-fixed.sh`.

Clean up:

```bash
docker rm -f pg 2>/dev/null
docker volume rm pgdata17
```

## Gotchas

1. **CRLF line endings.** A script saved on Windows has `\r` at the end of the shebang line, so the kernel looks for `/bin/sh\r`. The error says "no such file or directory" even though the file is there. Create scripts inside WSL2, or set `git config core.autocrlf input` and add `*.sh text eol=lf` in `.gitattributes`.
2. **Missing `exec`.** Your script becomes PID 1 and swallows `SIGTERM`, so `docker stop` hangs for 10 seconds and then kills the app, with no graceful shutdown. Always finish with `exec "$@"` (or `exec <program> "$@"`).
3. **Wrapping an image that has its own entrypoint.** Check `docker inspect <image> --format '{{json .Config.Entrypoint}}'` before overriding it. If the base image has one, your script should end by calling it, as in this problem.
4. **Init scripts only run on an empty data directory.** Changing or adding files in `docker-entrypoint-initdb.d/` has no effect on an existing volume. Delete the volume (data loss!) or run the SQL manually.
5. **Alpine has no `bash` and no `envsubst` by default.** Use `#!/bin/sh` and `apk add gettext`. On Debian-based images, the package is `gettext-base`.

## NOTES.md template

```markdown
# Problem 17: Shell Scripts as Entrypoints
## Scenario
## Core concept
## Commands / config I used and why
## What broke and what the error looked like
## Gotchas
## Interview answer (30 seconds)
```

**Likely interview question:** *"What's the difference between ENTRYPOINT and CMD, and why do entrypoint scripts end with `exec "$@"`?"*
**Model answer:** "ENTRYPOINT is the fixed executable and CMD supplies default arguments that `docker run` can override. An entrypoint script does setup like rendering config or waiting for a dependency, then ends with `exec "$@"` so the real process replaces the shell and becomes PID 1. That way it receives `SIGTERM` directly and shuts down gracefully. When wrapping an official image like Postgres, I hand off to the image's original entrypoint rather than the binary, or I'd skip its initialization and privilege drop."

## Hand-off

Run the lab and paste me:

1. The error from `docker logs pg` in experiment 1
2. The init-related lines from `docker logs pg` in experiment 2
3. The output of `time docker stop pg` with and without `exec` in experiment 6

I'll review the results and give you the next problem.