# duckdb-tpcds-to-parquet

Generate TPC-DS benchmark data using DuckDB and export to Parquet format. A simple way to generate big data for testing and development.

## Requirements

- Python >= 3.14
- [uv](https://docs.astral.sh/uv/) for dependency management
- Docker (optional)

## Installation

```bash
uv sync --locked
```

## Usage

```bash
uv run python tpcds_generator.py --scale-factor 1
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
uv run python tpcds_generator.py -s 0.01 -o out
SCALE_FACTOR=10 OUTPUT_DIR=/mnt/data uv run python tpcds_generator.py
```

### Scale Factor Reference

| Scale Factor | Size | Description |
|--------------|------|-------------|
| 1 | ~1 GB | Development/Testing |
| 10 | ~10 GB | Small benchmarks |
| 100 | ~100 GB | Medium benchmarks |
| 1000 | ~1 TB | Large benchmarks |

## Docker

Build the image:

```bash
docker build -t tpcds-to-parquet .
```

Run it with a mounted volume. The image writes to `/data` by default and uses the script as its entrypoint, so arguments go directly after the image name:

```bash
mkdir -p data
docker run --rm -v "$PWD/data:/data" tpcds-to-parquet --scale-factor 0.01
```

The scale factor can also be passed as an environment variable:

```bash
docker run --rm -e SCALE_FACTOR=10 -v "$PWD/data:/data" tpcds-to-parquet
```

Files written by the container are owned by root unless you pass `--user "$(id -u):$(id -g)"` (the mounted directory must be writable by that user). The container needs network access on first run because DuckDB downloads the `tpcds` extension.

## Output

Generated Parquet files, one per table, are saved in `tpcds_data/` by default (`/data` in the Docker image). Use `--output-dir` or `OUTPUT_DIR` to change it.

## Configuration

Edit this constant in `tpcds_generator.py`:

```python
COMPRESSION = "snappy"    # Compression: snappy, gzip, zstd
```

## Tests

The test suite uses [pytest](https://docs.pytest.org/), which is a dev dependency managed by uv:

```bash
uv sync --locked
uv run pytest
```

- `tests/test_scale_factor.py` covers scale-factor parsing and the resolution order: command-line argument, then `SCALE_FACTOR`, then the default when stdin is not a terminal.
- `tests/test_end_to_end.py` generates a small data set (scale factor `0.01`) in a temporary directory, then reads every Parquet file back with DuckDB and checks that it is non-empty.

The tests need no cloud credentials. The end-to-end test downloads the DuckDB `tpcds` extension the first time it runs, so that run needs network access; the extension is cached afterwards. GitHub Actions runs the suite on every push and pull request (see `.github/workflows/tests.yml`).

## Author

**Dionei Junior (juniorverli)**

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-blue)](https://linkedin.com/in/juniorverli)

## License

This script is provided as-is for benchmark and testing purposes.

## Resources

- [DuckDB Documentation](https://duckdb.org/)
- [TPC-DS Extension](https://duckdb.org/docs/extensions/tpcds.html)
- [Parquet Format](https://parquet.apache.org/)

---

**Note**: TPC-DS is a trademark of the Transaction Processing Performance Council (TPC). This tool is for generating test data and is not an official TPC benchmark implementation.
