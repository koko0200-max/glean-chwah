"""Python AST parser for building the code graph."""

from __future__ import annotations

import ast
from pathlib import Path

from gleanchwah.codegraph.models import (
    Relation,
    RelationType,
    Symbol,
    SymbolKind,
    symbol_id,
)


def _node_source(node: ast.AST, source_lines: list[str]) -> str:
    """Try to extract source text for a node."""
    try:
        if hasattr(node, "lineno") and hasattr(node, "end_lineno"):
            start = node.lineno - 1
            end = node.end_lineno or node.lineno
            lines = source_lines[start:end]
            return "\n".join(lines)
    except Exception as _exc:
        pass
    return ""


def _signature_for_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = node.args
    parts: list[str] = []
    defaults_offset = len(args.args) - len(args.defaults)
    for i, arg in enumerate(args.args):
        arg_str = arg.arg
        if arg.annotation:
            arg_str += f": {ast.unparse(arg.annotation)}"
        if i >= defaults_offset:
            arg_str += f" = {ast.unparse(args.defaults[i - defaults_offset])}"
        parts.append(arg_str)
    if args.vararg:
        parts.append(f"*{args.vararg.arg}")
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")
    if args.kwonlyargs:
        if not args.vararg:
            parts.append("*")
        for arg in args.kwonlyargs:
            parts.append(arg.arg)
    sig = f"({', '.join(parts)})"
    if node.returns:
        sig += f" -> {ast.unparse(node.returns)}"
    return sig


