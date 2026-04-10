from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import uuid


SCRIPT_PATH = Path.cwd() / "scaffold_templates" / "codex-bootstrap" / "scripts" / "bootstrap_workspace.py"
HELPER_SCRIPT_PATH = Path.cwd() / "scaffold_templates" / "codex-bootstrap" / "scripts" / "rehydrate_from_projection.py"


class BootstrapWorkspaceTests(unittest.TestCase):
    def make_root(self, name: str) -> Path:
        root = Path.cwd() / "tests" / f"_tmp_{name}"
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        return root

    def run_script(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python", str(SCRIPT_PATH), *args],
            cwd=Path.cwd(),
            check=check,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def run_helper(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["python", str(HELPER_SCRIPT_PATH), *args],
            cwd=Path.cwd(),
            check=check,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def write_projection(self, root: Path, name: str, projection: dict) -> Path:
        path = root / name
        path.write_text(json.dumps(projection, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def load_script_module(self):
        module_name = f"bootstrap_workspace_test_{uuid.uuid4().hex}"
        spec = importlib.util.spec_from_file_location(module_name, SCRIPT_PATH)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        script_dir = str(SCRIPT_PATH.parent.resolve())
        if script_dir not in sys.path:
            sys.path.insert(0, script_dir)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
        return module

    def test_rehydrate_materializes_local_projection_from_json(self) -> None:
        root = self.make_root("bootstrap_rehydrate")
        projection = {
            "project_id": "proj-sample",
            "bootstrap_mode": "rehydrate",
            "active_task": "05_backlog/014.md",
            "active_constraints": ["Keep the workspace minimal."],
            "current_focus": "Finish the active task.",
            "active_adr": "03_decisions/002.md",
            "materialize": {
                "core_files": [
                    "AGENTS.md",
                    "README_AI.md",
                    "ai/context/project_memory_manifest.md",
                    "ai/context/next_steps.md",
                    "ai/artifacts/RepoMap.md",
                ]
            },
            "last_sync": "20260407-101500",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }

        self.run_script("--root", str(root), "rehydrate", "--projection-json", json.dumps(projection))

        manifest = (root / "ai" / "context" / "project_memory_manifest.md").read_text(encoding="utf-8")
        active_task = (root / "ai" / "tasks" / "items" / "ACTIVE.md").read_text(encoding="utf-8")
        active_adr = (root / "ai" / "adr" / "ACTIVE.md").read_text(encoding="utf-8")

        self.assertIn("- ProjectId: `proj-sample`", manifest)
        self.assertIn("- ActiveTask: `05_backlog/014.md`", manifest)
        self.assertIn("`05_backlog/014.md`", active_task)
        self.assertIn("`03_decisions/002.md`", active_adr)

    def test_sync_writes_canonical_bootstrap_projection_bundle(self) -> None:
        root = self.make_root("bootstrap_sync")
        projection = {
            "project_id": "proj-sync",
            "bootstrap_mode": "rehydrate",
            "active_task": "05_backlog/001.md",
            "active_constraints": ["Use KB-first sync."],
            "current_focus": "Prepare a minimal sync unit.",
            "active_adr": "",
            "materialize": {"core_files": ["AGENTS.md"]},
            "last_sync": "20260407-101500",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }
        output_path = root / "bundle.md"

        self.run_script("--root", str(root), "rehydrate", "--projection-json", json.dumps(projection))
        self.run_script("--root", str(root), "sync", "--project-id", "proj-sync", "--output", str(output_path))

        bundle = output_path.read_text(encoding="utf-8")

        self.assertIn("# FILE: 09_bootstrap_projection/manifest.md", bundle)
        self.assertIn("# FILE: 09_bootstrap_projection/active_task.md", bundle)
        self.assertNotIn("# FILE: ai/context/project_memory_manifest.md", bundle)

    def test_sync_fails_on_manifest_project_id_mismatch(self) -> None:
        root = self.make_root("bootstrap_sync_project_id_mismatch")
        projection = {
            "project_id": "proj-a",
            "bootstrap_mode": "rehydrate",
            "active_task": "05_backlog/001.md",
            "active_constraints": ["Use KB-first sync."],
            "current_focus": "Prepare a minimal sync unit.",
            "active_adr": "",
            "materialize": {"core_files": ["AGENTS.md"]},
            "last_sync": "20260407-101500",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }
        output_path = root / "bundle.md"

        self.run_script("--root", str(root), "rehydrate", "--projection-json", json.dumps(projection))
        result = self.run_script(
            "--root",
            str(root),
            "sync",
            "--project-id",
            "proj-b",
            "--output",
            str(output_path),
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ProjectId mismatch", result.stdout)

    def test_rehydrate_without_active_task_writes_todo_active_index(self) -> None:
        root = self.make_root("bootstrap_rehydrate_no_active_task")
        projection = {
            "project_id": "proj-no-active",
            "bootstrap_mode": "rehydrate",
            "active_task": "",
            "active_constraints": ["Keep the workspace minimal."],
            "current_focus": "Finish the active task.",
            "active_adr": "",
            "materialize": {"core_files": ["AGENTS.md"]},
            "last_sync": "20260407-101500",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }

        self.run_script("--root", str(root), "rehydrate", "--projection-json", json.dumps(projection))

        active_index = (root / "ai" / "tasks" / "active.md").read_text(encoding="utf-8")
        self.assertFalse((root / "ai" / "tasks" / "items" / "ACTIVE.md").exists())
        self.assertIn("- TODO", active_index)
        self.assertNotIn("[ACTIVE](items/ACTIVE.md)", active_index)

    def test_validate_bundle_rejects_free_form_graph_relations(self) -> None:
        root = self.make_root("bootstrap_validate_graph_invalid")
        bundle_path = root / "bundle.md"
        bundle_path.write_text(
            "# FILE: graph_relations.md\n"
            "# Graph Relations\n\n"
            "task-001 -> implements -> component-001\n",
            encoding="utf-8",
        )

        result = self.run_script(
            "--root",
            str(root),
            "validate-bundle",
            "--project-id",
            "proj-validate",
            "--bundle-file",
            str(bundle_path),
            check=False,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("graph_relations requires structured records with Source/Relation/Target", result.stdout)

    def test_validate_bundle_accepts_bootstrap_sync_bundle(self) -> None:
        root = self.make_root("bootstrap_validate_bootstrap_bundle")
        projection = {
            "project_id": "proj-sync",
            "bootstrap_mode": "rehydrate",
            "active_task": "05_backlog/001.md",
            "active_constraints": ["Use KB-first sync."],
            "current_focus": "Prepare a minimal sync unit.",
            "active_adr": "",
            "materialize": {"core_files": ["AGENTS.md"]},
            "last_sync": "20260407-101500",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }
        output_path = root / "bundle.md"

        self.run_script("--root", str(root), "rehydrate", "--projection-json", json.dumps(projection))
        self.run_script("--root", str(root), "sync", "--project-id", "proj-sync", "--output", str(output_path))
        result = self.run_script(
            "--root",
            str(root),
            "validate-bundle",
            "--project-id",
            "proj-sync",
            "--bundle-file",
            str(output_path),
        )

        self.assertEqual(result.returncode, 0)
        self.assertIn("[OK] Bundle preflight validation passed for project `proj-sync`.", result.stdout)

    def test_validate_bundle_accepts_structured_graph_records(self) -> None:
        root = self.make_root("bootstrap_validate_graph_structured")
        bundle_path = root / "bundle.md"
        bundle_path.write_text(
            "# FILE: 00_project.md\n"
            "# Project\n\n"
            "## Title\n\nStructured Graph\n\n"
            "# FILE: graph_entities/001.md\n"
            "## [entity-task-001] Sync task\n"
            "- Type: task\n\n"
            "Tracks sync.\n\n"
            "# FILE: graph_entities/002.md\n"
            "## [entity-component-001] Adapter\n"
            "- Type: component\n\n"
            "Bundle adapter.\n\n"
            "# FILE: graph_relations/001.md\n"
            "## [rel-001]\n"
            "- Source: entity-task-001\n"
            "- Relation: implements\n"
            "- Target: entity-component-001\n\n"
            "Task implements adapter.\n",
            encoding="utf-8",
        )

        result = self.run_script(
            "--root",
            str(root),
            "validate-bundle",
            "--project-id",
            "proj-validate",
            "--bundle-file",
            str(bundle_path),
        )

        self.assertEqual(result.returncode, 0)
        self.assertIn("[OK] Bundle preflight validation passed for project `proj-validate`.", result.stdout)

    def test_rehydrate_helper_materializes_projection_from_file(self) -> None:
        root = self.make_root("helper_rehydrate")
        projection = {
            "project_id": "proj-helper",
            "bootstrap_mode": "rehydrate",
            "active_task": "05_backlog/100.md",
            "active_constraints": ["Keep the projection focused."],
            "current_focus": "Resume the active task.",
            "active_adr": "03_decisions/010.md",
            "materialize": {
                "core_files": [
                    "AGENTS.md",
                    "README_AI.md",
                    "ai/context/project_memory_manifest.md",
                    "ai/context/next_steps.md",
                    "ai/artifacts/RepoMap.md",
                ]
            },
            "last_sync": "20260407-111111",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }
        projection_path = self.write_projection(root, "projection.json", projection)

        result = self.run_helper("--root", str(root), "--projection-file", str(projection_path))

        manifest = (root / "ai" / "context" / "project_memory_manifest.md").read_text(encoding="utf-8")
        next_steps = (root / "ai" / "context" / "next_steps.md").read_text(encoding="utf-8")
        active_task = (root / "ai" / "tasks" / "items" / "ACTIVE.md").read_text(encoding="utf-8")
        active_adr = (root / "ai" / "adr" / "ACTIVE.md").read_text(encoding="utf-8")

        self.assertEqual(result.returncode, 0)
        self.assertIn("[OK] Rehydrated local projection for proj-helper", result.stdout)
        self.assertIn("- ProjectId: `proj-helper`", manifest)
        self.assertIn("# Next Steps", next_steps)
        self.assertIn("`05_backlog/100.md`", active_task)
        self.assertIn("`03_decisions/010.md`", active_adr)

    def test_rehydrate_helper_fails_for_missing_projection_file(self) -> None:
        root = self.make_root("helper_missing_file")
        missing = root / "missing.json"

        result = self.run_helper("--root", str(root), "--projection-file", str(missing), check=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR] Projection file does not exist:", result.stdout)

    def test_rehydrate_helper_fails_for_invalid_json(self) -> None:
        root = self.make_root("helper_invalid_json")
        projection_path = root / "projection.json"
        projection_path.write_text("{ invalid", encoding="utf-8")

        result = self.run_helper("--root", str(root), "--projection-file", str(projection_path), check=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR] Invalid projection JSON:", result.stdout)

    def test_rehydrate_helper_fails_for_missing_required_fields(self) -> None:
        root = self.make_root("helper_missing_fields")
        projection_path = self.write_projection(
            root,
            "projection.json",
            {
                "project_id": "proj-helper",
                "bootstrap_mode": "rehydrate",
            },
        )

        result = self.run_helper("--root", str(root), "--projection-file", str(projection_path), check=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR] Projection payload is missing required fields:", result.stdout)
        self.assertIn("active_task", result.stdout)

    def test_rehydrate_helper_fails_for_unsupported_bootstrap_mode(self) -> None:
        root = self.make_root("helper_wrong_mode")
        projection_path = self.write_projection(
            root,
            "projection.json",
            {
                "project_id": "proj-helper",
                "bootstrap_mode": "cold_start",
                "active_task": "",
                "active_constraints": [],
                "current_focus": "",
                "active_adr": "",
                "materialize": {},
                "last_sync": "not_captured",
                "source_of_truth": {
                    "long_term_memory": "PostgreSQL project_memory",
                    "local_workspace": "execution snapshot",
                },
            },
        )

        result = self.run_helper("--root", str(root), "--projection-file", str(projection_path), check=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR] Projection payload has unsupported bootstrap_mode `cold_start`", result.stdout)

    def test_rehydrate_helper_matches_direct_rehydrate_output(self) -> None:
        helper_root = self.make_root("helper_contract_helper")
        direct_root = self.make_root("helper_contract_direct")
        projection = {
            "project_id": "proj-contract",
            "bootstrap_mode": "rehydrate",
            "active_task": "05_backlog/123.md",
            "active_constraints": ["Stay minimal."],
            "current_focus": "Resume implementation.",
            "active_adr": "03_decisions/123.md",
            "materialize": {
                "core_files": [
                    "AGENTS.md",
                    "README_AI.md",
                    "ai/context/project_memory_manifest.md",
                    "ai/context/next_steps.md",
                    "ai/artifacts/RepoMap.md",
                ]
            },
            "last_sync": "20260407-121212",
            "source_of_truth": {
                "long_term_memory": "PostgreSQL project_memory",
                "local_workspace": "execution snapshot",
            },
        }
        helper_projection = self.write_projection(helper_root, "projection.json", projection)
        direct_projection = self.write_projection(direct_root, "projection.json", projection)

        helper_result = self.run_helper("--root", str(helper_root), "--projection-file", str(helper_projection))
        direct_result = self.run_script("--root", str(direct_root), "rehydrate", "--projection-file", str(direct_projection))

        self.assertEqual(helper_result.returncode, 0)
        self.assertEqual(direct_result.returncode, 0)
        self.assertEqual(
            (helper_root / "ai" / "context" / "project_memory_manifest.md").read_text(encoding="utf-8"),
            (direct_root / "ai" / "context" / "project_memory_manifest.md").read_text(encoding="utf-8"),
        )
        self.assertEqual(
            (helper_root / "ai" / "tasks" / "items" / "ACTIVE.md").read_text(encoding="utf-8"),
            (direct_root / "ai" / "tasks" / "items" / "ACTIVE.md").read_text(encoding="utf-8"),
        )
        self.assertEqual(
            (helper_root / "ai" / "adr" / "ACTIVE.md").read_text(encoding="utf-8"),
            (direct_root / "ai" / "adr" / "ACTIVE.md").read_text(encoding="utf-8"),
        )

    def test_drop_project_defaults_to_dry_run(self) -> None:
        module = self.load_script_module()
        fake_payload = {
            "project_id": "proj-test",
            "dry_run": True,
            "applied": False,
            "planned_actions": ["delete_db_project:proj-test"],
            "report": {
                "project": {"exists": True},
                "projection": {"exists": True},
                "lightrag": {"doc_ids": ["doc-1"], "entity_names": ["proj-test::__root__"]},
            },
        }

        with patch.object(module, "_drop_project_payload", return_value=fake_payload) as mocked:
            code = module._handle_drop_project(
                project_id="proj-test",
                execute=False,
                delete_projection=True,
                delete_lightrag=True,
            )

        self.assertEqual(code, 0)
        mocked.assert_called_once_with(
            project_id="proj-test",
            dry_run=True,
            delete_projection=True,
            delete_lightrag=True,
        )

    def test_drop_project_execute_switches_to_destructive_mode(self) -> None:
        module = self.load_script_module()
        fake_payload = {
            "project_id": "proj-test",
            "dry_run": False,
            "applied": True,
            "planned_actions": ["delete_db_project:proj-test"],
            "deleted_projection_files_count": 3,
            "deleted_doc_ids": ["doc-1"],
            "deleted_entities": ["proj-test::__root__"],
            "report": {
                "project": {"exists": True},
                "projection": {"exists": True},
                "lightrag": {"doc_ids": ["doc-1"], "entity_names": ["proj-test::__root__"]},
            },
        }

        with patch.object(module, "_drop_project_payload", return_value=fake_payload) as mocked:
            code = module._handle_drop_project(
                project_id="proj-test",
                execute=True,
                delete_projection=True,
                delete_lightrag=True,
            )

        self.assertEqual(code, 0)
        mocked.assert_called_once_with(
            project_id="proj-test",
            dry_run=False,
            delete_projection=True,
            delete_lightrag=True,
        )

    def test_drop_project_supports_keep_flags(self) -> None:
        module = self.load_script_module()
        with patch("sys.argv", ["bootstrap_workspace.py", "drop-project", "--project-id", "proj-test", "--keep-projection", "--keep-lightrag"]):
            args = module.parse_args()

        self.assertEqual(args.command, "drop-project")
        self.assertFalse(args.execute)
        self.assertFalse(args.delete_projection)
        self.assertFalse(args.delete_lightrag)

    def test_drop_project_fails_for_invalid_project_id(self) -> None:
        root = self.make_root("drop_project_invalid")
        result = self.run_script("--root", str(root), "drop-project", "--project-id", "../bad", check=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[ERROR] drop-project failed:", result.stdout)

    def test_docs_reference_file_first_rehydrate_helper(self) -> None:
        readme = (Path.cwd() / "README.md").read_text(encoding="utf-8")
        docs_index = (Path.cwd() / "docs" / "README.md").read_text(encoding="utf-8")
        external = (Path.cwd() / "docs" / "05-use-from-external-projects.md").read_text(encoding="utf-8")
        lifecycle = (Path.cwd() / "docs" / "07-project-lifecycle.md").read_text(encoding="utf-8")
        branch_workflow = (Path.cwd() / "docs" / "08-branch-workflow.md").read_text(encoding="utf-8")
        onboarding = (Path.cwd() / "docs" / "09-external-project-onboarding.md").read_text(encoding="utf-8")
        docker_doc = (Path.cwd() / "docs" / "10-docker-deployment.md").read_text(encoding="utf-8")
        workflow = (
            Path.cwd() / "scaffold_templates" / "codex-bootstrap" / "docs" / "AI_WORKFLOW.md"
        ).read_text(encoding="utf-8")
        scaffold_readme = (
            Path.cwd() / "scaffold_templates" / "codex-bootstrap" / "README_AI.md"
        ).read_text(encoding="utf-8")
        prompt_template = (
            Path.cwd()
            / "scaffold_templates"
            / "codex-bootstrap"
            / "ai"
            / "prompts"
            / "rehydrate_from_kb_template.md"
        ).read_text(encoding="utf-8")
        sync_prompt_template = (
            Path.cwd()
            / "scaffold_templates"
            / "codex-bootstrap"
            / "ai"
            / "prompts"
            / "sync_after_meaningful_step_template.md"
        ).read_text(encoding="utf-8")
        update_doc = (Path.cwd() / "docs" / "04-update-knowledge-base.md").read_text(encoding="utf-8")
        quickstart = (
            Path.cwd()
            / "scaffold_templates"
            / "codex-bootstrap"
            / "docs"
            / "EXTERNAL_CODEX_QUICKSTART.md"
        ).read_text(encoding="utf-8")

        self.assertIn("PostgreSQL stores canonical project truth", readme)
        self.assertIn("knowledge_base/{project_id}` stores a generated markdown projection", readme)
        self.assertIn("kb_drop_project(..., dry_run=true)", readme)
        self.assertIn("docs/07-project-lifecycle.md", readme)
        self.assertIn("docs/08-branch-workflow.md", readme)
        self.assertIn("docs/09-external-project-onboarding.md", readme)
        self.assertIn("docs/10-docker-deployment.md", readme)
        self.assertNotIn("knowledge_base/{project_id} stores source of truth", readme)
        self.assertIn("Project lifecycle and recovery", docs_index)
        self.assertIn("Branch workflow", docs_index)
        self.assertIn("External project onboarding", docs_index)
        self.assertIn("Docker deployment", docs_index)
        self.assertIn("rehydrate_from_projection.py", readme)
        self.assertIn(".codex/tmp/proj-my-game-bootstrap-projection.json", readme)
        self.assertIn("rehydrate_from_projection.py --projection-file", external)
        self.assertIn("kb_project_readiness(project_id)", workflow)
        self.assertIn(".codex/tmp/proj-my-game-bootstrap-projection.json", scaffold_readme)
        self.assertIn("sync_after_meaningful_step_template.md", scaffold_readme)
        self.assertIn("EXTERNAL_CODEX_QUICKSTART.md", scaffold_readme)
        self.assertIn("knowledge_base/{project_id}` является generated projection", scaffold_readme)
        self.assertIn("kb_bootstrap_projection(project_id=\"<project_id>\")", prompt_template)
        self.assertIn("kb_project_readiness(project_id=\"<project_id>\")", prompt_template)
        self.assertIn(".codex/tmp/<project_id>-bootstrap-projection.json", prompt_template)
        self.assertIn("python scripts/rehydrate_from_projection.py --projection-file", prompt_template)
        self.assertIn("python scripts/bootstrap_workspace.py sync --project-id", sync_prompt_template)
        self.assertIn("python scripts/bootstrap_workspace.py validate-bundle --project-id", sync_prompt_template)
        self.assertIn("kb_apply_update_bundle(project_id=\"<project_id>\"", sync_prompt_template)
        self.assertIn("python scripts/bootstrap_workspace.py prune", sync_prompt_template)
        self.assertIn("kb_apply_update_bundle(project_id=\"...\", bundle_text=", update_doc)
        self.assertIn("rehydrate -> work -> sync -> validate -> apply -> prune", quickstart)
        self.assertIn("rehydrate_from_kb_template.md", quickstart)
        self.assertIn("sync_after_meaningful_step_template.md", quickstart)
        self.assertIn("rehydrate_from_projection.py --projection-file", quickstart)
        self.assertIn("bootstrap_workspace.py validate-bundle --project-id", quickstart)
        self.assertIn("bootstrap_workspace.py prune", quickstart)
        self.assertIn("bootstrap_workspace.py drop-project --project-id", quickstart)
        self.assertIn("kb_project_readiness(project_id=\"proj-my-game\")", quickstart)
        self.assertIn("Main Tools", lifecycle)
        self.assertIn("kb_create_project", lifecycle)
        self.assertIn("kb_import_project", lifecycle)
        self.assertIn("kb_rebuild_project_projection", lifecycle)
        self.assertIn("kb_reload_project", lifecycle)
        self.assertIn("kb_drop_project", lifecycle)
        self.assertIn("drop-project --project-id", lifecycle)
        self.assertIn("drop-project --project-id \"proj-autonomous-core\" --execute", lifecycle)
        self.assertIn("dry_run=true", lifecycle)
        self.assertIn("kb_create_branch", branch_workflow)
        self.assertIn("kb_set_branch_status", branch_workflow)
        self.assertIn("kb_get_branch_bootstrap", branch_workflow)
        self.assertIn("Branch facts do not auto-promote into canonical project memory.", branch_workflow)
        self.assertIn("kb_create_project", onboarding)
        self.assertIn("kb_capture_project_bundle", onboarding)
        self.assertIn("External Project Onboarding From Zero", onboarding)
        self.assertIn("docker compose up -d --build", docker_doc)
        self.assertIn("Root `docker-compose.yml`", docker_doc)


if __name__ == "__main__":
    unittest.main()
