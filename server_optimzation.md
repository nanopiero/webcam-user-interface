# European map performance

Reduce the time to first useful markers and the work shared by 10–100 simultaneous viewers. Keep the initial Europe-wide view and national borders.

## Baseline

On the VM, the full Europe map took 2.87–3.07 seconds to first byte and returned 16.8–17.1 MB for roughly 22,000 sites and 27,000 camera rows. PostgreSQL execution took 0.60–0.92 seconds and used the existing observation-stream and latest-output indexes. Map assembly and JSON encoding took 0.62–0.73 seconds in a separate measurement. Loopback transfer added about 40 ms. Transfer over the usual access route and browser time to first markers still need measurement.

## Implementation order

1. **Shrink marker responses.** Send only the fields needed to draw, identify, and group markers. Fetch camera details on selection. Start with WEOW webcams, qualified scenes only, hide white markers, and national borders enabled. Omit white markers from the initial response.
2. **Use gzip for older browsers.** Compress each shared snapshot once and reuse the bytes across requests. Negotiate gzip with an uncompressed fallback. Measure compression time and response size with real marker data.
3. **Refresh live snapshots in the background.** Start with the default Europe views for snow and visibility. Build and compress each replacement before publishing it atomically. Keep serving the last good snapshot if a refresh fails and expose its age. Use a version or ETag for conditional polling. Account for observations changing freshness class even when no new data arrives. Keep historical requests outside this initial cache.
4. **Apply incremental updates.** Keep visible markers in place when filters change. Turning off hide white markers should add the missing markers. Turning off qualified scenes only can also recolor existing sites. Keep the supplementary CSV in its own layer so its updates leave WEOW markers in place. Try conditional polling before adding per-marker deltas for live refreshes.

## Verification

Measure first byte, first useful markers, payload size, and refresh cost before and after each step. Test with the browsers in use and with 10 and 100 simultaneous viewers. Recheck the compact snapshot query with `EXPLAIN (ANALYZE, BUFFERS)` and compare query or index changes against the baseline. Consider progressive batches if the compact snapshot still takes too long to draw or deliver. Verify that an unsuccessful refresh leaves the previous snapshot usable and that filter changes preserve the map view.

## Live cache scope

The API warms the compact live Europe view in memory and refreshes it in the background. Each refresh queries once for snow and once for visibility, then prepares four snow filter combinations and two visibility combinations. Historical queries and custom scopes still run on demand. The snapshot age header reports the time since the last successful check. An unchanged marker response retains its ETag and map timestamp so a browser can revalidate it without downloading it again. Blacklist writes invalidate the live cache immediately.

Each cached response is still a complete view. The stable site and camera IDs can support a later comparison between snapshots. Measure the benefit of marker deltas before retaining multiple versions or designing a delta response.
