"""Package archive extracts as lazy scripts for both Pages and file:// previews."""
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

from . import network_mqtt, network_shared


def build(site):
    source = Path(__file__).parent
    copyfile("simulation_results/runs.csv", site / "early-runs.csv")
    for name in ("network.js", "network.css"):
        copyfile(source / name, site / name)
    with TemporaryDirectory() as temporary:
        root = Path(temporary)
        network_mqtt.build(root)
        network_shared.build(root)
        # Classic scripts permit offline playback without cross-origin file fetches.
        for file in (root / "network-data").rglob("*.json"):
            relative = file.relative_to(root)
            key = relative.relative_to("network-data").with_suffix("").as_posix()
            dest = (site / relative).with_suffix(".js")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("window.allerlinkData[" + json.dumps(key) + "]=" +
                            file.read_text(encoding="utf8") + ";\n", encoding="utf8")
    return (source / "network.html").read_text(encoding="utf8")
