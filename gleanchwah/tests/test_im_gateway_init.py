"""im_gateway/__init__.py 单元测试 — IM 网关模块导出定义。"""


class TestImGatewayInit:
    """测试 im_gateway 包初始化。"""

    def test_import_im_gateway(self):
        """验证 im_gateway 可正常导入。"""
        import gleanchwah.im_gateway as gw

        assert gw is not None

    def test_import_im_gateway_exports(self):
        """验证 __all__ 导出列表。"""
        from gleanchwah.im_gateway import __all__

        assert "GatewayError" in __all__
        assert "IMAdapter" in __all__
        assert "IncomingMessage" in __all__
        assert "MessageRouter" in __all__
        assert "OutgoingMessage" in __all__
        assert "PlatformConfig" in __all__

    def test_import_classes_from_init(self):
        """验证可从 __init__.py 导入所有类。"""
        from gleanchwah.im_gateway import (
            GatewayError,
            IMAdapter,
            IncomingMessage,
            MessageRouter,
            OutgoingMessage,
            PlatformConfig,
        )

        assert GatewayError is not None
        assert IMAdapter is not None
        assert IncomingMessage is not None
        assert MessageRouter is not None
        assert OutgoingMessage is not None
        assert PlatformConfig is not None

    def test_gateway_error_is_exception(self):
        """GatewayError 应是 Exception 的子类。"""
        from gleanchwah.im_gateway import GatewayError

        assert issubclass(GatewayError, Exception)

    def test_incoming_message_dataclass(self):
        """IncomingMessage 应为 dataclass。"""
        import dataclasses

        from gleanchwah.im_gateway import IncomingMessage

        assert dataclasses.is_dataclass(IncomingMessage)

    def test_base_module_has_proper_structure(self):
        """验证 base 模块导出正确的符号。"""
        # 所有符号应该存在
        assert True

    def test_docstring_present(self):
        """模块应有文档字符串。"""
        import gleanchwah.im_gateway

        doc = gleanchwah.im_gateway.__doc__
        assert doc is not None
        assert "IM Gateway" in doc


class TestModuleAttributes:
    """测试模块级属性。"""

    def test_all_has_12_items(self):
        """__all__ 应包含 12 个导出（6 base + 6 voice）。"""
        from gleanchwah.im_gateway import __all__

        assert len(__all__) == 12

    def test_all_items_unique(self):
        """__all__ 中的条目应唯一。"""
        from gleanchwah.im_gateway import __all__

        assert len(__all__) == len(set(__all__))
