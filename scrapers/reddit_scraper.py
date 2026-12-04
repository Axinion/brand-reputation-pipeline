"""Legacy unauthenticated JSON access is disabled pending authorized Reddit API integration."""


def scrape_reddit(*args, **kwargs):
    raise RuntimeError("reddit_disabled: owner must establish approved API access and data rights")


def scrape_subreddit_search(*args, **kwargs):
    return scrape_reddit(*args, **kwargs)


def scrape_post_comments(*args, **kwargs):
    return scrape_reddit(*args, **kwargs)
