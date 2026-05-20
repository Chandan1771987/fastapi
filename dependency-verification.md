# Dependency Verification — `test-dependencies-may21`

Setup-phase smoke test confirming that every Python and Node package required by the
upcoming "FastAPI background job queue with admin React UI" task can be installed
autonomously into this workspace.

## 1. Environment summary

| Item | Value |
|---|---|
| Branch | `test-dependencies-may21` (from `origin/master` @ `f4cafbc46`) |
| Date | 2026-05-21 (IST) |
| OS / kernel | `MINGW64_NT-10.0-26200 NiksLappy 3.6.7-fb42d713.x86_64 2026-03-29 11:44 UTC x86_64 Msys` (Windows 11, Git-Bash / MSYS2) |
| Python | 3.14.5 |
| Pip | 26.1.1 |
| `which python` | `/c/Users/chand/bonsai/fastapi/.venv/Scripts/python` |
| Virtual env | `C:\Users\chand\bonsai\fastapi\.venv` (active) |
| Node | v24.15.0 |
| npm | 11.12.1 |
| Scratch frontend dir | `/tmp/dep-check-frontend/` (resolves to `C:\Users\chand\AppData\Local\Temp\dep-check-frontend` on this host — not committed) |

`requires-python` in `pyproject.toml` is `>=3.10`; the active interpreter (3.14.5) satisfies it.

## 2. Python install transcript

The repo declares extras `standard`, `standard-no-fastapi-cloud-cli`, and `all` under
`[project.optional-dependencies]`. There is no `[test]` extra — pytest and friends live in
the PEP 735 `[dependency-groups]` (`tests`, `dev`) instead. Per the prompt's "read
`pyproject.toml` to find the right extra name", I used **`all`** as the extras name passed
to `pip install -e ".[all]"` (it is the broadest *extra*; the test toolchain itself —
pytest, mypy, ruff, httpx, etc. — was already present in the venv from prior work, and
explicit re-installs below confirmed each).

### Command: `pip install -e ".[all]"`

Last 20 lines of output:

```
Using cached typer-0.25.1-py3-none-any.whl (58 kB)
Using cached shellingham-1.5.4-py2.py3-none-any.whl (9.8 kB)
Using cached urllib3-2.7.0-py3-none-any.whl (131 kB)
Using cached uvicorn-0.47.0-py3-none-any.whl (71 kB)
Using cached httptools-0.7.1-cp314-cp314-win_amd64.whl (88 kB)
Using cached watchfiles-1.2.0-cp314-cp314-win_amd64.whl (288 kB)
Using cached websockets-16.0-cp314-cp314-win_amd64.whl (178 kB)
Building wheels for collected packages: fastapi
  Building editable for fastapi (pyproject.toml): started
  Building editable for fastapi (pyproject.toml): finished with status 'done'
  Created wheel for fastapi: filename=fastapi-0.136.1-py3-none-any.whl size=10920 sha256=7a85b62068e299682c71b1c2647bd6f559b5577e24e0cd7a187b2f268d89241d
  Stored in directory: C:\Users\chand\AppData\Local\Temp\pip-ephem-wheel-cache-dfpulrlp\wheels\f5\9b\83\167cb2dbac0dbecbf35b0af2c0bdc24ee313af1bd325004240
Successfully built fastapi
Installing collected packages: websockets, urllib3, shellingham, rignore, python-dotenv, httptools, fastar, watchfiles, uvicorn, sentry-sdk, typer, rich-toolkit, pydantic-settings, pydantic-extra-types, fastapi, fastapi-cloud-cli, fastapi-cli
  Attempting uninstall: fastapi
    Found existing installation: fastapi 0.136.1
    Uninstalling fastapi-0.136.1:
      Successfully uninstalled fastapi-0.136.1

Successfully installed fastapi-0.136.1 fastapi-cli-0.0.24 fastapi-cloud-cli-0.17.1 fastar-0.11.0 httptools-0.7.1 pydantic-extra-types-2.11.1 pydantic-settings-2.14.1 python-dotenv-1.2.2 rich-toolkit-0.19.9 rignore-0.7.6 sentry-sdk-2.60.0 shellingham-1.5.4 typer-0.25.1 urllib3-2.7.0 uvicorn-0.47.0 watchfiles-1.2.0 websockets-16.0
```

### Command: `pip install aiosqlite`

```
Collecting aiosqlite
  Downloading aiosqlite-0.22.1-py3-none-any.whl.metadata (4.3 kB)
Downloading aiosqlite-0.22.1-py3-none-any.whl (17 kB)
Installing collected packages: aiosqlite
Successfully installed aiosqlite-0.22.1
```

### Command: `pip install pytest-asyncio`

