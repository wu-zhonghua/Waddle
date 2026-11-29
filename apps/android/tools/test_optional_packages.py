import importlib.util
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pkg', ROOT / 'runtime/python/_waddle_pkg.py')
pkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkg)
pip_spec = importlib.util.spec_from_file_location('waddle_pip', ROOT / 'runtime/python/_waddle_pip.py')
waddle_pip = importlib.util.module_from_spec(pip_spec)
pip_spec.loader.exec_module(waddle_pip)

class PackageTests(unittest.TestCase):
    def test_numpy_notice_tracks_pkg_metadata_without_changing_it(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict('os.environ', {'WADDLE_PACKAGE_PREFIX': directory}):
            self.assertIn('请运行 pkg install numpy', waddle_pip.notice())
            site = Path(directory) / 'lib/python3.14/site-packages'
            metadata = site / 'numpy-2.5.5.dist-info/METADATA'
            metadata.parent.mkdir(parents=True)
            metadata.write_text('Metadata-Version: 2.1\nName: numpy\nVersion: 2.5.5\n')
            # Metadata alone must not claim that an absent module is installed.
            self.assertIn('请运行 pkg install numpy', waddle_pip.notice())
            module = site / 'numpy/__init__.py'
            module.parent.mkdir(); module.write_text('# fixture')
            self.assertIn('numpy 2.5.5 已由 pkg 安装，可直接 import numpy', waddle_pip.notice())
            self.assertNotIn('请运行 pkg install numpy', waddle_pip.notice())
            self.assertEqual(module.read_text(), '# fixture')
            module.unlink()
            self.assertIn('请运行 pkg install numpy', waddle_pip.notice())

    def test_catalog_dependency_closure_and_pins(self):
        for abi in ('aarch64', 'x86_64'):
            catalog = json.loads((ROOT / 'runtime/packages' / (abi + '.json')).read_text())
            self.assertEqual(set(pkg.closure(catalog['roots'], catalog)), set(catalog['packages']))
            for name, p in catalog['packages'].items():
                self.assertEqual(len(p['SHA256']), 64)
                self.assertTrue(p['Filename'].startswith('pool/main/'))
                self.assertNotIn('..', p['Filename'])
            self.assertIn('npm', pkg.closure(['nodejs'], catalog))
            self.assertNotIn('python', pkg.closure(['python-numpy'], catalog))

    def deb(self, root, members):
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode='w:gz') as tar:
            for name, value, link in members:
                member = tarfile.TarInfo('data/data/com.termux/files/usr/' + name)
                if link:
                    member.type = tarfile.SYMTYPE; member.linkname = value
                    tar.addfile(member)
                else:
                    member.size = len(value); member.mode = 0o755
                    tar.addfile(member, io.BytesIO(value))
        data = payload.getvalue()
        header = f'{"data.tar.gz/":<16}{0:<12}{0:<6}{0:<6}{"100644":<8}{len(data):<10}`\n'.encode()
        target = root / 'sample.deb'; target.write_bytes(b'!<arch>\n' + header + data)
        return target

    def test_relocation_and_internal_links(self):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path); out = root / 'out'; out.mkdir()
            deb = self.deb(root, [('bin/probe', b'#!/data/data/com.termux/files/usr/bin/bash\n', False), ('bin/alias', 'probe', True)])
            pkg.extract(deb, out, '/data/data/dev.waddle.android/p', {})
            self.assertIn(b'dev.waddle.android/p', (out / 'bin/alias').read_bytes())
            self.assertTrue((out / 'bin/probe').stat().st_mode & 0o100)

    def test_rejects_traversal_and_external_links(self):
        for entry in [('../escape', b'x', False), ('bin/evil', '/etc/passwd', True), ('bin/evil', '../../escape', True)]:
            with tempfile.TemporaryDirectory() as path:
                root = Path(path); out = root / 'out'; out.mkdir()
                with self.assertRaises(ValueError): pkg.extract(self.deb(root, [entry]), out, '/data/data/dev.waddle.android/p', {})

    def test_failed_install_is_atomic_and_reset_recovers_corrupt_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / 'files/usr/share/waddle'; data.mkdir(parents=True)
            native = root / 'native'; native.mkdir()
            (native / 'bash.so').write_bytes(b'builtin')
            home = root / 'files/home'; home.mkdir()
            (home / 'user.txt').write_text('keep')
            catalog = {'provided': {}, 'roots': {'zip': 'ZIP'}, 'mirrors': [], 'packages': {
                'zip': {'Version': '1', 'dependencies': [], 'Size': '1', 'Installed-Size': '1'}}}
            (data / 'package-catalog.json').write_text(json.dumps(catalog))
            (data / '.manifest').write_text(json.dumps({'commands': {'bash': 'bash.so'}, 'libraryNames': {}}))
            env = {'WADDLE_RUNTIME_DATA': str(data), 'WADDLE_PACKAGES': str(root / 'files/packages'),
                   'WADDLE_PACKAGE_PREFIX': str(root / 'p'), 'WADDLE_NATIVE': str(native), 'HOME': str(home)}
            with patch.dict('os.environ', env):
                manager = pkg.Manager()
                manager.publish([])
                previous = manager.prefix.resolve()
                with patch.object(manager, 'download', return_value=root / 'fake.deb'), patch.object(pkg, 'extract', side_effect=ValueError('bad archive')):
                    with self.assertRaises(ValueError): manager.publish(['zip'])
                self.assertEqual(manager.prefix.resolve(), previous)
                (manager.prefix / '.waddle-packages.json').write_text('broken')
                output = io.StringIO()
                with redirect_stdout(output), patch.object(pkg.shutil, 'disk_usage', side_effect=AssertionError('reset must not stage an install')):
                    self.assertEqual(pkg.main(['reset', '--yes']), 0)
                self.assertIn('已清掉下载的软件包和缓存', output.getvalue())
                self.assertNotIn('已装的软件可在任意终端直接使用', output.getvalue())
                self.assertFalse(manager.cache.exists())
                self.assertFalse(list(manager.root.glob('generation-*')))
                with redirect_stdout(output):
                    self.assertEqual(pkg.main(['reset', '--yes']), 0)
                self.assertIn('没有已安装的下载软件包', output.getvalue())
                self.assertEqual(manager.state()['roots'], [])
                self.assertEqual((home / 'user.txt').read_text(), 'keep')
                self.assertEqual((native / 'bash.so').read_bytes(), b'builtin')
                for damaged in ('[]', 'null', '{}'):
                    with redirect_stdout(io.StringIO()):
                        manager.publish([])
                        (manager.prefix / '.waddle-packages.json').write_text(damaged)
                        self.assertEqual(pkg.main(['reset', '--yes']), 0)

if __name__ == '__main__': unittest.main()
