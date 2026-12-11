# duckdb-tpcds-generator

Generates the 24 TPC-DS benchmark tables with DuckDB and writes each table to its own Parquet file.

## Why

TPC-DS is a widely used decision-support benchmark schema. DuckDB ships a `tpcds` extension that generates the data at the scale factor you choose. This tool runs that generator in one command and exports the result as Parquet, so you can produce realistic test data without installing other tools.

## What it does

1. Reads the scale factor from `--scale-factor`, then from the `SCALE_FACTOR` environment variable, then from an interactive prompt (terminal only), and otherwise uses `1`.
2. Opens an in-memory DuckDB connection and installs and loads the `tpcds` extension.
3. Runs the extension's generator (`dsdgen`) at that scale factor, which creates the 24 tables in DuckDB.
4. Exports each table in turn with `COPY ... TO ... (FORMAT PARQUET)` to `<output-dir>/<table>.parquet`, compressed with snappy by default.
5. Logs progress for each table and a final report with the record count, total size and export time.

The entry point is the script `duckdb_tpcds_generator.py`. The project has no build backend and is not installed as a Python package, so there is no separate command.

## Requirements

- Python 3.12 or newer. Tested on 3.12 and 3.14; see [Design decisions and limits](#design-decisions-and-limits).
- [uv](https://docs.astral.sh/uv/) for dependency management
- Network access on the first run, so DuckDB can download the `tpcds` extension
- Docker (optional)

## Quickstart

```bash
uv sync --locked
uv run python duckdb_tpcds_generator.py --scale-factor 0.01 --output-dir out
```

Measured run at scale factor 0.01 on Linux (aarch64) with DuckDB 1.5.6 and Python 3.14.8. Your times and sizes will differ:

- 24 Parquet files in `out/`
- 277,976 records in total
- 6.94 MB of Parquet in total
- About one second end to end, with the extension already cached

The final report from that run:

```
======================================================================
FINAL REPORT - TPC-DS GENERATION
======================================================================
Scale Factor: 0.01
Tables processed: 24
  • Success: 24
  • Error: 0
Total records: 277,976
Total size: 6.94 MB
Total time: 0.23s
Directory: out/
======================================================================
```

`Total time` is the sum of the per-table export times.

## Usage

```bash
uv run python duckdb_tpcds_generator.py --scale-factor 1
```

| Argument | Environment variable | Default | Description |
|----------|----------------------|---------|-------------|
| `-s`, `--scale-factor` | `SCALE_FACTOR` | prompt, or `1` | TPC-DS scale factor. Fractional values such as `0.01` are accepted. |
| `-o`, `--output-dir` | `OUTPUT_DIR` | `tpcds_data` | Directory where the Parquet files are written. |

The command-line argument takes precedence over the environment variable. If no scale factor is given and stdin is a terminal, the script prompts for one:

```
Enter TPC-DS Scale Factor (default: 1):
```

If no scale factor is given and stdin is not a terminal (Docker, CI), the script uses `1` and logs a warning.

Examples:

```bash
uv run python duckdb_tpcds_generator.py -s 0.01 -o out
SCALE_FACTOR=10 OUTPUT_DIR=/mnt/data uv run python duckdb_tpcds_generator.py
```

### Scale factor

The scale factor is the approximate size of the raw data in GB, as the TPC-DS specification defines it:

| Scale factor | Approximate raw data size |
|--------------|---------------------------|
| 1 | ~1 GB |
| 10 | ~10 GB |
| 100 | ~100 GB |
| 1000 | ~1 TB |

The Parquet output is compressed. At scale factor 0.01 it was 6.94 MB, against 25.36 MB for the same data written as pipe-delimited CSV. The tests and the example above use scale factor 0.01; larger scale factors have not been measured here. See [Design decisions and limits](#design-decisions-and-limits).

## Docker

Build the image:

```bash
docker build -t duckdb-tpcds-generator .
```

The image writes to `/data` by default and runs the script as its entrypoint, so arguments go directly after the image name:

```bash
mkdir -p data
docker run --rm -v "$PWD/data:/data" duckdb-tpcds-generator --scale-factor 0.01
```

The scale factor can also be passed as an environment variable:

```bash
docker run --rm -e SCALE_FACTOR=10 -v "$PWD/data:/data" duckdb-tpcds-generator
```

Files written by the container are owned by root unless you pass `--user "$(id -u):$(id -g)"`. In that case the mounted directory must be writable by that user.

## Output

- One Parquet file per table, named `<table>.parquet`, in `tpcds_data/` by default (`/data` in the Docker image).
- Running again into the same directory overwrites files with the same names. This was checked by running the same command twice.
- Use `--output-dir` or `OUTPUT_DIR` to change the directory.

## Configuration

The compression codec is a constant in `duckdb_tpcds_generator.py`:

```python
COMPRESSION = "snappy"  # Compression: snappy, gzip, zstd
```

## Tests

The test suite uses [pytest](https://docs.pytest.org/), which is a dev dependency managed by uv:

```bash
uv sync --locked
uv run pytest
```

- `tests/test_scale_factor.py` covers scale-factor parsing and the resolution order: command-line argument, then `SCALE_FACTOR`, then the default when stdin is not a terminal. These tests are pure Python.
- `tests/test_end_to_end.py` generates a small data set (scale factor `0.01`) in a temporary directory, then reads every Parquet file back with DuckDB and checks that it is non-empty and has the expected row counts for the tables whose size does not depend on the scale factor.

The tests need no credentials. The end-to-end test downloads the DuckDB `tpcds` extension the first time it runs, so that run needs network access. DuckDB caches the extension afterwards.

Lint and format checks use ruff:

```bash
uv run ruff format --check .
uv run ruff check .
```

GitHub Actions (`.github/workflows/ci.yml`) runs both checks and the tests on every push and pull request. The tests run on Python 3.12 and 3.14.

## Design decisions and limits

- **Python range.** The code uses no Python 3.14-only features, so `requires-python` is `>=3.12`. CI tests the lowest and highest versions that the locked DuckDB release supports. No DuckDB 1.x release publishes a Python 3.15 wheel yet, so 3.15 is not supported by the locked dependencies. Python 3.13 is not in CI.
- **Generation runs inside DuckDB.** All data is produced by the `tpcds` extension in one in-memory connection. Tables are exported one at a time, with no parallel export.
- **The extension is downloaded at runtime.** DuckDB stores it under `~/.duckdb/extensions`. The Docker image sets `HOME=/tmp`, so when you run with `--rm` the cache is discarded and the extension is downloaded again on every run.
- **Local output only.** Files are written to a local directory. Nothing is uploaded to object storage.
- **No credentials.** The tool uses no secrets and no cloud services.
- **Scale limits.** The tests and examples use scale factor 0.01. Larger scale factors have not been measured here. Before a large run, check free disk space: the raw size in the table above is a guide, and the Parquet output is smaller. Memory use has not been measured.
- **Not an official benchmark.** This tool generates the data only. It does not run queries and does not produce TPC-DS results. It is not an official TPC benchmark implementation. TPC-DS is a trademark of the Transaction Processing Performance Council (TPC).

## Author

**Dionei Junior (juniorverli)**

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-blue)](https://linkedin.com/in/juniorverli)

## License

MIT. See [LICENSE](LICENSE).

## Resources

- [DuckDB Documentation](https://duckdb.org/)
- [TPC-DS Extension](https://duckdb.org/docs/extensions/tpcds.html)
- [Parquet Format](https://parquet.apache.org/)
