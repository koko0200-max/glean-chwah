"""AppAgent — 应用专属 Agent 模板。

借鉴 UFO² 的 AppAgent 设计，为常用桌面应用提供预配置的 Agent 知识库。
已内置：ExcelAgent（COM/API 操作）、ChromeAgent（Selenium）、WordAgent/OutlookAgent（预留）。

用法::

    excel = ExcelAgent(uia_controller=uia)
    data = await excel.read_range("Sheet1", "A1:D10")
    await excel.create_chart(data, chart_type="bar")
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class AppContext:
    app_name: str
    window_title: str = ""
    process_id: int = 0
    file_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseAppAgent(ABC):
    app_name: str = "generic"

    def __init__(self, uia_controller: Any = None) -> None:
        self._uia = uia_controller

    @abstractmethod
    async def connect(self, context: AppContext) -> bool: ...
    @abstractmethod
    async def get_capabilities(self) -> list[str]: ...

    @property
    def uia_available(self) -> bool:
        return self._uia is not None and getattr(self._uia, "available", False)


class ExcelAgent(BaseAppAgent):
    """Excel 自动化 Agent。COM API 层优先，UIA 兜底。"""

    app_name = "excel"

    def __init__(self, uia_controller: Any = None) -> None:
        super().__init__(uia_controller)
        self._excel_app: Any = None
        self._com_available = False
        try:
            import win32com.client  # noqa: F401

            self._com_available = True
        except ImportError:
            logger.info("pywin32 not installed; Excel COM disabled")

    async def connect(self, context: AppContext) -> bool:
        if self._com_available:
            try:
                import win32com.client

                self._excel_app = win32com.client.GetObject(Class="Excel.Application")
                logger.info("ExcelAgent: connected via COM")
                return True
            except Exception as _exc:
                try:
                    self._excel_app = win32com.client.Dispatch("Excel.Application")
                    self._excel_app.Visible = True
                    logger.info("ExcelAgent: launched via COM")
                    return True
                except Exception as e:
                    logger.warning("ExcelAgent: COM failed: %s", e)
        if self.uia_available:
            return self._uia.connect(window_title=context.window_title or "Excel")
        return False

    async def get_capabilities(self) -> list[str]:
        return [
            "read_range",
            "write_range",
            "create_chart",
            "apply_formula",
            "add_sheet",
            "auto_filter",
            "pivot_table",
        ]

    async def read_range(self, sheet: str, range_str: str) -> list[list[Any]] | None:
        if self._com_available and self._excel_app:
            try:
                data = self._excel_app.Worksheets(sheet).Range(range_str).Value
                return list(data) if isinstance(data, tuple) else [[data]]
            except Exception as e:
                logger.warning("ExcelAgent: COM read_range failed: %s", e)
        return None

    async def write_range(self, sheet: str, range_str: str, data: list[list[Any]]) -> bool:
        if self._com_available and self._excel_app:
            try:
                self._excel_app.Worksheets(sheet).Range(range_str).Value = data
                return True
            except Exception as e:
                logger.warning("ExcelAgent: COM write_range failed: %s", e)
        return False

    async def create_chart(
        self, data_range: str, chart_type: str = "bar", sheet: str = "Sheet1"
    ) -> bool:
        if self._com_available and self._excel_app:
            try:
                ws = self._excel_app.Worksheets(sheet)
                chart = ws.Shapes.AddChart2(Style=-1).Chart
                chart.SetSourceData(ws.Range(data_range))
                chart.ChartType = {"bar": 51, "line": 4, "pie": 5, "scatter": -4169}.get(
                    chart_type, 51
                )
                return True
            except Exception as e:
                logger.warning("ExcelAgent: COM create_chart failed: %s", e)
        return False

    async def apply_formula(self, sheet: str, cell: str, formula: str) -> bool:
        if self._com_available and self._excel_app:
            try:
                self._excel_app.Worksheets(sheet).Range(cell).Formula = formula
                return True
            except Exception as _exc:
                return False
        return False

    async def add_sheet(self, name: str) -> bool:
        if self._com_available and self._excel_app:
            try:
                self._excel_app.Worksheets.Add().Name = name
                return True
            except Exception as _exc:
                return False
        return False


class ChromeAgent(BaseAppAgent):
    """Chrome 浏览器自动化 Agent。通过 Selenium WebDriver 控制。"""

    app_name = "chrome"

    def __init__(self, uia_controller: Any = None) -> None:
        super().__init__(uia_controller)
        self._driver: Any = None
        self._selenium_available = False
        try:
            import selenium  # noqa: F401

            self._selenium_available = True
        except ImportError:
            logger.info("selenium not installed; Chrome automation disabled")

    async def connect(self, context: AppContext) -> bool:
        if self._selenium_available:
            try:
                from selenium import webdriver
                from selenium.webdriver.chrome.options import Options

                opts = Options()
                opts.add_argument("--remote-debugging-port=9222")
                self._driver = webdriver.Chrome(options=opts)
                return True
            except Exception as e:
                logger.warning("ChromeAgent: Selenium failed: %s", e)
        return False

    async def get_capabilities(self) -> list[str]:
        return [
            "navigate",
            "click",
            "type_text",
            "screenshot",
            "get_page_source",
            "execute_js",
            "fill_form",
        ]

    async def navigate(self, url: str) -> bool:
        if self._driver:
            self._driver.get(url)
            return True
        return False

    async def screenshot(self, path: str = "screenshot.png") -> str | None:
        if self._driver:
            self._driver.save_screenshot(path)
            return path
        return None

    async def execute_js(self, script: str) -> Any:
        if self._driver:
            return self._driver.execute_script(script)
        return None


class WordAgent(BaseAppAgent):
    app_name = "word"

    async def connect(self, context: AppContext) -> bool:
        logger.info("WordAgent: not yet implemented (reserved slot)")
        return False

    async def get_capabilities(self) -> list[str]:
        return ["open_document", "extract_text", "replace_text", "insert_table", "convert_to_pdf"]


class OutlookAgent(BaseAppAgent):
    app_name = "outlook"

    async def connect(self, context: AppContext) -> bool:
        logger.info("OutlookAgent: not yet implemented (reserved slot)")
        return False

    async def get_capabilities(self) -> list[str]:
        return [
            "send_email",
            "read_inbox",
            "search_emails",
            "create_meeting",
            "download_attachments",
        ]


_AGENT_REGISTRY: dict[str, type[BaseAppAgent]] = {
    "excel": ExcelAgent,
    "chrome": ChromeAgent,
    "word": WordAgent,
    "outlook": OutlookAgent,
}


def create_app_agent(app_name: str, uia_controller: Any = None) -> BaseAppAgent | None:
    cls = _AGENT_REGISTRY.get(app_name.lower())
    return cls(uia_controller=uia_controller) if cls else None


def list_app_agents() -> list[str]:
    return list(_AGENT_REGISTRY.keys())
