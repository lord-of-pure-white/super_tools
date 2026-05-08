# cython: language_level=3
"""文本编辑器 Cython 加速后端

提供高性能文本操作：
- 批量文本插入
- 大文件分块读取
- 行号计算
- 搜索匹配
"""

import cython
from libc.string cimport memcpy, memset
from libc.stdlib cimport malloc, free


@cython.boundscheck(False)
@cython.wraparound(False)
def count_lines(const unsigned char[:] data, int data_len):
    """快速统计文本行数"""
    cdef int i = 0
    cdef int lines = 1

    if data_len == 0:
        return 0

    for i in range(data_len):
        if data[i] == 10:  # '\n'
            lines += 1

    return lines


@cython.boundscheck(False)
@cython.wraparound(False)
def get_line_offsets(const unsigned char[:] data, int data_len):
    """获取每行的起始偏移量"""
    cdef int i = 0
    cdef int line_count = count_lines(data, data_len)
    cdef list offsets = [0]
    cdef int offset = 0

    offsets_reserved = [0] * line_count
    cdef int line_idx = 1

    for i in range(data_len):
        if data[i] == 10:
            offsets_reserved[line_idx] = i + 1
            line_idx += 1

    return offsets_reserved[:line_idx]


@cython.boundscheck(False)
@cython.wraparound(False)
def find_all_occurrences(const unsigned char[:] text, int text_len,
                          const unsigned char[:] pattern, int pattern_len):
    """在文本中查找所有匹配位置（Boyer-Moore风格简化版）

    Returns:
        list[int]: 所有匹配的起始位置
    """
    cdef list results = []
    cdef int i, j

    if pattern_len == 0 or text_len < pattern_len:
        return results

    # 简化搜索：滑动窗口
    for i in range(text_len - pattern_len + 1):
        match = True
        for j in range(pattern_len):
            if text[i + j] != pattern[j]:
                match = False
                break
        if match:
            results.append(i)

    return results


@cython.boundscheck(False)
@cython.wraparound(False)
def insert_text_at_positions(str original, list positions, str insert_text):
    """在多个位置同时插入文本（多光标编辑支持）

    Args:
        original: 原始文本
        positions: 排序后的位置列表
        insert_text: 要插入的文本

    Returns:
        str: 插入后的文本
    """
    cdef bytes orig_bytes = original.encode('utf-8')
    cdef bytes ins_bytes = insert_text.encode('utf-8')
    cdef int orig_len = len(orig_bytes)
    cdef int ins_len = len(ins_bytes)
    cdef int n_pos = len(positions)
    cdef int i, pos, total_len
    cdef unsigned char* result

    # 计算总长度
    total_len = orig_len + n_pos * ins_len

    # 分配结果缓冲区
    result = <unsigned char*>malloc(total_len)
    if result == NULL:
        raise MemoryError()

    try:
        cdef int src_idx = 0, dst_idx = 0
        sorted_positions = sorted(positions)

        for pos in sorted_positions:
            # 复制从当前位置到插入点
            cdef int copy_len = pos - src_idx
            if copy_len > 0:
                memcpy(result + dst_idx, <unsigned char*>orig_bytes + src_idx, copy_len)
                dst_idx += copy_len
                src_idx += copy_len

            # 插入新文本
            memcpy(result + dst_idx, <unsigned char*>ins_bytes, ins_len)
            dst_idx += ins_len

        # 复制剩余部分
        if src_idx < orig_len:
            memcpy(result + dst_idx, <unsigned char*>orig_bytes + src_idx, orig_len - src_idx)
            dst_idx += orig_len - src_idx

        return bytes(result[:dst_idx]).decode('utf-8')
    finally:
        free(result)


def chunk_read(str filepath, int chunk_size=65536):
    """分块读取大文件，避免内存溢出"""
    cdef list chunks = []
    with open(filepath, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            chunks.append(chunk)
    return b''.join(chunks)
