"""GUIAgent 测试 — B4 桌面GUI自动化。"""

from __future__ import annotations

from gleanchwah.desktop.gui_agent import GUIAction, GUIActionType, GUIAgent, GUIElement


class TestGUIAgent:
    def test_disabled_by_default(self):
        agent = GUIAgent()
        assert not agent.enabled

    def test_enable(self):
        agent = GUIAgent()
        agent.enable()
        assert agent.enabled

    def test_find_element_by_text(self):
        agent = GUIAgent()
        agent._elements = [GUIElement(id="e1", text="Submit Button")]
        elem = agent.find_element(text="submit")
        assert elem is not None
        assert elem.id == "e1"

    def test_find_element_by_type(self):
        agent = GUIAgent()
        agent._elements = [GUIElement(id="e1", type="input")]
        elem = agent.find_element(element_type="input")
        assert elem is not None

    def test_find_element_not_found(self):
        agent = GUIAgent()
        agent._elements = [GUIElement(id="e1", text="hello")]
        assert agent.find_element(text="nonexistent") is None

    def test_plan_action_click(self):
        agent = GUIAgent()
        elements = [GUIElement(id="btn1", text="Submit")]
        action = agent.plan_action("click Submit", elements)
        assert action.type == GUIActionType.CLICK
        assert action.target == "btn1"

    def test_plan_action_type(self):
        agent = GUIAgent()
        action = agent.plan_action("type hello world")
        assert action.type == GUIActionType.TYPE
        assert "hello world" in action.value

    def test_plan_action_scroll(self):
        agent = GUIAgent()
        action = agent.plan_action("scroll down")
        assert action.type == GUIActionType.SCROLL

    def test_plan_action_screenshot(self):
        agent = GUIAgent()
        action = agent.plan_action("take screenshot")
        assert action.type == GUIActionType.SCREENSHOT

    def test_plan_action_wait(self):
        agent = GUIAgent()
        action = agent.plan_action("do something unknown")
        assert action.type == GUIActionType.WAIT

    def test_execute_disabled(self):
        agent = GUIAgent()
        action = GUIAction(type=GUIActionType.CLICK)
        result = agent.execute(action)
        assert result["status"] == "disabled"

    def test_execute_enabled(self):
        agent = GUIAgent()
        agent.enable()
        action = GUIAction(type=GUIActionType.CLICK, target="btn1")
        result = agent.execute(action)
        assert result["status"] == "executed"
        assert agent.action_count == 1

    def test_run_sequence(self):
        agent = GUIAgent()
        agent.enable()
        actions = [
            GUIAction(type=GUIActionType.CLICK, target="a"),
            GUIAction(type=GUIActionType.TYPE, value="text"),
        ]
        results = agent.run_sequence(actions)
        assert len(results) == 2
        assert all(r["status"] == "executed" for r in results)

    def test_gui_element_defaults(self):
        elem = GUIElement(id="x")
        assert elem.type == "button"
        assert elem.bbox == (0, 0, 0, 0)
        assert elem.confidence == 1.0

    def test_gui_action_defaults(self):
        action = GUIAction(type=GUIActionType.WAIT)
        assert action.target == ""
        assert action.value == ""
        assert action.delay == 0.0
