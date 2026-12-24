from pathlib import Path

from tidakeep.core.clients.cache import HttpCache


def test_no_file_until_first_use(tmp_path: Path):
    cache = HttpCache(tmp_path / "api_cache")
    assert not (tmp_path / "api_cache.sqlite").exists()
    assert cache.load("missing") is None
    assert (tmp_path / "api_cache.sqlite").exists()


def test_save_and_load(tmp_path: Path):
    cache = HttpCache(tmp_path / "api_cache")
    key = HttpCache.make_key("https://api.test/albums/1", {"countryCode": "US"})
    cache.save(key, '{"foo": "bar"}', 60)
    assert cache.load(key) == '{"foo": "bar"}'
    cache.close()


def test_key_is_param_order_insensitive():
    assert HttpCache.make_key("u", {"a": 1, "b": 2}) == HttpCache.make_key(
        "u", {"b": 2, "a": 1}
    )
    assert HttpCache.make_key("u", {"a": 1}) != HttpCache.make_key("u", {"a": 2})
    assert HttpCache.make_key("u", None) != HttpCache.make_key("u2", None)


def test_expired_entry_is_not_returned(tmp_path: Path):
    cache = HttpCache(tmp_path / "api_cache")
    cache.save("k", "body", -1)
    assert cache.load("k") is None


def test_persistence_across_instances(tmp_path: Path):
    cache = HttpCache(tmp_path / "api_cache")
    cache.save("k", "body", 60)
    cache.close()
    assert HttpCache(tmp_path / "api_cache").load("k") == "body"


def test_omit_skips_reads_but_still_writes(tmp_path: Path):
    cache = HttpCache(tmp_path / "api_cache", omit=True)
    cache.save("k", "body", 60)
    assert cache.load("k") is None
    cache.close()
    assert HttpCache(tmp_path / "api_cache").load("k") == "body"
