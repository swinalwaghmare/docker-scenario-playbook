# Problem 16: Labels and metadata

This problem tests how to attach machine-readable information (who built the image, from which commit, for which team) to an image, and how to read it back later.

## WHY: labels are key-value tags on the image

A label is a **key-value pair stored in the image's metadata**. It doesn't change what the container does at runtime. Its value is that people and tools can ask questions about an image *without running it*:

- Which Git commit was this image built from?
- Who owns it, and which repo has the source?
- Which team or environment does it belong to?

Registries (GitHub Container Registry, Docker Hub), scanners, and dashboards read the OCI-standard keys (`org.opencontainers.image.*`) to display this information. Your own keys are for internal tooling, such as filtering, cleanup scripts, and cost tracking.

| Part | Rule |
|---|---|
| Format | `key=value`, both strings |
| Standard keys | `org.opencontainers.image.*` (title, version, source, revision, created, ...) |
| Your own keys | Use reverse-DNS naming (`com.company.team`) so they never clash with others |
| Inheritance | Labels from the base image carry over; the same key in your Dockerfile **overrides** it |
| Where they show up | `docker inspect`, `docker image ls --filter`, registry UIs |

Labels are **plain text and readable by anyone with the image**. Never put secrets in them.

## The solution

Your Dockerfile is a good starting point. Two things to fix:

1. **The `<https://...>` brackets** are a markdown artifact from pasting, same as in the first problem. In a real Dockerfile, remove the `<` and `>`.
2. **Hardcoded values go stale.** `created="2024-01-15..."` and `git-commit="abc1234"` would be wrong on the next build. Pass them in at build time with `ARG`.

```dockerfile
FROM nginx:1.25-alpine

# Values supplied at build time (defaults make a plain `docker build` still work)
ARG BUILD_DATE=unknown
ARG GIT_COMMIT=unknown
ARG VERSION=1.0.0

# One LABEL instruction with many keys
LABEL org.opencontainers.image.title="My Web App" \
      org.opencontainers.image.description="Company web application" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.revision="${GIT_COMMIT}" \
      org.opencontainers.image.authors="devops@company.com" \
      org.opencontainers.image.url="https://github.com/company/myapp" \
      org.opencontainers.image.source="https://github.com/company/myapp" \
      org.opencontainers.image.vendor="Company Inc." \
      org.opencontainers.image.licenses="MIT" \
      com.company.team="platform"

COPY nginx.conf /etc/nginx/nginx.conf
COPY dist/ /usr/share/nginx/html/

EXPOSE 80
```

**Line-by-line**

- `ARG BUILD_DATE=unknown`: a build-time variable. It must be declared **after** `FROM` to be usable inside the build stage, and the default means the build doesn't break if you forget to pass it.
- `LABEL a="x" \ b="y"`: one instruction with several pairs, with `\` for line continuation. Each `LABEL` line is its own history entry, so combining them keeps `docker history` tidier.
- `org.opencontainers.image.revision`: the standard key for the Git commit. Your `com.company.git-commit` works too, but the standard key is understood by more tools.
- I removed `com.company.environment="production"` on purpose. The same image should be promoted from dev to staging to production unchanged, so baking the environment into the image works against that. Environment belongs in runtime config.

**Build command:**

```bash
docker build \
  --build-arg BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  --build-arg GIT_COMMIT="$(git rev-parse --short HEAD)" \
  --build-arg VERSION="1.0.0" \
  -t myweb:1.0.0 .
```

- `date -u +%Y-%m-%dT%H:%M:%SZ` gives the current UTC time in RFC 3339 format, which the OCI `created` key expects.
- `git rev-parse --short HEAD` prints the current commit hash. The folder must be a Git repo (the lab makes one).

**The "already built, add a label without editing the Dockerfile" variant** (likely follow-up): use `--label` on the build command.

```bash
docker build --label com.company.team=platform -t myweb:1.0.0 .
```

Command-line labels override Dockerfile labels with the same key.

## The lab

Work in WSL2 on the Linux filesystem (`~/`).

**`lab.sh`:**

```bash
#!/usr/bin/env bash
set -e
docker rm -f lab16 2>/dev/null || true

