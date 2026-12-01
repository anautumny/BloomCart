"""Render deployment rejects localhost and keeps admin keys out of frontend builds."""
from pathlib import Path
import unittest
from bloomcart.config.deployment import render_environment, https_origin


class DeploymentTests(unittest.TestCase):
    def config(self):
        return {"RENDER_EXTERNAL_URL": "https://flowers.onrender.com", "FIREBASE_PROJECT_ID": "test-project",
            "FIREBASE_API_KEY": "test-public-config", "GOOGLE_APPLICATION_CREDENTIALS": "/etc/secrets/firebase-service-account.json"}

    def test_public_export_has_same_origin_and_no_admin_key(self):
        source = self.config()
        env = render_environment(source)
        self.assertEqual(env["BLOOMCART_API_URL"], source["RENDER_EXTERNAL_URL"])
        self.assertEqual(env["BLOOMCART_PUBLIC_URL"], source["RENDER_EXTERNAL_URL"])
        self.assertEqual(env["BLOOMCART_BACKEND"], "firebase")
        self.assertEqual(env["GOOGLE_APPLICATION_CREDENTIALS"], "")
        self.assertTrue(source["GOOGLE_APPLICATION_CREDENTIALS"])

    def test_public_export_requires_valid_host_and_public_firebase_config(self):
        for key in ("RENDER_EXTERNAL_URL", "FIREBASE_PROJECT_ID", "FIREBASE_API_KEY"):
            source = self.config()
            source.pop(key)
            with self.subTest(key=key), self.assertRaises(ValueError):
                render_environment(source)
        for value in ("http://localhost:8001", "https://user:password@shop.example", "https://shop.example/path", "https://shop.example?token=abc"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                https_origin(value)

    def test_runtime_requires_credentials_and_serves_prebuilt_frontend_in_one_process(self):
        config = {**self.config(), "PORT": "10000"}
        env = render_environment(config, runtime=True)
        self.assertEqual(env["PORT"], "10000")
        self.assertEqual(env["__REFLEX_MOUNT_FRONTEND_COMPILED_APP"], "true")
        self.assertEqual(env["__REFLEX_SKIP_COMPILE"], "true")
        self.assertEqual(env["WEB_CONCURRENCY"], "1")
        self.assertEqual(env["GOOGLE_APPLICATION_CREDENTIALS"], config["GOOGLE_APPLICATION_CREDENTIALS"])
        config.pop("GOOGLE_APPLICATION_CREDENTIALS")
        with self.assertRaises(ValueError):
            render_environment(config, runtime=True)

    def test_custom_domain_overrides_render_url_and_invalid_ports_are_rejected(self):
        env = render_environment({**self.config(), "BLOOMCART_PUBLIC_URL": "https://shop.example/"})
        self.assertEqual(env["BLOOMCART_API_URL"], "https://shop.example")
        for port in ("0", "65536", "invalid"):
            with self.subTest(port=port), self.assertRaises(ValueError):
                render_environment({**self.config(), "PORT": port}, runtime=True)

    def test_docker_source_allowlist_excludes_local_secrets_and_generated_files(self):
        root = Path(__file__).resolve().parent.parent
        rules = (root / ".dockerignore").read_text().splitlines()
        self.assertIn("**", rules)
        self.assertIn("**/*firebase-adminsdk*.json", rules)
        self.assertNotIn("!.env", rules)
        docker = (root / "Dockerfile").read_text()
        self.assertNotIn("ARG GOOGLE_APPLICATION_CREDENTIALS", docker)
        self.assertNotIn("COPY . .", docker)
