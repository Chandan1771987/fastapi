# Setup Verification — test_comparison_may20

Smoke test of the FastAPI dev environment. Performed autonomously on 2026-05-20.

## Environment summary

- OS: Windows 11 Home Single Language (10.0.26200)
- Shell: Git Bash on Windows
- Python: 3.14.5 (system: `C:\Python314\python`)
- Virtual environment: `C:\Users\chand\bonsai\fastapi\.venv` (freshly created)
- pip: 26.1.1
- Repo declares `requires-python = ">=3.10"` — 3.14.5 satisfies this.

```
$ python --version
Python 3.14.5

$ pip --version
pip 26.1.1 from C:\Python314\Lib\site-packages\pip (python 3.14)

$ which python
/c/Python314/python
```

After venv activation, the interpreter is `.venv/Scripts/python.exe`.

## Install transcript

Two `pip install` invocations were required. The project uses PEP 735
`[dependency-groups]` (not `[project.optional-dependencies]`) for dev tooling,
so the `tests` group was installed via pip's `--group` flag.

### 1. Editable install + tests dependency group

```
.venv/Scripts/python.exe -m pip install -e . --group tests
```

Last lines of output:

```
Building wheels for collected packages: fastapi
  Building editable for fastapi (pyproject.toml): started
  Building editable for fastapi (pyproject.toml): finished with status 'done'
  Created wheel for fastapi: filename=fastapi-0.136.1-py3-none-any.whl size=10920
Successfully built fastapi
Installing collected packages: sortedcontainers, typing-extensions, ty, termcolor, sniffio, six, ruff, pyyaml, pyjwt, pygments, pycparser, pwdlib, psutil, pluggy, pathspec, packaging, mypy_extensions, mdurl, markupsafe, librt, itsdangerous, iniconfig, idna, h11, greenlet, graphql-core, executing, execnet, dirty-equals, coverage, colorama, certifi, blinker, attrs, asttokens, ast-serialize, annotated-types, annotated-doc, a2wsgi, werkzeug, typing-inspection, SQLAlchemy, python-dateutil, pytest, pydantic-core, outcome, mypy, markdown-it-py, jinja2, httpcore, cross-web, click, cffi, anyio, trio, strawberry-graphql, starlette, rich, pytest-xdist, pytest-timeout, pytest-sugar, pytest-cov, pydantic, httpx, flask, argon2-cffi-bindings, sqlmodel, pytest-codspeed, inline-snapshot, fastapi, argon2-cffi

Successfully installed SQLAlchemy-2.0.49 a2wsgi-1.10.10 annotated-doc-0.0.4 annotated-types-0.7.0 anyio-4.13.0 argon2-cffi-25.1.0 argon2-cffi-bindings-25.1.0 ast-serialize-0.5.0 asttokens-3.0.1 attrs-26.1.0 blinker-1.9.0 certifi-2026.5.20 cffi-2.0.0 click-8.4.0 colorama-0.4.6 coverage-7.14.0 cross-web-0.7.0 dirty-equals-0.11 execnet-2.1.2 executing-2.2.1 fastapi-0.136.1 flask-3.1.3 graphql-core-3.2.8 greenlet-3.5.1 h11-0.16.0 httpcore-1.0.9 httpx-0.28.1 idna-3.15 iniconfig-2.3.0 inline-snapshot-0.33.0 itsdangerous-2.2.0 jinja2-3.1.6 librt-0.11.0 markdown-it-py-4.2.0 markupsafe-3.0.3 mdurl-0.1.2 mypy-2.1.0 mypy_extensions-1.1.0 outcome-1.3.0.post0 packaging-26.2 pathspec-1.1.1 pluggy-1.6.0 psutil-7.2.2 pwdlib-0.3.0 pycparser-3.0 pydantic-2.13.4 pydantic-core-2.46.4 pygments-2.20.0 pyjwt-2.12.1 pytest-9.0.3 pytest-codspeed-5.0.2 pytest-cov-7.1.0 pytest-sugar-1.1.1 pytest-timeout-2.4.0 pytest-xdist-3.8.0 python-dateutil-2.9.0.post0 pyyaml-6.0.3 rich-15.0.0 ruff-0.15.13 six-1.17.0 sniffio-1.3.1 sortedcontainers-2.4.0 sqlmodel-0.0.38 starlette-1.0.0 strawberry-graphql-0.316.0 termcolor-3.3.0 trio-0.33.0 ty-0.0.38 typing-extensions-4.15.0 typing-inspection-0.4.2 werkzeug-3.1.8
```

### 2. Missing runtime test dependencies

Test collection failed for 21 files with `RuntimeError: Form data requires
"python-multipart"` and similar messages for `email-validator`. These deps
are declared in `[project.optional-dependencies]` extras (`standard`, `all`)
but not in the `tests` dependency-group, so they had to be installed
separately. `itsdangerous` was already present transitively.

```
.venv/Scripts/python.exe -m pip install "python-multipart>=0.0.18" "email-validator>=2.0.0" "itsdangerous>=1.1.0"
```

Last lines:

```
Requirement already satisfied: itsdangerous>=1.1.0 in .\.venv\Lib\site-packages (2.2.0)
Collecting dnspython>=2.0.0 (from email-validator>=2.0.0)
Downloading python_multipart-0.0.29-py3-none-any.whl (29 kB)
Downloading email_validator-2.3.0-py3-none-any.whl (35 kB)
Downloading dnspython-2.8.0-py3-none-any.whl (331 kB)
Installing collected packages: python-multipart, dnspython, email-validator

Successfully installed dnspython-2.8.0 email-validator-2.3.0 python-multipart-0.0.29
```

## Tool versions

```
$ pytest --version
pytest 9.0.3

$ mypy --version
mypy 2.1.0 (compiled: yes)

$ ruff --version
ruff 0.15.13
```

## Sanity checks

### Import smoke

```
$ python -c "import fastapi; print(fastapi.__version__)"
0.136.1
```

### Test collection

```
$ pytest tests/ --collect-only -q | tail -5
tests/test_ws_router.py::test_depend_validation
tests/test_ws_router.py::test_depend_err_middleware
tests/test_ws_router.py::test_depend_err_handler

3130 tests collected in 2.89s
```

### Real test execution

Scoped to `tests/test_application.py` for a fast smoke run; `pytest-xdist`
and `pytest-sugar` were disabled to keep output deterministic.

```
$ pytest tests/test_application.py -x -q --maxfail=1 -p no:sugar -p no:xdist | tail -5
........                                                                 [100%]

8 passed in 0.61s
```

(An informational note from `inline-snapshot` about a missing formatter was
emitted but is not a failure — see Issues encountered.)

### Type check

mypy ran to completion (does not crash). The existing codebase has
pre-existing strict-mode complaints; these are not introduced by this task.

```
$ mypy fastapi/ 2>&1 | tail -5
fastapi\cli.py:2: note: See https://mypy.readthedocs.io/en/stable/running_mypy.html#missing-imports
fastapi\cli.py:5: error: Unused "type: ignore" comment  [unused-ignore]
fastapi\cli.py:9: error: Unused "type: ignore" comment  [unused-ignore]
fastapi\encoders.py:45: error: Cannot find implementation or library stub for module named "pydantic_extra_types.color"  [import-not-found]
Found 4 errors in 2 files (checked 48 source files)
```

### Lint

```
$ ruff check fastapi/ 2>&1 | tail -5
All checks passed!
```

## Final `pip freeze`

```
a2wsgi==1.10.10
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
Flask==3.1.3
graphql-core==3.2.8
greenlet==3.5.1
h11==0.16.0
httpcore==1.0.9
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
pydantic_core==2.46.4
Pygments==2.20.0
PyJWT==2.12.1
pytest==9.0.3
pytest-codspeed==5.0.2
pytest-cov==7.1.0
pytest-sugar==1.1.1
pytest-timeout==2.4.0
pytest-xdist==3.8.0
python-dateutil==2.9.0.post0
python-multipart==0.0.29
PyYAML==6.0.3
rich==15.0.0
ruff==0.15.13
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
typing-inspection==0.4.2
typing_extensions==4.15.0
Werkzeug==3.1.8
```

## Issues encountered

1. **`[project.optional-dependencies] test` does not exist.** The task prompt
   mentioned `test`, `dev`, `all` as possible extra names. The actual
   pyproject.toml puts dev tooling under PEP 735 `[dependency-groups]`
   (`tests`, `dev`, `docs`, `translations`, etc.), not under
   `[project.optional-dependencies]`. Resolved by using
   `pip install -e . --group tests` (requires pip ≥ 25.1; pip 26.1.1 was
   available).

2. **Test collection failed for 21 files** with
   `RuntimeError: Form data requires "python-multipart"` and matching errors
   for `email-validator`. These packages live in the `standard` / `all`
   *optional-dependencies* extras, not in the `tests` dependency-group, so
   they are not pulled in by `--group tests`. Resolved by installing
   `python-multipart`, `email-validator`, and `itsdangerous` explicitly
   (the prompt explicitly allows installing tools that the declared
   extras leave out).

3. **mypy strict-mode pre-existing errors.** `fastapi/cli.py` and
   `fastapi/encoders.py` report 4 errors against the `standard` extras
   (`fastapi_cli.cli`, `pydantic_extra_types.color`) which weren't installed
   in this minimal smoke environment. The acceptance criterion only requires
   mypy to *run to completion*, which it does.

4. **`inline-snapshot` formatter notice.** A non-fatal informational message
   asking to install `inline-snapshot[black]` or configure `format-command`.
   Does not affect test pass/fail and was not addressed.

5. **`pytest-sugar` ANSI output.** The default `pytest` output via
   `pytest-sugar` produces progress bars; disabled with `-p no:sugar` for the
   captured single-file run to keep logs readable. Did not affect outcome.

6. **`pytest-xdist` not used.** Disabled with `-p no:xdist` for the
   single-file smoke run so tests execute in-process (faster and clearer
   for a small subset).

## Time taken

Approximately 8–10 minutes wall-clock from branch creation to commit-ready.
