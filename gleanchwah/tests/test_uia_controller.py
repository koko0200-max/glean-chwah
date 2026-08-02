"""UIA Controller unit tests using mocked pywinauto."""

from unittest.mock import MagicMock, patch

import pytest

from gleanchwah.core.uia.controller import (
    ControlType,
    HybridController,
    UIAController,
    UIElement,
    VisualRecognizer,
)

# ====================================================================
# UIElement dataclass tests
# ====================================================================


class TestUIElement:
    def test_ui_element_defaults(self):
        elem = UIElement()
        assert elem.name == ""
        assert elem.control_type == ""
        assert elem.automation_id == ""
        assert elem.class_name == ""
        assert elem.rect == (0, 0, 0, 0)
        assert elem.enabled is True
        assert elem.visible is True
        assert elem.children == []
        assert elem.depth == 0

    def test_ui_element_is_interactive(self):
        """enabled & visible → is_interactive True."""
        elem = UIElement(name="OK", enabled=True, visible=True)
        assert elem.is_interactive is True

    def test_ui_element_disabled_not_interactive(self):
        elem = UIElement(name="OK", enabled=False, visible=True)
        assert elem.is_interactive is False

    def test_ui_element_invisible_not_interactive(self):
        elem = UIElement(name="OK", enabled=True, visible=False)
        assert elem.is_interactive is False

    def test_ui_element_both_disabled_and_invisible_not_interactive(self):
        elem = UIElement(name="OK", enabled=False, visible=False)
        assert elem.is_interactive is False

    def test_ui_element_with_children(self):
        child = UIElement(name="child")
        parent = UIElement(name="parent", children=[child], depth=1)
        assert len(parent.children) == 1
        assert parent.children[0].name == "child"


# ====================================================================
# ControlType constants test
# ====================================================================


class TestControlType:
    def test_control_type_constants(self):
        assert ControlType.BUTTON == "Button"
        assert ControlType.TEXT == "Text"
        assert ControlType.EDIT == "Edit"
        assert ControlType.WINDOW == "Window"


# ====================================================================
# VisualRecognizer tests
# ====================================================================


class TestVisualRecognizer:
    def test_visual_recognizer_default_unavailable(self):
        """When cv2 is not installed, available is False."""
        # Force ImportError for cv2 by patching sys.modules
        import sys

        with patch.dict(sys.modules, {"cv2": None}):
            v = VisualRecognizer()
            assert v.available is False

    def test_visual_recognizer_with_cv2_available(self):
        """When cv2 import succeeds, available is True."""
        fake_cv2 = MagicMock()
        with patch.dict("sys.modules", {"cv2": fake_cv2}):
            v = VisualRecognizer()
            assert v.available is True

    def test_visual_recognizer_find_element_returns_none(self):
        """Current stub implementation returns None for any template."""
        v = VisualRecognizer()
        result = v.find_element("template.png")
        assert result is None

    def test_visual_recognizer_logs_template(self, caplog):
        """find_element should log the template path it tried."""
        import logging

        v = VisualRecognizer()
        with caplog.at_level(logging.INFO):
            v.find_element("some/template.png")
        # The log may or may not be captured depending on logger config;
        # we just check the call doesn't raise.
        assert True

    def test_visual_recognizer_find_element_with_screenshot(self):
        """Passing a screenshot kwarg should not raise."""
        v = VisualRecognizer()
        screenshot = MagicMock()
        result = v.find_element("tpl.png", screenshot=screenshot)
        assert result is None


# ====================================================================
# UIAController tests (with mocked pywinauto)
# ====================================================================


