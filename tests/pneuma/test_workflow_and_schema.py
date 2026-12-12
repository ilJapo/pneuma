"""A00-T7: the CI workflow is valid YAML of the expected shape (it has NOT been run on GitHub);
the committed JSON Schema is in sync with pneuma.contracts."""

import dataclasses
import importlib.util
import json
from pathlib import Path

import pytest

import pneuma.contracts as c

ROOT = Path(__file__).resolve().parents[2]


def test_workflow_yaml_is_valid_and_has_no_gpu_job():
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "pneuma.yml").read_text(encoding="utf-8"))
    assert wf["name"] == "pneuma"
    assert True in wf or "on" in wf, "workflow needs a trigger"  # PyYAML reads the key `on` as True
    assert {"core", "live-nodes"} <= set(wf["jobs"])
    for name, job in wf["jobs"].items():
        assert job["runs-on"] == "ubuntu-latest", name  # no self-hosted / GPU runner
        assert all("steps" in job and isinstance(s, dict) for s in job["steps"])
    assert wf["jobs"]["live-nodes"].get("continue-on-error") is True


def _gen_schema():
    spec = importlib.util.spec_from_file_location("gen_schema", ROOT / "tools" / "pneuma" / "gen_schema.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_committed_schema_is_up_to_date():
    mod = _gen_schema()
    committed = json.loads((ROOT / "docs" / "pneuma" / "contracts.schema.json").read_text(encoding="utf-8"))
    assert committed == mod.build(), "run: python tools/pneuma/gen_schema.py"


def test_schema_covers_every_document_dataclass_and_field():
    schema = json.loads((ROOT / "docs" / "pneuma" / "contracts.schema.json").read_text(encoding="utf-8"))
    doc_types = [c.Fabric, c.Panel, c.Rib, c.Seam, c.Weld, c.Chamber, c.Gas, c.Pump, c.Valve, c.Leak,
                 c.Tether, c.Anchor, c.Collider, c.Scenario, c.WindSpec, c.Event, c.Transform3D,
                 c.EdgeRef, c.VertexRef, c.Design]  # fmt: skip
    for t in doc_types:
        assert t.__name__ in schema["$defs"], t.__name__
        assert set(schema["$defs"][t.__name__]["properties"]) == {f.name for f in dataclasses.fields(t)}
    assert "id" not in schema["$defs"]["Fabric"]["required"], "id comes from the map key"
