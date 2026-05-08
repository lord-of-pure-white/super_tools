"""纯 Python 实现的后备 —— 当 Cython 模块未编译时使用

提供与 editor_backend.pyx 相同的接口。
"""


def count_lines(data: bytes, data_len: int = -1) -> int:
    if data_len < 0:
        data_len = len(data)
    if data_len == 0:
        return 0
    return data[:data_len].count(10) + 1


def get_line_offsets(data: bytes, data_len: int = -1) -> list:
    if data_len < 0:
        data_len = len(data)
    offsets = [0]
    for i in range(data_len):
        if data[i] == 10:  # '\n'
            offsets.append(i + 1)
    return offsets


def find_all_occurrences(text: bytes, text_len: int,
                          pattern: bytes, pattern_len: int) -> list:
    results = []
    if pattern_len == 0 or text_len < pattern_len:
        return results
    for i in range(text_len - pattern_len + 1):
        if text[i:i + pattern_len] == pattern:
            results.append(i)
    return results


def insert_text_at_positions(original: str, positions: list, insert_text: str) -> str:
    orig_bytes = original.encode('utf-8')
    ins_bytes = insert_text.encode('utf-8')
    sorted_pos = sorted(positions)

    parts = []
    prev = 0
    for pos in sorted_pos:
        parts.append(orig_bytes[prev:pos])
        parts.append(ins_bytes)
        prev = pos
    parts.append(orig_bytes[prev:])
    return b''.join(parts).decode('utf-8')


def chunk_read(filepath: str, chunk_size: int = 65536) -> bytes:
    chunks = []
    with open(filepath, 'rb') as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            chunks.append(chunk)
    return b''.join(chunks)
