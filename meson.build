project('cassa',
  version: '0.6.0',  # keep in sync with cassa/__init__.py and pyproject.toml
  license: 'GPL-3.0-or-later',
  meson_version: '>= 0.59.0',
)

fs = import('fs')
gnome = import('gnome')
python = import('python')
py = python.find_installation('python3')

app_id = 'io.github.mfat.Cassa'
prefix = get_option('prefix')
datadir = prefix / get_option('datadir')
bindir = prefix / get_option('bindir')

# The package goes into the interpreter's site-packages; the launcher puts
# that directory on sys.path, so a prefix outside the default path
# (/usr/local, a home directory) still works.
moduledir = py.get_install_dir()

install_subdir('cassa',
  install_dir: moduledir,
  exclude_directories: ['__pycache__', 'transport/__pycache__'],
  # cassa.gresource: a copy run.py built in the source tree; the one
  # compiled below is installed instead.
  exclude_files: ['build_config.py.in', 'cassa.gresource'],
)

# The bundled icons (scripts/update-icons.py), loaded by cassa/app.py from
# next to the package.
gnome.compile_resources('cassa', 'cassa/resources/cassa.gresource.xml',
  source_dir: ['cassa/resources', 'data/icons/hicolor/scalable/apps'],
  gresource_bundle: true,
  install: true,
  install_dir: moduledir / 'cassa',
)

# The gtkghostty terminal widget, built from the copy in subprojects/gtkghostty
# (scripts/update-gtkghostty.sh) and installed privately into <libdir>/cassa,
# as SSH Pilot and sshtune do. It needs libghostty-vt, which distributions do
# not package yet: without it terminal tabs fall back to Vte.
gtkghostty_libdir = ''
gtkghostty_deps_found = true
foreach dep : [['libghostty-vt', '>= 1.0.0'], ['gtk4', '>= 4.14'],
               ['gobject-introspection-1.0', '>= 1.66']]
  if gtkghostty_deps_found
    gtkghostty_deps_found = dependency(dep[0], version: dep[1],
      required: get_option('gtkghostty')).found()
  endif
endforeach
if gtkghostty_deps_found and not get_option('gtkghostty').disabled()
  subproject('gtkghostty', default_options: [
    'private_libdir=cassa',
    'introspection=true',
  ])
  gtkghostty_libdir = prefix / get_option('libdir') / 'cassa'
  # Flathub wants each part's licence in share/licenses/<app id>. /app is
  # Flatpak's prefix; the other packages install these files themselves.
  if prefix == '/app'
    # A script, as Meson refuses install_data() on a subproject's files.
    meson.add_install_script('sh', '-c',
      'install -Dm644 -t "$DESTDIR$1" "$2/COPYING" "$2/NOTICE"', 'sh',
      datadir / 'licenses' / app_id / 'gtkghostty',
      meson.current_source_dir() / 'subprojects' / 'gtkghostty')
  endif
  if get_option('bundle_libghostty_vt') and host_machine.system() == 'linux'
    # Under its soname, so the widget's DT_NEEDED resolves to this copy once
    # terminal.py has loaded it from here.
    ghostty_vt = dependency('libghostty-vt')
    install_data(ghostty_vt.get_variable(pkgconfig: 'libdir') / 'libghostty-vt.so.' + ghostty_vt.version(),
      rename: 'libghostty-vt.so.1',
      install_dir: get_option('libdir') / 'cassa',
    )
    ghostty_vt_licences = ghostty_vt.get_variable(pkgconfig: 'prefix') / 'share' / 'licenses' / 'libghostty-vt'
    foreach licence : ['LICENSE', 'third-party.json']
      if fs.is_file(ghostty_vt_licences / licence)
        install_data(ghostty_vt_licences / licence,
          install_dir: get_option('libdir') / 'cassa' / 'licenses' / 'libghostty-vt')
      endif
    endforeach
  endif
endif

build_conf = configuration_data()
build_conf.set('GTKGHOSTTY_LIBDIR', gtkghostty_libdir)
configure_file(
  input: 'cassa/build_config.py.in',
  output: 'build_config.py',
  configuration: build_conf,
  install: true,
  install_dir: moduledir / 'cassa',
)

# Fedora puts /usr/sbin first on PATH, where python3 is a link back to
# /usr/bin: record the canonical path for the launcher's #! line.
python_path = py.full_path()
if python_path.startswith('/usr/sbin/')
  python_path = '/usr/bin/' + fs.name(python_path)
endif
launcher_conf = configuration_data()
launcher_conf.set('PYTHON', python_path)
launcher_conf.set('MODULEDIR', moduledir)
configure_file(
  input: 'bin/cassa.in',
  output: 'cassa',
  configuration: launcher_conf,
  install: true,
  install_dir: bindir,
  install_mode: 'rwxr-xr-x',
)

if prefix == '/app'
  install_data('NOTICE', install_dir: datadir / 'licenses' / app_id / 'cassa')
endif

subdir('data')

summary({'Terminal widget': gtkghostty_libdir != '' ? 'gtkghostty (' + gtkghostty_libdir + ')' : 'Vte (if installed)'},
  section: 'Features')
