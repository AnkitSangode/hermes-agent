"""Skills Hub index revalidation across independent searches."""

import time
from types import SimpleNamespace

import httpx
import pytest

from tools import skills_hub as hub
from tools import skills_hub_search as search


@pytest.fixture
def index(monkeypatch, public_dns):
    site = SimpleNamespace(name="first", etag='W/"1"', requests=[])

    def get(url, *, headers, **kwargs):
        if url == search.HERMES_INDEX_URL:
            return httpx.Response(301, headers={"Location": "https://pages.example/index.json"})
        sent = headers.get("If-None-Match")
        site.requests.append(sent)
        if sent == site.etag:
            return httpx.Response(304)
        body = {"skills": [{"name": site.name}]}
        return httpx.Response(200, json=body, headers={"ETag": site.etag})

    monkeypatch.setattr(hub, "_ssrf_safe_http_get", get)
    return site


def _browse():
    return [skill.name for skill in search.HermesIndexSource(auth=search.GitHubAuth()).search("")]


def _advance(monkeypatch, seconds=search.HERMES_INDEX_TTL + 1):
    now = time.time() + seconds
    monkeypatch.setattr(time, "time", lambda: now)


def test_304_keeps_the_index_fresh_for_another_ttl(index, monkeypatch):
    assert _browse() == ["first"]
    _advance(monkeypatch)
    assert _browse() == ["first"]
    _advance(monkeypatch, search.HERMES_INDEX_TTL - 1)
    assert _browse() == ["first"]
    assert index.requests == [None, 'W/"1"']


def test_new_etag_only_validates_the_matching_body(index, monkeypatch):
    assert _browse() == ["first"]
    index.name, index.etag = "second", '"2"'
    _advance(monkeypatch)
    assert _browse() == ["second"]
    _advance(monkeypatch)
    assert _browse() == ["second"]
    search._hermes_index_cache_file().write_bytes(b'{"skills":[{"name":"other!"}]}')
    _advance(monkeypatch)
    assert _browse() == ["second"]
    assert index.requests == [None, 'W/"1"', '"2"', None]
