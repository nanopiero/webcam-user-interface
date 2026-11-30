import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from webcam_ui import deployment
from webcam_ui.cli import compose, initialize
from webcam_ui.settings import BackendSettings, DatabaseSettings, load_settings

ROOT = Path(__file__).resolve().parents[2]


def test_legacy_configuration_and_host_paths(tmp_path):
    config = tmp_path / "backend.toml"
    config.write_text('[database]\nhost_data_directory = "database"\n'
                      'password_file = "/run/secrets/db_password"\n')
    settings = load_settings(config, repository_root=ROOT)
    assert not settings.deployment.rootless
    assert settings.database.host_password_file == ROOT / ".secrets/db_password"
    assert settings.database.host_data_directory == tmp_path / "database"
    assert settings.database.password_file == Path("/run/secrets/db_password")
    assert not settings.database.require_existing
    assert settings.database.required_mount_point is None


@pytest.mark.parametrize("configured,reported", [(True, True), (False, False), (False, True), (True, False)])
def test_daemon_context_and_mode(monkeypatch, configured, reported):
    settings = BackendSettings(deployment={"rootless": configured, "docker_context": "ewc"})
    env = {"DOCKER_HOST": "unix:///some-endpoint", "DOCKER_CONTEXT": "some-context"}

    def info(command, **kwargs):
        assert command[:3] == (["docker", "--context", "ewc"] if configured
                               else ["docker", "info", "--format"])
        assert kwargs["env"] == ({} if configured else {
            "DOCKER_HOST": "unix:///some-endpoint", "DOCKER_CONTEXT": "some-context"})
        return SimpleNamespace(returncode=0, stdout=json.dumps(["name=rootless"] if reported else []))

    monkeypatch.setattr(subprocess, "run", info)
    if configured == reported:
        deployment.docker_command(settings, env)
    else:
        with pytest.raises(ValueError, match="does not match"):
            deployment.docker_command(settings, env)


def test_custom_initialization_and_existing_database_guard(tmp_path):
    (tmp_path / "config").mkdir()
    shutil.copy(ROOT / "config/frontend.example.json", tmp_path / "config/frontend.example.json")
    storage = tmp_path / "var/db"
    storage.mkdir(parents=True)
    version = storage / "PG_VERSION"
    version.write_text("16\n")
    absolute_session = tmp_path / ".secrets/custom/session"
    config = tmp_path / "config/backend.local.toml"
    config.write_text(f"""
[deployment]
rootless = true
[database]
host_data_directory = "../var/db"
host_password_file = ".secrets/custom/password"
[auth]
host_session_secret_file = "{absolute_session}"
""")
    settings = load_settings(config, repository_root=tmp_path)
    assert settings.deployment.rootless
    assert settings.deployment.docker_context == "rootless"
    assert settings.auth.host_session_secret_file == absolute_session
    password = tmp_path / ".secrets/custom/password"
    with pytest.raises(ValueError, match="Restore the existing"):
        initialize(tmp_path)
    assert not password.exists()
    assert version.read_text() == "16\n"
    password.parent.mkdir(parents=True)
    password.write_text("original\n")
    initialize(tmp_path)
    session = absolute_session.read_bytes()
    initialize(tmp_path)
    assert absolute_session.read_bytes() == session
    assert password.read_text() == "original\n"
    assert password.stat().st_mode & 0o777 == 0o600


def test_mount_and_existing_directory_checks(tmp_path):
    mount = DatabaseSettings(host_data_directory=tmp_path / "db", required_mount_point=tmp_path)
    with pytest.raises(ValueError, match="not mounted"):
        deployment.database_directory(mount, rootless=True)
    missing = DatabaseSettings(host_data_directory=tmp_path / "db", require_existing=True)
    with pytest.raises(ValueError, match="Expected an existing"):
        deployment.database_directory(missing, rootless=False)
    mount.required_mount_point = Path("/")
    mount.host_data_directory.mkdir()
    assert deployment.database_directory(mount, rootless=True) == mount.host_data_directory


@pytest.mark.parametrize("code,reason", [(21, "Expected an existing"), (22, "PostgreSQL 16 cluster"),
                                        (23, "ownership is incompatible")])
def test_existing_cluster_preflight_failures(tmp_path, monkeypatch, code, reason):
    version = tmp_path / "PG_VERSION"
    version.write_text("invalid\n")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=code))
    with pytest.raises(ValueError, match=reason):
        deployment.prepare_database(["docker"], {}, tmp_path, expected=True, rootless=True)
    assert version.read_text() == "invalid\n"


def test_missing_and_invalid_required_credentials(tmp_path):
    database = tmp_path / "database"
    admin = tmp_path / "admin"
    session = tmp_path / "session"
    sources = {"DB_PASSWORD": database, "ADMIN_HASH": admin, "SESSION_SECRET": session,
               "WINDY_KEY": tmp_path / "optional"}
    with pytest.raises(ValueError, match="DB_PASSWORD"):
        deployment.validate_secrets(sources, api=True, listener=False)
    for file in (database, admin, session):
        file.write_text("invalid-hash")
        file.chmod(0o600)
    with pytest.raises(ValueError, match="Invalid application administrator"):
        deployment.validate_secrets(sources, api=True, listener=False)
    database.write_text("")
    with pytest.raises(ValueError, match="empty"):
        deployment.validate_secrets(sources, api=False, listener=False)


