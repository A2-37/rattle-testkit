# Preparing a Testkit release

The [changelog](../CHANGELOG.md) describes Testkit releases. The version in [VERSION](../VERSION) belongs to this toolkit. Identify the upstream Rattle revision separately.

## Before publishing

1. Review the release scope, update `VERSION` and add a matching changelog heading in a PR. Use a new `vMAJOR.MINOR.PATCH` tag. Describe compatibility changes and the limits of any live claims.
2. Regenerate the [offline guide](../CONTRIBUTING.md#maintain-the-offline-guide) when its sources change. Verify its links and the synthetic exercise at phone and desktop widths.
3. Run `python3 check_contributors.py` and `python3 -m unittest discover -v`. On a prepared host run `python3 verify_live.py` with `RATTLE_DIR` set. Report all skips. Review the full diff for unexpected artifacts.
4. Wait for all checks on the PR and the merged main commit. Use that exact commit to create a fresh asset directory outside the source tree.

```sh
python3 release_assets.py --output ../release-files
python3 release_assets.py --verify ../release-files
```

## Publish and verify

Create a draft GitHub release for the reviewed commit. Attach only the two HTML files and `SHA256SUMS` from that directory. Keep local evidence, compiler binaries, caches and raw reports out of the release. Label the exercise synthetic. Confirm the tag, notes, file list and checksums before publication.

After publication, confirm the tag resolves to the intended commit. Download all three assets into an empty directory. From a checkout of the same tag, run `python3 release_assets.py --verify ../downloads`. This compares bytes against the local checkout. Readers can also check the downloaded files from their directory using `sha256sum -c SHA256SUMS` on Linux or `shasum -a 256 -c SHA256SUMS` on macOS.

Link the release and any known limitations from [Announcements](https://github.com/karthik1219/rattle-testkit/discussions/categories/announcements). If a published file needs a correction, document the problem and issue a new patch version. Keep earlier tags intact.
