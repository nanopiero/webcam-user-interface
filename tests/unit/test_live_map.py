import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from unittest.mock import Mock

from webcam_ui.api import live_map
from webcam_ui.api.live_map import LiveMapCache
from webcam_ui.settings import BackendSettings


def test_live_variants_share_query_and_versions_track_freshness(monkeypatch):
    at = datetime(2026, 12, 2, 14, tzinfo=UTC)
    clock = Mock(wraps=datetime)
    clock.now.return_value = at
    monkeypatch.setattr(live_map, "datetime", clock)
    row = {"processing_stream_id": "cam", "name": "Camera", "naming_authority": "authority",
           "platform": "platform", "longitude": 2, "latitude": 47, "country": "FR",
           "download_timestamp": at, "snow_qualification": 1, "snow_class": 10}
    queries = Mock()
    queries.map_rows.return_value = [row]
    cache = LiveMapCache(BackendSettings(), queries)

    first = cache._build("snow", None)
    assert queries.map_rows.call_count == 1
    assert queries.map_rows.call_args.kwargs["qualified_only"] is False
    qualified_hidden = json.loads(first.variants[True, True].plain)
    qualified_all = json.loads(first.variants[True, False].plain)
    relaxed_hidden = json.loads(first.variants[False, True].plain)
    assert not qualified_hidden["features"]
    assert qualified_all["features"][0][5] == "white"
    assert relaxed_hidden["features"][0][5] == "snow.intermediate"
    assert gzip.decompress(first.variants[False, False].compressed) == first.variants[False, False].plain

    clock.now.return_value = at + timedelta(minutes=1)
    unchanged = cache._build("snow", first)
    assert unchanged.variants[False, True] is first.variants[False, True]
    assert unchanged.checked_at > first.checked_at
    clock.now.return_value = at + timedelta(minutes=40)
    ageing = cache._build("snow", unchanged)
    assert ageing.variants[False, True].version != unchanged.variants[False, True].version
    clock.now.return_value = at + timedelta(hours=4)
    expired = cache._build("snow", ageing)
    assert not json.loads(expired.variants[False, True].plain)["features"]
    assert len(cache._build("visibility", None).variants) == 2


def test_concurrent_viewers_share_refresh_and_failure_keeps_last_good_snapshot():
    release_first_query = Event()
    failed_refresh = Event()
    queries = Mock()

    def rows(parameter, *_args, **_kwargs):
        if parameter == "snow" and queries.map_rows.call_count == 1:
            assert release_first_query.wait(5)
        if queries.map_rows.call_count > 2:
            failed_refresh.set()
            raise RuntimeError("temporary query failure")
        return []

    queries.map_rows.side_effect = rows
    cache = LiveMapCache(BackendSettings(), queries, interval=0.1)
    cache.start()
    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            viewers = [pool.submit(cache.get, "snow") for _ in range(10)]
            release_first_query.set()
            first, *others = [viewer.result(timeout=5) for viewer in viewers]
        assert first is not None
        assert all(snapshot is first for snapshot in others)
        assert failed_refresh.wait(5)
        assert cache.get("snow") is first
    finally:
        release_first_query.set()
        cache.close()
