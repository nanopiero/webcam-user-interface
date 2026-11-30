"""Host-side checks and bind-mount preparation for the Compose wrapper."""

import errno
import fcntl
import io
import json
import os
import re
import shlex
import ssl
import stat
import subprocess
import tarfile
from pathlib import Path

from argon2 import extract_parameters
from argon2.exceptions import InvalidHashError

from webcam_ui.ingestion.mqtt import read_credentials
from webcam_ui.settings import BackendSettings, DatabaseSettings, read_secret

POSTGRES_IMAGE = "postgres:16-bookworm"
APP_ID = "10001"


def docker_command(settings: BackendSettings, env: dict[str, str]) -> list[str]:
    command = ["docker"]
    if settings.deployment.rootless:
        env.pop("DOCKER_HOST", None)
        env.pop("DOCKER_CONTEXT", None)
        command.extend(["--context", settings.deployment.docker_context])
    result = subprocess.run([*command, "info", "--format", "{{json .SecurityOptions}}"],
                            env=env, capture_output=True, text=True)
    if result.returncode:
        raise ValueError("Cannot contact the selected Docker daemon. " + result.stderr.strip())
    options = json.loads(result.stdout) or []
    rootless = any(option.split(",")[0] == "name=rootless" for option in options)
    if rootless != settings.deployment.rootless:
        raise ValueError("Selected Docker daemon does not match deployment.rootless.")
    return command


