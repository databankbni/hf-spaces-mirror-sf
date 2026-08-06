from __future__ import annotations

import pytest

from app.tools.nvd_tool import query_nvd
from app.tools.osv_tool import query_osv


@pytest.mark.integration
def test_real_nvd_lookup() -> None:
    result = query_nvd("CVE-2023-4863")
    assert result is None or result["id"] == "CVE-2023-4863"


@pytest.mark.integration
def test_real_osv_lookup() -> None:
    result = query_osv("django", "2.2.0", "PyPI")
    assert isinstance(result, list)
