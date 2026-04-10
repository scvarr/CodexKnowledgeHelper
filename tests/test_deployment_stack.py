from __future__ import annotations

from pathlib import Path
import unittest


class DeploymentStackTests(unittest.TestCase):
    def test_full_stack_files_exist(self) -> None:
        root = Path.cwd()
        self.assertTrue((root / "Dockerfile").is_file())
        self.assertTrue((root / "docker-compose.yml").is_file())
        self.assertTrue((root / "docker" / "postgres" / "init" / "00-bootstrap.sql").is_file())

    def test_compose_declares_full_stack_services(self) -> None:
        compose = (Path.cwd() / "docker-compose.yml").read_text(encoding="utf-8")

        self.assertIn("postgres_rag:", compose)
        self.assertIn("postgres_bootstrap:", compose)
        self.assertIn("knowledgehelper:", compose)
        self.assertIn("KNOWLEDGEHELPER_DB_DSN", compose)
        self.assertIn('GRAPH_RUNTIME_BACKEND: "postgres"', compose)
        self.assertIn('POSTGRES_DB: "${KNOWLEDGEHELPER_POSTGRES_DB:-project_memory}"', compose)
        self.assertIn('KNOWLEDGEHELPER_DB_DSN: "postgresql://rag:rag@postgres_rag:5432/project_memory"', compose)


if __name__ == "__main__":
    unittest.main()
