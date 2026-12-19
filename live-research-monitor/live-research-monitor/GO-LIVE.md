# How to put the Live Research Monitor online

This folder contains everything the dashboard needs. Follow the steps below on the
computer where you want to do this. You do **not** need to know Git, and you do **not**
need to install Git separately — the recommended tool (GitHub Desktop) includes it.

Time needed: about 15 minutes, once.

---

## What you are about to do

1. Put this folder onto GitHub (into a "repository" — a project folder on GitHub's website).
2. Turn on **GitHub Pages**, which publishes the dashboard as a public web page.
3. Let the built-in robot (**GitHub Actions**) run, which rebuilds and republishes the page
   on a schedule (hourly on weekdays). After that it looks after itself.

You need a free GitHub account (github.com). The repository must be **public** — free
GitHub Pages only works on public repositories, and nothing in this project is private
(the data is Donald Trump's public posts and Yahoo Finance prices; there are no passwords
in these files).

---

## The easy way: GitHub Desktop (recommended, no typing)

1. **Install GitHub Desktop** from https://desktop.github.com and sign in with your GitHub
   account. (This installs everything needed; you never touch a command line.)
2. In GitHub Desktop: **File -> Add local repository**, and choose THIS folder
   (`live-research-monitor`). It will say the folder is not a repository yet and offer to
   **"create a repository"** — click that, then **Create repository**.
3. Click the big **Publish repository** button. In the dialog, **untick "Keep this code
   private"** so it is public, and publish. Your files are now on GitHub.
4. In your web browser, open the repository on github.com (GitHub Desktop has a
   **Repository -> View on GitHub** menu item). Then:
   - Go to **Settings -> Pages**.
   - Under **Source**, choose **"GitHub Actions"**. (That is all; no branch to pick.)
5. Go to the **Actions** tab. If it asks you to enable workflows, click to enable them.
   Open the workflow named **run-oil-monitor** and click **Run workflow** to build the page
   now. (Otherwise it waits for the next weekday run.)
6. Wait a minute or two. Your dashboard is now live. See "Finding and sharing the link"
   below.

---

## The no-install way: upload in the browser

Use this only if you would rather not install GitHub Desktop.

1. On github.com, click **+ (top right) -> New repository**. Give it a name, e.g.
   `live-research-monitor`, set it to **Public**, and click **Create repository**.
2. On the new empty repository page, click **"uploading an existing file"**.
3. Drag the contents of this folder into the browser.
   - **IMPORTANT:** this folder contains a hidden folder called **`.github`** that holds
     the scheduler. Hidden files are easy to miss. In Windows File Explorer, turn on
     **View -> Show -> Hidden items** first, or you can simply drag the whole
     `live-research-monitor` folder in and let the browser include everything.
   - If the `.github` folder will not upload through the browser, use the GitHub Desktop
     method above instead; it handles hidden files automatically.
4. Click **Commit changes**.
5. Then do **Settings -> Pages -> Source -> "GitHub Actions"**, and the **Actions** tab ->
   **Run workflow**, exactly as in steps 4-5 above.

---

## Finding and sharing the link

After the first run finishes, your page lives at:

```
https://<your-username>.github.io/<repository-name>/
```

For example, if your username is `rabeyak` and the repository is `live-research-monitor`,
the address is `https://rabeyak.github.io/live-research-monitor/`.

GitHub also shows it to you directly: **Settings -> Pages** displays
*"Your site is live at ..."* with the exact link.

**To share it, just send that web address.** It is a public page, so anyone with the link
can open it, with no account or login. You can put it in the paper, on your profile page,
or next to the Mendeley data deposit.

---

## Optional: the AI-written summary

The dashboard works fully without this. If you want the one-paragraph summary to be written
by Claude instead of the plain template, add your Anthropic API key as a repository secret:
**Settings -> Secrets and variables -> Actions -> New repository secret**, name it exactly
`ANTHROPIC_API_KEY`, and paste the key as the value. Never put the key in any file.

---

## A few things worth knowing

- **It only changes on weekdays.** The robot runs hourly Monday to Friday. Most runs will
  show the same numbers, because prices only move during market hours and new posts are
  occasional. To change how often it runs, edit one line (`cron:`) in
  `.github/workflows/run-agent.yml`.
- **If a data check fails, the page is left untouched.** A safeguard failure stops the run
  and GitHub emails you; the previous good page stays live rather than showing something
  wrong.
- **One file is intentionally missing.** The 20 MB raw post archive (`ts_archive.json`) is
  not included because the agent re-downloads it automatically each run. You do not need it.
- **The published results never change.** Everything the agent shows is clearly separated
  from the frozen, published paper (Finance Research Letters, DOI 10.1016/j.frl.2026.111220;
  data at Mendeley, DOI 10.17632/xh7fk8c8yk.2). The live page extends those results to
  current data and says so.

If anything is unclear, bring the repository link (or the error GitHub shows) back to
Claude and we can sort it out together.