```
Collecting pytest-asyncio
  Downloading pytest_asyncio-1.3.0-py3-none-any.whl.metadata (4.1 kB)
Requirement already satisfied: pytest<10,>=8.2 in .\.venv\Lib\site-packages (from pytest-asyncio) (9.0.3)
Requirement already satisfied: colorama>=0.4 in .\.venv\Lib\site-packages (from pytest<10,>=8.2->pytest-asyncio) (0.4.6)
Requirement already satisfied: iniconfig>=1.0.1 in .\.venv\Lib\site-packages (from pytest<10,>=8.2->pytest-asyncio) (2.3.0)
Requirement already satisfied: packaging>=22 in .\.venv\Lib\site-packages (from pytest<10,>=8.2->pytest-asyncio) (26.2)
Requirement already satisfied: pluggy<2,>=1.5 in .\.venv\Lib\site-packages (from pytest<10,>=8.2->pytest-asyncio) (1.6.0)
Requirement already satisfied: pygments>=2.7.2 in .\.venv\Lib\site-packages (from pytest<10,>=8.2->pytest-asyncio) (2.20.0)
Downloading pytest_asyncio-1.3.0-py3-none-any.whl (15 kB)
Installing collected packages: pytest-asyncio
Successfully installed pytest-asyncio-1.3.0
```

### Command: `pip install httpx`

```
Requirement already satisfied: httpx in .\.venv\Lib\site-packages (0.28.1)
Requirement already satisfied: anyio in .\.venv\Lib\site-packages (from httpx) (4.13.0)
Requirement already satisfied: certifi in .\.venv\Lib\site-packages (from httpx) (2026.5.20)
Requirement already satisfied: httpcore==1.* in .\.venv\Lib\site-packages (from httpx) (1.0.9)
Requirement already satisfied: idna in .\.venv\Lib\site-packages (from httpx) (3.15)
Requirement already satisfied: h11>=0.16 in .\.venv\Lib\site-packages (from httpcore==1.*->httpx) (0.16.0)
```

### Command: `pip install jinja2`

```
Requirement already satisfied: jinja2 in .\.venv\Lib\site-packages (3.1.6)
Requirement already satisfied: MarkupSafe>=2.0 in .\.venv\Lib\site-packages (from jinja2) (3.0.3)
```

### Command: `pip install ruff`

```
Requirement already satisfied: ruff in .\.venv\Lib\site-packages (0.15.13)
```

### Command: `pip install mypy`

```
Requirement already satisfied: mypy in .\.venv\Lib\site-packages (2.1.0)
Requirement already satisfied: typing_extensions>=4.6.0 in .\.venv\Lib\site-packages (from mypy) (4.15.0)
Requirement already satisfied: mypy_extensions>=1.0.0 in .\.venv\Lib\site-packages (from mypy) (1.1.0)
Requirement already satisfied: pathspec>=1.0.0 in .\.venv\Lib\site-packages (from mypy) (1.1.1)
Requirement already satisfied: librt>=0.11.0 in .\.venv\Lib\site-packages (from mypy) (0.11.0)
Requirement already satisfied: ast-serialize<1.0.0,>=0.3.0 in .\.venv\Lib\site-packages (from mypy) (0.5.0)
```

## 3. Python per-package verification

```
$ python --version
Python 3.14.5

$ pip --version
pip 26.1.1 from C:\Users\chand\bonsai\fastapi\.venv\Lib\site-packages\pip (python 3.14)

$ which python
/c/Users/chand/bonsai/fastapi/.venv/Scripts/python

$ pytest --version
pytest 9.0.3

$ ruff --version
ruff 0.15.13

$ mypy --version
mypy 2.1.0 (compiled: yes)

$ python -c "import aiosqlite; print(aiosqlite.__version__)"
0.22.1

$ python -c "import httpx; print(httpx.__version__)"
0.28.1

$ python -c "import jinja2; print(jinja2.__version__)"
3.1.6

$ python -c "import pytest_asyncio; print(pytest_asyncio.__version__)"
1.3.0

$ python -c "import fastapi; print(fastapi.__version__)"
0.136.1
```

| Package | Installed | Status |
|---|---|---|
| fastapi (editable, this repo) | 0.136.1 | OK |
| aiosqlite | 0.22.1 | OK (newly installed) |
| pytest-asyncio | 1.3.0 | OK (newly installed) |
| httpx | 0.28.1 | OK (already present) |
| jinja2 | 3.1.6 | OK (already present) |
| ruff | 0.15.13 | OK (already present) |
| mypy | 2.1.0 | OK (already present) |
| pytest | 9.0.3 | OK (already present) |

## 4. Python `pip freeze`

