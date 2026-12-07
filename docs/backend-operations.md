# Backend deployment and operation

## Host preparation

Use Docker Engine with the Compose plugin. PostgreSQL and all application runtime dependencies
run in containers; host PostgreSQL/Node installations are not needed for backend deployment.
The public gateway is configured separately in [nginx-rocky.md](nginx-rocky.md),
using the administrator's `UI_HOSTNAME` parameter and the assigned EWC public DNS
name. DNS/TLS migration is a host operation; it does not change backend settings,
MQTT, database storage or the application's loopback port binding.

The application user (`sandbox`) initializes the repository and launches the application.
The administrator installs Docker and configures access once; Nginx and certificate management
remain administrator responsibilities. Docker-group membership grants root-equivalent access.
Use an approved Docker-access policy rather than running the application launcher as root.

## Initialize as the application user

```bash
cd /path/to/webcam-user-interface
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/webcam-ui init
```

For a new Europe deployment, use `.venv/bin/webcam-ui init --preset europe` instead.
The [Europe preset](../config/presets/europe/README.md) starts in English, loads all
configured European countries together and has no neighboring-country toggle.

Initialization is idempotent and preserves existing credentials and local settings. It creates:

| Ignored local file | Purpose |
| --- | --- |
| `config/backend.local.toml` | Backend configuration; set real broker/port/topics here |
| `config/frontend.local.json` | Independent display configuration, initially Bourges/France |
| `.secrets/db_password` | Random independent UI database password |
| `.secrets/session_secret` | Random application administrator session signing key |
| `.secrets/admin_password_hash` | Argon2 application administrator password hash |
| `.secrets/admin_initial_password` | Initial generated application password for local retrieval |
| `.secrets/mosquitto_sub` | Supplied MQTT username/password arguments; read as data only |
| `.secrets/esoh-ca.crt` | Supplied broker CA; TLS hostname verification stays enabled |
| `.secrets/wind_api_key` | Optional dedicated Windy key; mounted under the canonical runtime name |

The administrator username defaults to `admin`. Read the generated password locally; do not paste
it into chat, commands, public examples or Git. It is separate from the host Nginx `viewer` password.
For isolated local development only, `webcam-ui init --development` explicitly enables the initial
`admin`/`1234` credentials and development cookies. Production startup refuses that password.

The MQTT file can contain `-u USER --pw 'PASSWORD'` or the supplied `-username USER --pw PASSWORD`
form. Passwords with whitespace must be quoted as shell arguments, but no command is ever executed.
Only credentials come from this file; connection settings belong in the backend TOML.

## Configure before starting

Set the two observation-age thresholds per parameter in `config/backend.local.toml`:

```toml
[api.snow_freshness]
fresh_minutes = 30
max_age_minutes = 180

[api.visibility_freshness]
fresh_minutes = 15
max_age_minutes = 30
```

These are the defaults and this deployment's values. Below `fresh_minutes`, markers retain their
normal fill. From that age up to `max_age_minutes`, a white outer ring marks an ageing observation,
with its published snow/visibility colours retained in the centre. At `max_age_minutes` or older,
classified and unqualified cameras become small white dots. Grouped markers represent each camera's
age in its own sector when ages differ; expanding the group retains the same age treatment.
Qualification filtering still applies throughout the usable interval. Missing observations are
small white dots immediately. Provider images and stored histories remain available.

Ages use the published download/observation timestamp, never acquisition, processing, publication
or UI reception times. Historical maps measure age against their selected map time. The map response
provides the effective thresholds to the frontend legend, so there is no second setting to synchronize.
After observations stop, only small white WEOW dots and small black supplementary dots remain once
the parameter's maximum age is reached. Restart the API after changing threshold values; the listener
does not use them. When upgrading from the old single-threshold configuration, remove
`api.prediction_max_age_minutes`, add the two blocks above and rebuild both API and listener images
so both services recognize the updated configuration schema.

Set `mqtt.host`, `mqtt.port`, and `mqtt.topics` from the E-SOH observation connection information.
Keep `qos = 1`. Initialization generates a unique client ID; preserve it across restarts and run
one listener with that identity. Never reuse the operational ML consumer's ID.

The placeholder broker `.invalid` is deliberately rejected. Do not substitute an upstream N0V0
ingestion topic. The exact E-SOH observation prefix is deployment-specific.

Configure the ROI, the permitted neighbouring countries and the geographic rectangle together.
The actual France deployment uses:

```toml
[roi]
name = "France"
countries = ["FR"]

[filters]
allowed_countries = ["FR", "ES", "IT", "DE", "CH", "LU", "BE"]

[filters.bounding_box]
enabled = true
west = -6.0
south = 41.0
east = 10.0
north = 52.0
```

