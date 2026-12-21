"""Run the CCL seed/server with the sandbox app runner's $DB/$PORT.

The sandbox app runner substitutes $DB/$PORT into manifest commands.  This
helper sets CCL_DB/CCL_PORT so the setup seed and the server share the run
database and port, without shell wrappers (cross-platform).
"""
import os, runpy, sys
from pathlib import Path

IMPL = Path(__file__).resolve().parent


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: sandbox_run.py seed|serve $DB $PORT")
    mode, db, port = sys.argv[1], sys.argv[2], sys.argv[3]
    os.environ["CCL_DB"] = db
    os.environ["CCL_PORT"] = port
    if mode == "seed":
        runpy.run_path(str(IMPL / "seed.py"), run_name="__main__")
    elif mode == "serve":
        from server.main import main
        main()
    else:
        raise SystemExit("mode must be seed or serve")


if __name__ == "__main__":
    main()