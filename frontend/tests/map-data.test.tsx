import { renderHook, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { getMap } from "../src/api/client";
import type { Camera, MapPayload } from "../src/api/contracts";
import { mergeMapPayload } from "../src/features/map/cache";
import { useMapData } from "../src/features/map/useMapData";

vi.mock("../src/api/client", () => ({ getMap: vi.fn() }));

function payload(cameras: [string, string, string][]): MapPayload {
  const cams: Camera[] = cameras.map(([p, country, cls]) => ({ p, country, cls, name: p,
    altitude: 100, x: 2, y: 47, u: false, w: null, t: null, vl: null, vu: null, value: null }));
  return { type: "FeatureCollection", parameter: "snow", at: "2026-11-18T12:00:00Z", counts: { sites: cams.length ? 1 : 0, cameras: cams.length },
    features: cams.length ? [{ type: "Feature", geometry: { type: "Point", coordinates: [2, 47] },
      properties: { id: "group", platform: "example", name: "Example", cams, n: cams.length, cls: cams[0].cls, u: false } }] : [] };
}

it("replaces refreshed cameras, removes vanished cameras and recomputes mixed grouped classes", () => {
  const before = payload([["fr-old", "FR", "snow.none"], ["de", "DE", "snow.none"]]);
  const incoming = payload([["fr-new", "FR", "snow.intermediate"]]);
  const merged = mergeMapPayload(before, incoming, new Set(["FR"]));
  expect(merged.features[0].properties.cams.map(camera => camera.p)).toEqual(["de", "fr-new"]);
  expect(merged.features[0].properties.pie).toEqual(["snow.none", "snow.intermediate"]);
  expect(mergeMapPayload(merged, payload([]), new Set(["FR", "DE"])).features).toEqual([]);
});

it("loads the ROI first, caches bordering cameras and refreshes every selected country", async () => {
  const mock = vi.mocked(getMap);
  mock.mockReset();
  mock.mockImplementation(async (_parameter, _at, _signal, scope) => payload((scope?.countries ?? []).map(code => [code, code, "snow.none"])));
  const { result, rerender } = renderHook(({ codes, revision }) => useMapData("snow", null, revision, new Set(codes)),
    { initialProps: { codes: ["FR"], revision: 0 } });
  await waitFor(() => expect(result.current.data?.counts.cameras).toBe(1));
  expect(mock.mock.calls[0][3]).toEqual({ countries: ["FR"], includeUnknownCountry: false, qualifiedOnly: true, omitWhite: false });
  rerender({ codes: ["FR", "DE"], revision: 0 });
  await waitFor(() => expect(result.current.data?.counts.cameras).toBe(2));
  expect(mock).toHaveBeenCalledTimes(2);
  rerender({ codes: ["FR"], revision: 0 });
  rerender({ codes: ["FR", "DE"], revision: 0 });
  expect(mock).toHaveBeenCalledTimes(2);
  rerender({ codes: ["FR", "DE"], revision: 1 });
  await waitFor(() => expect(mock).toHaveBeenCalledTimes(3));
  await waitFor(() => expect(result.current.busy).toBe(false));
  expect(new Set(mock.mock.calls[2][3]?.countries)).toEqual(new Set(["FR", "DE"]));
  expect(result.current.loadedCountries).toEqual(new Set(["FR", "DE"]));
});

it("keeps displayed sites while loading white markers and reuses the full response", async () => {
  const mock = vi.mocked(getMap);
  mock.mockReset();
  const initial = payload([["coloured", "FR", "snow.none"]]);
  const full = payload([["coloured", "FR", "snow.none"], ["white", "FR", "white"]]);
  let resolveFull!: (value: MapPayload) => void;
  mock.mockResolvedValueOnce(initial).mockImplementationOnce(() => new Promise(resolve => { resolveFull = resolve; }));
  const { result, rerender } = renderHook(({ hide }: { hide: boolean }) =>
    useMapData("snow", null, 0, new Set(["FR"]), true, hide), { initialProps: { hide: true } });
  await waitFor(() => expect(result.current.data).toBe(initial));
  expect(mock.mock.calls[0][3]?.omitWhite).toBe(true);
  rerender({ hide: false });
  expect(result.current.data).toBe(initial);
  expect(mock.mock.calls[1][3]?.omitWhite).toBe(false);
  resolveFull(full);
  await waitFor(() => expect(result.current.data).toBe(full));
  rerender({ hide: true });
  rerender({ hide: false });
  expect(mock).toHaveBeenCalledTimes(2);
});

it("keeps same-view markers visible while switching qualification", async () => {
  const mock = vi.mocked(getMap);
  mock.mockReset();
  const initial = payload([["cam", "FR", "white"]]);
  const relaxed = payload([["cam", "FR", "snow.none"]]);
  let resolveRelaxed!: (value: MapPayload) => void;
  mock.mockResolvedValueOnce(initial).mockImplementationOnce(() => new Promise(resolve => { resolveRelaxed = resolve; }));
  const { result, rerender } = renderHook(({ qualified }: { qualified: boolean }) =>
    useMapData("snow", null, 0, new Set(["FR"]), qualified), { initialProps: { qualified: true } });
  await waitFor(() => expect(result.current.data).toBe(initial));
  rerender({ qualified: false });
  expect(result.current.data).toBe(initial);
  expect(result.current.busy).toBe(true);
  resolveRelaxed(relaxed);
  await waitFor(() => expect(result.current.data).toBe(relaxed));
});

it("keeps the same marker objects on 304 and scopes the validator to the matching response", async () => {
  const mock = vi.mocked(getMap);
  mock.mockReset();
  const initial = { ...payload([["cam", "FR", "snow.none"]]), etag: 'W/"qualified"' };
  mock.mockResolvedValueOnce(initial).mockResolvedValueOnce(null).mockResolvedValueOnce(initial);
  const { result, rerender } = renderHook(({ revision, hide }) =>
    useMapData("snow", null, revision, new Set(["FR"]), true, hide),
    { initialProps: { revision: 0, hide: true } });
  await waitFor(() => expect(result.current.data).toBe(initial));
  rerender({ revision: 1, hide: true });
  await waitFor(() => expect(result.current.busy).toBe(false));
  expect(mock.mock.calls[1][4]).toBe(initial.etag);
  expect(result.current.data).toBe(initial);
  rerender({ revision: 1, hide: false });
  await waitFor(() => expect(mock).toHaveBeenCalledTimes(3));
  expect(mock.mock.calls[2][4]).toBeUndefined();
});