`roi.countries` must be a nonempty subset of `filters.allowed_countries`. At startup the browser
requests only the ROI countries and leaves neighbouring and unknown-country cameras unselected.
**Show bordering webcams** is the single country control: it adds/removes all configured non-ROI
countries together. The Netherlands is not in the France configuration. Neighbours load on
first selection, subsequent hide/show changes reuse cached data, and manual/automatic refresh requests
every currently selected country. Altitude and other display filters remain selected during refresh.

Set `api.live_map_cache = true` to enable compact live map snapshots for a
deployment. Snapshots use the deployment bounding box and ROI countries.
When the option is unset, the Europe ROI enables snapshots by default.
Historical requests and custom map scopes run on demand. For on-demand views
that hide white markers, the query uses the selected parameter's freshness
window to skip sites without recent observations. It retains all cameras at
eligible sites so mixed markers preserve their position and classification.


The geographic rectangle is enabled by default and applies both to incoming observations and to map
reads of previously stored cameras, including supplementary catalogue points. An API `bbox` can narrow
the deployment rectangle but cannot widen it. Old observations outside the rectangle remain stored.

`roi.name` selects the administrative border profile independently of the webcam country list.
Only the **France** profile loads French region/department data and offers those controls. Other
ROI names currently provide national borders; European teams can add their own administrative
profile in `frontend/src/features/map/roi.ts`, alongside attributed GeoJSON assets. To deploy elsewhere,
set `roi.name`, `roi.countries`, the allowed countries and the rectangle for that area. The frontend's
`map.center`/`map.zoom` are independent initial-view settings in `config/frontend.local.json`.
Supplementary CSV webcams remain a separate optional catalogue with their own toggle; replace or
disable the catalogue for another deployment.

After changing the country list, restart the API and listener, then reload the browser:

```bash
.venv/bin/webcam-ui compose restart api listener
```

The listener reads country from `properties.history` (`country=FR`), also accepting the older
`properties.country`/`country_code`. Each new observation stores the published country; the
camera metadata keeps the most recently supplied country. Conflicting sources are rejected.
Missing country stays SQL NULL and bypasses the ingestion country filter; those cameras remain
excluded from the browser's ROI/neighbor views. Country is never inferred from coordinates.
Old observations remain unchanged; webcams acquire country metadata as new messages arrive.
Changing the configured list also hides previously stored webcams with a known excluded country
from the map; their observations remain in the database.