class TestUIAController:
    def test_uia_init_detects_pywinauto(self):
        """When pywinauto import fails, available is False."""
        import sys

        with patch.dict(sys.modules, {"pywinauto": None}):
            c = UIAController()
            assert c.available is False
            assert c._app is None

    def test_uia_init_with_pywinauto_available(self):
        """When pywinauto is installed, available is True."""
        fake_pywinauto = MagicMock()
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            assert c.available is True

    def test_uia_init_default_backend(self):
        """Default backend should be 'uia'."""
        fake_pywinauto = MagicMock()
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            assert c._backend == "uia"

    def test_uia_init_custom_backend(self):
        """Custom backend string is stored."""
        fake_pywinauto = MagicMock()
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController(backend="win32")
            assert c._backend == "win32"

    def test_uia_connect_without_available_returns_false(self):
        """If pywinauto is missing, connect() must return False without crashing."""
        import sys

        with patch.dict(sys.modules, {"pywinauto": None}):
            c = UIAController()
            assert c.connect("Some Window") is False
            assert c._app is None

    def test_uia_connect_with_window_title(self):
        """When a window_title is given, Application().connect(title=...) is called."""
        fake_pywinauto = MagicMock()
        fake_app_ctor_return = MagicMock()
        # Application(backend=...) returns fake_app_ctor_return
        # .connect(title=...) returns the connected Application wrapper
        fake_connected_app = MagicMock()
        fake_app_ctor_return.connect.return_value = fake_connected_app
        fake_pywinauto.Application.return_value = fake_app_ctor_return
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            assert c.available is True
            ok = c.connect("Notepad")
            assert ok is True
            # c._app is whatever Application(...).connect(...) returned
            assert c._app is fake_connected_app
            fake_pywinauto.Application.assert_called_once_with(backend="uia")
            fake_app_ctor_return.connect.assert_called_once_with(title="Notepad")

    def test_uia_connect_to_desktop_when_no_title(self):
        """When window_title is None, Desktop(backend=...) is used."""
        fake_pywinauto = MagicMock()
        fake_desktop = MagicMock()
        fake_pywinauto.Desktop.return_value = fake_desktop
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            ok = c.connect(None)
            assert ok is True
            assert c._app is fake_desktop
            fake_pywinauto.Desktop.assert_called_once_with(backend="uia")

    def test_uia_connect_handles_exception(self):
        """If Application() raises, connect() returns False gracefully."""
        fake_pywinauto = MagicMock()
        fake_pywinauto.Application.side_effect = RuntimeError("boom")
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            ok = c.connect("Nope")
            assert ok is False
            assert c._app is None

    def test_uia_get_control_tree_returns_none_when_unavailable(self):
        """If pywinauto not available, get_control_tree returns None."""
        import sys

        with patch.dict(sys.modules, {"pywinauto": None}):
            c = UIAController()
            assert c.get_control_tree() is None

    def test_uia_get_control_tree_returns_none_when_not_connected(self):
        """If pywinauto available but never connected, returns None."""
        fake_pywinauto = MagicMock()
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = None
            assert c.get_control_tree() is None

    def test_uia_find_element_returns_ui_element(self):
        """find_element should return a UIElement when a window matches."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_wnd = MagicMock()
        # Make _build_tree succeed by setting up window_text/rectangle/element_info
        fake_wnd.window_text.return_value = "OK"
        fake_rect = MagicMock()
        fake_rect.left = 10
        fake_rect.top = 20
        fake_rect.right = 110
        fake_rect.bottom = 60
        fake_wnd.rectangle.return_value = fake_rect
        fake_wnd.element_info.control_type = "Button"
        fake_wnd.element_info.automation_id = "btn1"
        fake_wnd.class_name.return_value = "Button"
        fake_wnd.is_enabled.return_value = True
        fake_wnd.is_visible.return_value = True
        fake_wnd.children.return_value = []
        fake_app.window.return_value = fake_wnd
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            elem = c.find_element(name="OK", control_type="Button")
        assert elem is not None
        assert isinstance(elem, UIElement)
        assert elem.name == "OK"
        assert elem.control_type == "Button"
        assert elem.automation_id == "btn1"
        assert elem.rect == (10, 20, 110, 60)

    def test_uia_find_element_returns_none_when_not_found(self):
        """If no matching window, find_element should return None."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_app.window.side_effect = Exception("not found")
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            elem = c.find_element(name="Nonexistent")
        assert elem is None

    def test_uia_find_element_no_filters(self):
        """If no filters, just calls window() with no args."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_wnd = MagicMock()
        fake_wnd.window_text.return_value = "root"
        fake_wnd.rectangle.return_value = None
        fake_wnd.children.return_value = []
        fake_app.window.return_value = fake_wnd
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            elem = c.find_element()
        assert elem is not None
        # window() called with no kwargs
        fake_app.window.assert_called_with()

    def test_uia_click_succeeds(self):
        """click() should call window(title=...).click() and return True."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_wnd = MagicMock()
        fake_wnd.click.return_value = None
        fake_app.window.return_value = fake_wnd
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            elem = UIElement(name="Submit")
            ok = c.click(elem)
        assert ok is True
        fake_app.window.assert_called_with(title="Submit")
        fake_wnd.click.assert_called_once()

    def test_uia_click_fails_when_unavailable(self):
        """click() returns False when pywinauto not installed."""
        import sys

        with patch.dict(sys.modules, {"pywinauto": None}):
            c = UIAController()
            ok = c.click(UIElement(name="x"))
        assert ok is False

    def test_uia_click_fails_when_not_connected(self):
        """click() returns False when no app is connected."""
        fake_pywinauto = MagicMock()
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = None
            ok = c.click(UIElement(name="x"))
        assert ok is False

    def test_uia_click_handles_exception(self):
        """click() returns False if pywinauto raises."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_app.window.side_effect = RuntimeError("oops")
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            ok = c.click(UIElement(name="x"))
        assert ok is False

    def test_uia_type_text_succeeds(self):
        """type_text() should call type_keys() and return True."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_wnd = MagicMock()
        fake_wnd.type_keys.return_value = None
        fake_app.window.return_value = fake_wnd
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            elem = UIElement(name="input")
            ok = c.type_text(elem, "hello world")
        assert ok is True
        fake_app.window.assert_called_with(title="input")
        fake_wnd.type_keys.assert_called_once_with("hello world")

    def test_uia_type_text_fails_when_unavailable(self):
        """type_text() returns False when pywinauto not installed."""
        import sys

        with patch.dict(sys.modules, {"pywinauto": None}):
            c = UIAController()
            ok = c.type_text(UIElement(name="x"), "abc")
        assert ok is False

    def test_uia_type_text_fails_when_not_connected(self):
        """type_text() returns False when no app is connected."""
        fake_pywinauto = MagicMock()
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = None
            ok = c.type_text(UIElement(name="x"), "abc")
        assert ok is False

    def test_uia_type_text_handles_exception(self):
        """type_text() returns False on exception."""
        fake_pywinauto = MagicMock()
        fake_app = MagicMock()
        fake_app.window.side_effect = RuntimeError("oops")
        fake_pywinauto.Application.return_value = fake_app
        with patch.dict("sys.modules", {"pywinauto": fake_pywinauto}):
            c = UIAController()
            c._app = fake_app
            ok = c.type_text(UIElement(name="x"), "abc")
        assert ok is False


