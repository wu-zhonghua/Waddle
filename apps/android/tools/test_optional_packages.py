import importlib.util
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

class PackageTests(unittest.TestCase):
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
                self.assertEqual(pkg.main(['reset', '--yes']), 0)
                self.assertEqual(manager.state()['roots'], [])
                self.assertEqual((home / 'user.txt').read_text(), 'keep')
                self.assertEqual((native / 'bash.so').read_bytes(), b'builtin')

if __name__ == '__main__': unittest.main()
