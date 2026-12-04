import sqlite3

import pytest
from pydantic import ValidationError

import database
from config import Settings
from pipeline.contracts import Mention, Prediction
from scrapers.normalizer import clean_text


def test_unicode():
    assert clean_text("<p>Café 很好 😊! Don't stop!</p>") == "Café 很好 😊! Don't stop!"
    assert clean_text("<script>alert(1)</script><b>okay</b>") == "okay"
    assert clean_text(None) == ""


@pytest.mark.parametrize(
    "change",
    [
        {"timestamp": ""},
        {"timestamp": "2026-12-01"},
        {"timestamp": "invalid"},
        {"text": "[deleted]"},
        {"rating": 5},
        {"language": "fr"},
        {"url": "javascript:alert(1)"},
    ],
)
def test_invalid(mention, change):
    with pytest.raises(ValidationError):
        Mention(**(mention.model_dump() | change))


def test_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("BRAND_NAME", "Example")
    monkeypatch.setenv("BATCH_SIZE", "8")
    assert Settings.from_env().brand == "Example"
    assert Settings.from_env().batch_size == 8
    assert Settings.from_env().keywords == ("Example",)
    for values in [
        {"batch_size": 0},
        {"brand": "../bad"},
        {"enabled_sources": ("reddit",)},
        {"mode": "live"},
        {"language": "fr"},
    ]:
        with pytest.raises(ValidationError):
            Settings(**values)


def test_storage(mention, tmp_path):
    path = tmp_path / "x.db"
    database.init_db(path)
    with database.transaction(path) as db:
        assert database.store_mention(db, mention) == "accepted"
        assert database.store_mention(db, mention) == "duplicate"
        assert (
            database.store_mention(db, Mention(**(mention.model_dump() | {"brand": "Other"})))
            == "accepted"
        )
    with database.connect(path, readonly=True) as db:
        assert db.execute("select count(*) from mentions_v2").fetchone()[0] == 2
        with pytest.raises(sqlite3.OperationalError):
            db.execute("delete from mentions_v2")
    with pytest.raises(RuntimeError):
        with database.transaction(path) as db:
            db.execute("delete from mentions_v2")
            raise RuntimeError()
    with database.connect(path, readonly=True) as db:
        assert db.execute("select count(*) from mentions_v2").fetchone()[0] == 2
    with pytest.raises(sqlite3.OperationalError):
        database.connect(tmp_path / "absent", readonly=True)
    assert not (tmp_path / "absent").exists()


def test_prediction_validation():
    with pytest.raises(ValidationError):
        Prediction(
            mention_id="a",
            model_version="x",
            label="NEUTRAL",
            probabilities={"NEGATIVE": 0.2, "NEUTRAL": 0.3, "POSITIVE": 0.5},
        )
    with pytest.raises(ValidationError):
        Prediction(mention_id="a", model_version="x", label="ERROR")
