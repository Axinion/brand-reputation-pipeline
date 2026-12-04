"""Compatibility entry point; use the installed brand-pipeline CLI."""

from pipeline.cli import main

if __name__ == "__main__":
    import sys

    main(sys.argv[1:] or ["demo"])
