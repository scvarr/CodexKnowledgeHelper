from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import subprocess
from typing import Any


class ProjectIngestError(ValueError):
    """Raised when a project cannot be safely prepared for ingest."""


class ProjectGitError(RuntimeError):
    """Raised when git-backed project inspection cannot be completed safely."""


@dataclass(frozen=True)
class ProjectDocument:
    file_source: str
    text: str


@dataclass(frozen=True)
class ProjectChangeSet:
    existing_file_sources: list[str]
    deleted_file_sources: list[str]
    documents: list[ProjectDocument]


@dataclass(frozen=True)
class BootstrapProjection:
    project_id: str
    bootstrap_mode: str
    active_task: str
    active_constraints: list[str]
    current_focus: str
    active_adr: str
    materialize: dict[str, Any]
    last_sync: str
    source_of_truth: dict[str, str]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_project_id(project_id: str) -> str:
    normalized = project_id.strip().replace("\\", "/")
    if not normalized:
        raise ProjectIngestError("project_id must not be empty")
    path = Path(normalized)
    if path.is_absolute():
        raise ProjectIngestError("project_id must be relative")
    if any(part in {"", ".", ".."} for part in path.parts):
        raise ProjectIngestError("project_id must not contain empty, '.', or '..' path parts")
    if len(path.parts) != 1:
        raise ProjectIngestError("project_id must name a direct child of knowledge_base")
    return normalized


def collect_project_documents(
    repo_root: Path,
    project_id: str,
    *,
    knowledge_base_dir: str = "knowledge_base",
) -> list[ProjectDocument]:
    safe_project_id = validate_project_id(project_id)
    project_dir = repo_root / knowledge_base_dir / safe_project_id
    if not project_dir.is_dir():
        raise ProjectIngestError(f"canonical project directory does not exist: {project_dir}")

    markdown_files = sorted(
        path for path in project_dir.rglob("*.md") if path.is_file()
    )
    if not markdown_files:
        raise ProjectIngestError(f"canonical project directory contains no markdown files: {project_dir}")

    docs: list[ProjectDocument] = []
    for path in markdown_files:
        rel_path = path.relative_to(project_dir).as_posix()
        file_source = f"{safe_project_id}/{rel_path}"
        body = path.read_text(encoding="utf-8")
        text = build_document_text(
            project_id=safe_project_id,
            file_source=file_source,
            body=body,
        )
        docs.append(ProjectDocument(file_source=file_source, text=text))
    return docs


def file_source_for_path(project_dir: Path, project_id: str, path: Path) -> str:
    return f"{project_id}/{path.relative_to(project_dir).as_posix()}"


def collect_changed_project_documents(
    repo_root: Path,
    project_id: str,
    *,
    base_ref: str = "HEAD",
    knowledge_base_dir: str = "knowledge_base",
) -> ProjectChangeSet:
    safe_project_id = validate_project_id(project_id)
    project_rel = Path(knowledge_base_dir) / safe_project_id
    project_dir = repo_root / project_rel
    if not project_dir.is_dir():
        raise ProjectIngestError(f"canonical project directory does not exist: {project_dir}")

    changed_existing = _git_changed_paths(repo_root, project_rel, base_ref, deleted=False)
    changed_deleted = _git_changed_paths(repo_root, project_rel, base_ref, deleted=True)
    untracked = _git_untracked_paths(repo_root, project_rel)
    existing_paths = sorted({*changed_existing, *untracked})
    deleted_paths = sorted(changed_deleted)

    docs: list[ProjectDocument] = []
    existing_file_sources: list[str] = []
    for rel_path in existing_paths:
        path = repo_root / rel_path
        if path.suffix.lower() != ".md" or not path.is_file():
            continue
        file_source = f"{safe_project_id}/{path.relative_to(project_dir).as_posix()}"
        body = path.read_text(encoding="utf-8")
        docs.append(
            ProjectDocument(
                file_source=file_source,
                text=build_document_text(safe_project_id, file_source, body),
            )
        )
        existing_file_sources.append(file_source)

    deleted_file_sources = [
        f"{safe_project_id}/{rel_path.relative_to(project_rel).as_posix()}"
        for rel_path in deleted_paths
        if rel_path.suffix.lower() == ".md"
    ]
    return ProjectChangeSet(
        existing_file_sources=existing_file_sources,
        deleted_file_sources=deleted_file_sources,
        documents=docs,
    )


def build_document_text(project_id: str, file_source: str, body: str) -> str:
    return (
        f"<!-- project_id: {project_id} -->\n"
        f"<!-- file_source: {file_source} -->\n\n"
        f"{body}"
    )


