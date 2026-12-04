"""Compatibility helper: all synthetic writes use the isolated demo runner."""

if __name__ == "__main__":
    from pipeline.cli import main

    main(["demo"])
