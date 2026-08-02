"""CodeGraph 测试 — B1 代码结构图检索。"""

from __future__ import annotations

from pathlib import Path

from gleanchwah.rag.code_graph import CodeEdge, CodeGraph, CodeNode


class TestCodeGraph:
    def test_add_node(self):
        graph = CodeGraph()
        node = CodeNode(id="n1", name="foo", type="function", file="test.py", line=1)
        graph.add_node(node)
        assert graph.node_count == 1

    def test_add_edge_calls(self):
        graph = CodeGraph()
        graph.add_node(CodeNode(id="n1", name="foo", type="function", file="a.py"))
        graph.add_node(CodeNode(id="n2", name="bar", type="function", file="b.py"))
        graph.add_edge(CodeEdge(source="n1", target="n2", type="calls"))
        assert graph.edge_count == 1

    def test_blast_radius_no_impact(self):
        graph = CodeGraph()
        graph.add_node(CodeNode(id="n1", name="foo", type="function", file="a.py"))
        impacted = graph.blast_radius("b.py")
        assert len(impacted) == 0

    def test_blast_radius_with_caller(self):
        graph = CodeGraph()
        graph.add_node(CodeNode(id="n1", name="foo", type="function", file="a.py"))
        graph.add_node(CodeNode(id="n2", name="bar", type="function", file="b.py"))
        graph.add_edge(CodeEdge(source="n2", target="n1", type="calls"))
        impacted = graph.blast_radius("a.py")
        assert "b.py" in impacted

    def test_get_dependencies(self):
        graph = CodeGraph()
        graph.add_node(CodeNode(id="n1", name="foo", type="function", file="a.py"))
        graph.add_node(CodeNode(id="n2", name="bar", type="function", file="b.py"))
        graph.add_edge(CodeEdge(source="n1", target="n2", type="calls"))
        deps = graph.get_dependencies("a.py")
        assert "b.py" in deps

    def test_get_dependencies_no_deps(self):
        graph = CodeGraph()
        graph.add_node(CodeNode(id="n1", name="foo", type="function", file="a.py"))
        deps = graph.get_dependencies("a.py")
        assert len(deps) == 0

    def test_build_from_file(self, tmp_path: Path):
        f = tmp_path / "test.py"
        f.write_text("def foo():\n    pass\n\nclass Bar:\n    pass\n")
        graph = CodeGraph()
        graph.build_from_file(f)
        assert graph.node_count == 2

    def test_build_from_file_invalid_syntax(self, tmp_path: Path):
        f = tmp_path / "bad.py"
        f.write_text("def foo(:\n    pass\n")
        graph = CodeGraph()
        graph.build_from_file(f)
        assert graph.node_count == 0

    def test_build_from_directory(self, tmp_path: Path):
        (tmp_path / "a.py").write_text("def foo():\n    pass\n")
        (tmp_path / "b.py").write_text("def bar():\n    pass\n")
        graph = CodeGraph()
        graph.build_from_directory(tmp_path)
        assert graph.node_count == 2

    def test_hash_content_deterministic(self):
        h1 = CodeGraph._hash_content("test")
        h2 = CodeGraph._hash_content("test")
        assert h1 == h2
