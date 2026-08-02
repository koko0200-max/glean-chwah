"""Project-level code graph indexer."""

from __future__ import annotations

import json
from pathlib import Path

from gleanchwah.codegraph.models import CodeGraphSnapshot
from gleanchwah.codegraph.parser import parse_python_file
from gleanchwah.codegraph.store import GraphStore


class ProjectIndexer:
    """Index a project directory into a code graph."""

    SUPPORTED_EXTS = {".py"}

    def __init__(self, project_id: str, root: Path) -> None:
        self.project_id = project_id
        self.root = Path(root).resolve()
        self.store = GraphStore()
        self._indexed_files: list[Path] = []

    def index(
        self,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
    ) -> CodeGraphSnapshot:
        """Scan the project and build the graph."""
        include_patterns = include_patterns or ["*.py"]
        exclude_patterns = exclude_patterns or [
            "*test*.py",
            "tests/**",
            "__pycache__/**",
            "*.egg-info/**",
            "venv/**",
            ".venv/**",
            "node_modules/**",
            ".git/**",
        ]

        files = self._discover_files(include_patterns, exclude_patterns)
        for file_path in files:
            self._index_file(file_path)
        self._resolve_call_targets()
        self._indexed_files = files
        return self.store.snapshot(self.project_id, str(self.root))

    def _discover_files(
        self, include_patterns: list[str], exclude_patterns: list[str]
    ) -> list[Path]:
        files: list[Path] = []
        for pattern in include_patterns:
            for path in self.root.rglob(pattern):
                if path.is_file() and path.suffix in self.SUPPORTED_EXTS:
                    files.append(path)
        # Simple exclude filtering
        filtered: list[Path] = []
        for path in files:
            rel = path.relative_to(self.root).as_posix()
            if any(self._match(rel, pat) for pat in exclude_patterns):
                continue
            filtered.append(path)
        return sorted(filtered)

    @staticmethod
    def _match(rel_path: str, pattern: str) -> bool:
        """Very simple glob-like matching."""
        import fnmatch

        return fnmatch.fnmatch(rel_path, pattern) or fnmatch.fnmatch(rel_path, pattern.lstrip("*/"))

    def _index_file(self, file_path: Path) -> None:
        try:
            source = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception as _exc:
            return
        symbols, relations = parse_python_file(file_path, source)
        self.store.add_symbols(symbols)
        self.store.add_relations(relations)

    def _resolve_call_targets(self) -> None:
        """Link unresolved CALLS edges to known symbols by name."""
        name_to_ids, parent_of, children_of = self._build_name_maps()

        for source, target, data in list(self.store._g.edges(data=True)):
            if data.get("type") != "calls":
                continue
            if self.store.has_symbol(target):
                continue

            chosen = self._resolve_single_target(
                source, target, name_to_ids, parent_of, children_of
            )
            if chosen is not None:
                self.store._g.add_edge(
                    source,
                    chosen,
                    type="calls",
                    line=data.get("line", 0),
                    metadata={**data.get("metadata", {}), "resolved_from": target},
                )
                self.store._g.remove_edge(source, target)

    def _build_name_maps(self) -> tuple[dict[str, list[str]], dict[str, str], dict[str, list[str]]]:
        name_to_ids: dict[str, list[str]] = {}
        parent_of: dict[str, str] = {}
        children_of: dict[str, list[str]] = {}
        for sym in self.store.all_symbols():
            name_to_ids.setdefault(sym.name, []).append(sym.id)
        for source, target, data in self.store._g.edges(data=True):
            if data.get("type") in {"contains", "defines"}:
                parent_of[target] = source
                children_of.setdefault(source, []).append(target)
        return name_to_ids, parent_of, children_of

    def _resolve_single_target(
        self,
        source: str,
        target: str,
        name_to_ids: dict[str, list[str]],
        parent_of: dict[str, str],
        children_of: dict[str, list[str]],
    ) -> str | None:
        target_name = target.split(".")[-1]

        parent_id = parent_of.get(source)
        if parent_id:
            for child_id in children_of.get(parent_id, []):
                child = self.store.get_symbol(child_id)
                if child and child.name == target_name:
                    return child_id

        source_sym = self.store.get_symbol(source)
        source_file = source_sym.file_path if source_sym else ""
        candidates = name_to_ids.get(target_name, [])
        for cand in candidates:
            cand_sym = self.store.get_symbol(cand)
            if cand_sym and cand_sym.file_path == source_file:
                return cand
        if candidates:
            return candidates[0]
        return None

    # ------------------------------------------------------------------ #
    # Persistence helpers
    # ------------------------------------------------------------------ #
    def save_snapshot(self, directory: Path) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        snapshot = self.store.snapshot(self.project_id, str(self.root))
        path = directory / f"{self.project_id}.json"
        path.write_text(
            json.dumps(snapshot.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return path

    def save_graphml(self, directory: Path) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.project_id}.graphml"
        self.store.save(path)
        return path

    @classmethod
    def load_snapshot(cls, path: Path) -> ProjectIndexer:
        data = json.loads(path.read_text(encoding="utf-8"))
        snapshot = CodeGraphSnapshot.from_dict(data)
        indexer = cls(snapshot.project_id, Path(snapshot.root))
        indexer.store.load_snapshot(snapshot)
        return indexer


def default_graph_dir() -> Path:
    """Return the default directory for storing code graphs."""
    return Path.home() / ".gleanchwah" / "codegraph"
