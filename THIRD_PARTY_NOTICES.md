# Third-party notices

## Scope

The [MIT License](LICENSE) applies to project-owned source code and documentation
only, to the extent the project copyright holder has rights to grant it.
Third-party software, data, branding and other materials retain their own
copyright notices, licences and applicable terms. Attribution does not by itself
grant permission to redistribute material.

This is a preliminary inventory, based on the dependency lockfiles and source
documentation as of 2026-12-08. It is not a complete collection of upstream
copyright notices or licence texts and does not certify source-code provenance.
The upstream texts and notices supplied with the exact distributed versions
remain authoritative.

## Software dependencies

### Frontend

The [npm lockfile](frontend/package-lock.json) records the following licence
expressions for runtime dependency entries, including indirect dependencies.
These declarations have not been independently checked against every package's
distributed files.

| Declared licence | Locked packages |
| --- | --- |
| (MIT OR Apache-2.0) | `@maplibre/mlt@1.3.0` |
| BSD-2-Clause | `@mapbox/tiny-sdf@2.3.0`, `@mapbox/unitbezier@1.0.0` |
| BSD-3-Clause | `@mapbox/vector-tile@3.0.0`, `maplibre-gl@6.19.0`, `pbf@5.1.2` |
| ISC | `@mapbox/point-geometry@1.1.0`, `@maplibre/geojson-vt@6.3.3`, `@maplibre/maplibre-gl-style-spec@26.8.0`, `earcut@3.2.4`, `kdbush@4.1.0`, `potpack@2.1.0`, `quickselect@3.0.0`, `tinyqueue@3.0.0` |
| MIT | `@mapbox/jsonlint-lines-primitives@2.0.3`, `@maplibre/vt-pbf@4.3.3`, `@types/geojson@7946.0.16`, `@types/react@19.3.0`, `bidi-js@1.1.0`, `csstype@3.2.4`, `dygraphs@2.2.2`, `gl-matrix@3.4.4`, `json-stringify-pretty-compact@4.0.0`, `minimist@1.2.8`, `murmurhash-js@1.0.0`, `protocol-buffers-schema@3.6.1`, `react@19.3.1`, `react-dom@19.3.1`, `require-from-string@2.0.2`, `resolve-protobuf-schema@2.1.0`, `scheduler@0.28.0`, `zustand@5.1.0` |

React, React DOM, Dygraphs and MapLibre GL JS are the direct runtime libraries.
The application build also uses development dependencies. The lockfile records
the following licence groups for development entries (including optional
platform-specific packages, not necessarily installed or shipped):

| Declared licence | Lockfile entries |
| --- | ---: |
| 0BSD | 1 |
| Apache-2.0 | 28 |
| BlueOak-1.0.0 | 1 |
| BSD-2-Clause | 2 |
| BSD-3-Clause | 2 |
| ISC | 2 |
| MIT | 98 |
| MPL-2.0 | 12 |

Inspect the actual production bundle, including worker scripts, CSS and any
code injected by build tools. Preserve the upstream copyright notices,
licence texts and any required NOTICE files for all distributed code. A
lockfile licence expression or this inventory is not a substitute for them.

### Backend

The direct Python libraries and selected indirect dependencies have the following
reported upstream licensing terms. The applicable terms for each installed
release and bundled native library must be checked before redistribution.

