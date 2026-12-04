import requests
from scrapers.news_scraper import fetch_news
from scrapers.reddit_scraper import scrape_reddit
import pytest

class Response:
    def __init__(self,status,payload):self.status_code=status;self.payload=payload
    def json(self):return self.payload
class Session:
    def __init__(self,items):self.items=iter(items);self.calls=0
    def get(self,*a,**kw):
        self.calls+=1
        item=next(self.items)
        if isinstance(item,Exception):raise item
        assert kw['timeout']==(5,20)
        assert 'apiKey' not in kw['params']
        return item


def test_sources(monkeypatch):
    monkeypatch.delenv('NEWS_API_KEY',raising=False)
    assert fetch_news('x','2026-12-03T00:00:00Z').status=='disabled'
    session=Session([Response(429,{}),Response(200,{'status':'ok','totalResults':101,'articles':[{'url':'https://a','title':'good story','publishedAt':None}]}),requests.Timeout(),requests.Timeout(),requests.Timeout()])
    r=fetch_news('x','2026-12-03T00:00:00Z',api_key='test',session=session,sleep=lambda _:None)
    assert r.status=='failed' and len(r.records)==1 and r.records[0]['timestamp'] is None
    assert fetch_news('x','2026-12-03T00:00:00Z',api_key='test',session=Session([Response(200,{'articles':'wrong'})])).error_code=='invalid_payload'
    with pytest.raises(RuntimeError):scrape_reddit()
