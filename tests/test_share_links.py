import pytest

from app.admin.links import ShareLinkManager
from app.config import Settings
from app.models.cache import WrappedCache


@pytest.fixture
def manager(tmp_path):
    settings = Settings(
        secret_key="test-secret",
        share_link_secret="share-secret",
        public_url="https://wrapped.example.com/",
        wrapped_year=2026,
        share_link_expiry_days=30,
        use_test_database=False,
        database_path=str(tmp_path / "wrapped.db"),
    )
    cache = WrappedCache(settings)
    cache.set(2, 2026, {"username": "bob", "display_name": "Bob"})
    cache.set(1, 2026, {"username": "alice", "display_name": "Alice"})
    cache.set(3, 2025, {"username": "carol", "display_name": "Carol"})
    return ShareLinkManager(settings, cache)


def test_create_links_for_year_covers_every_cached_user(manager):
    links = manager.create_links_for_year(2026)

    assert [link.user_id for link in links] == [1, 2]
    assert [link.display_name for link in links] == ["Alice", "Bob"]
    for link in links:
        assert link.url.startswith("https://wrapped.example.com/w/")
        token = link.url.rsplit("/w/", 1)[1]
        assert manager.validate_token(token) == (link.user_id, 2026)


def test_create_links_for_year_defaults_to_wrapped_year(manager):
    assert [link.user_id for link in manager.create_links_for_year()] == [1, 2]


def test_create_links_for_year_filters_user_ids(manager):
    links = manager.create_links_for_year(2026, user_ids={2})

    assert [link.username for link in links] == ["bob"]


def test_create_links_for_year_respects_max_views(manager):
    (link,) = manager.create_links_for_year(2026, user_ids={1}, max_views=1)
    token = link.url.rsplit("/w/", 1)[1]

    assert manager.validate_token(token) == (1, 2026)
    assert manager.validate_token(token) is None
