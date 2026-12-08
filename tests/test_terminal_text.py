"""Ordered job text resolves redraws without changing state-machine evidence."""
import unittest

from bridge.context_policy import AIContextPolicy
from bridge.terminal_text import render_terminal_text
from tests import test_terminal_event_order as ordered


class TerminalTextTests(unittest.TestCase):
    def test_readline_repaint_and_real_output(self):
        command = 'echo READY_OK_2026'
        raw = 'e\b' + command + '\r\x1b[2K' + command + '\r\nREADY_OK_2026\r\nprompt$ '
        result = AIContextPolicy.job_output('prompt$ ', raw, command, stream=True)
        self.assertEqual(result['content'], 'READY_OK_2026\nprompt$')
        self.assertNotIn('eecho', result['content'])

    def test_zsh_highlighting_and_st_terminated_titles_preserve_real_output(self):
        command = 'echo READY_OK_2026'
        raw = ('e\becho READY_OK_2026\x1b[18D\x1b[32me\x1b[32mc'
               '\x1b[32mh\x1b[32mo\x1b[39m\x1b[14C\x1b[?1l\x1b>'
               '\x1b[?2004l\r\r\n\x1b]2;echo READY_OK_2026\x1b\\'
               '\x1bkecho\x1b\\READY_OK_2026\r\n'
               '\x1b[1m\x1b[7m%\x1b[0m' + ' ' * 100 + '\r \r'
               '\x1b]2;user@host:directory\x1b\\\x1bkdirectory\x1b\\'
               '\r\x1b[0m\x1b[Jprompt$ \x1b[K\x1b[?2004h')
        result = AIContextPolicy.job_output('prompt$ ', raw, command, stream=True)
        self.assertEqual(result['content'], 'READY_OK_2026\nprompt$')

    def test_carriage_return_backspace_and_erase(self):
        self.assertEqual(render_terminal_text('loading 100%\rOK\x1b[K\r\nabc\bX'), 'OK\nabX')
        self.assertEqual(render_terminal_text('abcdef\x1b[3DXY\x1b[K'), 'abcXY')
        self.assertEqual(render_terminal_text('abcdef\x1b[2G!'), 'a!cdef')

    def test_cursor_up_repaints_existing_row(self):
        self.assertEqual(render_terminal_text('old\r\nsecond\x1b[1A\rnew\x1b[K'), 'new\nsecond')
        self.assertEqual(render_terminal_text('abcdef\x1b[1;3HZ'), 'abZdef')

    def test_metadata_and_unicode_do_not_become_output(self):
        raw = '\x1b]0;window title\x07\x1b[?2004l中文\r\n\x1b[32m你好\x1b[0m'
        self.assertEqual(render_terminal_text(raw), '中文\n你好')
        self.assertEqual(render_terminal_text('中文\x1b[2DX'), '中X')
        self.assertEqual(render_terminal_text('e\u0301\bX'), 'X')

    def test_application_output_matching_command_is_not_globally_deduplicated(self):
        raw = 'echo hello\r\nhello\r\nhello\r\nprompt$ '
        result = AIContextPolicy.job_output('prompt$ ', raw, 'echo hello', stream=True)
        self.assertEqual(result['content'], 'hello\nhello\nprompt$')

    def test_split_escape_sequence_replayed_from_cumulative_tail(self):
        raw = 'obsolete\r\x1b['
        render_terminal_text(raw)  # a partial event must not raise
        raw += '2Kactual\r\nprompt$ '
        self.assertEqual(render_terminal_text(raw), 'actual\nprompt$')


class RenderedEventTests(unittest.TestCase):
    setUp = ordered.TerminalEventOrderTest.setUp
    emit = ordered.TerminalEventOrderTest.emit

    def test_output_rendering_does_not_replace_raw_completion_or_interrupt_evidence(self):
        self.job['command'] = 'echo READY_OK_2026'
        raw = 'e\becho READY_OK_2026\r\nREADY_OK_2026\r\nprompt$ '
        self.emit('terminal_output', content=raw, output_chunk=raw)
        self.assertEqual(self.job['state'], 'COMPLETED')
        self.assertEqual(self.job['last_content'], raw)
        self.assertEqual(self.job['output_excerpt']['content'], 'READY_OK_2026\nprompt$')
        self.emit('human_interrupt')
        self.assertEqual(self.bridge.leases['%0']['state'], 'ACTIVE')

    def test_rendered_prompt_cannot_overtake_human_interrupt(self):
        self.emit('terminal_output', content='sleep 60\r\n')
        self.emit('human_interrupt')
        self.emit('terminal_output', content='^C\r\nprompt$ ')
        self.assertEqual(self.job['state'], 'INTERRUPTED_BY_HUMAN')
        self.assertEqual(self.bridge.leases['%0']['state'], 'REVOKED')
