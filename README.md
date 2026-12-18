# Repo Consolidator

A small web app that runs on your own computer. It takes a list of Bitbucket
repos, clones or updates each one (branch `master`), and packs the source files
of each repo into **one `.txt` file**, so the code can be uploaded to Copilot
for investigation.

```
PAY/payment-service   ──clone/update──►  C:\Users\you\RepoConsolidator\clones\PAY\payment-service
                      ──pack──────────►  C:\Users\you\RepoConsolidator\packed\PAY\payment-service-all-20261213-173005.txt
                      ──pack routes───►  C:\Users\you\RepoConsolidator\packed\PAY\payment-service-routes-20261213-173010.txt
                      ──pack endpoints►  C:\Users\you\RepoConsolidator\packed\PAY\payment-service-endpoints-20261213-173015.txt

(Pack routes and Pack endpoints are offered only for the projects listed in Settings, by default SPL.)
```

## Investigation workflow

1. Upload the global index and your base prompt to Copilot and ask which repos are relevant.
2. Paste Copilot's list into Repo Consolidator, one repo per line as `PROJECT/repo`.
3. Click **Clone** (or **Update** if a clone already exists). If you are in a hurry you can skip this and pack what is already cloned.
4. Click **Pack** for each repo (or **Pack all cloned**).
5. Optional, for SPL repos: click **Pack routes** for a small file with only the Apache Camel route files,
   and **Pack endpoints** for a file with only the `*Endpoint.java` files and an endpoint list.
6. Upload the packed `.txt` files (and the routes files) to Copilot and ask it to use them as the codebase.

## Requirements

| What | Version | Check with |
|------|---------|------------|
| Windows 10/11 (also works on macOS/Linux) | | |
| Python | 3.9 or newer | `python --version` |
| Git for Windows | any recent version | `git --version` |
| Access to Bitbucket | your normal single sign-on | clone any repo once by hand |

### Python dependencies

Only **one** package is needed. It is listed in `requirements.txt`:

| Package | Why |
|---------|-----|
| `Flask>=3.0,<4` | the small web server that shows the pages |

Flask installs its own helpers automatically: Werkzeug, Jinja2, MarkupSafe,
itsdangerous, click, blinker (and colorama on Windows).

For running the tests only: `pytest` (in `requirements-dev.txt`).

Everything else is the Python standard library (`os`, `subprocess`, `json`,
`pathlib`, `re`, `datetime`).

## Install and run (Windows)

