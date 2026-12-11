"""End-to-end run at a tiny scale factor, checked by reading the Parquet output back with DuckDB.

The DuckDB ``tpcds`` extension is loaded by the generator. It is downloaded on first use and cached
afterwards; no credentials are needed.
"""

import duckdb
import pytest

import duckdb_tpcds_generator

SCALE_FACTOR = "0.01"

EXPECTED_TABLES = {
    "call_center",
    "catalog_page",
    "catalog_returns",
    "catalog_sales",
    "customer",
    "customer_address",
    "customer_demographics",
    "date_dim",
    "household_demographics",
    "income_band",
    "inventory",
    "item",
    "promotion",
    "reason",
    "ship_mode",
    "store",
    "store_returns",
    "store_sales",
    "time_dim",
    "warehouse",
    "web_page",
    "web_returns",
    "web_sales",
    "web_site",
}

# Row counts that the TPC-DS specification fixes regardless of scale factor.
FIXED_ROW_COUNTS = {
    "date_dim": 73049,
    "income_band": 20,
    "time_dim": 86400,
}


@pytest.fixture(scope="module")
def output_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("tpcds") / "data"
    with pytest.MonkeyPatch.context() as mp:
        mp.delenv("SCALE_FACTOR", raising=False)
        mp.delenv("OUTPUT_DIR", raising=False)
        duckdb_tpcds_generator.main(
            ["--scale-factor", SCALE_FACTOR, "--output-dir", str(out)]
        )
    return out


def row_count(path) -> int:
    return duckdb.execute(
        "SELECT COUNT(*) FROM read_parquet(?)", [str(path)]
    ).fetchone()[0]


def test_writes_one_parquet_file_per_tpcds_table(output_dir):
    written = {p.stem for p in output_dir.glob("*.parquet")}
    assert written == EXPECTED_TABLES


@pytest.mark.parametrize("table", sorted(EXPECTED_TABLES))
def test_parquet_file_is_non_empty_and_readable(output_dir, table):
    path = output_dir / f"{table}.parquet"
    assert path.stat().st_size > 0
    assert row_count(path) > 0


@pytest.mark.parametrize(("table", "expected"), sorted(FIXED_ROW_COUNTS.items()))
def test_scale_independent_tables_have_spec_row_counts(output_dir, table, expected):
    assert row_count(output_dir / f"{table}.parquet") == expected
