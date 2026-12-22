# Flatpak

`io.github.mfat.Cassa.yaml` builds the checkout it sits in:

```sh
cd packaging/flatpak
flatpak-builder --user --install --force-clean build io.github.mfat.Cassa.yaml
flatpak run io.github.mfat.Cassa
```

It needs `org.gnome.Sdk//51` and the Zig SDK extension, which builds
libghostty-vt for the gtkghostty terminal:

```sh
flatpak install flathub org.gnome.Sdk//51 org.freedesktop.Sdk.Extension.ziglang//26.08
```

Each release also carries a ready-made bundle for x86_64 and aarch64,
built by the release workflow:

```sh
flatpak install --user ./cassa-<version>-x86_64.flatpak
```

It asks for the permissions in the manifest's `finish-args`: running
docker/podman/ssh on the host (`org.freedesktop.Flatpak`), network (SSH port
forwards), Wayland/X11 and GPU, and read-only `~/.ssh`.

## How it works in the sandbox

The sandbox has no `docker`, `podman` or `ssh`, and no access to the Docker
socket or the user's SSH keys and agent. So every command Cassa runs —
captured, streamed, and terminal tabs, local and over SSH — goes through
`flatpak-spawn --host` (see `cassa/hostspawn.py`).

Terminal tabs need a PTY the host can use, which the sandbox can't make (its
`/dev/pts` is separate). A small helper (`cassa/host_pty_helper.py`) runs on
the host with the host's `python3`, makes the PTY there, and passes it back
(`cassa/host_pty.py`), as in sshtune and SSH Pilot. ssh's ControlMaster
sockets live in `$XDG_RUNTIME_DIR/app/io.github.mfat.Cassa`, the one runtime
directory the host and the sandbox share.

## Submitting to Flathub

For the Flathub repository, replace the `cassa` module's `dir` source with
the release tag:

```yaml
    sources:
      - type: git
        url: https://github.com/mfat/cassa.git
        tag: v0.6.0
        commit: <the tag's commit>
```

`flatpak-builder-lint` passes with one warning,
`finish-args-flatpak-spawn-access`: Cassa can run commands on the host. It
needs no linter exception (checked December 2026), but Flathub reviews
permissions separately, so the pull request must explain why Cassa needs it.
"How it works in the sandbox" above has the facts.

Flathub doesn't accept AI-generated or AI-assisted manifests, or AI-written
pull request text: write both by hand. See its
[requirements](https://docs.flathub.org/docs/for-app-authors/requirements#generative-ai-policy).
