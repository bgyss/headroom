{
  description = "Headroom development environment";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
    rust-overlay.url = "github:oxalica/rust-overlay";
    rust-overlay.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs =
    { nixpkgs
    , flake-utils
    , rust-overlay
    , ...
    }:
    flake-utils.lib.eachDefaultSystem (
      system:
      let
        overlays = [ (import rust-overlay) ];
        pkgs = import nixpkgs {
          inherit system overlays;
        };
        lib = pkgs.lib;
        rustToolchain = pkgs.rust-bin.stable."1.95.0".default.override {
          extensions = [
            "rustfmt"
            "clippy"
          ];
        };
        python = pkgs.python312;
        linuxLibraries = with pkgs; [
          stdenv.cc.cc.lib
          zlib
        ];
      in
      {
        devShells.default = pkgs.mkShell {
          packages =
            with pkgs;
            [
              bashInteractive
              bc
              cargo-audit
              cargo-deny
              cmake
              curl
              git
              gnumake
              jq
              maturin
              mise
              nodejs_22
              pkg-config
              python
              rustToolchain
              uv
            ]
            ++ lib.optionals stdenv.isLinux [
              patchelf
            ]
            ++ lib.optionals stdenv.isDarwin [
              libiconv
            ];

          PIP_DISABLE_PIP_VERSION_CHECK = "1";
          PYTHONUNBUFFERED = "1";
          UV_LINK_MODE = "copy";
          UV_PROJECT_ENVIRONMENT = ".venv";
          UV_PYTHON = "${python}/bin/python";

          shellHook = ''
            ${lib.optionalString pkgs.stdenv.isLinux ''
              export LD_LIBRARY_PATH="${lib.makeLibraryPath linuxLibraries}:''${LD_LIBRARY_PATH:-}"
            ''}
            echo "Headroom dev shell: run 'mise run setup' once, then 'mise run check' or focused tasks."
          '';
        };

        formatter = pkgs.nixpkgs-fmt;
      }
    );
}
