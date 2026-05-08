"""文本编辑器后端测试（纯 Python 后备实现）"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest
from src.plugins.text_editor.backend_fallback import (
    count_lines, get_line_offsets, find_all_occurrences,
    insert_text_at_positions, chunk_read,
)


class TestBackendFallback:
    """纯 Python 后端实现测试"""

    def test_count_lines_empty(self):
        assert count_lines(b"") == 0

    def test_count_lines_single(self):
        assert count_lines(b"hello world") == 1

    def test_count_lines_multiple(self):
        text = b"line1\nline2\nline3\n"
        assert count_lines(text) == 4

    def test_count_lines_crlf(self):
        text = b"line1\r\nline2\r\nline3"
        assert count_lines(text) == 3  # \r 不是换行符

    def test_get_line_offsets(self):
        text = b"ab\ncd\nef"
        offsets = get_line_offsets(text)
        assert offsets == [0, 3, 6]

    def test_get_line_offsets_no_newline(self):
        offsets = get_line_offsets(b"hello")
        assert offsets == [0]

    def test_find_all_occurrences_simple(self):
        text = b"hello world hello"
        pattern = b"hello"
        results = find_all_occurrences(text, len(text), pattern, len(pattern))
        assert results == [0, 12]

    def test_find_all_occurrences_none(self):
        text = b"abcdefg"
        pattern = b"xyz"
        results = find_all_occurrences(text, len(text), pattern, len(pattern))
        assert results == []

    def test_find_all_occurrences_empty_pattern(self):
        results = find_all_occurrences(b"test", 4, b"", 0)
        assert results == []

    def test_insert_text_at_positions_single(self):
        result = insert_text_at_positions("hello world", [5], ", beautiful")
        assert result == "hello, beautiful world"

    def test_insert_text_at_positions_multiple(self):
        result = insert_text_at_positions("abc", [1, 2], "X")
        assert result == "aXbXc"

    def test_insert_text_at_positions_start(self):
        result = insert_text_at_positions("world", [0], "hello ")
        assert result == "hello world"

    def test_insert_text_at_positions_end(self):
        result = insert_text_at_positions("hello", [5], " world")
        assert result == "hello world"

    def test_insert_text_unsorted_positions(self):
        """位置未排序时应自动排序"""
        result = insert_text_at_positions("abc", [2, 1], "X")
        assert result == "aXbXc"

    def test_chunk_read(self, tmp_path):
        """分块读取"""
        filepath = tmp_path / "test.txt"
        content = "Hello World\n" * 1000
        filepath.write_text(content, encoding="utf-8")
        data = chunk_read(str(filepath), chunk_size=64)
        assert data.decode("utf-8") == content