@pytest.mark.parametrize("rootless,project_args,env_project,project", [
    (False, [], None, "webcam-ui"),
    (True, [], None, "webcam-ui"),
    (True, [], "from-env", "from-env"),
    (True, ["-p", "explicit"], "from-env", "explicit"),
])
def test_compose_configuration(rootless, project_args, env_project, project, tmp_path, monkeypatch):
    if shutil.which("docker") is None:
        pytest.skip("Docker CLI is needed to render Compose configuration")
    probe = subprocess.run(["docker", "compose", "version"], capture_output=True)
    if probe.returncode:
        pytest.skip("Compose plugin is needed to render Compose configuration")
    (tmp_path / "config").mkdir()
    shutil.copy(ROOT / "compose.yaml", tmp_path)
    config = tmp_path / "config/backend.local.toml"
    config.write_text(f'[deployment]\nrootless = {str(rootless).lower()}\n'
                      '[database]\nhost_password_file = ".secrets/custom/password"\n')
    monkeypatch.delenv("COMPOSE_PROJECT_NAME", raising=False)
    if env_project:
        monkeypatch.setenv("COMPOSE_PROJECT_NAME", env_project)
    run = subprocess.run
    rendered = {}

    def capture(command, **kwargs):
        if command[1] == "info" or command[3] == "info":
            return SimpleNamespace(returncode=0, stdout='["name=rootless"]' if rootless else "[]")
        # Rendering requires the CLI only. Endpoint selection is checked separately.
        command = [command[0], *command[3:]] if rootless else command
        result = run(command, **(kwargs | {"capture_output": True, "text": True}))
        assert result.returncode == 0, result.stderr
        rendered.update(json.loads(result.stdout))
        return result

    monkeypatch.setattr(subprocess, "run", capture)
    assert compose(tmp_path, config, [*project_args, "config", "--format", "json"]) == 0
    assert rendered["name"] == project
    services = rendered["services"]
    api = services["api"]
    listener = services["listener"]
    postgres = services["postgres"]
    assert postgres["image"] == "postgres:16-bookworm"
    assert postgres["environment"]["UI_REQUIRE_EXISTING_DB"] == "false"
    assert "exec docker-entrypoint.sh postgres" in postgres["command"][-1]
    assert postgres.get("user", "") == ("postgres" if rootless else "")
    assert postgres["volumes"][0]["bind"].get("selinux", "") == ("" if rootless else "Z")
    db_mount = next(volume for volume in api["volumes"] if volume["target"] == "/run/secrets/db_password")
    assert db_mount["read_only"]
    assert db_mount["source"] == str(tmp_path / (f".secrets/rootless/{project}/DB_PASSWORD" if rootless
                                              else ".secrets/custom/password"))
    assert db_mount["bind"].get("selinux", "") == ("" if rootless else "z")
    assert api["user"] == f"{deployment.APP_ID}:{deployment.APP_ID}"
    assert api["ports"][0]["host_ip"] == "127.0.0.1"
    assert "ports" not in listener and "ports" not in postgres
    assert not any(volume["target"].endswith("mqtt_credentials") for volume in api["volumes"])
    assert not any(volume["target"].endswith("session_secret") for volume in listener["volumes"])


def test_postgres_runtime_guard_precedes_standard_entrypoint(tmp_path):
    if shutil.which("docker") is None:
        pytest.skip("Docker CLI is needed to render Compose configuration")
    result = subprocess.run(["docker", "compose", "-f", str(ROOT / "compose.yaml"),
                             "config", "--format", "json"],
                            capture_output=True, text=True)
    if result.returncode and "unknown command" in result.stderr:
        pytest.skip("Compose plugin is needed to render Compose configuration")
    assert result.returncode == 0, result.stderr
    command = json.loads(result.stdout)["services"]["postgres"]["command"]
    # Escape markers remain in the rendered CLI output for Compose interpolation.
    command[-1] = command[-1].replace("$$", "$")
    entrypoint = tmp_path / "docker-entrypoint.sh"
    entrypoint.write_text("#!/bin/sh\ntest \"$1\" = postgres\n")
    entrypoint.chmod(0o700)
    data = tmp_path / "data"
    data.mkdir()
    env = {"PATH": f"{tmp_path}:/usr/bin:/bin", "PGDATA": str(data), "UI_REQUIRE_EXISTING_DB": "true"}
    assert subprocess.run(command, env=env, capture_output=True).returncode == 1
    (data / "global").mkdir()
    (data / "global/pg_control").touch()
    version = data / "PG_VERSION"
    version.write_text("15\n")
    assert subprocess.run(command, env=env, capture_output=True).returncode == 1
    assert version.read_text() == "15\n"
    version.write_text("16\n")
    assert subprocess.run(command, env=env, capture_output=True).returncode == 0
