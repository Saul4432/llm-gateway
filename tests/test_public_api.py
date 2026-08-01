"""The public API is a contract: everything in __all__ must import and exist."""

import llmgw


def test_all_exports_exist() -> None:
    for name in llmgw.__all__:
        assert hasattr(llmgw, name), f"llmgw.{name} missing"


def test_version_is_semver() -> None:
    assert all(part.isdigit() for part in llmgw.__version__.split("."))
