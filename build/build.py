#!/usr/bin/env python3
"""Build the components listed in components.json into one tree each.

usage: build.py [--sources DIR] [--source REPO=DIR] [--root DIR] [--static] --work DIR --out DIR COMPONENT...

COMPONENT is a name of components.json, or one of these groups: system for the
desktop without applications, essential, core or all to add more applications.

The toolkit comes first: every other Foundation program links its libraries.
With --static each program carries the toolkit instead.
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
GITHUB = "https://github.com/singularityos-lab/"


def run(*command, cwd=None, env=None):
    subprocess.run([str(part) for part in command], cwd=cwd, check=True,
                   env={**os.environ, **(env or {})})


class Builder:
    def __init__(self, arguments):
        self.sources = arguments.sources and arguments.sources.resolve()
        self.chosen = dict(item.split("=", 1) for item in arguments.source)
        self.root = arguments.root and arguments.root.resolve()
        self.static = arguments.static
        self.work = arguments.work.resolve()
        self.out = arguments.out.resolve()
        self.prefix = self.work / "prefix"
        self.components = {item["name"]: item for item in
                           json.loads((HERE / "components.json").read_text())}
        self.work.mkdir(parents=True, exist_ok=True)
        self.out.mkdir(parents=True, exist_ok=True)
        self.driver = self.write_driver()

    @staticmethod
    def clang():
        for name in ("clang-19", "clang"):
            if shutil.which(name):
                return name
        sys.exit("clang is missing")

    def write_driver(self):
        """The compiler calls it for native C and for the link."""
        driver = self.work / "cc"
        driver.write_text(
            "#!/bin/sh\n"
            f"set -- {self.clang()} -O2 -I{self.prefix}/usr/include \"$@\" -Wno-unused-command-line-argument\n"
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
        local = self.local(repo)
        if local:
            shutil.copytree(local, tree, symlinks=True, ignore=self.foreign)
            return tree
        tree.mkdir(parents=True)
        run("git", "init", "-q", cwd=tree)
        run("git", "fetch", "-q", "--depth=1", f"{GITHUB}{repo}.git", commit, cwd=tree)
        run("git", "checkout", "-q", "FETCH_HEAD", cwd=tree)
        run("git", "submodule", "update", "-q", "--init", "--depth=1", cwd=tree)
        return tree

    @staticmethod
    def foreign(folder, names):
        """Skip the history, the build trees and the other repositories in a tree."""
        return [name for name in names if name in (".git", "build")
                or (Path(folder) / name / ".git").exists()]

    def local(self, repo):
        """The tree to take a repository from, or nothing to fetch it."""
        if repo in self.chosen:
            return Path(self.chosen[repo]).resolve()
        if self.sources and any((self.sources / repo).glob("*")):
            return self.sources / repo
        return None

    @property
    def toolkit_sources(self):
        return self.prefix / "toolkit"

    def use_toolkit(self, tree):
        """Take the packages of the toolkit from its sources, and link its libraries."""
        if self.static:
            return
        run(sys.executable, self.toolkit_sources / "libsinty/scripts/link-toolkit.py",
            self.toolkit_sources, tree)

    def resolve(self, package):
        run("foundation", "package", "update", ".", "--compiler",
            shutil.which("foundationc"), cwd=package)

    def foundation(self, package, output, library):
        """Build the Foundation package in `package`."""
        output.parent.mkdir(parents=True, exist_ok=True)
        self.resolve(package)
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
                 if not path.is_symlink() and not path.name.startswith("libfoundation-runtime")]
        if len(built) != 1:
            sys.exit(f"{package}: expected one library, got {built}")
        shutil.copy2(built[0], output)
        run("strip", "--strip-unneeded", output)

    def toolkit(self, item, stage):
        libraries = self.prefix / PRIVATE.lstrip("/")
        libraries.mkdir(parents=True, exist_ok=True)
        previous = self.prefix / "toolkit.list"
        if previous.exists():
            for name in previous.read_text().split():
                (libraries / name).unlink(missing_ok=True)
        trees = {}
        shutil.rmtree(self.toolkit_sources, ignore_errors=True)
        for repo, commit in item["repos"].items():
            trees[repo] = self.toolkit_sources / repo
            shutil.copytree(self.checkout(repo, commit), trees[repo], symlinks=True)
        self.use_toolkit(self.toolkit_sources)
        built = set()
        for repo, folder in item["packages"]:
            package = trees[repo] / folder
            print(f"toolkit: {repo}/{folder}", flush=True)
            self.resolve(package)
            bundle = self.work / "bundle"
            shutil.rmtree(bundle, ignore_errors=True)
            run("foundationc", "build-library", ".", "-o", bundle,
                "--kind", "shared", "--abi", "fn", "--triple", TRIPLE,
                "--sysroot", "/", "--cc", self.driver, "--library-path", libraries,
                cwd=package)
            run("cp", "-a", f"{bundle}/lib/.", libraries)
            built.update(path.name for path in (bundle / "lib").glob("*.so*"))
        previous.write_text("\n".join(sorted(built)))
        private = stage / PRIVATE.lstrip("/")
        private.mkdir(parents=True)
        for library in (libraries / name for name in sorted(built)):
            shutil.copy2(library, private, follow_symlinks=False)
            if not library.is_symlink():
                run("strip", "--strip-unneeded", private / library.name)
        icons = stage / "usr/share/sit/icons"
        shutil.copytree(trees["sit"] / "foundation/sit/icons", icons)
        shutil.copytree(trees["libsinty"] / "data", stage / "usr/share/singularity",
                        dirs_exist_ok=True)
        for folder, domain in ((trees["libsinty"] / "po", "libsingularity"),
                               (trees["sit"] / "foundation/sit/po", "sit1")):
            for catalogue in sorted(folder.glob("*.po")):
                target = stage / "usr/share/locale" / catalogue.stem / "LC_MESSAGES"
                target.mkdir(parents=True, exist_ok=True)
                run("msgfmt", "-o", target / f"{domain}.mo", catalogue)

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
        members = item.get("members", [])
        if self.static and members and all(member["output"].endswith(".so") for member in members):
            return
        tree = self.checkout(item["repo"], item.get("commit", "")) / item.get("folder", "")
        self.use_toolkit(tree)
        built = self.work / "programs" / item["name"]
        shutil.rmtree(built, ignore_errors=True)
        options = []
        for member in members:
            # The program that loads a module has to share the toolkit with it.
            if self.static and member["output"].endswith(".so"):
                continue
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
        if self.root:
            self.root.mkdir(parents=True, exist_ok=True)
            run("cp", "-a", "--no-preserve=ownership", f"{stage}/.", self.root)
        print(f"{name}: done", flush=True)

    def expand(self, names):
        """Replace the groups in `names` by their components."""
        tiers = ["system", "essential", "core", "all"]
        wanted = []
        for name in names:
            if name not in tiers:
                wanted.append(name)
                continue
            reach = [None, "essential", "core", "extra"][:tiers.index(name) + 1]
            wanted += [key for key, item in self.components.items() if item.get("tier") in reach]
        return list(dict.fromkeys(wanted))

    def relocate(self):
        for description in self.prefix.glob("usr/lib/pkgconfig/*.pc"):
            text = re.sub(r"^prefix=/usr$", f"prefix={self.prefix}/usr",
                          description.read_text(), flags=re.M)
            description.write_text(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--source", action="append", default=[], metavar="REPO=DIR")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--static", action="store_true")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("components", nargs="+")
    arguments = parser.parse_args()
    builder = Builder(arguments)
    for name in builder.expand(arguments.components):
        builder.component(name)


if __name__ == "__main__":
    main()
