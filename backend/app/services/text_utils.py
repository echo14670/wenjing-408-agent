"""检索文本预处理：归一化、分词、参数（数字 / 单位）抽取。

设计要点
--------
1. 零强依赖：优先使用 jieba 分词；未安装时自动降级为「英文整词 + 中文 bigram」，
   保证在没有第三方分词库的机器上也能启动服务（降级效果是召回变噪，不会报错）。
2. 408 题干含大量数字与单位（64KB、32 位、4 路）。参数是否一致是判定
   「原题 / 相似题」的关键信号，因此单独提供 extract_numbers() 做参数比对。
3. 归一化统一全角 / 半角、大小写、空白与题号前缀，避免用户复制题干时
   带入的排版差异导致漏召回。
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

try:  # pragma: no cover - 取决于运行环境是否安装 jieba
    import jieba
except Exception:  # noqa: BLE001 - 任何异常都视为不可用，走降级分支
    jieba = None

HAS_JIEBA = jieba is not None

# NFKC 归一化后仍可能残留的排版符号。
_PUNCT_RE = re.compile(r"[^\w\u4e00-\u9fff]+", re.UNICODE)
# 保留“第12题的……”或“第十二题 的……”这类正文引用。
_EXPLICIT_QUESTION_NO_RE = re.compile(
    r"^\s*第\s*(?:\d+|[零〇一二两三四五六七八九十百千]+)\s*(?:小)?题"
    r"(?:\s*[:：]\s*|\s+(?=\S)(?!的|中的|里的)|$)"
)
_NUMBERED_QUESTION_NO_RE = re.compile(
    r"^\s*(?:[（(]\s*\d{1,3}\s*[）)]|[【\[]\s*\d{1,3}\s*[】\]]|"
    # 点号和冒号后紧跟数字时，可能是小数、时间或比例。
    r"\d{1,3}(?:[.．:：](?!\d)|[、)）]))\s*(?=\w)"
)
# 罗马数字保留为召回提示，严格身份比较只接受明确的数字题号。
_LEADING_ROMAN_NO_RE = re.compile(r"^\s*[\[(]?\s*[ivx]{1,3}[.、:)\]]\s*")
_ASCII_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[a-z0-9]+)*")
_ASCII_SPLIT_RE = re.compile(r"[a-z]+|\d+")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
# 参数单位：英文缩写（kb / mb / ns / bps）或常见单字中文单位（位 / 路 / 组 / 行 / 年 ...）。
_UNIT_CHARS = "位路组行次个倍年月日时分秒纳毫微千兆字页块%"
# 英文单位白名单：只认这些后缀，避免「3，FIFO」被归一化成 "3fifo" 后抽成参数 "3fif"。
_ASCII_UNITS = (
    "kbps", "mbps", "gbps", "mhz", "ghz", "khz", "bit", "byte", "bps", "mips",
    "kb", "mb", "gb", "tb", "ns", "us", "ms", "hz", "cpi", "b", "s",
)
_NUMBER_RE = re.compile(
    r"\d+(?:\.\d+)?(?:"
    + "|".join(_ASCII_UNITS)
    + r"|[" + _UNIT_CHARS + r"]"
    r")?"
)

# 只去除明确数值和计量单位之间的横向空白，保留数字本身、符号和单位大小写。
_IDENTITY_UNIT_SPACING_RE = re.compile(
    r"(?<![a-z0-9_.])(\d+(?:\.\d+)?)[ \t\u00a0\u3000]+"
    r"(?=(?:" + "|".join((*_ASCII_UNITS, "kib", "mib", "gib", "tib", "bytes", "bits"))
    + r")(?![a-z0-9_])|[" + _UNIT_CHARS + r"])",
    flags=re.IGNORECASE | re.ASCII,
)
_PROSE_LINE_WRAP_RE = re.compile(r"(?<=[\u3400-\u9fff，。！？；、：])[ \t]*\n[ \t]*(?=[\u3400-\u9fff])")
_LITERAL_FRAGMENT_RE = re.compile(
    r"""(\x60{3}[\s\S]*?\x60{3}|\x60[^\x60\r\n]*\x60|"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|“[^”]*”|‘[^’]*’)"""
)

