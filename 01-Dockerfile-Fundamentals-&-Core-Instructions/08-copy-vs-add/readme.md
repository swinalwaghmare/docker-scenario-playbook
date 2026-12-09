# Problem: COPY vs ADD in a Dockerfile

This problem tests when to use `COPY` and when `ADD` is worth its extra behavior. Number it in your repo to fit your sequence, for example `problem-NN-copy-vs-add/`.

## WHY: what each instruction does

During a build, Docker copies files from your **build context** (the folder you pass to `docker build`) into a new **image layer**. Both instructions do this, but they differ in how much they do for you.

| | `COPY` | `ADD` |
|---|---|---|
| Copies local files/folders | Yes | Yes |
| Auto-extracts local tar archives (`.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`) | **No**, copies the archive as-is | **Yes** |
| Fetches from a URL | No | Yes (but the download is **not** extracted) |
| Predictable | Always | Depends on what the source is |

`COPY` does exactly what it says, so there are no surprises. `ADD` quietly changes behavior based on the source: the same line extracts a `.tar.gz` but just copies a `.zip`. That is why the rule is **use `COPY` by default, and `ADD` only when you specifically want auto-extraction of a local tar file**.

## The solution

Your Dockerfile is already the correct pattern. Here it is with one fix, because the `<...>` around the URL in your paste is a markdown artifact and not valid Dockerfile syntax:

```dockerfile
FROM ubuntu:22.04

WORKDIR /app

# COPY: predictable, use for normal files
COPY app.py /app/
COPY config/ /app/config/
COPY *.txt /app/docs/

# ADD: use only for auto-extracting a local tar archive
ADD archive.tar.gz /app/extracted/

# Avoid ADD with URLs. Prefer RUN with curl/wget so you can extract,
# verify, and delete the download in ONE layer:
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -fsSL https://example.com/file.txt -o /app/file.txt \
    && rm -rf /var/lib/apt/lists/*
```

**Line-by-line**

- `WORKDIR /app` sets the working directory and creates it if missing. Relative destinations resolve against it.
- `COPY app.py /app/` copies one file. The trailing `/` on the destination tells Docker it is a directory.
- `COPY config/ /app/config/` copies the **contents** of `config/` into `/app/config/`. It does not create a nested `config/config/`.
- `COPY *.txt /app/docs/` is a wildcard copy. With multiple sources the destination **must** end with `/`. If nothing matches, the build fails.
- `ADD archive.tar.gz /app/extracted/` extracts the archive's contents into `/app/extracted/` at build time.
- The `curl` line is the preferred alternative to `ADD <url>`. You control extraction, can verify a checksum, and can clean up in the same layer so the image stays small.

**The "already in production" variant** (a likely follow-up question): if you must download and unpack a remote tarball, do it in one `RUN`:

```dockerfile
RUN curl -fsSL https://example.com/tool.tar.gz | tar -xz -C /opt/tool
```

If you use `ADD` with a URL, remember it does **not** extract the download. Recent BuildKit versions also support `ADD --checksum=...` for verification. Verify that against your own `docker --version` and the official Dockerfile reference before relying on it.

## The lab

You work on Windows with WSL2/Git Bash, so run these in **WSL2** and keep the files on the Linux filesystem (`~/`). That avoids CRLF line-ending surprises.

```bash
mkdir -p problem-NN-copy-vs-add/lab && cd problem-NN-copy-vs-add/lab
```

**`lab.sh`** (rebuilds the starting state every time):

```bash
#!/usr/bin/env bash
set -e
rm -rf config *.txt app.py archive.tar.gz payload
echo 'print("hello from app")' > app.py
mkdir config && echo "debug=true" > config/app.conf
echo "readme" > readme.txt
echo "notes"  > notes.txt
mkdir payload && echo "inside the tar" > payload/data.txt
tar -czf archive.tar.gz -C payload .
cp archive.tar.gz archive-copy.tar.gz   # used in experiment 1
echo "Lab files ready."
```

**`Dockerfile`**: use the one above, but drop the `curl` block for the first runs.

**Build and inspect:**

```bash
bash lab.sh
docker build -t copy-vs-add .
docker run --rm copy-vs-add ls -R /app
```

**Expected result:** `/app/extracted/data.txt` exists (extracted), `/app/docs/` has both `.txt` files, and `/app/config/app.conf` exists.

**Experiments**

| # | Experiment | Expected result |
|---|---|---|
| 1 | Change `ADD archive.tar.gz /app/extracted/` to `COPY archive.tar.gz /app/extracted/` | `/app/extracted/archive.tar.gz` is a **file**, not extracted |
| 2 | Run `zip` on a folder and `ADD archive.zip /app/` | Copied as a plain `.zip`; **not** extracted |
| 3 | Delete all `.txt` files and rebuild | Build fails at `COPY *.txt` ("no source files were specified" or similar) |
| 4 | Change `COPY config/ /app/config/` to `COPY config /app/` | `/app/app.conf` appears directly, no `config/` folder, because **contents** are copied |
| 5 | Run `docker history copy-vs-add` | Each `COPY`/`ADD` is its own layer; compare their sizes |

## Gotchas

1. **Silent behavior change.** Rename `archive.tar.gz` to something that is not a recognized archive and `ADD` stops extracting it. `COPY` never changes behavior.
2. **`ADD <url>` bloats images.** The downloaded file becomes its own layer, and deleting it in a later layer does not shrink the image. Use `curl ... && rm` in one `RUN`.
3. **Cache busting.** Copying everything with `COPY . .` before installing dependencies invalidates the cache on every code change. Copy dependency files first (`requirements.txt`), install, then copy the rest.
4. **Windows line endings.** Scripts created on Windows with CRLF endings and copied into a Linux image fail with `/bin/bash^M: bad interpreter`. Work inside WSL2 or set `git config core.autocrlf input`.

## NOTES.md template

```markdown
# Problem NN: COPY vs ADD
## Scenario
## Core concept
## Commands / config I used and why
## What broke and what the error looked like
## Gotchas
## Interview answer (30 seconds)
```

**Likely interview question:** *"What's the difference between COPY and ADD, and which do you prefer?"*
**Model answer:** "Both copy files from the build context into the image. `ADD` also auto-extracts local tar archives and can fetch URLs, but that makes it less predictable. I use `COPY` by default and `ADD` only when I need a local tarball extracted. For remote files I use `curl` inside a `RUN` so I can verify, extract, and clean up in one layer."

## Hand-off

Run `lab.sh`, build the image, and do all five experiments. Then paste me:

1. The output of `docker run --rm copy-vs-add ls -R /app`
2. The output of `docker history copy-vs-add`
3. What happened in experiments 1 and 3

I'll review your results and give you the next Docker problem.