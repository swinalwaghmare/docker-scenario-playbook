# Problem 9: Volumes and data persistence

This problem tests how a Docker container's data survives (or doesn't) when the container is deleted, and the three ways to attach storage.

You didn't paste any output from the COPY vs ADD lab, so I'm taking your word that it's done. If you'd like a review of any lab, paste the output and I'll check it.

## WHY: container storage is temporary

A container is a process with a **thin writable layer** on top of read-only image layers. When you `docker rm` the container, that writable layer is deleted with it, including your database files. A **volume** is storage that lives outside the container's writable layer, so it outlives the container.

There are three kinds, and the difference is who manages the storage:

| Type | Syntax | Who manages it | Typical use |
|---|---|---|---|
| **Named volume** | `-v postgres-data:/var/lib/postgresql/data` | Docker (under Docker's data directory) | Databases in real use; survives container deletion; easy to back up |
| **Bind mount** | `-v /host/data:/var/lib/postgresql/data` | You (a specific host path) | Local dev (live code edits), sharing config files from the host |
| **Anonymous volume** | no `-v`, or `-v /container/path` | Docker (random hash name) | Rarely what you want; easy to lose track of |

The syntax is how Docker tells them apart: if the left side of `:` is an **absolute path** it's a bind mount, if it's a **name** it's a named volume, and if there's no left side it's anonymous.

**What `VOLUME` in a Dockerfile really does:** it declares "this path holds data that should live outside the container." If the person running the image doesn't supply a `-v`, Docker automatically creates an **anonymous volume** for it. It does not create a named volume and it does not publish a host path. Two details to know:

- The official `postgres` image **already declares** `VOLUME /var/lib/postgresql/data`, so repeating it in your Dockerfile is redundant. Check this yourself with `docker inspect postgres:15-alpine --format '{{json .Config.Volumes}}'`.
- Any changes a later Dockerfile instruction makes to a `VOLUME` path after it's declared are discarded, so declare it last or leave it to the base image.

## The solution

Your Dockerfile works, but save it as `Dockerfile` and build it first (your commands use an image named `postgres-custom`):

```bash
docker build -t postgres-custom .
```

**The persistence pattern (named volume):**

```bash
docker run -d --name pg -v postgres-data:/var/lib/postgresql/data postgres-custom
```

**Line-by-line**

- `-d` runs the container in the background.
- `--name pg` gives it a name so you can `docker exec` and `docker rm` it easily.
- `-v postgres-data:/var/lib/postgresql/data`: `postgres-data` is the volume name (Docker creates it if it doesn't exist) and `/var/lib/postgresql/data` is where Postgres stores its files inside the container.

**Bind mount variant** (host folder, mind the WSL2 note below):

```bash
mkdir -p ~/pgdata
docker run -d --name pg -v ~/pgdata:/var/lib/postgresql/data postgres-custom
```

**The "production" variant** (the likely interview follow-up): don't bake the password into the image. Anyone with the image can run `docker history` or `docker inspect` and read it. Remove the `ENV POSTGRES_PASSWORD` line and pass it at runtime:

```bash
docker run -d --name pg \
  -e POSTGRES_PASSWORD="$(cat pg_password.txt)" \
  -v postgres-data:/var/lib/postgresql/data \
  postgres-custom
```

In orchestrators you'd use Docker/Kubernetes secrets or a secrets manager instead.

## The lab

Work inside **WSL2 on the Linux filesystem** (`~/`), not under `/mnt/c/`. Postgres needs POSIX file permissions, and bind mounts on NTFS paths commonly fail with permission errors.

**`lab.sh`** (resets everything so you can redo it):

```bash
#!/usr/bin/env bash
set -e
docker rm -fv pg 2>/dev/null || true
docker volume rm postgres-data 2>/dev/null || true
rm -rf ~/pgdata

cat > Dockerfile <<'EOF'
FROM postgres:15-alpine
VOLUME ["/var/lib/postgresql/data", "/var/log/postgresql"]
ENV POSTGRES_DB=mydb
ENV POSTGRES_USER=myuser
ENV POSTGRES_PASSWORD=mypassword
EXPOSE 5432
EOF

docker build -t postgres-custom .
echo "Ready. Run the experiments."
```

**Experiments**

| # | Experiment | Expected result |
|---|---|---|
| 1 | Start with a named volume, then write data: `docker run -d --name pg -v postgres-data:/var/lib/postgresql/data postgres-custom`. Wait ~5 s, then `docker exec pg psql -U myuser -d mydb -c "CREATE TABLE t(id int); INSERT INTO t VALUES (42);"` | Table and row are created |
| 2 | Destroy the container: `docker rm -f pg`. Start a new one on the **same** volume (same `docker run` as in 1). Then: `docker exec pg psql -U myuser -d mydb -c "SELECT * FROM t;"` | Row `42` is still there, so the data **survived** the container |
| 3 | Run **without** `-v`: `docker run -d --name pg2 postgres-custom`. Create the table again, `docker rm -f pg2`, then `docker volume ls` | An orphaned volume with a random 64-character name is left behind; the data is effectively lost because you can't easily tell which volume is which |
| 4 | Bind mount: `docker run -d --name pg3 -v ~/pgdata:/var/lib/postgresql/data postgres-custom`, then `ls ~/pgdata` | You see Postgres's own files (`PG_VERSION`, `base/`, `pg_wal/`) **on your host** |
| 5 | Reuse the experiment-1 volume with a **different** password: `docker run -d --name pg4 -e POSTGRES_PASSWORD=newpass -v postgres-data:/var/lib/postgresql/data postgres-custom` | The old password still works; `newpass` is ignored (see gotcha 2) |
| 6 | Inspect: `docker volume inspect postgres-data` and `docker inspect pg --format '{{json .Mounts}}'` | Shows the volume's name, `Mountpoint` on the host, and which container path it maps to |

Clean up when finished:

```bash
docker rm -fv pg pg2 pg3 pg4 2>/dev/null
docker volume rm postgres-data
```

## Gotchas

1. **Deleting the volume = deleting the data.** `docker rm -v`, `docker volume rm`, `docker volume prune`, and `docker compose down -v` all delete data permanently. Plain `docker rm` leaves named volumes alone but also leaves anonymous ones orphaned.
2. **`POSTGRES_*` variables only run on first initialization.** If the data directory already has a database in it, Postgres skips init and ignores `POSTGRES_DB`, `POSTGRES_USER`, and `POSTGRES_PASSWORD`. Changing the password in your Dockerfile and rebuilding does nothing for an existing volume.
3. **Secrets in `ENV` are readable.** `ENV POSTGRES_PASSWORD=...` stays in the image metadata and layers. It's fine for a throwaway lab, never for production.
4. **Bind mounts hide image content.** Mounting a host folder over a path that already has files in the image hides those files. A *new, empty named volume* is different: Docker copies the image's existing content for that path into it the first time.
5. **`EXPOSE` doesn't publish a port.** It's only documentation. To reach Postgres from your host you still need `-p 5432:5432` (the lab uses `docker exec`, so it isn't needed there).

## NOTES.md template

```markdown
# Problem 9: Volume and Data Persistence
## Scenario
## Core concept
## Commands / config I used and why
## What broke and what the error looked like
## Gotchas
## Interview answer (30 seconds)
```

**Likely interview question:** *"A database container was deleted and all the data was gone. Why, and how do you prevent it?"*
**Model answer:** "A container's writable layer is deleted with the container, so data stored there is lost. I mount a named volume at the database's data directory, so the data lives outside the container and survives deletion or upgrades. I use bind mounts for local dev and keep secrets out of the image by passing them at runtime."

## Hand-off

Run the lab and paste me:

1. The output of experiment 2 (`SELECT * FROM t;`)
2. The output of `docker volume ls` after experiment 3
3. What happened in experiment 5 (which password worked?)

I'll review the results and then give you the next problem.