```
a2wsgi==1.10.10
aiosqlite==0.22.1
annotated-doc==0.0.4
annotated-types==0.7.0
anyio==4.13.0
argon2-cffi==25.1.0
argon2-cffi-bindings==25.1.0
ast_serialize==0.5.0
asttokens==3.0.1
attrs==26.1.0
blinker==1.9.0
certifi==2026.5.20
cffi==2.0.0
click==8.4.0
colorama==0.4.6
coverage==7.14.0
cross-web==0.7.0
dirty-equals==0.11
dnspython==2.8.0
email-validator==2.3.0
execnet==2.1.2
executing==2.2.1
-e git+https://github.com/Chandan1771987/fastapi.git@f4cafbc467c225263ad3b5b0d4a7306b42ac855b#egg=fastapi
fastapi-cli==0.0.24
fastapi-cloud-cli==0.17.1
fastar==0.11.0
Flask==3.1.3
graphql-core==3.2.8
greenlet==3.5.1
h11==0.16.0
httpcore==1.0.9
httptools==0.7.1
httpx==0.28.1
idna==3.15
iniconfig==2.3.0
inline-snapshot==0.33.0
itsdangerous==2.2.0
Jinja2==3.1.6
librt==0.11.0
markdown-it-py==4.2.0
MarkupSafe==3.0.3
mdurl==0.1.2
mypy==2.1.0
mypy_extensions==1.1.0
outcome==1.3.0.post0
packaging==26.2
pathspec==1.1.1
pluggy==1.6.0
psutil==7.2.2
pwdlib==0.3.0
pycparser==3.0
pydantic==2.13.4
pydantic-extra-types==2.11.1
pydantic-settings==2.14.1
pydantic_core==2.46.4
Pygments==2.20.0
PyJWT==2.12.1
pytest==9.0.3
pytest-asyncio==1.3.0
pytest-codspeed==5.0.2
pytest-cov==7.1.0
pytest-sugar==1.1.1
pytest-timeout==2.4.0
pytest-xdist==3.8.0
python-dateutil==2.9.0.post0
python-dotenv==1.2.2
python-multipart==0.0.29
PyYAML==6.0.3
rich==15.0.0
rich-toolkit==0.19.9
rignore==0.7.6
ruff==0.15.13
sentry-sdk==2.60.0
shellingham==1.5.4
six==1.17.0
sniffio==1.3.1
sortedcontainers==2.4.0
SQLAlchemy==2.0.49
sqlmodel==0.0.38
starlette==1.0.0
strawberry-graphql==0.316.0
termcolor==3.3.0
trio==0.33.0
ty==0.0.38
typer==0.25.1
typing-inspection==0.4.2
typing_extensions==4.15.0
urllib3==2.7.0
uvicorn==0.47.0
watchfiles==1.2.0
websockets==16.0
Werkzeug==3.1.8
```

(92 packages total.)

## 5. Node install transcript

### Command: `cd /tmp/dep-check-frontend && npm init -y`

```
Wrote to C:\Users\chand\AppData\Local\Temp\dep-check-frontend\package.json:

{
  "name": "dep-check-frontend",
  "version": "1.0.0",
  "description": "",
  "main": "index.js",
  "scripts": {
    "test": "echo \"Error: no test specified\" && exit 1"
  },
  "keywords": [],
  "author": "",
  "license": "ISC",
  "type": "commonjs"
}
```

### Command: `npm install react@^18 react-dom@^18 typescript@^5 vite@^5 @vitejs/plugin-react @types/react @types/react-dom`

First attempt failed with `ERESOLVE` — the unpinned latest `@vitejs/plugin-react` (6.0.2) requires `vite@^8`, which conflicts with the required `vite@^5`. See section 8.

### Retried command: `npm install react@^18 react-dom@^18 typescript@^5 vite@^5 @vitejs/plugin-react@^4 @types/react @types/react-dom`

Last 20 lines of output (final attempt, success):

```
added 67 packages, and audited 68 packages in 12s

7 packages are looking for funding
  run `npm fund` for details

2 moderate severity vulnerabilities

To address all issues (including breaking changes), run:
  npm audit fix --force

Run `npm audit` for details.
```

## 6. Node per-package verification

