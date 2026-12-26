# Sinty packages

Packages of [Sinty Desktop](https://github.com/singularityos-lab/singularity-desktop)
for Linux distributions, built from source, signed and published here.

## Install

```sh
curl -fsSL https://singularityos-lab.github.io/packaging/install.sh | sudo sh
```

The desktop is a release candidate, tested little outside Sinty OS: the script says so
and asks before it changes anything. `sudo SINTY_ACCEPT_RC=1 sh` answers for you.

It adds the repository for your distribution and installs the
`singularity-desktop` package. Updates then arrive with the updates of the system.
Log out, or restart, and pick Sinty in the login screen. A system without a
login screen gets the one of Sinty.

On Solus every login screen excludes the others, so `singularity-greeter` stays a
separate package there. Void comes without curl: install it first with
`xbps-install -S curl`.

| Distribution | Repository |
| --- | --- |
| Debian 13, Ubuntu 25.10 and later | `deb` |
| Fedora, Nobara | `fedora` |
| openSUSE Tumbleweed | `opensuse` |
| Arch Linux | `archlinux` |
| Solus | `solus` |
| Void Linux (glibc) | `void` |

All packages are for x86-64.

On Vanilla OS the system is an image, so the desktop comes as one:

```sh
pkexec abroot rebase ghcr.io/singularityos-lab/vanilla-singularity:main
```

On a new computer, choose **Install Custom Image** in the installer of Vanilla OS and
type `ghcr.io/singularityos-lab/vanilla-singularity:main`.

`vanilla/Containerfile` adds the packages above to the image of Vanilla OS.

`singularity-core` installs the desktop without applications. Each application has a
package of its own, such as `singularity-write`.

## Build

`build/components.json` lists the components with the commit each one is built from.
`build/build.py` compiles them in the image that `build/Containerfile` describes, and
`build/package.py` turns the result into packages:

```sh
podman build -t singularity-build build
podman run --rm -v "$PWD:/s:ro" -v "$PWD/work:/work" -v "$PWD/out:/out" singularity-build \
    python3 /s/build/build.py --work /work --out /out singularity-toolkit singularity-calculator
podman run --rm -v "$PWD:/s:ro" -v "$PWD/out:/out:ro" -v "$PWD/packages:/packages" singularity-build \
    python3 /s/build/package.py --trees /out --out /packages --version 1 --format deb
```

`build/pin.py` moves every component to the latest commit of its repository. A push to
`main` that changes `build` rebuilds and publishes all the packages.

`build/packages.json` holds the descriptions and dependencies, with the names each
distribution gives them. Libraries whose name differs between distributions travel in
`singularity-libraries`, in a folder only Sinty reads.

The packages and indexes are signed with the key in `singularity.asc`.

## RPM specs

`rpm` has the sources of the October 2026 snapshot for Nobara 44, which these packages replace.
