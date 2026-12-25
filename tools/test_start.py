"""Exercise installation without Docker, platform accounts or real game data."""
import importlib.util
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1]/'assets/studio/start.py'


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        spec = importlib.util.spec_from_file_location('studio_launcher', SCRIPT)
        self.launcher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.launcher)

    def prepare(self, appid):
        launch = self.launcher
        launch.ROOT = Path(self.temp.name)/appid
        launch.ROOT.mkdir()
        launch.ENV = launch.ROOT/'.env'
        (launch.ROOT/'start.py').touch()
        os.chdir(launch.ROOT)
        opts = SimpleNamespace(appid=appid, name='Example', lang='zh', ai=False,
                               docker=True, profile='', tagline='')
        with launch.setup_lock():
            # Generate Docker profiles for the Windows target on any test runner.
            with patch.object(launch, 'WIN', True), patch.object(launch.socket, 'SO_EXCLUSIVEADDRUSE',
                    getattr(launch.socket, 'SO_EXCLUSIVEADDRUSE', launch.socket.SO_REUSEADDR), create=True):
                return launch.setup(opts)

    def test_sibling_builds_with_no_ports_bound(self):
        a = self.prepare('100000')
        b = self.prepare('100001')
        self.assertNotEqual(a['APP_PORT'], b['APP_PORT'])
        self.assertNotEqual(a['N8N_PORT'], b['N8N_PORT'])
        self.assertNotEqual(a['COMPOSE_PROJECT_NAME'], b['COMPOSE_PROJECT_NAME'])
        self.assertEqual(b['APP_BASE_URL'], 'http://127.0.0.1:'+b['APP_PORT'])

    def test_wait_for_docker_after_ports_bound(self):
        s = self.launcher
        cfg = dict(STUDIO_ENGINE='docker', APP_BASE_URL='http://127.0.0.1:19000')
        s.health = Mock(side_effect=[False, False, True, True])
        s.free = Mock(side_effect=AssertionError('Docker has already bound this port'))
        s.compose_up = Mock()
        with patch.object(s.time, 'sleep'):
            s.launch(cfg, SimpleNamespace(action='install', no_open=True))
        s.compose_up.assert_not_called()

    def test_stopped_engine_is_reported_before_build(self):
        s = self.launcher
        s.run = Mock()
        with patch.object(s.sp, 'run', return_value=SimpleNamespace(returncode=1, stdout='')):
            with self.assertRaisesRegex(SystemExit, 'Docker Desktop'):
                s.deps(dict(STUDIO_ENGINE='docker'))
        s.run.assert_not_called()

    def test_reopen_starts_stack_once(self):
        s = self.launcher
        cfg = dict(STUDIO_ENGINE='docker', APP_BASE_URL='http://127.0.0.1:19000')
        s.health = Mock(side_effect=[False, True, True])
        s.compose_up = Mock()
        s.launch(cfg, SimpleNamespace(action='open', no_open=True))
        s.compose_up.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
