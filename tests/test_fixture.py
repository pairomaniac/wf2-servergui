import json
from pathlib import Path


def test_fixture_is_valid_json():
    path = Path(__file__).parent / "fixtures" / "server_config.scnf"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["net server config"][0]["game port"] == 30100
