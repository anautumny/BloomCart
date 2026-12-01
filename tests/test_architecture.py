"""Keep presentation, server infrastructure and shared domain rules separate."""
import ast
from pathlib import Path
import unittest

from bloomcart.config.settings import ROOT


class ArchitectureTests(unittest.TestCase):
    def imports(self, directory):
        for path in (ROOT / "bloomcart" / directory).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    yield path, node.module
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        yield path, alias.name

    def test_frontend_uses_state_and_public_contracts_without_direct_persistence(self):
        for path, module in self.imports("frontend"):
            with self.subTest(path=path.name, module=module):
                if module.startswith("bloomcart.backend"):
                    self.assertIn(module, {"bloomcart.backend.state", "bloomcart.backend.gift_state"})
                self.assertNotIn(module.split(".")[0], {"firebase_admin", "sqlite3"})

    def test_domain_has_no_ui_or_database_dependencies(self):
        for path, module in self.imports("domain"):
            with self.subTest(path=path.name, module=module):
                self.assertFalse(module.startswith(("bloomcart.backend", "bloomcart.frontend")))
                self.assertNotIn(module.split(".")[0], {"reflex", "firebase_admin", "sqlite3"})

    def test_server_does_not_import_screen_implementations(self):
        for path, module in self.imports("backend"):
            with self.subTest(path=path.name, module=module):
                self.assertFalse(module.startswith("bloomcart.frontend"))

    def test_repository_paths_survive_nested_configuration(self):
        self.assertEqual(ROOT, Path(__file__).resolve().parents[1])
        self.assertTrue((ROOT / "assets/styles.css").is_file())
        self.assertTrue((ROOT / "rxconfig.py").is_file())