class PythonModuleParser:
    """Parse a single Python module into symbols and relations."""

    def __init__(self, file_path: Path, source: str) -> None:
        self.file_path = file_path
        self.source = source
        self.source_lines = source.splitlines()
        self.symbols: list[Symbol] = []
        self.relations: list[Relation] = []
        self._module_id: str = ""

    def parse(self) -> tuple[list[Symbol], list[Relation]]:
        try:
            tree = ast.parse(self.source, filename=str(self.file_path))
        except SyntaxError:
            return [], []

        rel_path = str(self.file_path).replace("\\", "/")
        self._module_id = symbol_id(self.file_path, rel_path, SymbolKind.MODULE)
        module_sym = Symbol(
            id=self._module_id,
            name=rel_path,
            kind=SymbolKind.MODULE,
            file_path=rel_path,
            line=1,
            source=self.source,
        )
        self.symbols.append(module_sym)

        self._visit_body(tree.body, self._module_id)
        self._resolve_calls_in_module()
        return self.symbols, self.relations

    def _resolve_calls_in_module(self) -> None:
        """Resolve simple CALLS targets to full symbol ids within the module."""
        symbol_ids = {s.id for s in self.symbols}
        name_to_id: dict[str, str] = {}
        for s in self.symbols:
            # Prefer module-level symbols when name conflicts with class methods.
            if s.kind in {SymbolKind.FUNCTION, SymbolKind.CLASS}:
                name_to_id.setdefault(s.name, s.id)
            elif s.kind == SymbolKind.METHOD and s.name not in name_to_id:
                name_to_id[s.name] = s.id

        resolved: list[Relation] = []
        for rel in self.relations:
            if rel.type != RelationType.CALLS:
                resolved.append(rel)
                continue
            if rel.target in symbol_ids:
                resolved.append(rel)
                continue
            target_name = rel.target.split(".")[-1]
            if target_name in name_to_id:
                resolved.append(
                    Relation(
                        source=rel.source,
                        target=name_to_id[target_name],
                        type=rel.type,
                        line=rel.line,
                        metadata={**rel.metadata, "resolved_from": rel.target},
                    )
                )
            else:
                resolved.append(rel)
        self.relations = resolved

    def _visit_body(self, body: list[ast.stmt], parent_id: str) -> None:
        for node in body:
            self._visit_statement(node, parent_id)

    def _visit_statement(self, node: ast.stmt, parent_id: str) -> None:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            self._handle_import(node, parent_id)
        elif isinstance(node, ast.ClassDef):
            self._handle_class(node, parent_id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._handle_function(node, parent_id)
        elif isinstance(node, ast.Assign):
            self._handle_assign(node, parent_id)
        elif isinstance(node, ast.AnnAssign):
            self._handle_annassign(node, parent_id)

    def _handle_import(self, node: ast.Import | ast.ImportFrom, parent_id: str) -> None:
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name
                sid = symbol_id(self.file_path, name, SymbolKind.IMPORT, parent_id)
                self.symbols.append(
                    Symbol(
                        id=sid,
                        name=name,
                        kind=SymbolKind.IMPORT,
                        file_path=str(self.file_path).replace("\\", "/"),
                        line=node.lineno or 0,
                        source=f"import {alias.name}",
                    )
                )
                self.relations.append(
                    Relation(
                        source=parent_id,
                        target=sid,
                        type=RelationType.IMPORTS,
                        line=node.lineno or 0,
                    )
                )
        else:
            module = node.module or ""
            for alias in node.names:
                name = alias.asname or alias.name
                sid = symbol_id(self.file_path, name, SymbolKind.IMPORT, parent_id)
                self.symbols.append(
                    Symbol(
                        id=sid,
                        name=name,
                        kind=SymbolKind.IMPORT,
                        file_path=str(self.file_path).replace("\\", "/"),
                        line=node.lineno or 0,
                        source=f"from {module} import {alias.name}",
                        metadata={"module": module},
                    )
                )
                self.relations.append(
                    Relation(
                        source=parent_id,
                        target=sid,
                        type=RelationType.IMPORTS,
                        line=node.lineno or 0,
                        metadata={"module": module},
                    )
                )

    def _handle_class(self, node: ast.ClassDef, parent_id: str) -> None:
        sid = symbol_id(self.file_path, node.name, SymbolKind.CLASS, parent_id)
        doc = ast.get_docstring(node) or ""
        source = _node_source(node, self.source_lines)
        self.symbols.append(
            Symbol(
                id=sid,
                name=node.name,
                kind=SymbolKind.CLASS,
                file_path=str(self.file_path).replace("\\", "/"),
                line=node.lineno or 0,
                end_line=node.end_lineno or 0,
                docstring=doc,
                source=source,
            )
        )
        self.relations.append(
            Relation(
                source=parent_id,
                target=sid,
                type=RelationType.CONTAINS,
                line=node.lineno or 0,
            )
        )
        for base in node.bases:
            base_name = self._expr_to_name(base)
            if base_name:
                self.relations.append(
                    Relation(
                        source=sid,
                        target=base_name,
                        type=RelationType.INHERITS,
                        line=node.lineno or 0,
                    )
                )
        self._visit_body(node.body, sid)

    def _handle_function(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, parent_id: str
    ) -> None:
        kind = SymbolKind.METHOD if self._is_method(parent_id) else SymbolKind.FUNCTION
        sid = symbol_id(self.file_path, node.name, kind, parent_id)
        doc = ast.get_docstring(node) or ""
        source = _node_source(node, self.source_lines)
        sig = _signature_for_function(node)
        self.symbols.append(
            Symbol(
                id=sid,
                name=node.name,
                kind=kind,
                file_path=str(self.file_path).replace("\\", "/"),
                line=node.lineno or 0,
                end_line=node.end_lineno or 0,
                docstring=doc,
                signature=sig,
                source=source,
            )
        )
        self.relations.append(
            Relation(
                source=parent_id,
                target=sid,
                type=RelationType.DEFINES,
                line=node.lineno or 0,
            )
        )
        self._scan_calls(node.body, sid)

    def _handle_assign(self, node: ast.Assign, parent_id: str) -> None:
        for target in node.targets:
            name = self._target_to_name(target)
            if name:
                sid = symbol_id(self.file_path, name, SymbolKind.VARIABLE, parent_id)
                source = _node_source(node, self.source_lines)
                self.symbols.append(
                    Symbol(
                        id=sid,
                        name=name,
                        kind=SymbolKind.VARIABLE,
                        file_path=str(self.file_path).replace("\\", "/"),
                        line=node.lineno or 0,
                        source=source,
                    )
                )
                self.relations.append(
                    Relation(
                        source=parent_id,
                        target=sid,
                        type=RelationType.DEFINES,
                        line=node.lineno or 0,
                    )
                )

    def _handle_annassign(self, node: ast.AnnAssign, parent_id: str) -> None:
        name = self._target_to_name(node.target)
        if name:
            sid = symbol_id(self.file_path, name, SymbolKind.VARIABLE, parent_id)
            source = _node_source(node, self.source_lines)
            self.symbols.append(
                Symbol(
                    id=sid,
                    name=name,
                    kind=SymbolKind.VARIABLE,
                    file_path=str(self.file_path).replace("\\", "/"),
                    line=node.lineno or 0,
                    source=source,
                )
            )
            self.relations.append(
                Relation(
                    source=parent_id,
                    target=sid,
                    type=RelationType.DEFINES,
                    line=node.lineno or 0,
                )
            )

    def _scan_calls(self, body: list[ast.stmt], parent_id: str) -> None:
        parent_symbol = next((s for s in self.symbols if s.id == parent_id), None)
        parent_of_parent = ""
        if parent_symbol and parent_symbol.kind == SymbolKind.METHOD:
            # Find the class that defines this method.
            for rel in self.relations:
                if rel.target == parent_id and rel.type in {
                    RelationType.CONTAINS,
                    RelationType.DEFINES,
                }:
                    parent_of_parent = rel.source
                    break

        for stmt in body:
            for child in ast.walk(stmt):
                if not isinstance(child, ast.Call):
                    continue
                callee = self._expr_to_name(child.func)
                if not callee:
                    continue
                target = callee
                # Resolve self.method() to Class.method() if we are inside a method.
                if parent_of_parent and self._is_self_call(child.func):
                    target = f"{parent_of_parent}.{callee}"
                self.relations.append(
                    Relation(
                        source=parent_id,
                        target=target,
                        type=RelationType.CALLS,
                        line=child.lineno or 0,
                    )
                )

    def _is_self_call(self, node: ast.AST) -> bool:
        """Return True if the expression is self.<something>."""
        return (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
        )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def _is_method(self, parent_id: str) -> bool:
        parent = next((s for s in self.symbols if s.id == parent_id), None)
        return parent is not None and parent.kind == SymbolKind.CLASS

    def _expr_to_name(self, node: ast.AST) -> str:
        """Convert an expression node to a dotted name string."""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parts: list[str] = []
            current: ast.AST = node
            while isinstance(current, ast.Attribute):
                parts.append(current.attr)
                current = current.value
            if isinstance(current, ast.Name):
                parts.append(current.id)
            full = ".".join(reversed(parts))
            # Inside a class, `self.method()` refers to a method of the current class.
            # Strip the leading `self.` so the call target can be resolved locally.
            if full.startswith("self."):
                return full[5:]
            return full
        if isinstance(node, ast.Subscript):
            return self._expr_to_name(node.value)
        return ""

    def _target_to_name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        return ""


def parse_python_file(
    file_path: Path, source: str | None = None
) -> tuple[list[Symbol], list[Relation]]:
    """Convenience entry point to parse a Python file."""
    if source is None:
        source = file_path.read_text(encoding="utf-8", errors="ignore")
    parser = PythonModuleParser(file_path, source)
    return parser.parse()
