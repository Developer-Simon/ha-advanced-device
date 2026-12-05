from pathlib import Path


def test_no_homeassistant_import_in_core():
    root = Path(__file__).parents[2] / "custom_components/advanced_device/core"
    for f in root.glob("*.py"):
        assert "homeassistant" not in f.read_text(), f
