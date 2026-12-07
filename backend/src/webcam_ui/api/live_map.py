"""Bounded, shared snapshots for the configured live map."""

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Condition, Thread

from webcam_ui.api.geography import deployment_bounds
from webcam_ui.api.map_response import MapRepresentation, encode_map, gzip_map
from webcam_ui.api.presentation import build_map, compact_without_white
from webcam_ui.settings import BackendSettings
from webcam_ui.storage.queries import Queries

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MapSnapshot:
    checked_at: datetime
    # Keys are (qualified only, omit white). Each representation is a complete view.
    variants: dict[tuple[bool, bool], MapRepresentation]

    def age(self) -> int:
        return max(0, int((datetime.now(UTC) - self.checked_at).total_seconds()))


class LiveMapCache:
    def __init__(self, settings: BackendSettings, queries: Queries, interval: float = 30):
        self.settings = settings
        self.queries = queries
        self.interval = interval
        self.condition = Condition()
        self.snapshots: dict[str, MapSnapshot] = {}
        self.attempted: set[str] = set()
        self.generation = 0
        self.stopping = False
        self.worker = Thread(target=self._run, name="live-map-cache", daemon=True)

    def start(self) -> None:
        self.worker.start()

    def close(self) -> None:
        with self.condition:
            self.stopping = True
            self.condition.notify_all()
        self.worker.join()

    def invalidate(self) -> None:
        # A blacklist write must not leave a hidden camera in a cached response.
        with self.condition:
            self.generation += 1
            self.snapshots.clear()
            self.attempted.clear()
            self.condition.notify_all()

    def get(self, parameter: str) -> MapSnapshot | None:
        with self.condition:
            self.condition.wait_for(lambda: parameter in self.attempted or self.stopping, timeout=25)
            return self.snapshots.get(parameter)

    def _run(self) -> None:
        while True:
            with self.condition:
                if self.stopping:
                    return
                generation = self.generation
            for parameter in ("snow", "visibility"):
                with self.condition:
                    if self.stopping:
                        return
                    if generation != self.generation:
                        break
                    previous = self.snapshots.get(parameter)
                snapshot = None
                try:
                    snapshot = self._build(parameter, previous)
                except Exception:
                    logger.exception("Could not refresh the %s live map snapshot", parameter)
                with self.condition:
                    if generation != self.generation:
                        break
                    if snapshot is not None:
                        self.snapshots[parameter] = snapshot
                    self.attempted.add(parameter)
                    self.condition.notify_all()
            with self.condition:
                self.condition.wait_for(
                    lambda generation=generation: self.stopping or generation != self.generation,
                    timeout=self.interval)

    def _build(self, parameter: str, previous: MapSnapshot | None) -> MapSnapshot:
        at = datetime.now(UTC)
        settings = self.settings
        limit = settings.api.maximum_map_cameras
        bounds = deployment_bounds(None, settings.filters.bounding_box)
        rows = self.queries.map_rows(parameter, at, limit, bounds,
                                    allowed_countries=settings.roi.countries,
                                    include_unknown_country=False, qualified_only=False)
        if len(rows) > limit:
            raise ValueError("live map exceeds the configured camera limit")
        variants = {}
        for qualified_only in (True, False) if parameter == "snow" else (True,):
            full = build_map(rows, parameter, at, settings.api.freshness_for(parameter),
                             qualified_only, compact=True)
            for omit_white, payload in ((True, compact_without_white(full)), (False, full)):
                variant = qualified_only, omit_white
                # Marker content determines the version, including age-driven changes.
                # Keep the old representation and its map time when the content is unchanged.
                stamp = payload.pop("at")
                content = encode_map(payload)
                version = hashlib.sha256(content).hexdigest()
                old = previous.variants.get(variant) if previous else None
                if old is not None and old.version == version:
                    variants[variant] = old
                else:
                    plain = content[:-1] + b',"at":' + encode_map(stamp) + b"}"
                    variants[variant] = MapRepresentation(plain, gzip_map(plain), version)
        return MapSnapshot(at, variants)
