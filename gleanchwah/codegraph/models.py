"""Data models for the CodeGraph engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class SymbolKind(StrEnum):
    """Kinds of code symbols that can appear in the graph."""

    MODULE = "module"
    PACKAGE = "package"
    CLASS = "class"
    FUNCTION = "function"
    METHOD = "method"
    VARIABLE = "variable"
    PARAMETER = "parameter"
    IMPORT = "import"
    UNKNOWN = "unknown"


class RelationType(StrEnum):
    """Kinds of relationships between code symbols."""

    CONTAINS = "contains"  # parent contains child (module -> class)
    DEFINES = "defines"  # module/class defines function/variable
    CALLS = "calls"  # function/method calls function/method
    IMPORTS = "imports"  # module imports module/name
    INHERITS = "inherits"  # class inherits class
    REFERENCES = "references"  # function references variable
    INSTANTIATES = "instantiates"  # function instantiates class
    DECORATES = "decorates"  # decorator applied to function/class


@dataclass(frozen=True, slots=True)
class Symbol:
    """A node in the code graph."""

    id: str
    name: str
    kind: SymbolKind
    file_path: str
    line: int = 0
    column: int = 0
    end_line: int = 0
    docstring: str = ""
    signature: str = ""
    source: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def short_id(self) -> str:
        """Return the shortest human-readable identifier."""
        return self.id

    def to_dict(self) -> dict[str, Any]:
        kind_value = self.kind.value if isinstance(self.kind, SymbolKind) else self.kind
        return {
            "id": self.id,
            "name": self.name,
            "kind": kind_value,
            "file_path": self.file_path,
            "line": self.line,
            "column": self.column,
            "end_line": self.end_line,
            "docstring": self.docstring,
            "signature": self.signature,
            "source": self.source,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Symbol:
        raw_kind = data.get("kind", "unknown")
        sym_kind = raw_kind if isinstance(raw_kind, SymbolKind) else SymbolKind(raw_kind)
        return cls(
            id=data["id"],
            name=data["name"],
            kind=sym_kind,
            file_path=data.get("file_path", ""),
            line=data.get("line", 0),
            column=data.get("column", 0),
            end_line=data.get("end_line", 0),
            docstring=data.get("docstring", ""),
            signature=data.get("signature", ""),
            source=data.get("source", ""),
            metadata=data.get("metadata", {}),
        )


@dataclass(frozen=True, slots=True)
class Relation:
    """An edge in the code graph."""

    source: str
    target: str
    type: RelationType
    line: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        type_value = self.type.value if isinstance(self.type, RelationType) else self.type
        return {
            "source": self.source,
            "target": self.target,
            "type": type_value,
            "line": self.line,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Relation:
        raw_type = data.get("type", "references")
        rel_type = raw_type if isinstance(raw_type, RelationType) else RelationType(raw_type)
        return cls(
            source=data["source"],
            target=data["target"],
            type=rel_type,
            line=data.get("line", 0),
            metadata=data.get("metadata", {}),
        )


@dataclass
class CodeGraphSnapshot:
    """Portable snapshot of a code graph."""

    project_id: str
    root: str
    symbols: dict[str, Symbol] = field(default_factory=dict)
    relations: list[Relation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "root": str(self.root),
            "symbols": {sid: sym.to_dict() for sid, sym in self.symbols.items()},
            "relations": [rel.to_dict() for rel in self.relations],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CodeGraphSnapshot:
        return cls(
            project_id=data.get("project_id", "unknown"),
            root=data.get("root", "."),
            symbols={sid: Symbol.from_dict(sym) for sid, sym in data.get("symbols", {}).items()},
            relations=[Relation.from_dict(rel) for rel in data.get("relations", [])],
        )


def symbol_id(file_path: Path, name: str, kind: SymbolKind, parent: str = "") -> str:
    """Generate a deterministic symbol id."""
    if parent:
        return f"{parent}.{name}"
    rel = str(file_path).replace("\\", "/")
    return f"{rel}::{name}"
