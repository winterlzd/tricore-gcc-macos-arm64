# Corresponding source assets

The [v1.1.0 release](https://github.com/winterlzd/tricore-gcc-macos-arm64/releases/tag/v1.1.0)
ships `*-source.tar.gz` archives of the pinned upstream Git trees for GCC,
binutils, Newlib, GDB, OpenOCD and Jim Tcl. Local changes are distributed in
`patches/` at the release tag. The SDK contains TC2x iLLD source and its license.
GMP, MPFR, MPC, ISL and libusb source archives are also attached to the release.
Download the release assets together and run `shasum -a 256 -c SHA256SUMS`.

Revisions, source URLs and library hashes are recorded in `../sources.lock.json`
and `../scripts/build-aurix.sh`. See [the build instructions](../docs/BUILDING.md).
`SHA256SUMS.txt` covers the earlier combined toolchain archive and four math
libraries. The Homebrew recipes document the earlier distribution.