def build_bootstrap_projection(
    repo_root: Path,
    project_id: str,
    *,
    knowledge_base_dir: str = "knowledge_base",
) -> BootstrapProjection:
    safe_project_id = validate_project_id(project_id)
    project_dir = repo_root / knowledge_base_dir / safe_project_id
    if not project_dir.is_dir():
        raise ProjectIngestError(f"canonical project directory does not exist: {project_dir}")

    markdown_files = sorted(path for path in project_dir.rglob("*.md") if path.is_file())
    if not markdown_files:
        raise ProjectIngestError(f"canonical project directory contains no markdown files: {project_dir}")

    explicit_projection = _load_explicit_bootstrap_projection(repo_root, safe_project_id, project_dir, markdown_files)
    if explicit_projection is not None:
        return explicit_projection

    task_ref = _pick_active_task_ref(project_dir)
    adr_ref = _pick_active_adr_ref(project_dir)
    active_constraints = _collect_bootstrap_constraints(project_dir)
    if not active_constraints:
        active_constraints = [
            "Use PostgreSQL project_memory as the long-term source of truth.",
            "Keep the local workspace as a minimal execution snapshot.",
            "Fetch extra context from KB on demand instead of materializing the archive.",
        ]

    active_task = task_ref or ""
    active_adr = adr_ref or ""
    current_focus = _derive_current_focus(task_ref, adr_ref)
    last_sync = _detect_last_sync(repo_root, safe_project_id, markdown_files)

    return BootstrapProjection(
        project_id=safe_project_id,
        bootstrap_mode="rehydrate",
        active_task=active_task,
        active_constraints=active_constraints,
        current_focus=current_focus,
        active_adr=active_adr,
        materialize={
            "core_files": [
                "AGENTS.md",
                "README_AI.md",
                "ai/context/project_memory_manifest.md",
                "ai/context/next_steps.md",
                "ai/artifacts/RepoMap.md",
            ],
            "task_refs": [task_ref] if task_ref else [],
            "adr_refs": [adr_ref] if adr_ref else [],
            "on_demand_context": [
                "historical tasks",
                "historical ADRs",
                "full dialog archive",
                "obsolete alternatives",
            ],
            "prune_recommended": True,
        },
        last_sync=last_sync,
        source_of_truth={
            "long_term_memory": "PostgreSQL project_memory",
            "local_workspace": "execution snapshot",
        },
    )


def _run_git(repo_root: Path, args: list[str]) -> list[Path]:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            stdin=subprocess.DEVNULL,
            timeout=10,
        )
    except FileNotFoundError as exc:
        raise ProjectGitError("git executable is not available") from exc
    except subprocess.TimeoutExpired as exc:
        raise ProjectGitError(f"git command timed out: {' '.join(args)}") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        raise ProjectGitError(f"git command failed: {' '.join(args)}{': ' + stderr if stderr else ''}") from exc
    return [
        Path(line.strip().replace("\\", "/"))
        for line in completed.stdout.splitlines()
        if line.strip()
    ]


def _git_changed_paths(repo_root: Path, project_rel: Path, base_ref: str, *, deleted: bool) -> list[Path]:
    diff_filter = "D" if deleted else "ACMRT"
    return _run_git(
        repo_root,
        [
            "diff",
            "--name-only",
            f"--diff-filter={diff_filter}",
            base_ref,
            "--",
            project_rel.as_posix(),
        ],
    )


def _git_untracked_paths(repo_root: Path, project_rel: Path) -> list[Path]:
    return _run_git(
        repo_root,
        [
            "ls-files",
            "--others",
            "--exclude-standard",
            "--",
            project_rel.as_posix(),
        ],
    )


def _candidate_markdown_paths(base: Path) -> list[Path]:
    if base.is_file() and base.suffix.lower() == ".md":
        return [base]
    if base.is_dir():
        return sorted(path for path in base.rglob("*.md") if path.is_file())
    return []


def _load_explicit_bootstrap_projection(
    repo_root: Path,
    project_id: str,
    project_dir: Path,
    markdown_files: list[Path],
) -> BootstrapProjection | None:
    projection_dir = project_dir / "09_bootstrap_projection"
    manifest_path = projection_dir / "manifest.md"
    if not manifest_path.is_file():
        return None

    manifest_text = manifest_path.read_text(encoding="utf-8")
    active_task = _read_projection_reference(projection_dir / "active_task.md")
    active_adr = _read_projection_reference(projection_dir / "active_adr.md")
    active_constraints = _read_projection_bullets(projection_dir / "active_constraints.md")
    current_focus = _read_projection_scalar(manifest_text, "CurrentFocus") or _derive_current_focus(active_task, active_adr)
    bootstrap_mode = _read_projection_scalar(manifest_text, "BootstrapMode") or "rehydrate"
    last_sync = _read_projection_scalar(manifest_text, "LastSync") or _detect_last_sync(repo_root, project_id, markdown_files)

    return BootstrapProjection(
        project_id=_read_projection_scalar(manifest_text, "ProjectId") or project_id,
        bootstrap_mode=bootstrap_mode,
        active_task=active_task or "",
        active_constraints=active_constraints
        or [
            "Use PostgreSQL project_memory as the long-term source of truth.",
            "Keep the local workspace as a minimal execution snapshot.",
        ],
        current_focus=current_focus,
        active_adr=active_adr or "",
        materialize={
            "core_files": _read_projection_materialize(manifest_text)
            or [
                "AGENTS.md",
                "README_AI.md",
                "ai/context/project_memory_manifest.md",
                "ai/context/next_steps.md",
                "ai/artifacts/RepoMap.md",
            ],
            "task_refs": [active_task] if active_task else [],
            "adr_refs": [active_adr] if active_adr else [],
            "on_demand_context": [
                "historical tasks",
                "historical ADRs",
                "full dialog archive",
                "obsolete alternatives",
            ],
            "prune_recommended": True,
        },
        last_sync=last_sync,
        source_of_truth={
            "long_term_memory": "PostgreSQL project_memory",
            "local_workspace": "execution snapshot",
        },
    )


