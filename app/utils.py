"""
共通ユーティリティ関数
"""


def filter_text(text: str, min_length: int = 2, exclude_whitespace_only: bool = True) -> str:
    """基本的なテキストフィルタリング（品質向上用）"""
    if not text:
        return ""

    if exclude_whitespace_only and not text.strip():
        return ""

    if len(text.strip()) < min_length:
        return ""

    return text
