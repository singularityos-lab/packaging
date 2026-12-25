#!/usr/bin/env python3
"""Build the components listed in components.json into one tree each.

usage: build.py [--sources DIR] --work DIR --out DIR COMPONENT...

The toolkit comes first: every other Foundation program links its libraries.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIVATE = "/usr/lib/singularity/lib"
TRIPLE = "x86_64-unknown-linux-gnu"
SHARED = ("sit", "sit.gio", "sinty", "sinty.i18n")
GITHUB = "https://github.com/singularityos-lab/"


def run(*command, cwd=None, env=None):
    subprocess.run([str(part) for part in command], cwd=cwd, check=True,
                   env={**os.environ, **(env or {})})


class Builder:
    def __init__(self, arguments):
        self.sources = arguments.sources and arguments.sources.resolve()
        self.work = arguments.work.resolve()
        self.out = arguments.out.resolve()
        self.prefix = self.work / "prefix"
        self.components = {item["name"]: item for item in
                           json.loads((HERE / "components.json").read_text())}
        self.work.mkdir(parents=True, exist_ok=True)
        self.out.mkdir(parents=True, exist_ok=True)
        self.driver = self.write_driver()

    def write_driver(self):
        """The compiler calls it for native C and for the link."""
        driver = self.work / "cc"
        driver.write_text(
            "#!/bin/sh\n"
            f"set -- clang-19 -O2 -I{self.prefix}/usr/include \"$@\" -Wno-unused-command-line-argument\n"
            "for argument in \"$@\"; do\n"
            "    case \"$argument\" in -c|-E|-S|--version|-v) exec \"$@\" ;; esac\n"
            "done\n"
            f"exec \"$@\" -L{self.prefix}{PRIVATE} -L{self.prefix}/usr/lib "
            f"-Wl,-rpath,{PRIVATE} -Wl,--as-needed -Wno-fuse-ld-path\n")
        driver.chmod(0o755)
        return driver

    def checkout(self, repo, commit):
        tree = self.work / "source" / repo
        shutil.rmtree(tree, ignore_errors=True)
        if self.sources and (self.sources / repo).is_dir():
            shutil.copytree(self.sources / repo, tree, symlinks=True,
                            ignore=shutil.ignore_patterns(".git"))
            return tree
        tree.mkdir(parents=True)
        run("git", "init", "-q", cwd=tree)
        run("git", "fetch", "-q", "--depth=1", f"{GITHUB}{repo}.git", commit, cwd=tree)
        run("git", "checkout", "-q", "FETCH_HEAD", cwd=tree)
        run("git", "submodule", "update", "-q", "--init", "--depth=1", cwd=tree)
        return tree

    def share_toolkit(self, tree):
        names = "|".join(re.escape(name) for name in SHARED)
        line = re.compile(rf"^(dependency (?:{names}) \S+ registry foundation)$", re.M)
        for manifest in tree.rglob("foundation.package"):
            manifest.write_text(line.sub(r"\1 link shared", manifest.read_text()))

    def foundation(self, package, output, library):
        """Build the Foundation package in `package`."""
        output.parent.mkdir(parents=True, exist_ok=True)
        run("foundationc", "package", "resolve", ".", cwd=package)
        run("foundation", "package", "prepare", ".", "--compiler",
            shutil.which("foundationc"), cwd=package)
        target = ["--triple", TRIPLE, "--sysroot", "/", "--cc", self.driver,
                  "--library-path", f"{self.prefix}{PRIVATE}"]
        if not library:
            run("foundationc", "build", ".", "-o", output, *target, cwd=package)
            run("strip", "--strip-unneeded", output)
            return
        bundle = output.parent / f"{output.name}.bundle"
        shutil.rmtree(bundle, ignore_errors=True)
        run("foundationc", "build-library", ".", "-o", bundle,
            "--kind", "shared", "--abi", "fn", *target, cwd=package)
        built = [path for path in (bundle / "lib").glob("*.so*")
                 if not path.name.startswith("libfoundation-runtime")]
        if len(built) != 1:
            sys.exit(f"{package}: expected one library, got {built}")
        shutil.copy2(built[0], output)
        run("strip", "--strip-unneeded", output)

    def toolkit(self, item, stage):
        libraries = self.prefix / PRIVATE.lstrip("/")
        libraries.mkdir(parents=True, exist_ok=True)
        trees = {}
        for repo, commit in item["repos"].items():
            trees[repo] = self.checkout(repo, commit)
            self.share_toolkit(trees[repo])
        for repo, folder in item["packages"]:
            package = trees[repo] / folder
            print(f"toolkit: {repo}/{folder}", flush=True)
            run("foundationc", "package", "resolve", ".", cwd=package)
            run("foundation", "package", "prepare", ".", "--compiler",
                shutil.which("foundationc"), cwd=package)
            bundle = self.work / "bundle"
            shutil.rmtree(bundle, ignore_errors=True)
            run("foundationc", "build-library", ".", "-o", bundle,
                "--kind", "shared", "--abi", "fn", "--triple", TRIPLE,
                "--sysroot", "/", "--cc", self.driver, "--library-path", libraries,
                cwd=package)
            run("cp", "-a", f"{bundle}/lib/.", libraries)
        private = stage / PRIVATE.lstrip("/")
        private.mkdir(parents=True)
        for library in libraries.glob("*.so*"):
            shutil.copy2(library, private, follow_symlinks=False)
            if not library.is_symlink():
                run("strip", "--strip-unneeded", private / library.name)
        icons = stage / "usr/share/sit/icons"
        shutil.copytree(trees["sit"] / "foundation/sit/icons", icons)

    def meson(self, item, tree, stage, options):
        build = self.work / "build" / item["name"]
        shutil.rmtree(build, ignore_errors=True)
        pkgconfig = f"{self.prefix}/usr/lib/pkgconfig:{self.prefix}/usr/share/pkgconfig"
        env = {"PKG_CONFIG_PATH": pkgconfig,
               "PATH": f"{self.prefix}/usr/bin:{os.environ['PATH']}",
               "CPPFLAGS": f"-I{self.prefix}/usr/include",
               "LDFLAGS": f"-L{self.prefix}/usr/lib -L{self.prefix}{PRIVATE} "
                          f"-Wl,-rpath,{PRIVATE} -Wl,-rpath-link,{self.prefix}{PRIVATE}"}
        run("meson", "setup", build, tree, "--prefix=/usr", "--libdir=lib",
            "--libexecdir=libexec", "--sysconfdir=/etc", "--localstatedir=/var",
            "--buildtype=release", "-Dstrip=true", "--wrap-mode=nofallback",
            *options, *item.get("options", []), env=env)
        run("meson", "compile", "-C", build, env=env)
        run("meson", "install", "-C", build, "--no-rebuild",
            env={**env, "DESTDIR": str(stage)})

    def application(self, item, stage):
        tree = self.checkout(item["repo"], item.get("commit", ""))
        self.share_toolkit(tree)
        built = self.work / "programs" / item["name"]
        shutil.rmtree(built, ignore_errors=True)
        options = []
        for member in item.get("members", []):
            output = built / member["output"]
            print(f"{item['name']}: {member['folder']}", flush=True)
            self.foundation(tree / member["folder"], output, member["output"].endswith(".so"))
            if "option" in member:
                options.append(f"-D{member['option']}={output}")
            if "install" in member:
                target = stage / member["install"]
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(output, target)
        if "folder_option" in item:
            options.append(f"-D{item['folder_option']}={built}")
        if (tree / "meson.build").exists() and item.get("meson", True):
            self.meson(item, tree, stage, options)

    def commands(self, item, stage):
        tree = self.checkout(item["repo"], item.get("commit", ""))
        env = {"STAGE": str(stage), "PREFIX_TREE": str(self.prefix),
               "WORK": str(self.work), "PRIVATE": PRIVATE}
        run("sh", "-eu", HERE / "recipes" / f"{item['name']}.sh", cwd=tree, env=env)

    def component(self, name):
        item = self.components[name]
        stage = self.out / name
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        kind = item.get("kind", "application")
        {"toolkit": self.toolkit, "application": self.application,
         "commands": self.commands}[kind](item, stage)
        if item.get("development"):
            run("cp", "-a", f"{stage}/.", self.prefix)
            self.relocate()
            for folder in ("usr/include", "usr/lib/pkgconfig", "usr/share/vala"):
                shutil.rmtree(stage / folder, ignore_errors=True)
            for path in stage.rglob("*.a"):
                path.unlink()
        for path in item.get("remove", []):
            for found in stage.glob(path):
                shutil.rmtree(found) if found.is_dir() else found.unlink()
        for folder in sorted((path for path in stage.rglob("*") if path.is_dir()), reverse=True):
            if not any(folder.iterdir()):
                folder.rmdir()
        print(f"{name}: done", flush=True)

    def relocate(self):
        for description in self.prefix.glob("usr/lib/pkgconfig/*.pc"):
            text = re.sub(r"^prefix=/usr$", f"prefix={self.prefix}/usr",
                          description.read_text(), flags=re.M)
            description.write_text(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("components", nargs="+")
    arguments = parser.parse_args()
    builder = Builder(arguments)
    for name in arguments.components:
        builder.component(name)


if __name__ == "__main__":
    main()
