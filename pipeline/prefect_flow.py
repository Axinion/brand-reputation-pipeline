"""Optional Prefect wrapper around the single runner. No side-effect caching or validation retries."""

from prefect import flow, task
from prefect.cache_policies import NO_CACHE

from config import Settings
from pipeline.runner import run


@task(name="validated-pipeline", cache_policy=NO_CACHE, retries=0, timeout_seconds=3600)
def execute(settings: dict, as_of: str):
    return run(Settings(**settings), as_of).model_dump(mode="json")


@flow(name="brand-reputation-pipeline", retries=0)
def brand_reputation_pipeline(
    brand_name="Netflix", db_path=None, as_of="2026-12-03T00:00:00Z", mode="demo"
):
    values = {"brand": brand_name, "mode": mode}
    if db_path:
        values["db_path"] = db_path
    settings = Settings.from_env(**values)
    return execute(settings.model_dump(mode="json"), as_of)


if __name__ == "__main__":
    from pipeline.cli import main

    main()
