"""Start the loopback Ollama server used by Bruno's local chat."""

import argparse
import os
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parallel", type=int, default=2, help="simultaneous replies per model (default: 2)")
    args = parser.parse_args()
    if args.parallel < 1:
        parser.error("--parallel must be at least 1")
    binary = shutil.which("ollama")
    if binary is None:
        parser.exit(1, "Ollama not found. Install it and add the ollama command to PATH.\n")
    env = {
        **os.environ,
        "OLLAMA_HOST": "127.0.0.1:11434",
        "OLLAMA_NUM_PARALLEL": str(args.parallel),
    }
    try:
        return subprocess.call([binary, "serve"], env=env)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