| Library | Reported upstream licence | Upstream information |
| --- | --- | --- |
| FastAPI | MIT | [Upstream](https://pypi.org/project/fastapi/) |
| Uvicorn | BSD-3-Clause | [Upstream](https://pypi.org/project/uvicorn/) |
| Psycopg, psycopg-binary, psycopg-pool | LGPL-3.0-only | [Upstream](https://github.com/psycopg/psycopg) |
| Paho MQTT | EPL-2.0 OR BSD-3-Clause | [Upstream](https://pypi.org/project/paho-mqtt/2.2.0/) |
| HTTPX | BSD-3-Clause | [Upstream](https://pypi.org/project/httpx/) |
| Argon2-cffi | MIT | [Upstream](https://pypi.org/project/argon2-cffi/) |
| ItsDangerous | BSD-3-Clause | [Upstream](https://pypi.org/project/itsdangerous/) |
| Prometheus client | Apache-2.0 | [Upstream](https://pypi.org/project/prometheus-client/) |
| Pydantic | MIT | [Upstream](https://pypi.org/project/pydantic/) |
| certifi (transitive) | MPL-2.0 | [Upstream](https://pypi.org/project/certifi/2026.10.23/) |

The [Python runtime lockfile](requirements.lock) lists the following resolved
dependencies. Release links are provided for the remaining version-specific
verification; not every licence or wheel has been independently audited.

| Package | Locked version | Source of release metadata |
| --- | --- | --- |
| `annotated-doc` | `0.0.6` | [Release metadata](https://pypi.org/project/annotated-doc/0.0.6/) |
| `annotated-types` | `0.8.0` | [Release metadata](https://pypi.org/project/annotated-types/0.8.0/) |
| `anyio` | `4.16.0` | [Release metadata](https://pypi.org/project/anyio/4.16.0/) |
| `argon2-cffi` | `25.1.0` | [Release metadata](https://pypi.org/project/argon2-cffi/25.1.0/) |
| `argon2-cffi-bindings` | `26.2.0` | [Release metadata](https://pypi.org/project/argon2-cffi-bindings/26.2.0/) |
| `certifi` | `2026.10.23` | [Release metadata](https://pypi.org/project/certifi/2026.10.23/) |
| `cffi` | `2.1.1` | [Release metadata](https://pypi.org/project/cffi/2.1.1/) |
| `click` | `8.5.1` | [Release metadata](https://pypi.org/project/click/8.5.1/) |
| `fastapi` | `0.163.1` | [Release metadata](https://pypi.org/project/fastapi/0.163.1/) |
| `h11` | `0.16.0` | [Release metadata](https://pypi.org/project/h11/0.16.0/) |
| `httpcore` | `1.0.9` | [Release metadata](https://pypi.org/project/httpcore/1.0.9/) |
| `httptools` | `0.9.0` | [Release metadata](https://pypi.org/project/httptools/0.9.0/) |
| `httpx` | `0.28.1` | [Release metadata](https://pypi.org/project/httpx/0.28.1/) |
| `idna` | `3.20` | [Release metadata](https://pypi.org/project/idna/3.20/) |
| `itsdangerous` | `2.2.0` | [Release metadata](https://pypi.org/project/itsdangerous/2.2.0/) |
| `opentelemetry-api` | `1.45.2` | [Release metadata](https://pypi.org/project/opentelemetry-api/1.45.2/) |
| `paho-mqtt` | `2.2.0` | [Release metadata](https://pypi.org/project/paho-mqtt/2.2.0/) |
| `prometheus-client` | `0.26.0` | [Release metadata](https://pypi.org/project/prometheus-client/0.26.0/) |
| `psycopg` | `3.3.9` | [Release metadata](https://pypi.org/project/psycopg/3.3.9/) |
| `psycopg-binary` | `3.3.9` | [Release metadata](https://pypi.org/project/psycopg-binary/3.3.9/) |
| `psycopg-pool` | `3.3.3` | [Release metadata](https://pypi.org/project/psycopg-pool/3.3.3/) |
| `pycparser` | `3.12` | [Release metadata](https://pypi.org/project/pycparser/3.12/) |
| `pydantic` | `2.14.3` | [Release metadata](https://pypi.org/project/pydantic/2.14.3/) |
| `pydantic-core` | `2.50.4` | [Release metadata](https://pypi.org/project/pydantic-core/2.50.4/) |
| `python-dotenv` | `1.2.4` | [Release metadata](https://pypi.org/project/python-dotenv/1.2.4/) |
| `pyyaml` | `6.0.3` | [Release metadata](https://pypi.org/project/pyyaml/6.0.3/) |
| `starlette` | `1.10.0` | [Release metadata](https://pypi.org/project/starlette/1.10.0/) |
| `typing-extensions` | `4.16.0` | [Release metadata](https://pypi.org/project/typing-extensions/4.16.0/) |
| `typing-inspection` | `0.4.5` | [Release metadata](https://pypi.org/project/typing-inspection/0.4.5/) |
| `uvicorn` | `0.54.0` | [Release metadata](https://pypi.org/project/uvicorn/0.54.0/) |
| `uvloop` | `0.23.0` | [Release metadata](https://pypi.org/project/uvloop/0.23.0/) |
| `watchfiles` | `1.3.0` | [Release metadata](https://pypi.org/project/watchfiles/1.3.0/) |
| `websockets` | `17.4` | [Release metadata](https://pypi.org/project/websockets/17.4/) |

Development-only Python packages are declared in [pyproject.toml](pyproject.toml)
and are not part of this runtime lockfile.

Psycopg and its binary/pool packages are separately licensed under the LGPL.
Redistribution must satisfy the applicable LGPL/GPL notice, licence and
corresponding-source requirements, including the applicable conditions for
combining with the library and allowing replacement of the library.
The binary distribution may contain additional native libraries with separate
terms. Certifi is covered by the MPL-2.0; the covered files retain that licence.

### Deployment components

The [Dockerfile](deploy/Dockerfile.backend) uses Python and Node.js Debian-based
images; [compose.yaml](compose.yaml) uses the PostgreSQL 16 image. The documented
deployment also uses Nginx. These components and the packages in their images
retain their original licences. See the [Python licence](https://docs.python.org/3/license.html),
[Node.js licence](https://github.com/nodejs/node/blob/main/LICENSE),
[PostgreSQL licence](https://www.postgresql.org/about/licence/),
[Nginx licence](https://nginx.org/LICENSE) and the image/package-specific notices.
Before redistributing container images, inventory their actual contents and
satisfy all applicable licence, notice and source-distribution obligations.

## Geographical data and map services

| Material | Provenance and licence |
| --- | --- |
| `frontend/src/features/map/data/national.geojson` | [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/), public-domain geographical data. |
| `frontend/src/features/map/data/regions.geojson` and `departments.geojson` | [Contours administratifs (Etalab / data.gouv.fr)](https://www.data.gouv.fr/datasets/contours-administratifs), derived from IGN ADMIN EXPRESS. The published dataset is listed under the [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); IGN ADMIN EXPRESS is separately published under [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). Retain source/date attribution and comply with the applicable dataset terms, including ODbL database obligations where applicable. These data are not under the project's MIT licence. |
| Default OpenStreetMap raster basemap | © OpenStreetMap contributors; [copyright and licence](https://www.openstreetmap.org/copyright) and [tile usage policy](https://operations.osmfoundation.org/policies/tiles/). Tiles are requested from the external provider and are not bundled with the repository. |

See the [border overlay documentation](frontend/src/features/map/data/README.md)
for exact download URLs, retrieval date (2026-11-17), and local transformations.
The data files have been filtered and minified; source geometry is documented as
unchanged. Confirm the exact downloaded snapshot's terms before further
redistribution and preserve its required attribution and licence information.

## Provider logos and external imagery

The following original provider branding is bundled in [logos/](logos/).
The respective providers retain their rights. These assets are expressly
excluded from the project's MIT licence; their redistribution permissions have
not yet been verified.

| Provider | File |
| --- | --- |
| Windy | `logos/windy.png` |
| Skaping | `logos/skaping.png` |
| Fintraffic | `logos/fintraffic.svg` |
| Météo Centre | `logos/meteo-centre.png` |

See [logos/README.md](logos/README.md) for original source URLs and retrieval
details (2026-11-26). No endorsement by the providers is implied. Confirm
permission or another applicable basis for use and redistribution; remove or
replace assets if such a basis cannot be established.

External webcam images, provider APIs, observation feeds and catalogues
are subject to their respective providers' terms and rights. The MIT licence
does not grant access to, or redistribution rights over, these services or data.

## Reference implementation and provenance

The map icon implementation in
[frontend/src/features/map/icons.ts](frontend/src/features/map/icons.ts)
documents its adaptation from the reference ML service's administrative UI.
The reference sources consulted are recorded in
[docs/publication-contract.md](docs/publication-contract.md).
Project-owned adaptations fall within the MIT licence only to the extent that
the project copyright holder has the relevant rights. Any separately owned
legacy assets or code remain subject to their own terms.

## Outstanding verification

- Perform a source-code fingerprint/similarity scan (e.g. SCANOSS) and
  investigate substantial matches, including AI-generated code.
- Complete version-specific Python and native-library licence verification,
  and check all actual frontend bundle contents.
- Collect and include required upstream licence texts, copyright notices and
  source materials or offers, as applicable, with distributed builds and images.
- Verify provider logo permissions and the terms of the exact geographical
  datasets used.

Update this inventory when dependencies or assets change. No exhaustive
snippet-matching scan or complete distribution-level compliance review is
represented as having been performed.
