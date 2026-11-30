# GitHub Copilot Prompt to Deploy & Go Live

Copy and paste the prompt inside the code block below directly into **GitHub Copilot** (CLI or VS Code Agent mode) opened inside `C:\Users\Rajesh Baderiya\.gemini\antigravity\scratch\campus-pyq-archive`:

```text
You are setting up and deploying this Campus PYQ Archive project end-to-end so it goes live at https://deveshbaderiya.github.io/projects/1249/ with automated OCR, GitHub Releases PDF hosting, background FTP checking, and Gmail change notifications.

Work step-by-step and verify every step:

1. **Check local tools & auth**:
   - Run `gh auth status` and `git status`. Make sure we are authenticated as `deveshbaderiya`.
   - Check if `wrangler` (`npx wrangler whoami`) is authenticated for Cloudflare (if not, prompt me to run login or finish browser auth).

2. **Initialize & Push Public Repo**:
   - Inside `C:\Users\Rajesh Baderiya\.gemini\antigravity\scratch\campus-pyq-archive`, initialize git if needed, make an initial commit on branch `main`, and create a **public** GitHub repository `deveshbaderiya/campus-pyq-archive` (public is required so GitHub Releases PDF downloads and unlimited GitHub Actions work for free). Push `main`.
   - Enable GitHub Pages on `deveshbaderiya/campus-pyq-archive` using GitHub Actions as the build source.

3. **Verify `deveshbaderiya.github.io/projects/1249` Deployment**:
   - Inspect `deveshbaderiya/deveshbaderiya.github.io` to confirm its branch and structure.
   - Guide me to create (or help configure) a fine-grained PAT `PORTFOLIO_DEPLOY_TOKEN` with `Contents: Read and write` access to `deveshbaderiya/deveshbaderiya.github.io` and store it via `gh secret set PORTFOLIO_DEPLOY_TOKEN --repo deveshbaderiya/campus-pyq-archive`.
   - Confirm `VITE_BASE_PATH` variable is `/projects/1249/` in `deveshbaderiya/campus-pyq-archive` so `build-site.yml` pushes `web/dist/` straight into `deveshbaderiya/deveshbaderiya.github.io/projects/1249/`. Also check if `deveshbaderiya.github.io` has a custom workflow or pages deploy that expects files directly on `main` (e.g., inside `projects/1249/`).

4. **Test Campus FTP Reachability from GitHub Actions**:
   - Trigger `gh workflow run probe-ftp.yml --repo deveshbaderiya/campus-pyq-archive` and watch its run logs (`gh run watch`).
   - **If `103.220.82.76` connects and lists the 9 root directories**, continue with GitHub-hosted `ubuntu-latest` runners.
   - **If `103.220.82.76` times out or is blocked from Azure US GitHub runners**, help me spin up a lightweight Ubuntu runner in DigitalOcean `blr1` (Bangalore) or Azure India using my GitHub Education Pack credits, register it as a self-hosted runner for this repo, and switch `runs-on` in `.github/workflows/{probe-ftp,check-ftp,backfill-ocr,ingest-new}.yml` to `self-hosted`.

5. **Create Public Status Gist & Secrets**:
   - Create a public GitHub Gist named `ftp-status.json` with initial JSON `{}` using `gh gist create`. Grab its Gist ID and raw URL (`https://gist.githubusercontent.com/deveshbaderiya/<GIST_ID>/raw/ftp-status.json`).
   - Set repo variable `FTP_STATUS_GIST_ID` and `VITE_STATUS_GIST_URL`.
   - Help me create and set `GIST_TOKEN` (PAT with `gist` scope) and a fine-grained PAT for the Cloudflare Worker (`actions:write` only on `deveshbaderiya/campus-pyq-archive`).
   - Prompt me for my Gmail address and a Google App Password, then set `SMTP_USER`, `SMTP_PASS`, and `NOTIFY_EMAIL` via `gh secret set`.

6. **Deploy Cloudflare Worker (`worker/`)**:
   - Verify `worker/wrangler.toml` has `GITHUB_REPO = "deveshbaderiya/campus-pyq-archive"` and `ALLOWED_ORIGIN = "https://deveshbaderiya.github.io"`.
   - Run `npm install` in `worker/`, `npx wrangler secret put GITHUB_PAT`, and `npx wrangler deploy`.
   - Copy the deployed `https://campus-pyq-ping-worker.<subdomain>.workers.dev` URL and set it as `VITE_PING_WORKER_URL` via `gh variable set`.

7. **Run Smoke Backfill -> Verify Website -> Full Backfill**:
   - Trigger `gh workflow run backfill-ocr.yml -f 'roots=/B. E/AI AND APPLICATION' -f limit=10` and monitor it until `merge-and-commit` pushes `state/manifest/` chunks and `build-site.yml` finishes.
   - Verify:
     a) GitHub Releases (`gh release list`) now contain OCR'd PDFs and download publicly.
     b) `https://deveshbaderiya.github.io/projects/1249/` loads with zero 404 assets, Pagefind search works, and the top status banner reads `ftp-status.json` and triggers `check-ftp.yml` via the Cloudflare Worker.
   - Once verified, trigger the full archive backfill: `gh workflow run backfill-ocr.yml -f roots="/" -f limit=0`.
```
