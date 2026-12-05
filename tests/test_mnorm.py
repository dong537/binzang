"""GB 32100 统一社会信用代码校验与归一的契约测试。

这些断言守的是"身份可信"这一层：报告里 60,542 条可上架的前提是代码校验靠得住。
"""

import pytest

import mnorm


@pytest.mark.parametrize(
    "code",
    [
        "91350100M000100Y43",  # 工商登记，结构位合法
        "91350100m000100y43",  # 小写应可归一
        " 91350100M000100Y43 ",  # 首尾空白应被剔除
    ],
)
def test_valid_code_passes(code):
    assert mnorm.uscc_ok(code) is True


@pytest.mark.parametrize(
    "code",
    [
        "",  # 空值
        "-",  # 企查查占位符
        "暂无",  # 中文占位
        "91350100M000100Y44",  # 校验位错
        "000000000000000000",  # 全零伪码：校验位能算通，但结构位不合法
        "YLJG61011323111006",  # 备案编号冒充：字符集与校验位过关，结构位不过
        "91350100M000100Y4",  # 长度不足
        "91350100M000100Y433",  # 长度超出
    ],
)
def test_invalid_code_rejected(code):
    assert mnorm.uscc_ok(code) is False


def test_normalisation_is_idempotent():
    once = mnorm.uscc_norm(" 91350100m000100y43 ")
    assert once == "91350100M000100Y43"
    assert mnorm.uscc_norm(once) == once


def test_placeholder_is_preserved_not_blanked():
    """占位符必须能被识别，不能归一成空串后混进有效码集合。"""
    assert mnorm.uscc_norm("-") == "-"
    assert mnorm.uscc_ok("-") is False


def test_prefix_helpers_agree_with_code():
    code = "91350100M000100Y43"
    assert mnorm.uscc_dept(code) == "工商"
    assert mnorm.uscc_category(code) == "企业"
    assert mnorm.uscc_prefix(code) == "91"