```
$ npx --no-install tsc --version
Version 5.9.3

$ npx --no-install vite --version
vite/5.4.21 win32-x64 node-v24.15.0

$ node -e "require('react'); console.log('react:', require('react/package.json').version)"
react: 18.3.1

$ node -e "require('react-dom'); console.log('react-dom:', require('react-dom/package.json').version)"
react-dom: 18.3.1

$ node -e "console.log('vite-plugin-react:', require('@vitejs/plugin-react/package.json').version)"
# Failed: ERR_PACKAGE_PATH_NOT_EXPORTED — @vitejs/plugin-react's "exports" field does not
# expose ./package.json. The package itself is installed correctly; this is a probe
# limitation, not a missing dep. Re-probed via direct fs read:

$ node -e "console.log('vite-plugin-react:', JSON.parse(require('fs').readFileSync('node_modules/@vitejs/plugin-react/package.json','utf8')).version)"
vite-plugin-react: 4.7.0

$ ls node_modules/@types/react/package.json   # exists
$ ls node_modules/@types/react-dom/package.json   # exists
```

| Package | Requested | Installed | Status |
|---|---|---|---|
| react | ^18 | 18.3.1 | OK |
| react-dom | ^18 | 18.3.1 | OK |
| typescript | ^5 | 5.9.3 | OK |
| vite | ^5 | 5.4.21 | OK |
| @vitejs/plugin-react | (pinned to ^4 to match vite 5) | 4.7.0 | OK |
| @types/react | (latest compatible) | 19.2.15 | OK |
| @types/react-dom | (latest compatible) | 19.2.3 | OK |

## 7. Node `npm list --depth=0` (from `/tmp/dep-check-frontend/`)

```
dep-check-frontend@1.0.0 C:\Users\chand\AppData\Local\Temp\dep-check-frontend
+-- @types/react-dom@19.2.3
+-- @types/react@19.2.15
+-- @vitejs/plugin-react@4.7.0
+-- react-dom@18.3.1
+-- react@18.3.1
+-- typescript@5.9.3
`-- vite@5.4.21
```

## 8. Issues encountered

1. **`@vitejs/plugin-react` peer-dep conflict with `vite@^5`.** The unpinned package
   resolved to `@vitejs/plugin-react@6.0.2`, which declares `peerDependencies: vite ^8`.
   That collides with the prompt's `vite@^5` pin. Resolved by pinning the plugin to
   `@vitejs/plugin-react@^4`, which is the official last major line supporting Vite 5.
   Final resolved version: 4.7.0. No use of `--force` or `--legacy-peer-deps`.

2. **`require('@vitejs/plugin-react/package.json')` ERR_PACKAGE_PATH_NOT_EXPORTED.** The
   package's `"exports"` field doesn't whitelist `./package.json`, so Node 24 refuses the
   subpath. Not a missing-dependency issue. Worked around with a direct
   `fs.readFileSync(... 'node_modules/@vitejs/plugin-react/package.json')` probe, which
   reported version 4.7.0. The version is also visible in `npm list --depth=0`.

3. **`@types/react` / `@types/react-dom` floated to v19.** With no version range
   pinned by the prompt, npm picked the latest majors (19.x) even though React itself is
   pinned to ^18. These types are largely backward-compatible; if the real task hits
   type-mismatch noise, pin `@types/react@^18` and `@types/react-dom@^18` at that point.

4. **npm reported "2 moderate severity vulnerabilities".** Listed only — not addressed,
   per the constraint to install only the requested packages and not run `npm audit fix`.

5. **No `[test]` extra in `pyproject.toml`.** The repo uses PEP 735 `[dependency-groups]`
   for test/dev tooling rather than a `[test]` extra under `[project.optional-dependencies]`.
   The available extras are `standard`, `standard-no-fastapi-cloud-cli`, and `all`. I used
   `pip install -e ".[all]"` per the prompt's "read pyproject.toml to find the right extra
   name" instruction. The test tools (pytest, mypy, ruff, httpx, jinja2) were already
   present in the pre-existing `.venv` from earlier work and the explicit
   `pip install <name>` commands below confirmed each.

6. **Pre-existing `.venv` directory.** `.venv` is in `.gitignore` and survived
   `git clean -fd`, so `python -m venv .venv` reused the existing virtualenv. This is the
   normal behavior of `venv` against an existing directory and did not interfere with the
   install — the `pip install -e ".[all]"` step re-resolved and re-installed FastAPI
   editably (note the `Uninstalling fastapi-0.136.1` line in the transcript). No
   `--clear` was needed.

7. **Host OS is Windows, not Unix.** All commands ran under Git-Bash / MSYS2. The
   `/tmp/dep-check-frontend/` path resolves to `C:\Users\chand\AppData\Local\Temp\dep-check-frontend`
   on this host; that is still under `/tmp` from the shell's perspective and not under the
   repo, so it is correctly excluded from version control. `which python` and `uname -a`
   work as expected via MSYS.

## 9. Time taken

~12 minutes wall-clock from branch creation to ready-to-commit (most of it spent on the
single npm resolution retry).

## 10. Readiness statement

**All dependencies required by the upcoming FastAPI jobs task are installed and verified.**
