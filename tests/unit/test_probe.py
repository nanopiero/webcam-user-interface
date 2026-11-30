import json
from collections import Counter

from webcam_ui.ingestion.probe import ProbeReport


def test_probe_report_serializes_received_observation_counts():
    report = ProbeReport(
        tls_verified=True,
        mqtt_connected=True,
        granted_subscription_qos=[1, 1],
        counts=Counter({"messages": 3, "snow": 2, "visibility": 1, "qos_0": 3}),
        latest_observation_times={"snow": "2026-11-17T10:00:00+00:00"},
    )
    decoded = json.loads(json.dumps(report.as_dict()))
    assert decoded["counts"] == {"messages": 3, "snow": 2, "visibility": 1, "qos_0": 3}
    assert decoded["tls_verified"] and decoded["mqtt_connected"]
    assert decoded["production_rows_written"] == 0
    assert report.counts["messages"] == 3


def test_failed_connection_report_is_serializable_without_messages():
    report = ProbeReport(error="ConnectionRefusedError")
    decoded = json.loads(json.dumps(report.as_dict()))
    assert decoded["counts"] == {}
    assert decoded["error"] == "ConnectionRefusedError"
    assert not decoded["mqtt_connected"]


def test_cli_probe_paths_preserve_legacy_and_explicit_overrides(monkeypatch, tmp_path):
    from importlib import import_module
    from pathlib import Path

    from webcam_ui.cli import main

    module = import_module("webcam_ui.ingestion.probe")
    calls = []

    def probe(settings, filters, *, credentials_file, ca_file, **kwargs):
        calls.append((credentials_file or settings.credentials_file, ca_file or settings.ca_file))
        return module.ProbeReport()

    monkeypatch.setattr(module, "probe", probe)
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config" / "backend.toml"
    config.parent.mkdir()
    legacy = '[mqtt]\ncredentials_file = "old-auth"\nca_file = "old-ca"\n'
    config.write_text(legacy)
    command = ["--config", str(config), "probe"]
    assert main(command) == 1
    assert calls[-1] == (config.parent / "old-auth", config.parent / "old-ca")
    config.write_text(legacy + 'host_credentials_file = "host-auth"\nhost_ca_file = "/host-ca"\n')
    assert main(command) == 1
    assert calls[-1] == (tmp_path / "host-auth", Path("/host-ca"))
    assert main([*command, "--credentials-file", "cli-auth", "--ca-file", "cli-ca"]) == 1
    assert calls[-1] == (Path("cli-auth"), Path("cli-ca"))
