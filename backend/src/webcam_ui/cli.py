"""Small operational commands: initialize, migrate, listen, serve, inspect, and Compose."""

import argparse
import getpass
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn
from argon2 import PasswordHasher

from webcam_ui.deployment import (
    APP_ID,
    allow_catalogue_access,
    allow_new_database_password,
    compose_project,
    database_directory,
    docker_command,
    prepare_database,
    protect_build_context,
    secret_sources,
    stage_files,
    validate_secrets,
)
from webcam_ui.settings import load_settings
from webcam_ui.storage.database import Database


def _write_secret(path: Path, value: str, *, replace: bool = False):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | (os.O_TRUNC if replace else os.O_EXCL), 0o600)
    with os.fdopen(fd, "w") as stream:
        stream.write(value + "\n")
    path.chmod(0o600)


def initialize(root: Path, development: bool = False, preset: str = "france",
               config: Path | None = None):
    """Do not overwrite existing settings or credentials on repeat runs."""
    examples = {"france": root / "config", "europe": root / "config/presets/europe"}
    if preset not in examples:
        raise ValueError("unknown configuration preset")
    template = examples[preset]
    directory = root / ".secrets"
    directory.mkdir(exist_ok=True, mode=0o700)
    directory.chmod(0o700)
    local = (config or root / "config/backend.local.toml").resolve()
    protect_build_context(root, local)
    if not local.exists():
        local.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        content = (template / "backend.example.toml").read_text()
        content = content.replace('client_id = "webcam-ui-observations"',
                                  f'client_id = "webcam-ui-{uuid.uuid4().hex[:16]}"')
        if development:
            content = content.replace("allow_development_credentials = false",
                                      "allow_development_credentials = true")
        local.write_text(content)
        local.chmod(0o600)
    frontend = root / "config/frontend.local.json"
    if not frontend.exists():
        shutil.copyfile(template / "frontend.example.json", frontend)
    settings = load_settings(local, repository_root=root)
    sources = secret_sources(settings)
    for path in sources.values():
        protect_build_context(root, path)
    if not sources["DB_PASSWORD"].exists():
        allow_new_database_password(settings)
        _write_secret(sources["DB_PASSWORD"], secrets.token_urlsafe(48))
    if not sources["SESSION_SECRET"].exists():
        _write_secret(sources["SESSION_SECRET"], secrets.token_urlsafe(48))
    if not sources["ADMIN_HASH"].exists():
        password = "1234" if development else secrets.token_urlsafe(24)
        initial = directory / "admin_initial_password"
        if initial.exists():
            raise ValueError("Restore the administrator hash or use set-admin-password.")
        _write_secret(initial, password)
        _write_secret(sources["ADMIN_HASH"], PasswordHasher().hash(password))
    if not sources["WINDY_KEY"].exists():
        _write_secret(sources["WINDY_KEY"], "")
    for path in sources.values():
        if path.is_file() and not path.is_symlink() and path.stat().st_uid == os.getuid():
            path.chmod(0o600)
    print("Local configuration and credentials initialized; existing values preserved.")
    print("Application admin username: admin. Initial password: .secrets/admin_initial_password")
    print("Set MQTT host, port and topics in config/backend.local.toml before starting the listener.")


