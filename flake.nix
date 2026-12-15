{
  description = "PBH neutrino pipeline: Python analysis and local BlackHawk build tools";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      forAll = nixpkgs.lib.genAttrs systems;
    in {
      devShells = forAll (system:
        let
          pkgs = import nixpkgs { inherit system; };
          python = pkgs.python3.withPackages (ps: with ps; [
            numpy scipy astropy matplotlib pytest pytest-cov
            jupyterlab ipykernel nbformat nbclient setuptools
            xarray
            nbdime jupytext
          ]);
        in {
          default = pkgs.mkShell {
            packages = [ python pkgs.nbstripout pkgs.gcc pkgs.gnumake pkgs.git ];
            shellHook = ''
              export PYTHONPATH="$PWD/src:$PYTHONPATH"
              echo "Run pytest, then jupyter lab. Build the vendor BlackHawk tree separately."
            '';
          };
        });
    };
}