`database.host_data_directory` defaults to `/data/db_ui`. The Compose wrapper reads it directly
from the backend file. See [Docker execution modes and storage](#docker-execution-modes-and-storage)
for directory preparation and persistent volume checks.

Runtime secret paths in the example refer to the read-only mounts in `compose.yaml`. Changing
those paths also requires updating the corresponding mount targets. API and listener secret mounts
are separate: the API receives no MQTT credentials and the listener receives no administrator key.

## Start as the application user

As `sandbox`, from the repository root:

```bash
.venv/bin/webcam-ui compose up -d --build
.venv/bin/webcam-ui compose ps
.venv/bin/webcam-ui compose logs --tail=100 listener api
```

Initialize and invoke the wrapper as the application user. The API and listener run unprivileged.
Only the API port is published, on `127.0.0.1:8080`. See [host-side secret paths](#host-side-secret-paths)
for file ownership and mounts.

Migrations run under a lock at service startup. The API and listener are independently restartable.
When upgrading an existing database with qualification columns, fill old visibility observations
after the updated listener is collecting again:

```bash
.venv/bin/webcam-ui compose exec -T api python -m webcam_ui.cli backfill-visibility-qualification
```

The command assigns code 2 in short, resumable batches, preserving normal collection and avoiding
a large data update inside the schema migration. It is safe to repeat. Old snow qualifications are
filled automatically from each webcam's current published code as the listener receives it.

The API image builds and serves the React frontend at `/`. The listener uses the smaller backend
build target and runs independently of browser requests. To deploy frontend/API changes while
keeping MQTT collection uninterrupted:

```bash
.venv/bin/webcam-ui compose up -d --build --no-deps --wait api
```

This replaces the API container and preserves the database and listener containers.

To start just the API and database while MQTT connection settings are being confirmed:

```bash
.venv/bin/webcam-ui compose up -d --build postgres api
```

## Verify collection

On the host:

```bash
curl --fail http://127.0.0.1:8080/health/ready
curl --fail http://127.0.0.1:8080/api/status
```

The public equivalents pass through Nginx viewer authentication. `/api/status` reports counts
for each parameter, oldest/newest observation time, missing-country counts, listener heartbeat,
accepted/duplicate/filtered/invalid counts and actual received QoS. Do not equate an open MQTT
socket with confirmed data ingestion: accepted counts and latest timestamps must advance.
If counts remain zero, check topics, ACLs, enabled bbox/country filters and publication activity.

The listener exposes Prometheus metrics on container port 9090 without a published host port.
Readiness health checks require the listener to be connected with a recent heartbeat. A quiet
observation topic is acceptable: the heartbeat remains active even without received messages.

## Application administrator API

Use **Admin** in the frontend over HTTPS to sign in, select a webcam to hide it, or restore one
from the hidden-webcam list. The application credentials are independent of the gateway viewer
credentials. The generated initial password is kept in the local, ignored
`.secrets/admin_initial_password` file. The frontend performs these exchanges:

1. `POST /api/admin/login` with JSON username/password; save the HttpOnly cookie and CSRF token.
2. Use `GET /api/admin/blacklist` to inspect local exclusions.
3. `PUT /api/admin/blacklist/{processing_stream_id}` with JSON `{"reason":"..."}` and the
   `X-CSRF-Token` header; `DELETE` removes an exclusion.
4. `POST /api/admin/logout` with the CSRF header clears the browser cookie.

The Nginx viewer login alone cannot authorize any administrator write. API responses contain no
broker configuration, passwords, Windy API key or session signing secret.

Replace the application password as its local file owner:

```bash
.venv/bin/webcam-ui set-admin-password
.venv/bin/webcam-ui compose restart api
```

The command prompts without echoing and requires matching passwords of at least 12 characters.
Restarting loads the new hash and invalidates prior administrator sessions. The initial generated
password file is historical after a change; use the new password thereafter.

## Rebuild, restart and persistence

```bash
.venv/bin/webcam-ui compose restart listener
.venv/bin/webcam-ui compose up -d --build
```

Both commands preserve `/data/db_ui`. Changes to database locations, bind mounts,
or Compose environment variables require container recreation. Use
`webcam-ui compose up -d` to apply the updated Compose configuration, adding
`--force-recreate` if needed. A simple `compose restart` reuses the container's
existing mounts and environment. PostgreSQL storage is a host bind mount rather than a
container layer. There is no automatic history cleanup. Apply host backup and disk-capacity
management to that directory; stop or use a PostgreSQL-consistent backup procedure rather than
copying an actively changing data directory as if it were ordinary files.

Tests use synthetic observations and disposable PostgreSQL schemas. They do not seed the live
database with demonstration webcams. Live observations and test fixtures remain separate.

## Docker execution modes and storage

The same `webcam-ui init`, `webcam-ui compose` commands and `compose.yaml` work
with conventional or rootless Docker. Conventional installations can retain their
TOML and existing Docker endpoint selection. On a provisioned EWC rootless host,
verify the existing user service and context before enabling them in the local
backend TOML:

```bash
systemctl --user is-active docker
docker context ls
docker --context rootless info --format '{{json .SecurityOptions}}'
```

The selected daemon should report `name=rootless`.

```toml
[deployment]
rootless = true
docker_context = "rootless"
```

`deployment.rootless` defaults to `false`. In rootless mode the wrapper selects
`deployment.docker_context` (default `"rootless"`) explicitly, clears
`DOCKER_HOST` and `DOCKER_CONTEXT` for that invocation, and checks the daemon's
security options. Conventional mode honors normal Docker endpoint selection and
requires a conventional daemon. Run the wrapper as the user who owns the rootless
daemon. The context should point to the local rootless engine.

For a new rootless deployment, the administrator prepares a dedicated, empty,
searchable filesystem location on which the rootless engine can change identity.
For the standard EWC account and path:

```bash
sudo install -d -m 0700 -o sandbox -g sandbox -- /data/db_ui
```

Use the actual deployment account and group on other hosts. Run this preparation
only for new storage. Rootless Docker maps the invoking host user to namespace
UID 0 and maps container service users into the subordinate ranges. The wrapper
resolves the PostgreSQL image's account inside that namespace and assigns it
ownership of the empty directory itself. The standard PostgreSQL entrypoint
initializes it while running as `postgres`. Existing clusters must already be
compatible with the selected daemon and are checked for PostgreSQL major version
16. A nonempty directory without a complete cluster is refused.

`database.host_data_directory` defaults to `"/data/db_ui"`. Relative database
paths resolve against the backend TOML directory. `database.require_existing`
defaults to `false`. This permits initialization of empty storage and reuses a
compatible cluster if one is already present. With `true`, an existing
compatible PostgreSQL 16 cluster is mandatory. Both settings reject nonempty
storage that fails the cluster or ownership checks. Rootless deployments
require the bind directory to exist in either mode. The container repeats the
storage check before the image entrypoint runs, including on automatic restart.

To reuse a cluster, point `database.host_data_directory` at the prepared
cluster and set `database.require_existing = true`. Set the configured
database name and user to the existing database and login. Put the existing
login password in the private file referenced by `database.host_password_file`,
then use the Compose wrapper to start services. The wrapper refuses missing
credentials. The database health check connects to the container’s private network address
and runs a SQL query before a normal Compose startup brings up its dependents.
The default PostgreSQL host authentication rules check the supplied password. The image uses
the supplied password to initialize a new cluster and preserves the login
password stored by an existing cluster. If authentication fails, restore the
correct password file and recreate the affected containers with the wrapper.
The `init` command preserves an existing password file and refuses to generate
a new one for an existing cluster.

For a logical backup, temporarily use `require_existing = false` with a
dedicated empty directory and start only PostgreSQL via the wrapper. Restore the
archive with the standard PostgreSQL tools and verify row counts and timestamp
ranges. Then set `require_existing = true` and run `webcam-ui compose up -d` to
start the application against the restored cluster.

When the administrator provisions a persistent volume, stop the deployment and
create or restore the dedicated directory on the mounted volume. Configure
`database.required_mount_point = "/data"` under `[database]` once that volume
is required. The option is unset by default. Relative mount-point paths resolve
against the backend TOML directory. The wrapper verifies the path is
actually mounted and contains the data directory before starting services.
Arrange for the volume to mount before the Docker daemon automatically restarts
containers after reboot. Use a dedicated subdirectory of the volume for PostgreSQL. Moving a cluster
between Docker modes and converting existing ownership are deferred operator tasks.

Use PostgreSQL-consistent backups, such as a logical `pg_dump` plus the required
role information or an offline physical backup. Retain the configuration and
original source secrets in access-controlled backups. Restore into separately
prepared storage, verify the data and credentials there, then make it the
configured data directory. Regenerate rootless staging through the wrapper.

Conventional Docker retains shared `z` labels on read-only inputs and private
`Z` labeling on database data. Rootless mode omits relabel flags and uses the
host's existing filesystem labels. Rootless SELinux enforcing-mode operation
requires administrator verification of the data and staging file contexts.
The EWC deployment was tested with SELinux permissive.

## Host-side secret paths

| TOML setting | Default host path | Fixed container mount target |
| --- | --- | --- |
| `database.host_password_file` | `.secrets/db_password` | `/run/secrets/db_password` |
| `auth.host_password_hash_file` | `.secrets/admin_password_hash` | `/run/secrets/admin_password_hash` |
| `auth.host_session_secret_file` | `.secrets/session_secret` | `/run/secrets/session_secret` |
| `mqtt.host_credentials_file` | `.secrets/mosquitto_sub` | `/run/secrets/mqtt_credentials` |
| `mqtt.host_ca_file` | `.secrets/esoh-ca.crt` | `/run/secrets/esoh-ca.crt` |
| `providers.host_windy_api_key_file` | `.secrets/wind_api_key` | `/run/secrets/windy_api_key` |

Relative host secret paths resolve from the repository root, even with an external
backend TOML. Absolute host paths are used directly. Keep custom local inputs and
data outside the checkout or under ignored `.secrets/` or `var/` directories.
Keep source secrets private, normally mode `0600`. Initialization uses these paths
for generated secrets and preserves existing values. For `webcam-ui probe`,
explicit `--credentials-file` and `--ca-file` options take precedence. When
omitted, the probe uses the corresponding host path if configured, and otherwise
uses the legacy `mqtt.credentials_file` or `mqtt.ca_file` setting.

Conventional Docker uses the database password file owner's UID/GID for the API
and listener. Keep each service's inputs readable by that identity. In rootless
mode the wrapper stages inputs under `.secrets/rootless/<compose-project>/` and
assigns ownership inside the daemon's namespace. Changed files are installed
atomically. Running containers keep their current file mounts until restarted
or recreated. When upgrading from an earlier release with unscoped staging,
use `webcam-ui compose up -d --build` once to recreate containers with the
project-specific mount sources. API/listener run as UID/GID
10001 with read-only bind mounts. The database receives a separately staged copy
of its password readable by the image's PostgreSQL account. Start or restart
services through the wrapper to refresh staging after local edits and rotations.
The optional Windy key may be empty or absent. Confirm simultaneous MQTT sessions
are permitted for shared credentials and that the Europe client ID is unique
before starting the listener alongside the live deployment.

## Conventional Docker regression check before merge

On the former VM, record the current service health and observation counts and
take a PostgreSQL-consistent backup. Retain the existing backend and frontend
TOML/JSON, database directory and secrets. Confirm the wrapper still selects the
conventional daemon and renders the existing data mount, shared read-only labels
and loopback API binding with `webcam-ui compose config`.

During the approved deployment window, use the usual
`webcam-ui compose up -d --build` command. Check `webcam-ui compose ps`,
`/health/ready`, and `/api/status`. Confirm existing history remains visible,
the listener receives new observations under the original client ID, and the
existing HTTPS gateway still serves the UI. If a check fails, restore the former
application revision with the same local configuration and storage. Make any
database restore separately using the validated backup procedure.
