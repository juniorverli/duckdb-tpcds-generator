"""Generate TPC-DS tables with DuckDB and export each table to a Parquet file."""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

import duckdb

DEFAULT_OUTPUT_DIR = "tpcds_data"
DEFAULT_SCALE_FACTOR = 1
COMPRESSION = "snappy"


def parse_scale_factor(value: str) -> float:
    """Parse a positive scale factor (e.g. 1, 10, 0.01)."""
    try:
        scale = float(value)
    except ValueError:
        raise ValueError(f"invalid scale factor: {value!r}") from None
    if not scale > 0 or scale == float("inf"):
        raise ValueError(f"scale factor must be a positive number: {value!r}")
    return int(scale) if scale == int(scale) else scale


def _scale_factor_arg(value: str) -> float:
    try:
        return parse_scale_factor(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate TPC-DS data with DuckDB and export it to Parquet."
    )
    parser.add_argument(
        "-s",
        "--scale-factor",
        type=_scale_factor_arg,
        default=None,
        help="TPC-DS scale factor, e.g. 1, 10, 0.01 "
        "(env: SCALE_FACTOR; prompts if unset and stdin is a TTY, "
        f"otherwise {DEFAULT_SCALE_FACTOR})",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default=None,
        help=f"Directory for the Parquet files (env: OUTPUT_DIR; default: {DEFAULT_OUTPUT_DIR})",
    )
    return parser.parse_args(argv)


def resolve_scale_factor(cli_value):
    """CLI argument, then SCALE_FACTOR env var, then prompt (TTY only), then default."""
    if cli_value is not None:
        return cli_value
    env_value = os.environ.get("SCALE_FACTOR", "").strip()
    if env_value:
        try:
            return parse_scale_factor(env_value)
        except ValueError as e:
            sys.exit(f"Error: SCALE_FACTOR: {e}")
    if sys.stdin.isatty():
        return get_scale_factor()
    log_progress(
        f"No scale factor given and stdin is not a TTY; using default {DEFAULT_SCALE_FACTOR}",
        "WARNING",
    )
    return DEFAULT_SCALE_FACTOR


def get_scale_factor() -> float:
    print("\n" + "=" * 70)
    print("TPC-DS DATA GENERATOR")
    print("=" * 70)
    print("\nScale Factor Reference:")
    print("  1    = ~1 GB    (Development/Testing)")
    print("  10   = ~10 GB   (Small benchmarks)")
    print("  100  = ~100 GB  (Medium benchmarks)")
    print("  1000 = ~1 TB    (Large benchmarks)")
    print("=" * 70)

    while True:
        try:
            sf = input("\nEnter TPC-DS Scale Factor (default: 1): ").strip()
            if sf == "":
                return 1
            scale = parse_scale_factor(sf)
            if scale <= 0:
                print("WARNING: Scale factor must be positive. Please try again.")
                continue
            if scale > 10000:
                confirm = input(
                    f"WARNING: Scale factor {scale} will generate ~{scale} GB. Continue? (y/n): "
                )
                if confirm.lower() != "y":
                    continue
            return scale
        except ValueError:
            print("WARNING: Invalid input. Please enter a number.")
        except KeyboardInterrupt:
            print("\n\nOperation cancelled by user.")
            sys.exit(0)


def create_directory(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)
    print(f"Directory '{path}' created/verified")


def log_progress(message: str, level: str = "INFO") -> None:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level}] {message}")


def install_tpcds_extension(conn: duckdb.DuckDBPyConnection) -> None:
    try:
        log_progress("Installing TPC-DS extension...")
        conn.execute("INSTALL tpcds;")
        conn.execute("LOAD tpcds;")
        log_progress("TPC-DS extension loaded successfully")
    except Exception as e:
        log_progress(f"Error loading TPC-DS extension: {e}", "ERROR")
        raise