def _pick_active_task_ref(project_dir: Path) -> str | None:
    task_paths = _candidate_markdown_paths(project_dir / "05_backlog")
    if not task_paths:
        task_paths = _candidate_markdown_paths(project_dir / "05_backlog.md")
    if not task_paths:
        return None

    ranked = sorted(task_paths, key=_task_rank_key)
    return ranked[0].relative_to(project_dir).as_posix()


def _pick_active_adr_ref(project_dir: Path) -> str | None:
    decision_paths = _candidate_markdown_paths(project_dir / "03_decisions")
    if not decision_paths:
        decision_paths = _candidate_markdown_paths(project_dir / "03_decisions.md")
    if not decision_paths:
        return None

    ranked = sorted(decision_paths, key=_decision_rank_key)
    return ranked[0].relative_to(project_dir).as_posix()


def _collect_bootstrap_constraints(project_dir: Path) -> list[str]:
    candidates = _candidate_markdown_paths(project_dir / "00_project")
    if not candidates:
        candidates = _candidate_markdown_paths(project_dir / "00_project.md")

    seen: set[str] = set()
    constraints: list[str] = []
    for path in candidates[:3]:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line.startswith(("- ", "* ")):
                continue
            normalized = line[2:].strip()
            lowered = normalized.lower()
            if not any(token in lowered for token in ("constraint", "limit", "restriction", "огранич", "нельзя")):
                continue
            for prefix in ("constraint:", "limit:", "restriction:", "ограничение:", "constraints:"):
                if lowered.startswith(prefix):
                    normalized = normalized[len(prefix) :].strip()
                    break
            if normalized in seen:
                continue
            seen.add(normalized)
            constraints.append(normalized)
            if len(constraints) == 5:
                return constraints
    return constraints


def _read_projection_scalar(manifest_text: str, key: str) -> str:
    prefix = f"- {key}:"
    for line in manifest_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith(prefix):
            continue
        value = stripped[len(prefix) :].strip()
        return value.strip("`")
    return ""


def _read_projection_bullets(path: Path) -> list[str]:
    if not path.is_file():
        return []
    bullets: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith(("- ", "* ")):
            bullets.append(stripped[2:].strip().strip("`"))
    return bullets


def _read_projection_reference(path: Path) -> str:
    bullets = _read_projection_bullets(path)
    return bullets[0] if bullets else ""


def _read_projection_materialize(manifest_text: str) -> list[str]:
    lines = manifest_text.splitlines()
    items: list[str] = []
    in_materialize = False
    for line in lines:
        stripped = line.strip()
        if stripped == "- Materialize:":
            in_materialize = True
            continue
        if in_materialize and line.startswith("- "):
            break
        if in_materialize and line.startswith("  - "):
            items.append(line[4:].strip().strip("`"))
    return items


def _derive_current_focus(task_ref: str | None, adr_ref: str | None) -> str:
    if task_ref:
        return f"Materialize and execute the active task from `{task_ref}`."
    if adr_ref:
        return f"Resume implementation with the active ADR `{adr_ref}` in scope."
    return "Rehydrate the minimal working set and fetch extra KB context on demand."


def _detect_last_sync(repo_root: Path, project_id: str, markdown_files: list[Path]) -> str:
    for audit_dir_name in ("source_updates", "source"):
        audit_dir = repo_root / audit_dir_name / project_id
        if audit_dir.is_dir():
            audits = sorted(path.stem for path in audit_dir.glob("*.md"))
            if audits:
                return audits[-1]
    latest_mtime = max(path.stat().st_mtime for path in markdown_files)
    return datetime.fromtimestamp(latest_mtime, tz=timezone.utc).date().isoformat()


def _task_rank_key(path: Path) -> tuple[int, str]:
    content = path.read_text(encoding="utf-8")
    lowered = content.lower()
    priorities = (
        ("`active`", 0),
        ("status: active", 0),
        ("статус: active", 0),
        ("`in_progress`", 1),
        ("status: in_progress", 1),
        ("статус: in_progress", 1),
        ("`current`", 2),
        ("status: current", 2),
        ("статус: current", 2),
        ("`proposed`", 3),
        ("status: proposed", 3),
        ("статус: proposed", 3),
    )
    for token, rank in priorities:
        if token in lowered:
            return (rank, path.as_posix())
    return (9, path.as_posix())


def _decision_rank_key(path: Path) -> tuple[int, str]:
    content = path.read_text(encoding="utf-8").lower()
    if "status: accepted" in content or "статус: accepted" in content or "accepted" in content:
        return (0, path.as_posix())
    return (1, path.as_posix())
