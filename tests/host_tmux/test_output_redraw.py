"""Real readline/ZLE redraw and application overwrites yield readable job text."""
import pathlib
import shlex
import shutil
import tempfile
import time
import unittest
import uuid

from bridge.tmux.backend import TmuxBackend
from tests.context_support import bridge_fixture


class OutputRedrawHostTests(unittest.TestCase):
    def test_shell_echo_and_cursor_overwrites(self):
        if not shutil.which('tmux'):
            self.skipTest('host tmux required')
        for shell_name in ('bash', 'zsh'):
            shell = shutil.which(shell_name)
            if not shell:
                continue
            with self.subTest(shell=shell_name), tempfile.TemporaryDirectory() as folder:
                backend = TmuxBackend('stb-redraw-' + uuid.uuid4().hex[:12])
                bridge = bridge_fixture()
                bridge.tmux = backend
                try:
                    if shell_name == 'zsh':
                        pathlib.Path(folder, '.zshrc').write_text(r"""PS1='STBREDRAW> '
RPS1=''
bindkey -e
preexec() { printf '\033]2;%s\033\\\033k%s\033\\' "$1" "$1"; }
precmd() { printf '\033]2;user@host:fixture\033\\\033kfixture\033\\'; }
""")
                        launch = 'env ZDOTDIR=' + shlex.quote(folder) + ' ' + shlex.quote(shell) + ' -d -i'
                    else:
                        launch = "env PS1='STBREDRAW> ' " + shlex.quote(shell) + ' --noprofile --norc -i'
                    backend.run('new-session', '-d', '-s', 'redraw', '-x', '100', '-y', '24', launch)
                    deadline = time.monotonic() + 5
                    while not backend.read('%0', 100).rstrip().endswith('STBREDRAW>'):
                        self.assertLess(time.monotonic(), deadline, 'shell not ready')
                        time.sleep(.05)
                    commands = [
                        ('echo READY_OK_2026', ['READY_OK_2026']),
                        (r"printf 'obsolete progress\rOK\033[K\nabcdef\033[3DXY\033[K\n'", ['OK', 'abcXY']),
                        (r"printf 'old\nsecond\033[1A\rnew\033[K\033[1B\r\n'", ['new', 'second']),
                    ]
                    for command, expected in commands:
                        result = bridge.dispatch('terminal_run', dict(pane='%0', text=command, wait_ms=5000))
                        self.assertEqual(result['state'], 'COMPLETED', result)
                        lines = result['output_excerpt']['content'].splitlines()
                        for line in expected:
                            self.assertIn(line, lines, result)
                        self.assertNotIn(command, result['output_excerpt']['content'])
                    # Fixture only: shell identity and prompt remain intact.
                    self.assertTrue(backend.read('%0', 100).rstrip().endswith('STBREDRAW>'))
                finally:
                    bridge.close_terminal_streams()
                    backend.run('kill-server', check=False)
