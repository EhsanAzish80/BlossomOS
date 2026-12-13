"""Package versions, verified inputs and the closed public artifact set."""
import hashlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts/repo' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

ARTIFACTS = module('check_artifacts')
DOWNLOAD = module('download_inputs')

class PackageChannel(unittest.TestCase):
    def test_each_published_recipe_version_tracks_commits(self):
        with tempfile.TemporaryDirectory() as directory:
            checkout = Path(directory)
            subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
            for number in (1, 2):
                subprocess.run(['git', '-C', directory, '-c', 'user.name=Version test',
                                '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false',
                                'commit', '-q', '--allow-empty', '-m', str(number)], check=True)
                head = subprocess.check_output(['git', '-C', directory, 'rev-parse', '--short', 'HEAD'], text=True).strip()
                for name in ARTIFACTS.PUBLISHED:
                    recipe = ROOT / 'distribution/packages' / name / 'PKGBUILD'
                    version = subprocess.check_output(['bash', '-eu', '-c',
                        'source "$1"; BLOSSOM_REPO_ROOT="$2"; pkgver', 'version', str(recipe), directory], text=True).strip()
                    self.assertEqual(version, f'0.r{number}.{head}', name)

    def test_qualification_filename_and_disguised_metadata_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'blossom-qualification-1-any.pkg.tar.zst'
            path.touch()
            with self.assertRaisesRegex(ValueError, 'qualification'):
                ARTIFACTS.check(directory)
            path.rename(Path(directory) / 'innocent.pkg.tar.zst')
            with patch.object(ARTIFACTS.subprocess, 'check_output', return_value='pkgname = blossom-qualification\n'):
                with self.assertRaisesRegex(ValueError, 'unexpected'):
                    ARTIFACTS.check(directory)

    def test_complete_archive_set(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ARTIFACTS.PUBLISHED:
                path = Path(directory) / (name + '-1-any.pkg.tar.zst')
                # bsdtar detects the stream format, not the file suffix.
                with tarfile.open(path, 'w') as archive:
                    content = ('pkgname = ' + name + '\n').encode()
                    info = tarfile.TarInfo('.PKGINFO'); info.size = len(content)
                    archive.addfile(info, io.BytesIO(content))
            ARTIFACTS.check(directory)

    def test_download_rejects_wrong_hash_before_promoting_input(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'model.gguf'
            def download(arguments, check):
                Path(arguments[arguments.index('--output') + 1]).write_bytes(b'wrong')
            with patch.object(DOWNLOAD.subprocess, 'run', side_effect=download):
                with self.assertRaisesRegex(ValueError, 'digest/size'):
                    DOWNLOAD.fetch({'sha256': hashlib.sha256(b'right').hexdigest(), 'bytes': 5},
                                   'https://example.invalid/model', destination)
            self.assertFalse(destination.exists())
            self.assertFalse(destination.with_suffix('.gguf.part').exists())

if __name__ == '__main__':
    unittest.main()
