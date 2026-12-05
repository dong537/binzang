# -*- coding: utf-8 -*-
"""共享清洗与校验工具（v3.11 映射流水线用）。
只做纯函数，不读写文件，供 scan_pool / s5_* / s6_* 复用。
"""
import re
import unicodedata

# GB 32100-2015 统一社会信用代码字符集与加权因子
_USCC_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY"
_USCC_W = [1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28]
# 第 1 位登记管理部门代码：1 机构编制 / 5 民政 / 9 工商 / Y 其他（司法、宗教、农业等）
_USCC_DEPT = set("159Y")

# 第 1 位登记管理部门代码 -> 名称（GB 32100 表 1）
DEPT = {
    "1": "机构编制", "2": "外交", "3": "司法行政", "4": "文化",
    "5": "民政", "6": "旅游", "7": "宗教", "8": "工会", "9": "工商", "Y": "其他",
}
# 前 2 位机构类别代码 -> 名称（常用子集）
CATEGORY = {
    "11": "机关", "12": "事业单位", "13": "中央编办直接管理机构编制的群众团体",
    "19": "其他机构编制",
    "51": "社会团体", "52": "民办非企业单位", "53": "基金会", "54": "社会服务机构",
    "55": "宗教活动场所法人",
    "91": "企业", "92": "个体工商户", "93": "农民专业合作社",
}

