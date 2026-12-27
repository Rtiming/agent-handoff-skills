import hashlib
import os
import shutil
import subprocess
import sys
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

# A third-party package named "scripts" can shadow this repository's directory.
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "package_skills.py"
spec = spec_from_file_location("package_skills", SCRIPT)
package_skills = module_from_spec(spec)
spec.loader.exec_module(package_skills)
NAMES = ("conversation-handoff", "resume-handoff")


class PackageTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "fixture"
        self.skills = self.root / "skills"
        self.dist = self.root / "dist"
        self.sources = {}
        for name in NAMES:
            path = self.skills / name / "SKILL.md"
            path.parent.mkdir(parents=True)
            front = f'---\nname: {name}\ndescription: "Example: café"\n---\n'
            path.write_bytes((front + f"# {name}\r\n").encode())
            self.sources[name] = path

    def outputs(self):
        return {p.name: p.read_bytes() for p in self.dist.iterdir()}

    def test_archives_match_sources_and_manifest(self):
        package_skills.build(self.root)
        files = self.outputs()
        self.assertEqual(
            set(files), {"conversation-handoff.zip", "resume-handoff.zip", "SHA256SUMS"}
        )
        manifest = ""
        for name, source in self.sources.items():
            filename = f"{name}.zip"
            with ZipFile(self.dist / filename) as package:
                self.assertEqual(package.namelist(), ["SKILL.md"])
                self.assertEqual(package.read("SKILL.md"), source.read_bytes())
                entry = package.getinfo("SKILL.md")
                self.assertEqual(entry.date_time, (2000, 1, 1, 0, 0, 0))
                self.assertEqual(entry.create_system, 0)
                self.assertEqual(entry.external_attr, 0x20)
                self.assertEqual(entry.compress_type, ZIP_STORED)
                self.assertEqual(entry.extra + entry.comment + package.comment, b"")
            manifest += f"{hashlib.sha256(files[filename]).hexdigest()}  {filename}\n"
        self.assertEqual(files["SHA256SUMS"], manifest.encode("ascii"))

    def test_reproducible_after_move_and_metadata_changes(self):
        package_skills.build(self.root)
        original = self.outputs()
        for path in self.sources.values():
            os.utime(path, (1000000000, 1000000000))
            path.chmod(0o755)
        self.root.rename(self.base / "moved")
        self.root = self.base / "moved"
        self.dist = self.root / "dist"
        package_skills.build(self.root)
        self.assertEqual(self.outputs(), original)

    def test_cli_anchors_output_to_repository_and_rejects_extra_paths(self):
        script = self.root / "scripts" / "package_skills.py"
        script.parent.mkdir()
        shutil.copyfile(SCRIPT, script)
        command = [sys.executable, str(script)]
        result = subprocess.run(
            command + ["../other"], cwd=self.base, capture_output=True
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.dist.exists())
        subprocess.run(command, cwd=self.base, check=True)
        self.assertTrue((self.dist / "SHA256SUMS").is_file())
        self.assertFalse((self.base / "dist").exists())

    def test_bad_input_preserves_both_previous_packages(self):
        package_skills.build(self.root)
        original = self.outputs()
        self.sources[NAMES[0]].write_bytes(self.sources[NAMES[0]].read_bytes() + b"new")
        source = self.sources[NAMES[1]]
        good = source.read_bytes()
        description = '"Example: café"'.encode()
        for bad in (
            b"\xff" + good,
            good + b"\0",
            good.replace(b"resume-handoff", b"../other"),
            good.replace(b"description:", b"name:"),
            good.replace(b"description:", b"other:"),
            good.replace(description, b'"  "'),
            good.replace(description, b"null"),
            good.replace(b"---\n#", b"#"),
            good.split(b"#")[0],
        ):
            with self.subTest(data=bad):
                source.write_bytes(bad)
                with self.assertRaises(ValueError):
                    package_skills.build(self.root)
                self.assertEqual(self.outputs(), original)

    def test_plain_and_single_quoted_descriptions(self):
        description = '"Example: café"'.encode()
        for name, value in zip(NAMES, (b"Plain text", b"'Quoted: don''t strip'")):
            path = self.sources[name]
            path.write_bytes(path.read_bytes().replace(description, value))
        package_skills.build(self.root)
        for name, path in self.sources.items():
            with ZipFile(self.dist / f"{name}.zip") as package:
                self.assertEqual(package.read("SKILL.md"), path.read_bytes())

    def test_rejects_unlisted_sources_and_hidden_files(self):
        for extra in (self.skills / "third", self.skills / NAMES[0] / ".hidden"):
            with self.subTest(extra=extra):
                extra.write_bytes(b"must never be packaged")
                with self.assertRaises(ValueError):
                    package_skills.build(self.root)
                self.assertFalse(self.dist.exists())
                extra.unlink()

    def test_rejects_hard_link_to_external_file(self):
        source = self.sources[NAMES[0]]
        os.link(source, self.base / "external.md")
        with self.assertRaises(ValueError):
            package_skills.build(self.root)
        self.assertFalse(self.dist.exists())

    def test_rejects_unlisted_output_without_removing_it(self):
        self.dist.mkdir()
        other = self.dist / "other.zip"
        other.write_bytes(b"unrelated data")
        with self.assertRaises(ValueError):
            package_skills.build(self.root)
        self.assertEqual(self.outputs(), {"other.zip": b"unrelated data"})

    def test_rejects_symlinks_at_every_input_and_output_level(self):
        package_skills.build(self.root)
        original = self.outputs()
        for path in (
            self.skills,
            self.skills / NAMES[0],
            self.sources[NAMES[1]],
            self.dist,
            self.dist / "conversation-handoff.zip",
            self.dist / "SHA256SUMS",
        ):
            with self.subTest(path=path):
                target = self.base / "outside"
                path.rename(target)
                try:
                    path.symlink_to(target, target_is_directory=target.is_dir())
                except (NotImplementedError, PermissionError):
                    target.rename(path)
                    self.skipTest("Symlink creation unavailable")
                except OSError as exc:
                    if getattr(exc, "winerror", None) != 1314:
                        raise
                    target.rename(path)
                    self.skipTest("Symlink permission required on Windows")
                with self.assertRaises(ValueError):
                    package_skills.build(self.root)
                path.unlink()
                target.rename(path)
                self.assertEqual(self.outputs(), original)

    def test_replaces_malicious_archive_without_extracting_or_appending(self):
        self.dist.mkdir()
        output = self.dist / "resume-handoff.zip"
        with ZipFile(output, "w") as package:
            package.writestr("../escaped", b"unsafe")
            package.writestr("SKILL.md", b"forged")
            package.comment = b"untrusted"
        package_skills.build(self.root)
        self.assertFalse((self.root / "escaped").exists())
        with ZipFile(output) as package:
            self.assertEqual(package.namelist(), ["SKILL.md"])
            self.assertEqual(
                package.read("SKILL.md"), self.sources[NAMES[1]].read_bytes()
            )
            self.assertEqual(package.comment, b"")


if __name__ == "__main__":
    unittest.main()