def compose(root: Path, config: Path, arguments: list[str]) -> int:
    root = root.resolve()
    config = config.resolve()
    settings = load_settings(config, repository_root=root)
    rootless = settings.deployment.rootless
    env = dict(os.environ)
    arguments = arguments[1:] if arguments[:1] == ["--"] else arguments
    arguments = arguments or ["ps"]
    position = 0
    while position < len(arguments):
        option = arguments[position]
        if not option.startswith("-"):
            break
        position += 1
        if option in {"--ansi", "--env-file", "--file", "-f", "--parallel", "--profile",
                      "--progress", "--project-directory", "--project-name", "-p"}:
            position += 1
    action = arguments[position] if position < len(arguments) else ""
    service_args = arguments[position + 1:]
    starts_services = (action in {"up", "create", "run", "start", "restart", "watch"}
                       and "--dry-run" not in arguments)
    services = {"postgres", "api", "listener"}.intersection(service_args)
    api = not services or "api" in services
    listener = not services or "listener" in services
    directory = (database_directory(settings.database, rootless=rootless) if starts_services
                 else settings.database.host_data_directory)
    sources = secret_sources(settings)
    frontend = root / "config/frontend.local.json"
    catalogue = settings.supplementary_webcams.host_directory
    for path in (config, frontend, directory, *sources.values()):
        protect_build_context(root, path)
    command = docker_command(settings, env)
    compose_command = [*command, "compose", "--project-directory", str(root),
                       "-f", str(root / "compose.yaml"), *arguments[:position]]
    storage_check = root / "deploy/check-postgres-storage.sh"
    stage = root / ".secrets/rootless"
    if rootless:
        stage /= compose_project(compose_command, env)
    if starts_services:
        validate_secrets(sources, api=api, listener=listener)
        if api and not frontend.is_file():
            raise ValueError(f"Frontend configuration is missing: {frontend}")
        prepare_database(command, env, directory, storage_check,
                         expected=settings.database.require_existing, rootless=rootless)
        catalogue.mkdir(parents=True, exist_ok=True)
        if rootless:
            files = {"BACKEND_CONFIG": config, "DB_PASSWORD": sources["DB_PASSWORD"],
                     "POSTGRES_PASSWORD": sources["DB_PASSWORD"], "POSTGRES_STORAGE_CHECK": storage_check}
            if api:
                files["FRONTEND_CONFIG"] = frontend
                for name in ("ADMIN_HASH", "SESSION_SECRET", "WINDY_KEY"):
                    files[name] = sources[name] if sources[name].exists() else None
            if listener:
                files.update({name: sources[name] for name in ("MQTT_CREDENTIALS", "MQTT_CA")})
            stage_files(command, env, stage, files)
            if api and settings.supplementary_webcams.enabled:
                mapped_uid = (stage / "FRONTEND_CONFIG").stat().st_uid
                allow_catalogue_access(catalogue, settings.supplementary_webcams.csv_file, mapped_uid)
        elif api and not sources["WINDY_KEY"].exists():
            _write_secret(sources["WINDY_KEY"], "")
    uid, gid = APP_ID, APP_ID
    if not rootless and sources["DB_PASSWORD"].is_file():
        owner = sources["DB_PASSWORD"].stat()
        if owner.st_uid == 0:
            raise ValueError("Initialize secrets as the application user, not root.")
        uid, gid = str(owner.st_uid), str(owner.st_gid)
    env.update(UI_DB_DATA_DIRECTORY=str(directory), UI_RUN_UID=uid, UI_RUN_GID=gid,
               UI_DATABASE_NAME=settings.database.name, UI_DATABASE_USER=settings.database.user,
               UI_API_PORT=str(settings.api.port), UI_CATALOGUE_DIRECTORY=str(catalogue),
               UI_POSTGRES_USER="postgres" if rootless else "",
               UI_REQUIRE_EXISTING_DB=str(settings.database.require_existing).lower(),
               UI_DB_MOUNT_MODE="rw" if rootless else "Z",
               UI_READ_MOUNT_MODE="ro" if rootless else "ro,z",
               UI_BACKEND_CONFIG=str(stage / "BACKEND_CONFIG" if rootless else config),
               UI_FRONTEND_CONFIG=str(stage / "FRONTEND_CONFIG" if rootless else frontend),
               UI_POSTGRES_STORAGE_CHECK=str(stage / "POSTGRES_STORAGE_CHECK" if rootless else storage_check),
               UI_POSTGRES_PASSWORD=str(stage / "POSTGRES_PASSWORD" if rootless
                                        else sources["DB_PASSWORD"]))
    env.update({f"UI_{name}": str(stage / name if rootless else path)
                for name, path in sources.items()})
    return subprocess.run([*compose_command, *arguments[position:]], env=env).returncode


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path,
                        default=Path(os.environ.get("WEBCAM_BACKEND_CONFIG", "config/backend.local.toml")))
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="initialize ignored local settings and strong credentials")
    init.add_argument("--development", action="store_true", help="local-only initial admin/1234 credentials")
    init.add_argument("--preset", choices=("france", "europe"), default="france",
                      help="starting configuration for a new deployment; existing settings are preserved")
    commands.add_parser("set-admin-password", help="replace the application admin password; restart API afterwards")
    for name in ("migrate", "listen", "serve", "status", "health-listener", "health-api"):
        commands.add_parser(name)
    commands.add_parser("backfill-visibility-qualification", help="fill past visibility qualification with code 2 in batches")
    probe_parser = commands.add_parser("probe", help="verify live TLS MQTT observations without Docker or PostgreSQL")
    probe_parser.add_argument("--seconds", type=int, default=30)
    probe_parser.add_argument("--maximum-messages", type=int, default=100)
    probe_parser.add_argument("--credentials-file", type=Path)
    probe_parser.add_argument("--ca-file", type=Path)
    docker = commands.add_parser("compose", help="derive Compose environment from backend settings")
    docker.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "init":
            initialize(Path.cwd(), args.development, args.preset, args.config)
            return 0
        if args.command == "set-admin-password":
            password = getpass.getpass("New application admin password: ")
            if len(password) < 12 or password != getpass.getpass("Repeat password: "):
                raise ValueError("passwords must match and contain at least 12 characters")
            root = Path.cwd()
            settings = load_settings(args.config, repository_root=root)
            path = settings.auth.host_password_hash_file
            protect_build_context(root, path)
            _write_secret(path, PasswordHasher().hash(password), replace=True)
            print("Password hash updated. Restart the API to apply and invalidate existing sessions.")
            return 0
        if args.command == "compose":
            return compose(Path.cwd(), args.config, args.arguments)
        settings = load_settings(args.config)
        if args.command == "probe":
            from webcam_ui.ingestion.probe import probe
            if not 1 <= args.seconds <= 300 or not 1 <= args.maximum_messages <= 10000:
                raise ValueError("probe duration must be 1–300 seconds and message limit 1–10000")
            mqtt = settings.mqtt
            credentials = args.credentials_file
            ca = args.ca_file
            if credentials is None and "host_credentials_file" in mqtt.model_fields_set:
                credentials = Path.cwd() / mqtt.host_credentials_file
            if ca is None and "host_ca_file" in mqtt.model_fields_set:
                ca = Path.cwd() / mqtt.host_ca_file
            result = probe(mqtt, settings.filters, seconds=args.seconds,
                           maximum_messages=args.maximum_messages,
                           credentials_file=credentials, ca_file=ca)
            print(json.dumps(result.as_dict(), indent=2))
            return 0 if result.counts["snow"] + result.counts["visibility"] else 1
        if args.command == "serve":
            from webcam_ui.api.app import create_app
            uvicorn.run(create_app(settings), host=settings.api.host, port=settings.api.port,
                        proxy_headers=True, forwarded_allow_ips="*")
            return 0
        if args.command == "health-api":
            import httpx
            response = httpx.get(f"http://127.0.0.1:{settings.api.port}/health/ready", timeout=5,
                                 trust_env=False)
            return 0 if response.status_code == 200 else 1
        database = Database(settings.database)
        database.open()
        try:
            if args.command == "migrate":
                database.migrate()
                print("Database migrations applied.")
            elif args.command == "backfill-visibility-qualification":
                from webcam_ui.storage.writer import ObservationWriter
                database.migrate()
                filled = ObservationWriter.backfill_visibility_qualification(database)
                print(f"Past visibility observations assigned qualification 2: {filled}")
            elif args.command == "listen":
                from webcam_ui.ingestion.mqtt import MQTTListener
                from webcam_ui.ingestion.service import IngestionService
                from webcam_ui.storage.writer import ObservationWriter
                database.migrate()
                service = IngestionService(ObservationWriter(database, settings.mqtt.client_id),
                                           settings.filters, settings.mqtt.maximum_payload_bytes)
                MQTTListener(settings.mqtt, service).run()
            elif args.command == "status":
                from webcam_ui.storage.queries import Queries
                print(json.dumps(Queries(database).statistics(), default=str, indent=2))
            elif args.command == "health-listener":
                with database.connection() as connection:
                    row = connection.execute("SELECT connected, heartbeat_at FROM listener_state WHERE client_id = %s",
                                             (settings.mqtt.client_id,)).fetchone()
                return 0 if row and row["connected"] and row["heartbeat_at"] > datetime.now(UTC) - timedelta(seconds=90) else 1
        finally:
            database.close()
        return 0
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        # Third-party connection exceptions may contain infrastructure details.
        # Only known, local validation messages are printed; secret values never are.
        from pydantic import ValidationError
        if isinstance(error, ValidationError):
            print("Invalid backend configuration: " + ", ".join(".".join(map(str, e["loc"]))
                  for e in error.errors(include_input=False)), file=sys.stderr)
        elif isinstance(error, ValueError) and type(error).__module__ == "builtins":
            print(str(error), file=sys.stderr)
        else:
            print(f"{args.command} failed ({type(error).__name__}); check service readiness and local configuration.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
