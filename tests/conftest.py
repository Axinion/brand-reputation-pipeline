import socket

import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("ordinary tests must not use network")

    monkeypatch.setattr(socket.socket, "connect", blocked)


@pytest.fixture
def mention():
    from pipeline.contracts import Mention

    return Mention(
        brand="Netflix",
        source="fixture",
        source_detail="authored-v1",
        native_id="1",
        text="The service is good!",
        timestamp="2026-12-01T12:00:00Z",
        provenance="synthetic-authored",
        synthetic=True,
    )
