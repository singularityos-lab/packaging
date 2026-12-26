#!/usr/bin/env python3
"""Turn the trees written by build.py into native packages.

usage: package.py --trees DIR --out DIR --version VERSION [--release N] --format deb|fedora|opensuse|archlinux|solus|void [COMPONENT...]

A library the distribution has becomes a dependency. The others travel in
singularity-libraries, in a private folder.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import eopkg
import xbps

HERE = Path(__file__).resolve().parent
PRIVATE = "usr/lib/singularity/lib"
MULTIARCH = "usr/lib/x86_64-linux-gnu"
LIBDIR = {"deb": MULTIARCH, "fedora": "usr/lib64", "opensuse": "usr/lib64", "archlinux": "usr/lib",
          "solus": "usr/lib64", "void": "usr/lib"}
KIND = {"deb": "deb", "fedora": "rpm", "opensuse": "rpm", "archlinux": "archlinux",
        "solus": "solus", "void": "void"}
LIBRARIES = "singularity-libraries"
# How each distribution names the login rules that every program shares.
LOGIN = {"deb": "@include common-auth\n@include common-account\n",
         "opensuse": "auth include common-auth\naccount include common-account\n"}
LOGIN_DEFAULT = "auth include system-auth\naccount include system-auth\n"
CATALOG = json.loads((HERE / "packages.json").read_text())


def needed(path):
    """The libraries an ELF file asks for."""
    with path.open("rb") as file:
        if file.read(4) != b"\x7fELF":
            return set()
    listing = subprocess.run(["readelf", "-d", str(path)], check=True,
                             capture_output=True, text=True).stdout
    return set(re.findall(r"\(NEEDED\).*\[(.+)\]", listing))


def files(tree):
    return [path for path in tree.rglob("*") if path.is_file() and not path.is_symlink()]


class Packager:
    def __init__(self, arguments):
        self.trees = arguments.trees.resolve()
        self.out = arguments.out.resolve()
        self.version = arguments.version
        self.release = arguments.release
        self.date = f"{date.today():%Y-%m-%d}"
        self.format = arguments.format
        self.kind = KIND[self.format]
        self.shipped = {tree.name for tree in self.trees.iterdir() if files(tree)
                        and self.format in CATALOG["packages"].get(tree.name, {}).get(
                            "formats", [self.format])}
        self.owners = {}
        self.carried = {}
        for tree in sorted(self.trees.iterdir()):
            for path in tree.glob(f"{PRIVATE}/*.so*"):
                self.owners[path.name] = tree.name
        self.out.mkdir(parents=True, exist_ok=True)

    def carry(self, name):
        """Copy a library the distribution lacks, with what it needs."""
        if name in self.carried:
            return
        listing = subprocess.run(["ldconfig", "-p"], check=True,
                                 capture_output=True, text=True).stdout
        found = re.search(rf"^\s*{re.escape(name)} .*x86-64.* => (\S+)$", listing, re.M)
        if not found:
            sys.exit(f"{name}: no such library on this system")
        self.carried[name] = Path(found.group(1)).resolve()
        for other in needed(self.carried[name]):
            if other not in CATALOG["system"] and not self.library(other):
                self.carry(other)

    def dependencies(self, name, tree):
        wanted = set()
        inside = {path.name for path in tree.rglob("*.so*")}
        for library in {entry for path in files(tree) for entry in needed(path)} - inside:
            if library in CATALOG["system"]:
                continue
            owner = self.owners.get(library) or self.library(library)
            if owner:
                wanted.add(owner)
            else:
                self.carry(library)
                wanted.add(LIBRARIES)
        wanted.discard(name)
        return wanted

    def library(self, name):
        """What brings a library in this distribution, or None when it has none."""
        names = CATALOG["libraries"].get(name)
        if names is None:
            return None
        return names.get(self.format, f"{name}()(64bit)" if self.kind == "rpm" else None)

    def own(self, name):
        """A dependency on another package of the same build."""
        return {"deb": f"{name} (>= {self.version})", "rpm": f"{name} >= {self.version}",
                "archlinux": f"{name}>={self.version}",
                "void": f"{name}>={self.version}_{self.release}"}.get(self.kind, name)

    def named(self, name):
        """The name a distribution gives to a service or program."""
        names = CATALOG["programs"][name]
        found = names.get(self.format, names.get(self.kind))
        return found if isinstance(found, list) else [found]

    def package(self, name, tree, depends, recommends=()):
        about = CATALOG["packages"].get(name, {})
        ours = CATALOG["packages"].keys() | self.shipped | {LIBRARIES}
        unknown = set(about.get("depends", [])) - ours
        if unknown:
            raise SystemExit(f"{name} depends on {', '.join(sorted(unknown))}, which is not packaged here")
        depends = {self.own(entry) if entry in ours else entry
                   for entry in depends | set(about.get("depends", []))}
        for entry in about.get("programs", []):
            depends.update(self.named(entry))
        # Arch, Solus and Void have no weak dependencies.
        if self.kind in ("archlinux", "solus", "void"):
            for entry in about.get("wants", []):
                depends.update(self.named(entry))
        weak = {self.own(entry) if entry in ours else entry for entry in recommends}
        for entry in about.get("wants", []):
            weak.update(self.named(entry))
        with tempfile.TemporaryDirectory() as scratch:
            stage = Path(scratch) / "stage"
            shutil.copytree(tree, stage, symlinks=True)
            if (stage / MULTIARCH).is_dir() and self.format != "deb":
                shutil.copytree(stage / MULTIARCH, stage / LIBDIR[self.format],
                                symlinks=True, dirs_exist_ok=True)
                shutil.rmtree(stage / MULTIARCH)
            extra = HERE / self.format / name
            if extra.is_dir():
                shutil.copytree(extra, stage, symlinks=True, dirs_exist_ok=True)
            for rules in stage.glob("etc/pam.d/singularity-lockscreen"):
                rules.write_text(LOGIN.get(self.format, LOGIN_DEFAULT))
            self.reach(stage)
            contents = [{"src": f"{stage}/", "dst": "/", "type": "tree"}] if any(stage.iterdir()) else []
            contents += [{"src": str(path), "dst": "/" + str(path.relative_to(stage)),
                          "type": "config|noreplace"}
                         for path in files(stage) if path.relative_to(stage).parts[0] == "etc"
                         and path.relative_to(stage).parts[1] != "sv"]
            if len(contents) > 1:
                contents = self.split(stage, contents[1:])
            config = {
                "name": name, "arch": "amd64", "platform": "linux",
                "version": self.version, "version_schema": "none", "release": self.release,
                "section": "x11", "priority": "optional",
                "maintainer": "Singularity OS <packages@sinty.dev>",
                "description": about.get("description") or self.describe(tree, name),
                "homepage": "https://github.com/singularityos-lab/singularity-desktop",
                "license": about.get("license", "GPL-3.0-or-later"),
                "depends": sorted(depends), "recommends": sorted(weak),
                "contents": contents,
            }
            script = next((path for path in (HERE / "scripts" / self.format / f"{name}.sh",
                                             HERE / "scripts" / f"{name}.sh") if path.exists()), None)
            if script:
                config["scripts"] = {"postinstall": str(script)}
            if self.kind == "solus":
                eopkg.write({**config, "date": self.date, "depends": sorted(
                    (entry, self.release if entry in ours else "") for entry in depends)},
                    stage, self.out)
                return
            if self.kind == "void":
                xbps.write({**config, "depends": sorted(
                    entry if ">=" in entry else f"{entry}>=0" for entry in depends)}, stage, self.out)
                return
            description = Path(scratch) / "nfpm.json"
            description.write_text(json.dumps(config))
            subprocess.run(["nfpm", "package", "-f", str(description), "-p", self.kind,
                            "-t", str(self.out)], check=True)

    def reach(self, stage):
        """Point the programs that need a library of the private folder to it."""
        for path in files(stage):
            wanted = needed(path)
            if any(entry in self.owners or entry in self.carried for entry in wanted):
                subprocess.run(["patchelf", "--add-rpath", f"/{PRIVATE}", str(path)], check=True)

    @staticmethod
    def split(stage, settings):
        """List a tree with settings file by file, so upgrades keep the edited ones."""
        known = {entry["dst"] for entry in settings}
        plain = []
        for path in stage.rglob("*"):
            target = "/" + str(path.relative_to(stage))
            if path.is_symlink():
                plain.append({"src": str(path.readlink()), "dst": target, "type": "symlink"})
            elif path.is_file() and target not in known:
                plain.append({"src": str(path), "dst": target})
        return plain + settings

    @staticmethod
    def describe(tree, name):
        """The comment of the application, as its launcher gives it."""
        for launcher in sorted(tree.glob("usr/share/applications/*.desktop")):
            found = re.search(r"^Comment=(.+)$", launcher.read_text(), re.M)
            if found:
                return found.group(1)
        return f"{name}, part of the Singularity desktop"

    def libraries(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch) / PRIVATE
            folder.mkdir(parents=True)
            for name, path in self.carried.items():
                shutil.copy2(path, folder / name)
                subprocess.run(["patchelf", "--set-rpath", "$ORIGIN", str(folder / name)], check=True)
            depends = self.dependencies(LIBRARIES, Path(scratch))
            self.package(LIBRARIES, Path(scratch), depends)

    def run(self, names):
        chosen = names or sorted(self.shipped)
        depends = {name: self.dependencies(name, self.trees / name) for name in chosen}
        with ThreadPoolExecutor(os.cpu_count()) as pool:
            list(pool.map(lambda name: self.package(name, self.trees / name, depends[name]), chosen))
        self.libraries()
        with tempfile.TemporaryDirectory() as empty:
            for name, about in CATALOG["packages"].items():
                if about.get("group") == "system":
                    members = set(about["members"])
                elif about.get("group"):
                    members = {item["name"] for item in json.loads((HERE / "components.json").read_text())
                               if item.get("tier") in about["group"]}
                else:
                    continue
                members -= set(about.get("without", {}).get(self.format, []))
                self.package(name, Path(empty), members & self.shipped)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trees", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--release", default="1")
    parser.add_argument("--format", choices=LIBDIR, required=True)
    parser.add_argument("components", nargs="*")
    arguments = parser.parse_args()
    Packager(arguments).run(arguments.components)


if __name__ == "__main__":
    main()