1. Download this repo: green **Code** button → **Download ZIP**, then unzip it, for example to `C:\tools\repo-consolidator`.
2. Double-click **`run.bat`**.
   - The first time, it creates a private Python environment in `.venv` and installs Flask (needs access to pip / your company's package mirror).
   - Then it starts the app and opens http://127.0.0.1:5000 in your browser.
3. Open **Settings** first and set at least the **Bitbucket base URL** (see below).
4. To stop the app, close the black command window (or press Ctrl+C in it).

Manual start instead of `run.bat`:

```bat
cd C:\tools\repo-consolidator
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Options: `python app.py --port 5050` (other port), `python app.py --no-browser`.

The app listens on `127.0.0.1` only, so nobody else on the network can open it.

## Settings

Edit on the **Settings** page. They are stored in `settings.json` next to `app.py`
(created on first start, not committed to git).

| Setting | Default | Meaning |
|---------|---------|---------|
| Clone base folder | `%USERPROFILE%\RepoConsolidator\clones` | Each repo is cloned to `<folder>\<PROJECT>\<repo>`. Keep it short, for example `C:\repos`, to avoid long-path problems. |
| Packed files folder | `%USERPROFILE%\RepoConsolidator\packed` | Each pack is written to `<folder>\<PROJECT>\<repo>-all-<datetime>.txt`, the same project sub-folders as the clone folder. |
| Bitbucket base URL | `https://bitbucket.mycompany.com` | Your Bitbucket server address. **Change this.** |
| Clone URL pattern | `{base_url}/scm/{project_lower}/{repo}.git` | How the clone URL is built. Open any repo in Bitbucket, click **Clone**, copy the HTTPS URL and compare. Placeholders: `{base_url}`, `{project}`, `{project_lower}`, `{repo}`. For SSH use for example `ssh://git@bitbucket.mycompany.com:7999/{project_lower}/{repo}.git`. |
| Branch | `master` | Branch that is cloned and updated. |
| File extensions to pack (normal pack) | `.java .xml .yml .yaml .properties .json .md .txt .adoc .vm .conf .cfg .sql .xsd .wsdl .gradle .kts .jsp .py .js .ts .sh .groovy .ini .env .csv .kt .ftl .jrxml .tsx .cbl .rpg` | Only these files go into the packed file (case-insensitive). A file named just `.env` counts as `.env`. **Note:** `.env` and some `.properties`/`.ini` files can hold passwords or keys; check before uploading a pack. |
| Folders to skip | `.git .svn .hg .idea .vscode .settings .gradle .mvn target build out bin dist node_modules __pycache__ .venv venv` | Build output, IDE and dependency folders. Matched by name anywhere in the repo, case-insensitive. Remove a name here if real source code lives in such a folder. |
| Replace old packed files | on | After a successful pack, that repo's older `<repo>-all-*.txt` files are deleted so only the newest stays. Other repos' files are never touched. Untick to keep every pack. |
| Projects with routes and endpoints packs | `SPL` | **Pack routes** and **Pack endpoints** are offered only for repos of these Bitbucket projects (any case). Empty = all projects. |
| Endpoint file name patterns | `*Endpoint.java` | Files packed by **Pack endpoints** (any upper/lower case). |
| Route file markers | see [Routes pack](#routes-pack) | Text that marks a file as a Camel route file. |
| Route file name patterns | `*.camel.xml *.camel.yaml *.camel.yml` | File names that are always route files. |
| Route folders | `route routes` | Every routes-pack file type inside a folder with one of these names goes into the routes pack. |
| File types for the routes pack | `.java .xml .yaml .yml .properties .json .vm .conf .cfg .sql .xsd .wsdl .gradle .kts` | The routes pack's own list, separate from the normal pack's extensions. Docs such as README/.adoc are left out. |
| Leave out test code | on | Routes and endpoints packs skip files under folders named `test` or `tests`. |
| Git timeout | 900 seconds | Longest time one git command may run. |

## The repo list

One repo per line as `PROJECT/repo`. To make pasting from Copilot easy, these also work:
`- PAY/svc`, `1. PAY/svc`, `` `PAY/svc` ``, `PAY/svc.git`, and full Bitbucket URLs such as
`https://bitbucket.mycompany.com/projects/PAY/repos/svc/browse`.
Blank lines and lines starting with `#` are ignored. Lines that cannot be understood are shown in red.

## What Clone, Update and Pack do

* **Clone**: `git clone --branch master --single-branch <url> <clone folder>\<PROJECT>\<repo>`
* **Update**: `git checkout master` then `git pull --ff-only origin master` in the existing clone.
  `--ff-only` means local edits are never overwritten; if you changed files in the clone, Update stops and shows git's message.
* **Pack**: walks the clone, takes the files with the listed extensions, skips the listed folders and binary files, and writes
  `<packed folder>\<PROJECT>\<repo>-all-<YYYYMMDD-HHMMSS>.txt`. Each run creates a new file and then deletes that repo's older packs
  (setting **Replace old packed files**, on by default). The page shows the date of the newest pack.

The git commands run with your normal git setup, so they use your Bitbucket single sign-on
(Git Credential Manager) or SSH key. The app never asks for or stores passwords.
Every result has a **details** link that shows the exact git command and its output.

## Routes pack

In a large repo the Camel routes are hard for an AI to find among thousands of files.
**Pack routes** writes a second, much smaller file with only the route files:
`<packed folder>\<PROJECT>\<repo>-routes-<YYYYMMDD-HHMMSS>.txt`.
The normal Pack and its `-all-` file are not changed. Upload the routes file to Copilot as an extra file.

Files in skipped folders and test folders are never included. Then a file goes into the routes pack when:

The routes pack has its own list of file types (**File types for the routes pack**, default
`.java .xml .yaml .yml .properties .json .vm .conf .cfg .sql .xsd .wsdl .gradle .kts`); the normal pack's
extension list is not used for it. A file of one of those types goes into the routes pack when:

* it is inside a folder named `route` or `routes` (anywhere in the repo, any case; setting **Route folders**);
  `matched: in folder routes/`, **or**
* its name matches a **Route file name pattern** or its content contains
one of the **Route file markers**. Default markers (plain text, case-sensitive):

| Camel DSL | Markers |
|-----------|---------|
| Java | `RouteBuilder` (also matches `EndpointRouteBuilder`, `LambdaRouteBuilder`, company classes like `BaseRouteBuilder`), `RoutesBuilder`, `RouteConfigurationBuilder`, `from("` |
| XML (Spring, Blueprint, routes files) | `<camelContext`, `<routeContext`, `<routeConfiguration`, `<routeTemplate`, `<routes`, `<route `, `<route>`, `<rests`, `<rest ` |
| YAML | `- route:`, `- from:`, `- rest:`, `- routeTemplate:`, `- routeConfiguration:` |

Under each `FILE:` line the routes pack shows `matched: <marker>`, the reason the file was picked.
If routes are missed, add a word that appears in them (for example your company's base route class) to
**Route file markers** in Settings. If too many files are picked, remove the marker shown in `matched:`.
When no route file is found, no routes file is written and the result line says so.

Replacing old packs works the same way: a new routes file replaces only that repo's older routes files,
never its `-all-` file.

## Endpoints pack

**Pack endpoints** (for the projects in Settings, by default SPL) writes a third file with only the
`*Endpoint.java` files: `<packed folder>\<PROJECT>\<repo>-endpoints-<YYYYMMDD-HHMMSS>.txt`.
The normal pack and the routes pack are not changed. Test code and skipped folders are left out.

The file starts with an **ENDPOINT LIST**: for each endpoint file, its path, class name, the annotations
that define an endpoint, and URI text constants found in the code. Then the full source of each file follows.

```text
################################################################################
# ENDPOINT LIST (2 files)
################################################################################
orders-service/src/main/java/com/spl/orders/ws/OrderEndpoint.java
  class: OrderEndpoint
  @Endpoint
  @PayloadRoot(namespace = NAMESPACE_URI, localPart = "GetOrderRequest")
  uri: http://spl.com/orders/v1

orders-service/src/main/java/com/spl/billing/BillingEndpoint.java
  class: BillingEndpoint
  uri: jms:queue:spl.billing.in
  uri: cxf:bean:billingService?dataFormat=PAYLOAD
```

Annotations listed: Spring WS (`@Endpoint`, `@PayloadRoot`, `@SoapAction`, `@Action`, `@Namespace`), Camel
(`@UriEndpoint`), JAX-WS (`@WebService`, `@WebServiceProvider`, `@WebMethod`, `@SOAPBinding`), JAX-RS
(`@Path`, `@GET`, `@POST`, `@PUT`, `@DELETE`, `@PATCH`, `@Produces`, `@Consumes`) and Spring MVC
(`@RestController`, `@Controller`, `@RequestMapping`, `@GetMapping`, `@PostMapping`, `@PutMapping`,
`@DeleteMapping`, `@PatchMapping`). URIs are text constants that look like `scheme:something`
(for example `jms:queue:x`, `direct:x`, `http://host/x`); at most 15 per file are listed. Commented-out
code is ignored. A new endpoints file replaces only that repo's older endpoints files.

## Packed file format

```text
################################################################################
# PACKED REPOSITORY: PAY/payment-service
# Branch: master   Commit: a1b2c3d (2026-12-01)
# Packed at: 2026-12-13 17:30:05   Files: 42   Lines: 5120
# Every file below starts with a "FILE: <full path>" header line and ends
# with an "END OF FILE: <full path>" line. Paths start with the repo name.
# A list of all packed files is at the very end of this file.
################################################################################

================================================================================
FILE: payment-service/pom.xml   (35 lines)
================================================================================
<project> ... </project>
======================== END OF FILE: payment-service/pom.xml ========================

... one block like this for every file ...

################################################################################
# LIST OF PACKED FILES (42)
################################################################################
payment-service/pom.xml
payment-service/src/main/java/com/acme/pay/PaymentService.java
```

* The code starts right after the short header. The list of file names is at the **end** on purpose:
  some AI tools read only the start of a large file, and a long list of names at the top would use that space up.
* Paths always use `/` and start with the repo name, so the full folder hierarchy is visible.
* Line endings are normalised to `\n`. UTF-8, UTF-16 and Windows-1252 files are all read.
* Files containing NUL bytes (and no UTF-16 marker) are treated as binary and skipped; they are listed in the Pack **details**.
* After Pack, the result line shows the number of files and lines of code. Click **view** under "Last packed" to open the packed file in the browser.
* If every file in a clone is empty (0 KB), Pack shows a red warning instead of OK.

## Troubleshooting

| Problem | What to do |
|---------|------------|
| `python` is not recognised | Install Python 3.9+ and tick "Add python.exe to PATH", or use `py` instead of `python`. |
| `pip install` fails | Your company may use an internal package mirror or proxy. Ask IT for the pip settings (`pip config set global.index-url <mirror>` or `set HTTPS_PROXY=...`) and run `run.bat` again. |
| "git was not found" | Install Git for Windows and reopen the command window. |
| Clone fails with `Authentication failed` or `could not read Username` | Clone one repo by hand in a command prompt (`git clone <url>`) and sign in once; Git Credential Manager then remembers it. |
| Clone fails with `not found` / `repository does not exist` | Check the Bitbucket base URL and Clone URL pattern in Settings against the clone URL Bitbucket shows. |
| `Filename too long` | The app already passes `core.longpaths=true`. Also choose a short Clone base folder such as `C:\repos`. |
| Update fails with "would be overwritten" or "Not possible to fast-forward" | Someone edited files in the clone. Run `git status` in that folder, then `git checkout -- .` (drops local edits) or delete the folder and Clone again. |
| Port 5000 is already used | `run.bat --port 5050` |
| Packed file has file names but no code | Click **view** next to the pack and check: each `FILE:` header should be followed by code and the result line should show many "lines of code". If the files in the clone folder are 0 KB, delete that clone folder and Clone again. If the file is fine but Copilot only sees names, the file is probably too large for one upload; tell the maintainer so splitting can be added. |

## Project structure (for reading the code)

```
app.py                       Web routes (Flask): home page, buttons, settings page, start-up
consolidator/settings.py     Default settings, load/save settings.json
consolidator/repo_list.py    Parse the pasted repo list into PROJECT/repo pairs
consolidator/git_ops.py      Build clone URL, run git clone / checkout / pull
consolidator/packer.py       Find files, read them as text, write the packed .txt
consolidator/routes.py       Find Camel route files, write the <repo>-routes-<datetime>.txt
consolidator/endpoints.py    Find *Endpoint.java files, build the endpoint list, write <repo>-endpoints-<datetime>.txt
templates/                   HTML pages (Jinja2): base.html, index.html, settings.html
static/style.css             Page styling
tests/                       Automated tests (pytest), using local test git repos
run.bat                      Windows starter
requirements.txt             Runtime dependency (Flask)
requirements-dev.txt         Test dependency (pytest)
```

## Running the tests

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -v
```

The tests create temporary git repositories on disk that act as a fake Bitbucket, then clone,
update and pack them through the real web app. They also run automatically on Windows and Linux
on every push (GitHub Actions, see `.github/workflows/tests.yml`).

## Planned / possible later

* Split very large packed files into parts (`<repo>-all-<datetime>-part1.txt`, ...) if Copilot upload limits require it.
  The packer already builds each file block separately (`render_file_block`), so this is a small change in `pack_repo`.
