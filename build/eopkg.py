"""Write packages for Solus.

A package is a zip archive with the files in install.tar.xz, their list in
files.xml and the description in metadata.xml.
"""
import hashlib
import tarfile
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree

KINDS = (("usr/share/man", "man"), ("usr/share/locale", "localedata"),
         ("usr/share/doc", "doc"), ("usr/share", "data"), ("usr/include", "header"),
         ("usr/lib", "library"), ("usr/bin", "executable"), ("usr/libexec", "executable"),
         ("etc", "config"))


def add(parent, tag, text=None, **attributes):
    child = ElementTree.SubElement(parent, tag, attributes)
    child.text = text
    return child


def kind(path):
    return next((name for prefix, name in KINDS if path.startswith(f"{prefix}/")), "data")


def listing(stage):
    root = ElementTree.Element("Files")
    total = 0
    for path in sorted(stage.rglob("*")):
        if path.is_dir() and not path.is_symlink():
            continue
        name = str(path.relative_to(stage))
        content = str(path.readlink()).encode() if path.is_symlink() else path.read_bytes()
        mode = 0o777 if path.is_symlink() else path.stat().st_mode & 0o7777
        entry = add(root, "File")
        for tag, text in (("Path", name), ("Type", kind(name)), ("Size", str(len(content))),
                          ("Uid", "0"), ("Gid", "0"), ("Mode", f"0{mode:o}"),
                          ("Hash", hashlib.sha1(content).hexdigest())):
            add(entry, tag, text)
        total += len(content)
    return root, total


def metadata(package, size):
    root = ElementTree.Element("PISI")
    source = add(root, "Source")
    add(source, "Name", package["name"])
    add(source, "Homepage", package["homepage"])
    packager = add(source, "Packager")
    author, address = package["maintainer"].rstrip(">").split(" <")
    add(packager, "Name", author)
    add(packager, "Email", address)
    entry = add(root, "Package")
    add(entry, "Name", package["name"])
    english = {"{http://www.w3.org/XML/1998/namespace}lang": "en"}
    add(entry, "Summary", package["description"], **english)
    add(entry, "Description", package["description"], **english)
    add(entry, "PartOf", "desktop")
    add(entry, "License", package["license"])
    if package["depends"]:
        needs = add(entry, "RuntimeDependencies")
        for name, release in package["depends"]:
            add(needs, "Dependency", name, **({"releaseFrom": release} if release else {}))
    update = add(add(entry, "History"), "Update", release=package["release"])
    for tag, text in (("Date", package["date"]), ("Version", package["version"]),
                      ("Comment", "Automatic build"), ("Name", author), ("Email", address)):
        add(update, tag, text)
    # eopkg takes a size of 0 for a missing one and refuses the package.
    for tag, text in (("BuildHost", "singularity"), ("Distribution", "Solus"),
                      ("DistributionRelease", "1"), ("Architecture", "x86_64"),
                      ("InstalledSize", str(max(size, 1))), ("PackageFormat", "1.2")):
        add(entry, tag, text)
    return root


def write(package, stage, out):
    """Pack the files in `stage` as `package` describes them."""
    files, size = listing(stage)
    target = out / f"{package['name']}-{package['version']}-{package['release']}-1-x86_64.eopkg"

    def owned(entry):
        entry.uid = entry.gid = 0
        entry.uname = entry.gname = "root"
        return entry

    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / "install.tar.xz"
        with tarfile.open(archive, "w:xz") as tar:
            for path in sorted(stage.iterdir()):
                tar.add(path, path.name, filter=owned)
        with zipfile.ZipFile(target, "w") as packed:
            for name, root in (("metadata.xml", metadata(package, size)), ("files.xml", files)):
                ElementTree.indent(root, "    ")
                packed.writestr(name, ElementTree.tostring(root, "utf-8"), zipfile.ZIP_DEFLATED)
            packed.write(archive, "install.tar.xz", zipfile.ZIP_STORED)
    print(f"created package: {target}")
