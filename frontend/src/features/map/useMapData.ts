import { useEffect, useRef, useState } from "react";
import { getMap } from "../../api/client";
import type { MapPayload, Parameter } from "../../api/contracts";
import { mergeMapPayload } from "./cache";
import type { CountrySelection } from "./countries";

interface Cache {
  context: string;
  view: string;
  revision: number;
  loaded: Set<string | null>;
  loadedWhite: Set<string | null>;
  data: MapPayload | null;
  requestKey?: string;
}

export function useMapData(parameter: Parameter, at: string | null, revision: number, countries: CountrySelection, qualifiedOnly = true, omitWhite = false) {
  const qualificationFilter = qualifiedOnly;
  const view = JSON.stringify([parameter, at]);
  const context = JSON.stringify([view, qualificationFilter]);
  const selection = JSON.stringify([...countries].sort());
  const requestKey = JSON.stringify([selection, omitWhite]);
  const cache = useRef<Cache>({ context, view, revision: -1, loaded: new Set(), loadedWhite: new Set(), data: null });
  const [result, setResult] = useState<Cache>(cache.current);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (cache.current.context !== context) cache.current = { context, view, revision: -1, loaded: new Set(), loadedWhite: new Set(), data: null };
    const current = cache.current;
    const selected = new Set<string | null>(JSON.parse(selection));
    setError("");
    if (!selected.size || (current.revision === revision && [...selected].every(country => (omitWhite ? current.loaded : current.loadedWhite).has(country)))) {
      setResult(current); setBusy(false);
      return;
    }
    const abort = new AbortController();
    setBusy(true);
    getMap(parameter, at, abort.signal, {
      countries: [...selected].filter((value): value is string => value !== null),
      includeUnknownCountry: selected.has(null),
      qualifiedOnly: qualificationFilter,
      omitWhite,
    }, current.requestKey === requestKey ? current.data?.etag : undefined).then(incoming => {
      if (abort.signal.aborted) return;
      if (!incoming) {
        const next = { ...current, revision };
        cache.current = next; setResult(next);
        return;
      }
      const loadedWhite = new Set(current.loadedWhite);
      for (const country of selected) {
        if (omitWhite) loadedWhite.delete(country);
        else loadedWhite.add(country);
      }
      const next = { context, view, revision, requestKey, loaded: new Set([...current.loaded, ...selected]), loadedWhite,
        data: mergeMapPayload(current.data, incoming, selected) };
      cache.current = next; setResult(next);
    }).catch(error => { if (!abort.signal.aborted) setError(error.message); })
      .finally(() => { if (!abort.signal.aborted) setBusy(false); });
    return () => abort.abort();
  }, [context, view, selection, revision, parameter, at, qualificationFilter, omitWhite, requestKey]);

  return { data: result.view === view ? result.data : null,
    loadedCountries: result.context === context ? result.loaded : new Set<string | null>(), busy, error };
}