# 仅过滤高频虚词，不过滤单字实词（"组""位""路"在 408 题干里是有义项的参数词）。
_STOPWORDS = frozenset(
    {
        "的", "了", "是", "在", "和", "与", "及", "对", "某", "请", "问",
        "下列", "关于", "以下", "中", "为", "其", "该", "有", "若", "则",
        "并", "或", "这", "那", "上", "下", "之", "把", "被", "给", "从",
        "到", "于", "以", "而", "且", "所", "等", "一个", "什么", "如何",
    }
)


def _strip_question_number(text: str) -> str:
    value, removed = _EXPLICIT_QUESTION_NO_RE.subn("", text, count=1)
    if removed:
        return value
    return _NUMBERED_QUESTION_NO_RE.sub("", value, count=1)


def normalize(text: str | None) -> str:
    """把任意输入压成可比较的检索串：全角转半角、小写、去空白、去标点、去题号前缀。"""
    if not text:
        return ""
    value = _strip_question_number(str(text))
    value = unicodedata.normalize("NFKC", value).lower()
    value = _LEADING_ROMAN_NO_RE.sub("", value)
    value = re.sub(r"\s+", "", value)
    value = _PUNCT_RE.sub("", value)
    return value


def normalize_identity(text: str | None) -> str:
    """严格比较题目身份，只忽略可确认的复制排版差异。"""
    if not text:
        return ""
    # 前缀与召回使用同一语法。文本内容仍保留全角、大小写、公式和选项顺序。
    fragments = _LITERAL_FRAGMENT_RE.split(_strip_question_number(str(text)).strip())
    for index in range(0, len(fragments), 2):
        prose = fragments[index].replace("\r\n", "\n").replace("\r", "\n")
        prose = _PROSE_LINE_WRAP_RE.sub("", prose)
        fragments[index] = _IDENTITY_UNIT_SPACING_RE.sub(r"\1", prose)
    return "".join(fragments)


def _cjk_bigrams(segment: str) -> list[str]:
    """中文串切 2-gram；单字成串时保留单字，避免短查询丢词。"""
    tokens: list[str] = []
    for run in _CJK_RUN_RE.findall(segment):
        if len(run) == 1:
            tokens.append(run)
            continue
        tokens.extend(run[i : i + 2] for i in range(len(run) - 1))
    return tokens


def _fallback_tokens(normalized: str) -> list[str]:
    """无 jieba 时的降级分词：英文 / 数字整词 + 中文 bigram。"""
    tokens: list[str] = []
    for segment in _ASCII_TOKEN_RE.split(normalized):
        if segment:
            tokens.extend(_cjk_bigrams(segment))
    tokens.extend(_ASCII_TOKEN_RE.findall(normalized))
    return tokens


def _expand_mixed(token: str) -> list[str]:
    """把「数字+字母」粘连的 token 拆开，同时保留原 token。

    归一化会去掉标点，于是「块数 3，FIFO 置换」变成 "3fifo"，jieba 会把它当成一个词，
    导致 "fifo" 这个关键术语匹配不上任何题（实测会让 FIFO / LRU 两类题得分完全相同）。
    这里额外产出 "3" 与 "fifo"，原 token 一并保留，属于只增不减的召回补偿。
    """
    if not token or not token.isascii() or not token.isalnum():
        return [token]
    parts = _ASCII_SPLIT_RE.findall(token)
    if len(parts) <= 1:
        return [token]
    return [token, *parts]


def tokenize(text: str | None) -> list[str]:
    """检索用分词。jieba 可用时走 jieba，否则降级。返回去重无关的 token 列表。"""
    normalized = normalize(text)
    if not normalized:
        return []

    if HAS_JIEBA:  # pragma: no cover - 依赖环境
        raw = jieba.lcut(normalized)
        tokens = [t.strip() for t in raw if t.strip()]
    else:
        tokens = _fallback_tokens(normalized)

    expanded: list[str] = []
    for token in tokens:
        expanded.extend(_expand_mixed(token))
    return [t for t in expanded if t and t not in _STOPWORDS]


def extract_numbers(text: str | None) -> set[str]:
    """抽取题干中的参数（数字 + 单位），用于判断两道题是否为同一道（参数一致）。"""
    normalized = normalize(text)
    if not normalized:
        return set()
    return {m.group(0) for m in _NUMBER_RE.finditer(normalized)}


def unique(items: Iterable[str]) -> list[str]:
    """保持顺序去重。"""
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def warmup() -> None:
    """预热分词器，避免首个请求承担 jieba 首次加载的开销。"""
    if HAS_JIEBA:  # pragma: no cover - 依赖环境
        jieba.lcut("计算机组成原理 Cache 组相联映射")