def list_tpcds_tables(conn: duckdb.DuckDBPyConnection, scale_factor: float) -> list:
    try:
        log_progress(f"Generating TPC-DS schema with scale_factor={scale_factor}...")
        conn.execute(f"CALL dsdgen(sf={scale_factor});")

        result = conn.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'main'
            ORDER BY table_name;
        """).fetchall()

        tables = [row[0] for row in result]
        log_progress(f"Schema generated: {len(tables)} tables found")
        return tables

    except Exception as e:
        log_progress(f"Error listing TPC-DS tables: {e}", "ERROR")
        raise


def export_table(
    conn: duckdb.DuckDBPyConnection, table: str, output_dir: str, compression: str
) -> dict:
    try:
        file_path = os.path.join(output_dir, f"{table}.parquet")

        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

        log_progress(f"Exporting '{table}' ({count:,} records)...")

        start = datetime.now()
        conn.execute(f"""
            COPY {table}
            TO '{file_path}'
            (FORMAT PARQUET, COMPRESSION '{compression}');
        """)
        duration = (datetime.now() - start).total_seconds()

        size_mb = os.path.getsize(file_path) / (1024 * 1024)

        log_progress(
            f"'{table}' exported: {size_mb:.2f} MB "
            f"in {duration:.2f}s ({count:,} records)"
        )

        return {
            "table": table,
            "records": count,
            "size_mb": size_mb,
            "duration_s": duration,
        }

    except Exception as e:  # noqa: BLE001 - one failed table must not stop the others
        log_progress(f"Error exporting '{table}': {e}", "ERROR")
        return {"table": table, "error": str(e)}


def generate_report(statistics: list, scale_factor: float, output_dir: str) -> None:
    print("\n" + "=" * 70)
    print("FINAL REPORT - TPC-DS GENERATION")
    print("=" * 70)

    total_records = sum(s.get("records", 0) for s in statistics)
    total_size = sum(s.get("size_mb", 0) for s in statistics)
    total_duration = sum(s.get("duration_s", 0) for s in statistics)
    success_tables = len([s for s in statistics if "error" not in s])
    error_tables = len([s for s in statistics if "error" in s])

    print(f"Scale Factor: {scale_factor}")
    print(f"Tables processed: {len(statistics)}")
    print(f"  • Success: {success_tables}")
    print(f"  • Error: {error_tables}")
    print(f"Total records: {total_records:,}")
    print(f"Total size: {total_size:.2f} MB")
    print(f"Total time: {total_duration:.2f}s")
    print(f"Directory: {output_dir}/")

    if error_tables > 0:
        print("\nWARNING: Tables with errors:")
        for s in statistics:
            if "error" in s:
                print(f"  • {s['table']}: {s['error']}")

    print("=" * 70 + "\n")


def main(argv=None):
    args = parse_args(argv)
    scale_factor = resolve_scale_factor(args.scale_factor)
    output_dir = args.output_dir or os.environ.get("OUTPUT_DIR") or DEFAULT_OUTPUT_DIR

    log_progress("Starting TPC-DS data generation")
    log_progress(f"Settings: SF={scale_factor}, DIR={output_dir}, COMP={COMPRESSION}")

    create_directory(output_dir)

    conn = duckdb.connect(database=":memory:")

    try:
        install_tpcds_extension(conn)

        tables = list_tpcds_tables(conn, scale_factor)

        if not tables:
            log_progress("No tables found in TPC-DS schema", "WARNING")
            return

        log_progress(f"Starting export of {len(tables)} tables...")
        print("-" * 70)

        statistics = []
        for i, table in enumerate(tables, 1):
            log_progress(f"[{i}/{len(tables)}] Processing '{table}'...")
            result = export_table(conn, table, output_dir, COMPRESSION)
            statistics.append(result)
            print("-" * 70)

        generate_report(statistics, scale_factor, output_dir)

        log_progress("TPC-DS generation completed successfully!")

    except Exception as e:
        log_progress(f"Fatal error during execution: {e}", "ERROR")
        raise

    finally:
        conn.close()
        log_progress("DuckDB connection closed")


if __name__ == "__main__":
    main()
