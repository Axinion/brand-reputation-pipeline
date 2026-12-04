import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from config import Settings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Brand reputation pipeline; safe offline demo by default"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("demo", "run"):
        p = sub.add_parser(command)
        p.add_argument("--db", type=Path)
        p.add_argument("--output", type=Path)
        p.add_argument(
            "--as-of",
            default="2026-12-03T00:00:00Z"
            if command == "demo"
            else datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z"),
        )
        p.add_argument("--input", type=Path)
        p.add_argument("--rebuild", action="store_true")
    p = sub.add_parser("evaluate")
    p.add_argument(
        "--dataset",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "evaluation/fixture.json",
    )
    p.add_argument("--output", type=Path, default=Path("runtime/evaluation"))
    p.add_argument("--transformers", action="store_true")
    p = sub.add_parser("migrate")
    p.add_argument("--db", type=Path, required=True)
    p = sub.add_parser("backup")
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--destination", type=Path, required=True)
    p = sub.add_parser("snapshot")
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--destination", type=Path, required=True)
    p.add_argument("--approved-live", action="store_true")
    p = sub.add_parser("prepare-release")
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--destination", type=Path, required=True)
    p.add_argument("--source-root", type=Path)
    p = sub.add_parser("verify-release")
    p.add_argument("--directory", type=Path, required=True)
    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)
    if args.command in {"demo", "run"}:
        overrides = {"mode": "demo" if args.command == "demo" else "live"}
        if args.db:
            overrides["db_path"] = args.db
        if args.output:
            overrides["output_dir"] = args.output
        settings = Settings.from_env(**overrides)
        logging.basicConfig(level=settings.log_level, format="%(message)s")
        from pipeline.runner import run

        print(run(settings, args.as_of, args.input, rebuild=args.rebuild).model_dump_json(indent=2))
    elif args.command == "evaluate":
        from nlp.evaluator import evaluate

        print(
            json.dumps(evaluate(args.dataset, args.output, args.transformers)["metrics"], indent=2)
        )
    elif args.command == "migrate":
        import database

        print(json.dumps(database.migrate(args.db), indent=2))
    elif args.command == "backup":
        import database

        database.backup(args.db, args.destination)
    elif args.command == "snapshot":
        from pipeline.publication import snapshot

        print(json.dumps(snapshot(args.summary, args.destination, args.approved_live), indent=2))
    elif args.command == "prepare-release":
        from pipeline.release import prepare

        print(json.dumps(prepare(args.summary, args.destination, args.source_root), indent=2))
    elif args.command == "verify-release":
        from pipeline.release import verify

        print(json.dumps(verify(args.directory), indent=2))
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("api.main:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
