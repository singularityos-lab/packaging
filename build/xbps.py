"""Write packages for Void Linux."""
import shutil
import subprocess


def write(package, stage, out):
    """Pack the files in `stage` as `package` describes them."""
    script = package.get("scripts", {}).get("postinstall")
    if script:
        install = stage / "INSTALL"
        shutil.copy(script, install)
        install.chmod(0o755)
    settings = [entry["dst"] for entry in package["contents"] if "config" in entry.get("type", "")]
    command = ["xbps-create", "--quiet", "--architecture", "x86_64",
               "--pkgver", f"{package['name']}-{package['version']}_{package['release']}",
               "--desc", package["description"], "--homepage", package["homepage"],
               "--license", package["license"], "--maintainer", package["maintainer"],
               "--compression", "zstd"]
    if package["depends"]:
        command += ["--dependencies", " ".join(package["depends"])]
    if settings:
        command += ["--config-files", " ".join(settings)]
    subprocess.run([*command, str(stage)], cwd=out, check=True)
