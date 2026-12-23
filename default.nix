{ pkgs ? import <nixpkgs> { } }:

pkgs.python3Packages.buildPythonApplication {
  pname = "voice-notes";
  version = "1.3.0";
  format = "other";
  src = pkgs.lib.cleanSource ./.;
  nativeBuildInputs = [ pkgs.wrapGAppsHook3 pkgs.gobject-introspection ];
  buildInputs = [ pkgs.gtk3 pkgs.at-spi2-core pkgs.gsettings-desktop-schemas ];
  propagatedBuildInputs = [ pkgs.python3Packages.pygobject3 ];
  dontWrapGApps = true;
  doCheck = true;
  checkPhase = "VOICE_NOTES_QUIET=1 HOME=$TMPDIR python3 tests/test_core.py";
  installPhase = ''
    install -Dm644 notes_core.py $out/${pkgs.python3.sitePackages}/notes_core.py
    install -Dm755 voice_notes.py $out/bin/voice-notes
    install -Dm644 voice-notes.desktop $out/share/applications/voice-notes.desktop
  '';
  preFixup = ''
    makeWrapperArgs+=(
      "''${gappsWrapperArgs[@]}"
      --set-default VOICE_NOTES_WHISPER "${pkgs.whisper-cpp}/bin/whisper-cli"
      --suffix PATH : "${pkgs.lib.makeBinPath [ pkgs.pipewire pkgs.pulseaudio pkgs.alsa-utils pkgs.xdg-utils ]}:/run/current-system/sw/bin"
    )
  '';
  meta = {
    description = "Jot down or dictate notes and ideas, with offline speech recognition";
    mainProgram = "voice-notes";
  };
}
