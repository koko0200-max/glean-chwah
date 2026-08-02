"""ApprovalVisualizer 测试 — B15 审批可视化。"""

from __future__ import annotations

from gleanchwah.observability.approval_visualizer import (
    ApprovalRequest,
    ApprovalStatus,
    ApprovalVisualizer,
)


class TestApprovalVisualizer:
    def test_create_request(self):
        viz = ApprovalVisualizer()
        req = viz.create_request("r1", "Deploy", risk_level="high")
        assert req.id == "r1"
        assert req.status == ApprovalStatus.PENDING

    def test_approve(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy")
        assert viz.approve("r1", reviewer="admin")
        req = viz.get_request("r1")
        assert req.status == ApprovalStatus.APPROVED
        assert req.reviewed_by == "admin"

    def test_reject(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy")
        assert viz.reject("r1", reviewer="admin")
        req = viz.get_request("r1")
        assert req.status == ApprovalStatus.REJECTED

    def test_escalate(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy")
        assert viz.escalate("r1")
        req = viz.get_request("r1")
        assert req.status == ApprovalStatus.ESCALATED

    def test_approve_nonexistent(self):
        viz = ApprovalVisualizer()
        assert not viz.approve("nonexistent")

    def test_approve_already_decided(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy")
        viz.approve("r1")
        assert not viz.approve("r1")

    def test_list_pending(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "A")
        viz.create_request("r2", "B")
        viz.approve("r1")
        pending = viz.list_pending()
        assert len(pending) == 1
        assert pending[0].id == "r2"

    def test_list_all(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "A")
        viz.create_request("r2", "B")
        assert len(viz.list_all()) == 2

    def test_render_terminal(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy to prod", risk_level="high")
        rendered = viz.render_terminal("r1")
        assert "Deploy to prod" in rendered
        assert "PENDING" in rendered

    def test_render_terminal_nonexistent(self):
        viz = ApprovalVisualizer()
        rendered = viz.render_terminal("nonexistent")
        assert "ERROR" in rendered

    def test_render_summary_table_empty(self):
        viz = ApprovalVisualizer()
        assert "No approval" in viz.render_summary_table()

    def test_render_summary_table(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy")
        table = viz.render_summary_table()
        assert "r1" in table
        assert "Deploy" in table

    def test_to_dict(self):
        viz = ApprovalVisualizer()
        viz.create_request("r1", "Deploy", description="desc", risk_level="low")
        d = viz.to_dict("r1")
        assert d["id"] == "r1"
        assert d["status"] == "pending"
        assert d["risk_level"] == "low"

    def test_to_dict_nonexistent(self):
        viz = ApprovalVisualizer()
        assert viz.to_dict("nonexistent") is None

    def test_approval_request_defaults(self):
        req = ApprovalRequest(id="x", title="t")
        assert req.status == ApprovalStatus.PENDING
        assert req.risk_level == "medium"
        assert req.metadata == {}
