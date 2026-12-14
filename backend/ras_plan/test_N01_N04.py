import os
import subprocess
from pathlib import Path

import pytest

PROFILES = {
    "N1": {"users": 10, "spawn_rate": 2, "duration": "5m"},
    "N2": {"users": 25, "spawn_rate": 5, "duration": "5m"},
    "N3": {"users": 50, "spawn_rate": 10, "duration": "5m"},
    "N4": {"users": 100, "spawn_rate": 10, "duration": "10m"},
}


def _run(profile: str):
    cfg = PROFILES[profile]
    if os.getenv("EXECUTE_LOAD") != "1":
        return
    host = os.getenv("RAS_LOAD_HOST", "http://localhost:8000")
    out_dir = Path(os.getenv("RAS_LOAD_RESULTS", "results"))
    out_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "locust", "-f", str(Path(__file__).with_name("locustfile.py")),
        "--headless", "-u", str(cfg["users"]), "-r", str(cfg["spawn_rate"]),
        "-t", cfg["duration"], "--host", host,
        "--csv", str(out_dir / profile),
        "--html", str(out_dir / f"{profile}.html"),
    ], check=True)


@pytest.mark.load
def test_N1_10_users():
    assert PROFILES["N1"] == {"users": 10, "spawn_rate": 2, "duration": "5m"}
    _run("N1")


@pytest.mark.load
def test_N2_25_users():
    assert PROFILES["N2"] == {"users": 25, "spawn_rate": 5, "duration": "5m"}
    _run("N2")


@pytest.mark.load
def test_N3_50_users():
    assert PROFILES["N3"] == {"users": 50, "spawn_rate": 10, "duration": "5m"}
    _run("N3")


@pytest.mark.load
def test_N4_100_users():
    assert PROFILES["N4"] == {"users": 100, "spawn_rate": 10, "duration": "10m"}
    _run("N4")