# 养老机构语义词（用于判断工商主体名称是否机构语义）
ORG_WORDS = re.compile(
    r"养老|敬老|护老|颐养|养护|疗养|老年公寓|老年福利|福利院|护理院|老人院|"
    r"托老|日间照料|居家养老|养老院|敬老院|寿星|夕阳红|安老|长者"
)
# 经营范围里的强信号（仅用于把无名称信号的主体纳入池子，不单独作为机构认定）
BIZ_WORDS = re.compile(r"养老服务|集中养老|机构养老|居家养老服务|老年人照料|托养服务")

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[，,。.、；;：:！!？?…·\u00b7*#＃\-—_~`\"'“”‘’《》<>【】\[\]{}]")
_BRACKET_PAIRS = ["（）", "()", "〔〕", "[]", "【】", "《》"]


def to_half(s, keep_brackets=False):
    """全角字母数字与常见符号转半角，去掉不可见字符。
    keep_brackets=True 时保留全角括号原样（中文机构名习惯用全角括号）。
    """
    if not isinstance(s, str):
        return ""
    s = s.replace("\u3000", " ").replace("\u00a0", " ").replace("\u200b", "")
    out = []
    for ch in s:
        code = ord(ch)
        if code == 0x3000:
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:
            if keep_brackets and ch in "（）":
                out.append(ch)
            else:
                out.append(chr(code - 0xFEE0))
        elif unicodedata.category(ch) == "Cf":
            continue
        else:
            out.append(ch)
    return "".join(out)


def fix_brackets(s):
    """括号配平：保留原有全角/半角风格，只修配平关系，丢弃孤立括号。
    例：「XX中心(YY公司）」-> 「XX中心(YY公司)」
    """
    s = to_half(s, keep_brackets=True)
    out = []
    stack = []  # 记录每个未闭合左括号的风格
    for ch in s:
        if ch in "(（":
            stack.append("（" if ch == "（" else "(")
            out.append(ch)
        elif ch in ")）":
            if stack:
                style = stack.pop()
                out.append("）" if style == "（" else ")")
            # 无配对的右括号直接丢弃
        else:
            out.append(ch)
    if stack:  # 有未闭合左括号：保留文本，补上对应右括号
        for style in reversed(stack):
            out.append("）" if style == "（" else ")")
    return "".join(out)


def clean_name(s):
    """名称清洗：配平括号、去空白与装饰符号，保留括号内容与公司后缀。
    用于展示与一级匹配键。
    """
    s = fix_brackets(str(s or ""))
    s = _WS.sub("", s)
    s = s.replace("．", ".").replace("。", "")
    s = s.strip(" .,;:、-—")
    return s


def name_core(s):
    """名称核心键：去括号内容、去行政区划后仍保留主体字号，用于二级匹配。
    仅在「同区县 + 同类型」条件下使用，不单独作为事实认定依据。
    """
    s = clean_name(s)
    s = re.sub(r"\([^)]*\)", "", s)
    return s


def name_flat(s):
    """匹配用扁平键：去所有标点与括号符号，仅留汉字/字母/数字。"""
    s = fix_brackets(str(s or ""))
    s = _WS.sub("", s)
    return _PUNCT.sub("", s).replace("(", "").replace(")", "")


def uscc_norm(s):
    """信用代码归一：去空白、转大写。"""
    return _WS.sub("", str(s or "")).upper()


def uscc_ok(code, strict=True):
    """GB 32100 校验：字符集 + 校验位 + **结构位**。返回 bool。

    v3.17 修补（重要）：原实现只验字符集与校验位，有两类伪码能通过：
      1) 全零码 `000000000000000000`——`sum(0*w)=0`，`31-0%31=31→0`，校验位算出也是 '0'，
         于是「全零」被判为合法。湖南省民政厅省级备案表里就有 26 行用它当「无码」占位符，
         v3.15/v3.16 曾把 31 行这样的占位码写进可信映射。
      2) 备案编号冒充——`YLJG61011323111006`（YLJG = 「养老机构」拼音首字母），
         恰好字符集与校验位都过关。

    strict=True 时额外要求 GB32100 的两个结构位：
      - 第 1 位：登记管理部门代码，只能是 1(机构编制) / 5(民政) / 9(工商) / Y(其他)
      - 第 3–8 位：登记管理机关行政区划码，必须是 6 位数字
    """
    c = uscc_norm(code)
    if len(c) != 18:
        return False
    if any(ch not in _USCC_CHARS for ch in c):
        return False
    if strict:
        if c[0] not in _USCC_DEPT:
            return False
        if not c[2:8].isdigit():
            return False
    s = sum(_USCC_CHARS.index(c[i]) * _USCC_W[i] for i in range(17))
    r = 31 - (s % 31)
    r = 0 if r == 31 else r
    return _USCC_CHARS[r] == c[17]


def uscc_bad_reason(code):
    """返回该码不合法的原因，合法返回空串。用于质量台账，不参与判定。"""
    c = uscc_norm(code)
    if len(c) != 18:
        return f"长度{len(c)}"
    if any(ch not in _USCC_CHARS for ch in c):
        return "字符集非法"
    if c[0] not in _USCC_DEPT:
        return "登记管理部门代码非法"
    if c == "0" * 18:
        return "全零占位"
    if not c[2:8].isdigit():
        return "行政区划段非数字"
    if not uscc_ok(c):
        return "校验位不通过"
    return ""


def uscc_prefix(code):
    """取前 2 位机构类别代码（如 52 / 12 / 91）。"""
    c = uscc_norm(code)
    return c[:2] if len(c) >= 2 else ""


def uscc_category(code):
    """机构类别名称（GB 32100 前 2 位）。"""
    return CATEGORY.get(uscc_prefix(code), "")


def uscc_dept(code):
    """登记管理部门名称（GB 32100 第 1 位）。"""
    c = uscc_norm(code)
    return DEPT.get(c[:1], "") if c else ""


def is_enterprise_code(code):
    """是否工商登记的企业/个体/农合代码（9 开头）。"""
    return uscc_prefix(code).startswith("9")


def is_civil_code(code):
    """是否民政登记（5x）或机构编制（1x）等非企业代码。"""
    p = uscc_prefix(code)
    return p[:1] in ("1", "5")


def addr_norm(s, province="", city="", district=""):
    """地址归一：全角转半角、去重复层级前缀、合并重复半段、统一「号」前后空白。
    只做字符串规范化与去冗余，不做补全推断。
    """
    raw = to_half(str(s or "")).strip()
    if not raw:
        return ""
    # 1) 空格分隔的两段若互为重复（如「新河镇-三堤东村 新河镇三堤东村新坡路70号」），取信息更全的一段
    parts = ["".join(p.split()) for p in re.split(r"\s+", raw) if p.strip()]
    if len(parts) >= 2:
        keep = max(parts, key=len)
        if any(k != keep and (k in keep or seq_ratio(k, keep) > 0.7) for k in parts):
            raw = keep
    a = _WS.sub("", raw)
    a = a.replace("－", "-").replace("—", "-")

    # 2) 去省/市/区县前缀（直辖市的「重庆」+「重庆市」两种写法都要能吃）
    cands = []
    for g in (district, city, province):
        g = clean_name(g)
        if not g:
            continue
        cands.append(g)
        if not g.endswith(("省", "市", "区", "县", "州", "盟", "旗")):
            cands += [g + "市", g + "省"]
        elif len(g) >= 3 and g[-1] in "省市县区":  # 「南宁市」→「南宁」，吃掉漏写后缀的地址
            cands.append(g[:-1])
    for g in sorted(set(cands), key=len, reverse=True):
        if g and a.startswith(g) and len(a) > len(g) + 1:
            a = a[len(g):]
    # 3) 直辖市剥离省名后残留的「市」（如「重庆市沙坪坝区…」→「市沙坪坝区…」）
    if len(a) > 2 and a[0] == "市" and a[1] in "区县城":
        a = a[1:]
    if a.startswith("中国") and len(a) > 4:
        a = a[2:]
    return a.strip(" .,;-")


def phone_norm(s):
    """电话归一：只留数字与分机符，去 +86 / 0086 前缀与区号括号。"""
    t = to_half(str(s or ""))
    t = re.sub(r"[^\d\-]", "", t)
    t = t.lstrip("-")
    if t.startswith("0086"):
        t = t[4:]
    elif t.startswith("86") and len(t) > 11:
        t = t[2:]
    if t.startswith("1") and len(t) == 11:
        return t
    return t.strip("-")


def seq_ratio(a, b):
    """轻量相似度（difflib），用于第三级线索匹配。"""
    from difflib import SequenceMatcher
    return SequenceMatcher(None, a, b).ratio()


def same_geo(m_prov, m_city, m_dist, g_prov, g_city, g_dist):
    """层级地理一致性判定，返回 '区县' / '市' / '省' / '跨省' / '未知'。
    只做同层级比较，不做行政区划名称归并推断。
    """
    def eq(x, y):
        x, y = clean_name(x), clean_name(y)
        return bool(x) and bool(y) and x == y

    if eq(m_dist, g_dist):
        return "区县"
    if eq(m_city, g_city):
        return "市"
    if eq(m_prov, g_prov):
        return "省"
    if not any([clean_name(x) for x in (m_prov, g_prov)]):
        return "未知"
    return "跨省"
