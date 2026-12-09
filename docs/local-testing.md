# Local-only test and preview instructions

These commands require a local Python installation and no GitHub Actions account or credit card.

## Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
python scripts/build_portfolio_preview.py --verify
python -m compileall -q src tests scripts
```

## macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
python scripts/build_portfolio_preview.py --verify
python -m compileall -q src tests scripts
```

The demo and the preview generator **do not call TLC**. The preview script creates its own temporary directory, runs `run_demo(rows=500)`, reads the warehouse and SQL marts, and compares the four checked-in assets against the new output. Generate updated files intentionally with `python scripts/build_portfolio_preview.py --write` and review the diff before committing.

The fixtures must return 500 source, 497 accepted, 3 rejected, 497 loaded; all SQL marts must sum to 497. The regression tests also use mocked HTTP objects, not live downloads.

### Other checks and limitations

The original repository declares Python 3.11 or newer. Local tests run on the available Python version, not a version matrix. The `pyarrow` dependency is required for **real Parquet ingestion** but is not used by the CSV-based demo; production dataset memory limits remain untested. The demo uses artificial taxi-zone labels and fictional trip values, so it must not be presented as actual NYC ridership.

Do not add real TLC trips or credentials to Git. For live monthly loads, confirm data release dates, source terms, available disk/RAM and safety of the warehouse/manifest before enabling automation. No live TLC source, Google account or cloud deployment is exercised in this portfolio verification.
