"""Exercise compatibility collection without depending on local hardware."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("node-exporter-compat-metrics")


class CompatMetricsTest(unittest.TestCase):
    def collect(self, sensor_mode="valid", stat_fails=False):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            commands = root / "bin"
            commands.mkdir()
            mocks = {
                "stat": "exit 1" if stat_fails else "echo '1024 1000 400 300'",
                "cat": '''
case "$1" in
    */capacity) [ "$SENSOR_MODE" = valid ] && echo 8 || exit 1 ;;
    */temp) [ "$SENSOR_MODE" = valid ] && echo 282 || echo invalid ;;
    */voltage_now) [ "$SENSOR_MODE" = valid ] && echo 3736000 || exit 1 ;;
    */status) [ "$SENSOR_MODE" = valid ] && echo Discharging || exit 1 ;;
    *) exit 1 ;;
esac
''',
            }
            for name, body in mocks.items():
                target = commands / name
                target.write_text("#!/bin/sh\n" + body + "\n")
                target.chmod(0o755)
            output = root / "tablet-compat.prom"
            output.write_text("previous sample\n")
            result = subprocess.run(
                ["sh", str(SCRIPT)],
                env=os.environ | {
                    "PATH": str(commands) + ":" + os.environ["PATH"],
                    "TEXTFILE_DIRECTORY": str(root),
                    "SENSOR_MODE": sensor_mode,
                },
                capture_output=True, text=True,
            )
            return result, output.read_text(), list(root.glob(".tablet-compat.*"))

    def test_units_and_reserved_blocks(self):
        result, text, leftovers = self.collect()
        self.assertEqual(result.returncode, 0, result.stderr)
        for sample in (
            "tablet_root_filesystem_size_bytes 1024000",
            "tablet_root_filesystem_free_bytes 409600",
            "tablet_root_filesystem_avail_bytes 307200",
            "tablet_battery_capacity_percent 8",
            "tablet_battery_temperature_celsius 28.2",
            "tablet_battery_voltage_volts 3.736",
            'tablet_battery_status_info{status="Discharging"} 1',
        ):
            self.assertIn(sample, text)
        self.assertNotIn("current", text)
        self.assertEqual(leftovers, [])

    def test_missing_sensors_are_absent_not_zero(self):
        result, text, _ = self.collect(sensor_mode="missing")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("tablet_battery_", text)
        self.assertIn("tablet_root_filesystem_size_bytes", text)

    def test_failure_preserves_previous_sample(self):
        result, text, leftovers = self.collect(stat_fails=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(text, "previous sample\n")
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
