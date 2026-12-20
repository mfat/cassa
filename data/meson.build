install_data(app_id + '.desktop',
  install_dir: datadir / 'applications')

install_data(app_id + '.metainfo.xml',
  install_dir: datadir / 'metainfo')

install_data('icons/hicolor/scalable/apps' / app_id + '.svg',
  install_dir: datadir / 'icons/hicolor/scalable/apps')

desktop_file_validate = find_program('desktop-file-validate', required: false)
if desktop_file_validate.found()
  test('validate-desktop', desktop_file_validate,
    args: [meson.current_source_dir() / app_id + '.desktop'])
endif

appstreamcli = find_program('appstreamcli', required: false)
if appstreamcli.found()
  test('validate-metainfo', appstreamcli,
    args: ['validate', '--no-net', '--explain',
           meson.current_source_dir() / app_id + '.metainfo.xml'])
endif
