"""Bounded terminal text rendering for job excerpts, never execution decisions.

Replay the ordered job tail to resolve readline redraws and cursor overwrites.
This is a text view, not a full-screen terminal emulator or a completion signal.
"""
import re
import unicodedata

TOKENS = re.compile(
    r'\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)'
    r'|\x1bk[^\x1b]*\x1b\\'
    r'|\x1b[P^_].*?\x1b\\'
    r'|\x1b\[[0-?]*[ -/]*[@-~]'
    r'|\x1b[()][0-2A-Z0-9]|\x1b.'
    r'|[^\x1b]', re.DOTALL,
)
MAX_ROWS = 1000
MAX_COLUMNS = 4096


def render_terminal_text(content):
    rows = [[]]
    row = col = 0
    saved = (0, 0)

    def ensure_row():
        while len(rows) <= row:
            rows.append([])

    def write(char):
        nonlocal col
        cells = rows[row]
        if unicodedata.combining(char):
            index = min(col, len(cells)) - 1
            while index >= 0 and cells[index] == '':
                index -= 1
            if index >= 0:
                cells[index] += char
            return
        width = 2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1
        if col + width > MAX_COLUMNS:
            return
        cells.extend(' ' for _ in range(col + width - len(cells)))
        # Clear both halves when an overwrite intersects a wide glyph.
        for index in range(col, col + width):
            if cells[index] == '' and index:
                cells[index - 1] = ' '
            elif index + 1 < len(cells) and cells[index + 1] == '':
                cells[index + 1] = ' '
        cells[col:col + width] = [char] + [''] * (width - 1)
        col += width

    for match in TOKENS.finditer(content):
        token = match.group()
        if token.startswith('\x1b['):
            final = token[-1]
            params = token[2:-1]
            if not all(c.isdigit() or c == ';' for c in params):
                continue  # modes, colours and other private terminal controls
            values = [int(v[:8]) if v else 0 for v in params.split(';')]
            n = values[0] or 1
            if final == 'A': row = max(0, row - n)
            elif final in ('B', 'e'): row = min(MAX_ROWS - 1, row + n)
            elif final in ('C', 'a'): col = min(MAX_COLUMNS - 1, col + n)
            elif final == 'D': col = max(0, col - n)
            elif final in ('G', '`'): col = min(MAX_COLUMNS - 1, n - 1)
            elif final == 'E': row, col = min(MAX_ROWS - 1, row + n), 0
            elif final == 'F': row, col = max(0, row - n), 0
            elif final in ('H', 'f'):
                row = min(MAX_ROWS - 1, n - 1)
                col = min(MAX_COLUMNS - 1, (values[1] or 1) - 1) if len(values) > 1 else 0
            elif final == 's': saved = row, col
            elif final == 'u': row, col = saved
            ensure_row()
            cells = rows[row]
            if final == 'K':
                if values[0] == 0: del cells[col:]
                elif values[0] == 1: cells[:min(col + 1, len(cells))] = [' '] * min(col + 1, len(cells))
                elif values[0] == 2: cells.clear()
            elif final == 'J':
                if values[0] in (2, 3): rows = [[] for _ in rows]
                elif values[0] == 0:
                    del cells[col:]
                    del rows[row + 1:]
            elif final == 'P': del cells[col:col + n]
            elif final == 'X':
                end = min(len(cells), col + n)
                cells[col:end] = [' '] * max(0, end - col)
        elif token.startswith('\x1b'):
            if token == '\x1b7': saved = row, col
            elif token == '\x1b8': row, col = saved
        elif token == '\r': col = 0
        elif token == '\n':
            row += 1
            if row >= MAX_ROWS:
                rows.pop(0)
                row -= 1
            ensure_row()
        elif token == '\b': col = max(0, col - 1)
        elif token == '\t': col = min(MAX_COLUMNS - 1, (col // 8 + 1) * 8)
        elif ord(token) >= 32 and token != '\x7f': write(token)
    return '\n'.join(''.join(cells).rstrip() for cells in rows)
