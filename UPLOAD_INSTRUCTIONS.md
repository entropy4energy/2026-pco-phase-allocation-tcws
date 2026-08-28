# Upload Instructions

Recommended URL path after `s4e.ai`:

```text
/publications/2026-pco-phase-allocation-tcws/data/
```

Expected full URL after upload:

```text
https://s4e.ai/publications/2026-pco-phase-allocation-tcws/data/
```

The public directory on `mintaka` is:

```text
/srv/s4e/app/pub/publications/2026-pco-phase-allocation-tcws/data/
```

## Option 1: Direct Upload As Root

Use this route if `root@mintaka` accepts SSH/rsync directly.

Dry-run first:

```bash
rsync -avzn --delete --progress --chmod=D755,F644 \
  /Users/corey/Dropbox/AI_WORKSPACE/Project_2026_PCO/2026-pco-phase-allocation-tcws/DATA/ \
  root@mintaka:/srv/s4e/app/pub/publications/2026-pco-phase-allocation-tcws/data/
```

Then upload:

```bash
rsync -avz --delete --progress --chmod=D755,F644 \
  /Users/corey/Dropbox/AI_WORKSPACE/Project_2026_PCO/2026-pco-phase-allocation-tcws/DATA/ \
  root@mintaka:/srv/s4e/app/pub/publications/2026-pco-phase-allocation-tcws/data/
```

## Option 2: Upload Through `/tmp` As `coses1`

Use this route if root SSH is disabled and you normally log in as `coses1`
before changing to root.

Create a temporary upload directory:

```bash
ssh coses1@mintaka 'mkdir -p /tmp/2026-pco-phase-allocation-tcws-data'
```

Dry-run the transfer into `/tmp`:

```bash
rsync -avzn --delete --progress \
  /Users/corey/Dropbox/AI_WORKSPACE/Project_2026_PCO/2026-pco-phase-allocation-tcws/DATA/ \
  coses1@mintaka:/tmp/2026-pco-phase-allocation-tcws-data/
```

Upload into `/tmp`:

```bash
rsync -avz --delete --progress \
  /Users/corey/Dropbox/AI_WORKSPACE/Project_2026_PCO/2026-pco-phase-allocation-tcws/DATA/ \
  coses1@mintaka:/tmp/2026-pco-phase-allocation-tcws-data/
```

Move the staged files into the public directory:

```bash
ssh -t coses1@mintaka 'sudo rsync -a --delete --chmod=D755,F644 /tmp/2026-pco-phase-allocation-tcws-data/ /srv/s4e/app/pub/publications/2026-pco-phase-allocation-tcws/data/'
```

Remove the temporary copy after checking the public URL:

```bash
ssh coses1@mintaka 'rm -rf /tmp/2026-pco-phase-allocation-tcws-data'
```
