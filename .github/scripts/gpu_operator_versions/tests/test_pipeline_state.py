import json
import tempfile
import unittest
from pathlib import Path

from gpu_operator_versions.pipeline_state import (
    DELAYED_DRIVER_IMAGES,
    EFFECTIVE_OCP_VERSIONS,
    RAW_OCP_VERSIONS,
    STATE_SCHEMA_VERSION,
    load_delayed_state,
    load_ocp_state,
    raw_state_path,
    write_delayed_state,
    write_ocp_state,
)


class PipelineStateTests(unittest.TestCase):
    def test_ocp_state_round_trips_with_schema_and_required_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            raw_path = Path(directory) / "raw_ocp_versions.json"
            write_ocp_state(raw_path, RAW_OCP_VERSIONS, {"4.22": "4.22.23"})

            value = json.loads(raw_path.read_text())
            self.assertEqual(value["schema_version"], STATE_SCHEMA_VERSION)
            self.assertEqual(value["state_type"], RAW_OCP_VERSIONS)
            self.assertEqual(value["ocp_versions"], {"4.22": "4.22.23"})
            self.assertEqual(load_ocp_state(raw_path, RAW_OCP_VERSIONS), {"4.22": "4.22.23"})

    def test_delayed_state_round_trips_and_preserves_issue_report_fields(self):
        delayed = [{
            "ocp_minor": "4.22",
            "raw_ocp_patch": "4.22.23",
            "kernel_version": "5.14.0",
            "rhel_version": "9.6",
            "os_stream": "rhel-coreos",
            "gpu_repository": "nvidia/gpu-driver-rhel9",
            "driver_versions": [],
        }]
        with tempfile.TemporaryDirectory() as directory:
            delayed_path = Path(directory) / "delayed_driver_images.json"
            write_delayed_state(delayed_path, "amd64", delayed)

            value = json.loads(delayed_path.read_text())
            self.assertEqual(value["schema_version"], STATE_SCHEMA_VERSION)
            self.assertEqual(value["state_type"], DELAYED_DRIVER_IMAGES)
            self.assertEqual(load_delayed_state(delayed_path), ("amd64", delayed))

    def test_missing_required_fields_and_wrong_state_type_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "effective_ocp_versions.json"
            path.write_text(json.dumps({
                "schema_version": STATE_SCHEMA_VERSION,
                "state_type": EFFECTIVE_OCP_VERSIONS,
            }))

            with self.assertRaisesRegex(ValueError, "missing required ocp_versions"):
                load_ocp_state(path, EFFECTIVE_OCP_VERSIONS)
            with self.assertRaisesRegex(ValueError, "state must have state_type"):
                load_ocp_state(path, RAW_OCP_VERSIONS)

    def test_invalid_ocp_map_and_schema_version_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw_ocp_versions.json"
            state = {
                "schema_version": 2,
                "state_type": RAW_OCP_VERSIONS,
                "ocp_versions": {"4.22": 23},
            }
            path.write_text(json.dumps(state))

            with self.assertRaisesRegex(ValueError, "unsupported state schema_version"):
                load_ocp_state(path, RAW_OCP_VERSIONS)

            state["schema_version"] = 1
            path.write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "map minor strings to patch strings"):
                load_ocp_state(path, RAW_OCP_VERSIONS)

    def test_delayed_items_require_expected_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "delayed_driver_images.json"
            path.write_text(json.dumps({
                "schema_version": STATE_SCHEMA_VERSION,
                "state_type": DELAYED_DRIVER_IMAGES,
                "architecture": "amd64",
                "delayed": [{}],
            }))

            with self.assertRaisesRegex(ValueError, "delayed item missing required fields"):
                load_delayed_state(path)

    def test_atomic_write_does_not_leave_a_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            effective_path = Path(directory) / "effective_ocp_versions.json"
            write_ocp_state(effective_path, EFFECTIVE_OCP_VERSIONS, {})
            write_ocp_state(effective_path, EFFECTIVE_OCP_VERSIONS, {"4.22": "4.22.23"})

            self.assertEqual(sorted(path.name for path in effective_path.parent.iterdir()), [
                "effective_ocp_versions.json",
            ])
            self.assertEqual(
                raw_state_path(effective_path).name,
                "raw_ocp_versions.json",
            )


if __name__ == "__main__":
    unittest.main()
