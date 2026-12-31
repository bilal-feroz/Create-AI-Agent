"""Run a private PostgreSQL 16 for development on a machine without Docker.

    uv run --no-project --python 3.12 --with pgserver==0.1.4 python scripts/local_db.py start
    ... local_db.py stop | status

Data lives in .localdb/ in this repo and listens on 127.0.0.1:5433 only.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import pgserver

BIN = Path(pgserver.__file__).parent / "pginstall" / "bin"
DATA = Path(__file__).resolve().parent.parent / ".localdb"
PORT = "5433"
USER = PASSWORD = "aftershow"  # local development only, matches .env.example
DATABASES = ("aftershow", "aftershow_test")


def run(tool: str, *args: str, check: bool = True, **kwargs) -> subprocess.CompletedProcess:
    exe = BIN / (tool + (".exe" if sys.platform == "win32" else ""))
    return subprocess.run([str(exe), *args], check=check, **kwargs)


def init() -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".pw", delete=False) as f:
        f.write(PASSWORD)
    try:
        run(
            "initdb", "-D", str(DATA), "-U", USER, "-E", "UTF8", "--locale=C",
            "--auth=scram-sha-256", f"--pwfile={f.name}", stdout=subprocess.DEVNULL,
        )  # fmt: skip
    finally:
        Path(f.name).unlink()


def running() -> bool:
    return run("pg_ctl", "-D", str(DATA), "status", check=False, capture_output=True).returncode == 0


def start() -> None:
    if not (DATA / "PG_VERSION").exists():
        init()
    if not running():
        # Development data can be rebuilt from the seed, so skip waiting for disk flushes.
        options = f"-p {PORT} -c listen_addresses=127.0.0.1 -c fsync=off -c full_page_writes=off"
        run(
            "pg_ctl", "-D", str(DATA), "-l", str(DATA / "server.log"), "-o", options, "-w", "start",
            stdout=subprocess.DEVNULL,
        )  # fmt: skip
    url = f"postgresql://{USER}:{PASSWORD}@127.0.0.1:{PORT}/postgres"
    for name in DATABASES:
        found = run(
            "psql", "-d", url, "-tAc", f"select 1 from pg_database where datname='{name}'",
            capture_output=True, text=True,
        )  # fmt: skip
        if found.stdout.strip() != "1":
            run("psql", "-d", url, "-qc", f"create database {name}")
    print(f"PostgreSQL ready on 127.0.0.1:{PORT} ({', '.join(DATABASES)})")


def main() -> None:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    if action == "start":
        start()
    elif action == "stop":
        run("pg_ctl", "-D", str(DATA), "-m", "fast", "stop")
    elif action == "status":
        print("running" if running() else "stopped")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
