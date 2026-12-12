"""Lets `python -m theguardian` work the same as the `guardian` command."""

from theguardian.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
