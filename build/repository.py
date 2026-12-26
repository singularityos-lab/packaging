#!/usr/bin/env python3
"""Turn a folder of packages into a signed repository.

usage: repository.py --format deb|fedora|opensuse|archlinux|solus|void --packages DIR --key ID
                     [--base URL --metadata DIR]

The indexes land next to the packages. RPM indexes are a tree of their own: they
go to --metadata, and point to the packages at --base. For Void the key is an RSA
private key in a file.
"""
import argparse
import hashlib
import lzma
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import eopkg

NAME = "singularity"
PATTERN = {"deb": "*.deb", "fedora": "*.rpm", "opensuse": "*.rpm",
           "archlinux": "*.pkg.tar.zst", "solus": "*.eopkg", "void": "*.xbps"}


def run(*command, cwd=None):
    return subprocess.run(command, cwd=cwd, check=True, capture_output=True).stdout


class Repository:
    def __init__(self, arguments):
        self.folder = arguments.packages.resolve()
        self.key = arguments.key
        self.base = arguments.base
        self.metadata = arguments.metadata
        self.packages = sorted(self.folder.glob(PATTERN[arguments.format]))
        if not self.packages:
            raise SystemExit(f"{self.folder}: no packages")

    def sign(self, path, *options):
        run("gpg", "--batch", "--yes", "--local-user", self.key, *options, str(path))

    def deb(self):
        listing = run("apt-ftparchive", "packages", ".", cwd=self.folder)
        # The packages sit next to the index, on a server that keeps "./" in the address.
        listing = listing.replace(b"Filename: ./", b"Filename: ")
        (self.folder / "Packages").write_bytes(listing)
        run("gzip", "--keep", "--force", "--no-name", "Packages", cwd=self.folder)
        release = run("apt-ftparchive", "-o", "APT::FTPArchive::Release::Origin=Singularity",
                      "-o", "APT::FTPArchive::Release::Label=Singularity",
                      "-o", "APT::FTPArchive::Release::Architectures=amd64",
                      "release", ".", cwd=self.folder)
        path = self.folder / "Release"
        path.write_bytes(release)
        self.sign(path, "--clearsign", "--output", str(self.folder / "InRelease"))
        self.sign(path, "--armor", "--detach-sign", "--output", str(self.folder / "Release.gpg"))

    def rpm(self):
        for package in self.packages:
            run("rpmsign", "--define", f"_gpg_name {self.key}", "--addsign", str(package))
        self.metadata.mkdir(parents=True, exist_ok=True)
        run("createrepo_c", "--baseurl", self.base, "--outputdir", str(self.metadata), str(self.folder))
        self.sign(self.metadata / "repodata/repomd.xml", "--armor", "--detach-sign")
        (self.metadata / "repodata/repomd.xml.key").write_bytes(
            run("gpg", "--armor", "--export", self.key))

    def archlinux(self):
        for package in self.packages:
            self.sign(package, "--detach-sign")
        run("repo-add", "--sign", "--key", self.key, f"{NAME}.db.tar.gz",
            *(package.name for package in self.packages), cwd=self.folder)
        for index in ("db", "files"):
            for suffix in ("", ".sig"):
                link = self.folder / f"{NAME}.{index}{suffix}"
                target = self.folder / f"{NAME}.{index}.tar.gz{suffix}"
                link.unlink(missing_ok=True)
                target.rename(link)

    def solus(self):
        root = ElementTree.Element("PISI")
        about = eopkg.add(root, "Distribution")
        for tag, text in (("SourceName", "Solus"), ("Version", "1"),
                          ("Description", "Singularity desktop"), ("Type", "main"),
                          ("BinaryName", "Singularity")):
            eopkg.add(about, tag, text)
        for package in self.packages:
            with zipfile.ZipFile(package) as packed:
                entry = ElementTree.fromstring(packed.read("metadata.xml")).find("Package")
            eopkg.add(entry, "PackageSize", str(package.stat().st_size))
            eopkg.add(entry, "PackageHash", hashlib.sha1(package.read_bytes()).hexdigest())
            eopkg.add(entry, "PackageURI", package.name)
            root.append(entry)
        index = ElementTree.tostring(root, "utf-8")
        for name, content in (("eopkg-index.xml", index), ("eopkg-index.xml.xz", lzma.compress(index))):
            path = self.folder / name
            path.write_bytes(content)
            path.with_name(f"{name}.sha1sum").write_text(hashlib.sha1(content).hexdigest())


    def void(self):
        packages = [str(package) for package in self.packages]
        run("xbps-rindex", "--add", *packages)
        signer = ("--signedby", "Singularity OS <packages@sinty.dev>", "--privkey", self.key)
        run("xbps-rindex", "--sign", *signer, str(self.folder))
        run("xbps-rindex", "--sign-pkg", *signer, *packages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=PATTERN, required=True)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--base")
    parser.add_argument("--metadata", type=Path)
    arguments = parser.parse_args()
    if arguments.format in ("fedora", "opensuse") and not (arguments.base and arguments.metadata):
        parser.error("RPM repositories need --base and --metadata")
    repository = Repository(arguments)
    {"deb": repository.deb, "fedora": repository.rpm, "opensuse": repository.rpm,
     "archlinux": repository.archlinux, "solus": repository.solus,
     "void": repository.void}[arguments.format]()
    print(f"{arguments.format}: {len(repository.packages)} packages")


if __name__ == "__main__":
    main()