def compose_project(command: list[str], env: dict[str, str]) -> str:
    """Ask Compose to resolve flag, environment, dotenv, and file precedence."""
    result = subprocess.run([*command, "config", "--format", "json"],
                            env=env, capture_output=True, text=True)
    if result.returncode:
        raise ValueError("Could not resolve the Compose project name.")
    name = json.loads(result.stdout).get("name", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError("Invalid Compose project name.")
    return name


def allow_catalogue_access(directory: Path, csv_file: Path, uid: int) -> None:
    """Grant the mapped API user read access without making the CSV public."""
    mount = Path("/app/catalogue")
    if not csv_file.is_relative_to(mount):
        return
    source = (directory / csv_file.relative_to(mount)).resolve()
    directory = directory.resolve()
    if not source.is_relative_to(directory):
        raise ValueError("The supplementary CSV must resolve within its catalogue directory.")
    parents = [parent for parent in source.parents if parent.is_relative_to(directory)
               and parent.is_dir()]
    try:
        # Default ACLs cover ordinary new files even under umask 077.
        subprocess.run(["setfacl", "-m", f"u:{uid}:rx,d:u:{uid}:rx", *parents], check=True)
        if source.is_file():
            subprocess.run(["setfacl", "-m", f"u:{uid}:r", source], check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        raise ValueError("Rootless catalogue access requires setfacl and an ACL-capable, writable source directory.") from None


def database_preparation(directory: Path) -> str:
    return (f"Prepare empty database storage as administrator: install -d -m 0700 "
            f"-o {os.getuid()} -g {os.getgid()} -- {shlex.quote(str(directory))}")


def database_directory(database: DatabaseSettings, *, rootless: bool) -> Path:
    directory = database.host_data_directory.resolve()
    mount = database.required_mount_point
    if mount is not None:
        mount = mount.resolve()
        # ismount() does not detect same-filesystem bind mounts.
        with Path("/proc/self/mountinfo").open() as table:
            mounts = {line.split()[4] for line in table}
        encoded = str(mount).replace("\\", "\\134").replace(" ", "\\040").replace(
            "\t", "\\011").replace("\n", "\\012")
        if not directory.is_relative_to(mount) or encoded not in mounts:
            raise ValueError(f"Required database mount point is not mounted: {mount}")
    try:
        info = directory.stat()
    except FileNotFoundError:
        if database.require_existing:
            raise ValueError(f"Expected an existing PostgreSQL database at {directory}") from None
        if rootless:
            raise ValueError(database_preparation(directory)) from None
        # Compose historically creates a missing bind source on conventional Docker.
    except PermissionError:
        raise ValueError(f"Cannot access PostgreSQL storage at {directory}. "
                         "Ask the administrator to check search access on its parent directories.") from None
    else:
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Database storage is not a directory: {directory}")
    return directory


def allow_new_database_password(settings: BackendSettings) -> None:
    directory = database_directory(settings.database, rootless=False)
    if settings.database.require_existing:
        raise ValueError("Restore the existing PostgreSQL password file before running init.")
    try:
        if directory.exists() and any(directory.iterdir()):
            raise ValueError("Restore the existing PostgreSQL password file before running init.")
    except PermissionError:
        raise ValueError("Cannot inspect PostgreSQL storage. Restore its password file before running init.") from None


def secret_sources(settings: BackendSettings) -> dict[str, Path]:
    return {
        "DB_PASSWORD": settings.database.host_password_file,
        "ADMIN_HASH": settings.auth.host_password_hash_file,
        "SESSION_SECRET": settings.auth.host_session_secret_file,
        "MQTT_CREDENTIALS": settings.mqtt.host_credentials_file,
        "MQTT_CA": settings.mqtt.host_ca_file,
        "WINDY_KEY": settings.providers.host_windy_api_key_file,
    }


def protect_build_context(root: Path, path: Path) -> None:
    resolved = path.resolve()
    if not resolved.is_relative_to(root):
        return
    relative = resolved.relative_to(root)
    if relative.parts[:1] in {(".secrets",), ("var",)}:
        return
    if relative not in {Path("config/backend.local.toml"), Path("config/frontend.local.json")}:
        raise ValueError(f"Keep deployment files outside the checkout or under .secrets/ or var/: {path}")


def validate_secrets(sources: dict[str, Path], *, api: bool, listener: bool) -> None:
    required = {"DB_PASSWORD"}
    if api:
        required.update(("ADMIN_HASH", "SESSION_SECRET"))
    if listener:
        required.update(("MQTT_CREDENTIALS", "MQTT_CA"))
    for name, path in sources.items():
        optional = name == "WINDY_KEY" and api and path.exists()
        if name not in required and not optional:
            continue
        if not path.is_file() or path.stat().st_mode & (stat.S_IRWXO | stat.S_IWGRP):
            raise ValueError(f"Expected a private regular file for {name}: {path}")
        if not optional:
            read_secret(path)
    if api:
        try:
            extract_parameters(read_secret(sources["ADMIN_HASH"]))
        except InvalidHashError:
            raise ValueError("Invalid application administrator password hash.") from None
    if listener:
        read_credentials(sources["MQTT_CREDENTIALS"])
        try:
            ssl.create_default_context(cafile=str(sources["MQTT_CA"]))
        except (OSError, ssl.SSLError):
            raise ValueError("Invalid MQTT CA certificate file.") from None


# Run in the daemon's user namespace. The standard entrypoint then runs as the
# image's postgres account and never recursively takes ownership of existing data.
CHECK_DATABASE = """
entries=$(ls -A /data)
if [ -z "$entries" ]; then
    test "$1" = false || exit 21
    if [ "$2" = true ]; then
        test "$(stat -c %u /data)" = 0 ||
            test "$(stat -c %u:%g /data)" = "$(id -u postgres):$(id -g postgres)" || exit 24
        chmod 0700 /data
        chown "$(id -u postgres):$(id -g postgres)" /data
    fi
else
    test -f /data/PG_VERSION && test ! -L /data/PG_VERSION &&
        test "$(cat /data/PG_VERSION)" = 16 && test -f /data/global/pg_control || exit 22
    owner=$(id -u postgres)
    test "$(stat -c %u /data)" = "$owner" || exit 23
    if [ "$2" = false ]; then
        # The image starts as root and would otherwise change ownership.
        mismatch=$(find /data ! -uid "$owner" -print -quit)
        test -z "$mismatch" || exit 23
    fi
fi
"""


def prepare_database(command: list[str], env: dict[str, str], directory: Path,
                     *, expected: bool, rootless: bool) -> None:
    if not directory.exists():
        if expected or rootless:
            raise ValueError(f"Database directory is missing: {directory}")
        return
    options = []
    mount = f"type=bind,source={directory},target=/data"
    if not rootless:
        try:
            if not expected and next(directory.iterdir(), None) is None:
                return
        except PermissionError:
            pass
        mount += ",readonly"
        # An existing :Z mount has its own MCS level. Inspect at that level
        # without relabeling a directory PostgreSQL may still be using.
        try:
            label = os.getxattr(directory, "security.selinux").decode().rstrip("\x00")
        except OSError as error:
            if error.errno not in {errno.ENODATA, errno.ENOTSUP}:
                raise
        else:
            options.extend(["--security-opt", "label=level:" + label.split(":", 3)[3]])
    result = subprocess.run([*command, "run", "--rm", "--network", "none", *options, "--mount", mount,
                             "--entrypoint", "sh", POSTGRES_IMAGE, "-ec", CHECK_DATABASE,
                             "check-database", str(expected).lower(), str(rootless).lower()],
                            env=env)
    if result.returncode == 21:
        raise ValueError(f"Expected an existing PostgreSQL database at {directory}")
    if result.returncode == 22:
        raise ValueError(f"Expected an empty directory or a PostgreSQL 16 cluster at {directory}")
    if result.returncode == 24:
        raise ValueError(database_preparation(directory))
    if result.returncode == 23:
        raise ValueError(f"Database ownership is incompatible with the selected Docker daemon: {directory}")
    if result.returncode:
        raise ValueError(f"Could not inspect or prepare PostgreSQL storage: {directory}")


STAGE_FILES = """
umask 077
temp=$(mktemp -d /stage/.incoming.XXXXXX)
trap 'rm -rf -- "$temp"' EXIT
tar -xf - -C "$temp"
for source in "$temp"/*; do
    name=${source##*/}
    if [ "$name" = POSTGRES_PASSWORD ]; then
        owner="$(id -u postgres):$(id -g postgres)"
    else
        owner="$1:$1"
    fi
    target="/stage/$name"
    chmod 0600 "$source"
    chown "$owner" "$source"
    if ! cmp -s "$source" "$target" ||
       [ "$(stat -c '%u:%g:%a' "$target")" != "$owner:600" ]; then
        mv -fT -- "$source" "$target"
    fi
done
"""


def stage_files(command: list[str], env: dict[str, str], directory: Path,
                files: dict[str, Path | None]) -> None:
    """Copy private inputs without changing originals or exposing values as arguments."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as stream:
        for name, path in files.items():
            info = tarfile.TarInfo(name)
            data = path.read_bytes() if path else b""
            info.size = len(data)
            info.mode = 0o600
            stream.addfile(info, io.BytesIO(data))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.getuid():
        raise ValueError(f"Unsafe rootless staging directory: {directory}")
    directory.chmod(0o700)
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = subprocess.run([*command, "run", "--rm", "-i", "--network", "none",
                                 "--mount", f"type=bind,source={directory},target=/stage",
                                 "--entrypoint", "sh", POSTGRES_IMAGE, "-ec", STAGE_FILES,
                                 "stage-files", APP_ID], env=env, input=archive.getvalue())
    if result.returncode:
        raise ValueError("Could not stage rootless configuration and secrets.")
