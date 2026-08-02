"""Offline tests for CodeContextGraph (code-context-graph, code-review-graph inspired).

Uses the regex fallback path (zero-dependency) so it runs in sandboxes where
Tree-sitter is unavailable.
"""

from __future__ import annotations

from gleanchwah.learning.forage.code_context import CodeContextGraph

_SAMPLE = """
def ingest(data):
    cleaned = clean(data)
    saved = persist(cleaned)
    return saved

def clean(data):
    return normalize(data)

def persist(item):
    write_db(item)
    return True

def normalize(x):
    return x.strip()
"""


def test_index_counts_functions():
    g = CodeContextGraph().index_source(_SAMPLE)
    for name in ("ingest", "clean", "persist", "normalize"):
        assert name in g.funcs
    assert g.summary()["defs"] == 4


def test_call_edges_captured():
    g = CodeContextGraph().index_source(_SAMPLE)
    # ingest calls clean + persist (not normalize directly)
    assert "clean" in g.funcs["ingest"].calls
    assert "persist" in g.funcs["ingest"].calls
    # reverse edge: clean is called by ingest
    assert "ingest" in g.callers["clean"]


def test_blast_radius_upstream():
    g = CodeContextGraph().index_source(_SAMPLE)
    # changing `clean` affects upstream caller `ingest`
    r = g.blast_radius("clean")
    assert r["target"] == "clean"
    assert "ingest" in r["upstream_callers"]
    assert r["impact_count"] >= 1


def test_blast_radius_downstream():
    g = CodeContextGraph().index_source(_SAMPLE)
    r = g.blast_radius("ingest")
    # ingest directly calls clean + persist
    assert "clean" in r["downstream_callees"]
    assert "persist" in r["downstream_callees"]


def test_blast_radius_unknown_target():
    g = CodeContextGraph().index_source(_SAMPLE)
    r = g.blast_radius("does_not_exist")
    assert r["impact_count"] == 0
    assert r["upstream_callers"] == []
