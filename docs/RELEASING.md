# Releasing TricoreKit and aurix

Update the bundle versions in `desktop/Resources/Info.plist` and check the
source revisions and download hashes. Use a clean checkout on Apple Silicon
with Xcode 26, Python 3.11+ for tests and the build dependencies below.

```bash
brew install make texinfo automake autoconf libtool pkgconf
bash scripts/build-release-tools.sh
bash scripts/package-clients.sh v1.1.0
python3 -m unittest discover -s tests
swift test --package-path desktop
(cd dist/release && shasum -a 256 -c SHA256SUMS)
python3 scripts/verify-release.py dist/release
```

The SDK is packaged first. `package-clients.sh` writes its exact SHA-256 and
version into `aurix/sdk.py` before assembling both clients. Keep that file in
the release commit. Rebuilding the SDK requires repackaging both clients.
The verifier installs the archived CLI in a temporary home, supplies the SDK
from disk, downloads CMake, builds the generic boards and compares ELF and HEX
analysis against the application backend. It never programs a board.

Run [release-macos.yml](../.github/workflows/release-macos.yml) manually to
build on macOS 26, verify on macOS 15 and 26 and retain the release files for
14 days. The default run only uploads an Actions artifact. Selecting `publish`
on `main` also commits the generated SDK pin, pushes main and a new version tag
atomically, uploads all files to a draft and publishes it. It needs write access
to main. Existing tags and divergent remote branches stop the push.

For a local release, tag the matching commit, upload all of `dist/release/`
including [the source materials](../sources/README.md) to a draft and verify
the uploaded checksums before publication. GitHub's repository archive contains
the packaging scripts, build patches and license texts. A release published
outside Actions triggers download verification with `--online` on both runners.
The `verify_published` input repeats those checks against the version in the app
plist, launches the published app on macOS 26 and skips building a new toolchain.
Document the deployment targets, tested operating systems, ad-hoc signature,
supported ABIs and hardware coverage in the release notes.
