import unittest

from configure_openwebui_modes import DESCRIPTIONS, MODES, preset_payload, sync


class Fake:
    def __init__(self, models, base_ids):
        self.models = models
        self.base_ids = base_ids
        self.created = []

    def model(self, model_id):
        return self.models.get(model_id)

    def base_model_ids(self):
        return self.base_ids

    def create(self, payload):
        self.created.append(payload)
        self.models[payload["id"]] = payload


def template(model_id="personal-hq", base_model_id="deepseek/deepseek-v4.1-flash"):
    return {
        "id": model_id,
        "name": "Personal HQ",
        "base_model_id": base_model_id,
        "meta": {"description": "template", "toolIds": ["personal_hq"]},
        "params": {"temperature": 0.4},
    }


def world():
    return {
        "personal-hq": template(),
        "personal-hq-deep": template("personal-hq-deep", "openai/gpt-6-luna-pro"),
    }


BASE_IDS = {
    "google/gemini-3.1-flash-lite",
    "deepseek/deepseek-v4.1-flash",
    "openai/gpt-6-luna-pro",
}


class ModesTest(unittest.TestCase):
    def test_payload_changes_identity_and_keeps_config(self):
        source = template()
        payload = preset_payload(
            source, "hq-deep", "Deep Work", "openai/gpt-6-luna-pro"
        )
        self.assertEqual(payload["id"], "hq-deep")
        self.assertEqual(payload["name"], "Deep Work")
        self.assertEqual(payload["base_model_id"], "openai/gpt-6-luna-pro")
        self.assertEqual(
            payload["meta"]["description"], DESCRIPTIONS["hq-deep"]
        )
        self.assertEqual(payload["meta"]["toolIds"], source["meta"]["toolIds"])
        self.assertEqual(payload["params"], source["params"])
        self.assertEqual(source["id"], "personal-hq")

    def test_sync_skips_existing_presets(self):
        models = world()
        models["hq-economy"] = template("hq-economy")
        client = Fake(models, BASE_IDS)
        created = sync(client)
        self.assertNotIn("hq-economy", created)
        self.assertIn("hq-balanced", created)
        self.assertEqual(
            [payload["id"] for payload in client.created],
            ["hq-balanced", "hq-deep"],
        )

    def test_sync_fails_before_writing_when_a_base_model_is_missing(self):
        client = Fake(world(), {"deepseek/deepseek-v4.1-flash"})
        with self.assertRaises(RuntimeError):
            sync(client)
        self.assertEqual(client.created, [])

    def test_sync_fails_before_writing_when_a_template_is_missing(self):
        models = world()
        del models["personal-hq-deep"]
        client = Fake(models, BASE_IDS)
        with self.assertRaises(RuntimeError):
            sync(client)
        self.assertEqual(client.created, [])

    def test_dry_run_writes_nothing(self):
        client = Fake(world(), BASE_IDS)
        created = sync(client, dry_run=True)
        self.assertEqual(created, list(MODES))
        self.assertEqual(client.created, [])


if __name__ == "__main__":
    unittest.main()
