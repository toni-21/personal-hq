import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / "workflows" / "n8n"


def load(name: str) -> dict:
    return json.loads((WORKFLOWS / f"{name}.json").read_text())


def http_nodes(data: dict) -> list[dict]:
    return [
        node for node in data["nodes"] if node["type"] == "n8n-nodes-base.httpRequest"
    ]


class WorkflowTest(unittest.TestCase):
    def test_scheduled_urls_match_the_api(self) -> None:
        for name, path in (
            ("daily-briefing", "daily"),
            ("weekly-review", "weekly"),
            ("commitment-reminder", "reminders"),
        ):
            node = http_nodes(load(name))[0]
            self.assertEqual(
                node["parameters"]["url"], "={{ $env.HQ_API_URL }}/api/automation/" + path
            )
            names = {
                header["name"]
                for header in node["parameters"]["headerParameters"]["parameters"]
            }
            self.assertLessEqual({"Authorization", "Content-Type", "Origin", "X-HQ-Request"}, names)

    def test_failure_workflow_uses_a_real_expression(self) -> None:
        data = load("failure-alert")
        node = http_nodes(data)[0]
        self.assertEqual(data["id"], "hq-failure")
        self.assertEqual(
            node["parameters"]["url"],
            "={{ $env.HQ_API_URL }}/api/automation/failures",
        )
        body = node["parameters"]["jsonBody"]
        self.assertTrue(body.startswith("={{"))
        self.assertIn("JSON.stringify", body)
        self.assertIn("$json.workflow", body)
        self.assertIn("$json.execution", body)

    def test_error_workflow_is_assigned(self) -> None:
        for name in ("daily-briefing", "weekly-review", "commitment-reminder"):
            self.assertEqual(load(name)["settings"]["errorWorkflow"], "hq-failure")


if __name__ == "__main__":
    unittest.main()
