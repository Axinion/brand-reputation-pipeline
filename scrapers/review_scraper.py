"""Review scraping disabled pending provider authorization; approved exports can be imported."""


def scrape_app_reviews(*args, **kwargs):
    raise RuntimeError(
        "review_sources_disabled: establish provider access and redistribution policy"
    )


def scrape_google_play(*args, **kwargs):
    return scrape_app_reviews(*args, **kwargs)


def scrape_app_store(*args, **kwargs):
    return scrape_app_reviews(*args, **kwargs)