mkdir -p dist
echo "<h1>Labels lab</h1>" > dist/index.html

cat > nginx.conf <<'EOF'
events {}
http {
  server {
    listen 80;
    location / { root /usr/share/nginx/html; index index.html; }
  }
}
EOF

cat > Dockerfile <<'EOF'
FROM nginx:1.25-alpine
ARG BUILD_DATE=unknown
ARG GIT_COMMIT=unknown
ARG VERSION=1.0.0
LABEL org.opencontainers.image.title="My Web App" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.revision="${GIT_COMMIT}" \
      org.opencontainers.image.source="https://github.com/company/myapp" \
      com.company.team="platform"
COPY nginx.conf /etc/nginx/nginx.conf
COPY dist/ /usr/share/nginx/html/
EXPOSE 80
EOF

[ -d .git ] || { git init -q && git add . && git -c user.name=lab -c user.email=lab@example.com commit -qm "lab16"; }
echo "Ready."
```

**Experiments**

| # | Experiment | Expected result |
|---|---|---|
| 1 | Build with no `--build-arg`: `docker build -t myweb:plain .`, then `docker inspect myweb:plain --format '{{json .Config.Labels}}'` | Labels appear, with `revision` and `created` showing `unknown` |
| 2 | Build with real args (the build command above), then run the same `inspect` | `revision` is your short commit hash and `created` is a real timestamp |
| 3 | Read one label only: `docker inspect myweb:1.0.0 --format '{{index .Config.Labels "com.company.team"}}'` | Prints `platform` |
| 4 | Filter images by label: `docker image ls --filter "label=com.company.team=platform"` | Lists only images carrying that label |
| 5 | Override from the CLI: rebuild with `--label com.company.team=security`, then inspect | The value is `security`; the command-line value wins over the Dockerfile |
| 6 | Run a container and filter containers: `docker run -d --name lab16 --label owner=swinal myweb:1.0.0`, then `docker ps --filter "label=owner=swinal"` and `docker inspect lab16 --format '{{json .Config.Labels}}'` | The container shows the image's labels **plus** its own `owner` label |
| 7 | Compare with the base image: `docker inspect nginx:1.25-alpine --format '{{json .Config.Labels}}'` | The base image has its own labels (e.g. `maintainer`), which your image inherits. Verify the exact output on your machine |

Clean up:

```bash
docker rm -f lab16
```

## Gotchas

1. **Hardcoded labels rot.** A `git-commit` or `created` value typed into the Dockerfile is wrong from the second build onward. Always inject them with `ARG` and `--build-arg`, which CI systems do automatically.
2. **Labels are not secret.** Anyone who can pull the image can read every label. Use runtime secrets for passwords and tokens, never labels or `ARG` values you care about (build args also appear in `docker history`).
3. **`ARG` placement and scope.** An `ARG` declared *before* `FROM` isn't available after `FROM` unless you declare it again. For labels inside the build stage, declare `ARG` after `FROM`.
4. **Inherited and overridden labels.** Your image carries the base image's labels. If you set the same key, yours wins, which is useful for `maintainer`/`authors`, but surprising if you didn't know the base set one.

## NOTES.md template

```markdown
# Problem 16: Labels and Metadata
## Scenario
## Core concept
## Commands / config I used and why
## What broke and what the error looked like
## Gotchas
## Interview answer (30 seconds)
```

**Likely interview question:** *"How do you make an image traceable back to the exact commit and pipeline that built it?"*
**Model answer:** "I add OCI standard labels such as `org.opencontainers.image.revision`, `created`, and `source`. The values are passed in with build args from the CI pipeline, so they're always accurate. Then anyone can run `docker inspect` on the image to see the commit it came from, and registries and scanners can display it. I never put secrets in labels because they're readable by anyone with the image."

## Hand-off

Run the lab and paste me:

1. The output of experiment 2 (the labels JSON)
2. The output of experiment 4 (`docker image ls --filter ...`)
3. What `docker inspect lab16` showed for labels in experiment 6

I'll review the results and give you the next problem.