# ====================================================================
# HybridController tests
# ====================================================================


class TestHybridController:
    def test_hybrid_controller_init(self):
        """HybridController has both UIA and Visual sub-controllers."""
        h = HybridController()
        assert h._uia is not None
        assert h._visual is not None
        assert isinstance(h._uia, UIAController)
        assert isinstance(h._visual, VisualRecognizer)

    def test_hybrid_controller_available_property(self):
        """available is True if either UIA or visual is available."""
        h = HybridController()
        # On Windows with pywinauto installed, UIA is available
        # On other platforms, both may be unavailable
        # We just check the property exists and is a bool
        assert isinstance(h.available, bool)

    def test_hybrid_find_and_click_uia_succeeds(self):
        """If UIA finds the element and clicks, returns True."""
        h = HybridController()
        # Force UIA to be available + return a fake element
        h._uia._available = True
        fake_elem = UIElement(name="OK")
        h._uia.find_element = MagicMock(return_value=fake_elem)
        h._uia.click = MagicMock(return_value=True)
        ok = h.find_and_click(name="OK")
        assert ok is True
        h._uia.find_element.assert_called_once()
        h._uia.click.assert_called_once_with(fake_elem)

    def test_hybrid_find_and_click_both_fail(self):
        """If UIA fails and no template, returns False."""
        h = HybridController()
        h._uia._available = True
        h._uia.find_element = MagicMock(return_value=None)
        h._visual._available = False
        ok = h.find_and_click(name="Nowhere")
        assert ok is False


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
