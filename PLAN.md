# Goal
Deliver a local-first Czech translator for Safari plus optional Azure Translator F0 and reproducible Mac measurements.

## Acceptance
Meet the cases in SPECS.md. Include a launch command, install notes, a results table and clearly identified live checks still needing sign-in or permission.

## Steps
1. Create a local repository, pin dependencies and prepare weights from upstream.
2. On a dedicated branch write failing API, model, benchmark and UI tests.
3. Build the offline model worker, private loopback endpoint and opt-in Azure provider.
4. Benchmark identical Czech examples on this machine and review quality.
5. Implement the Userscripts controls, viewport scheduling and restore behavior.
6. Verify through WebKit and the real helper. Review screenshots, lint, formatting, types, tests and diff. Commit and merge locally.
7. Assist with the Userscripts and Azure setup. Keep any credentials under the user's control and document verification limits.
8. Use the existing Vltava Translate repository name, support private Azure configuration, move the project to ~/projects/vltava-translate and verify the rebuilt environment.
9. Recheck F0 pricing and API codes. Calibrate on five inputs, compare identical batches for each target, and check Alza, PID and gov.cz in isolated WebKit. Record process metrics, measured input usage and translation errors.
10. Write failing bridge and WebKit tests for quota identification, consent, shared state, daily recovery, overrides, and restoration.
11. Implement the quota check and temporary on-device controls. Verify all branches with synthetic failures, four screenshots, real sites, the full quality gate and diff review. Commit and merge locally.

12. Build an Apple silicon beta in a release branch. Write failing tests for the standalone helper, safe script installation and artifact contents.
13. Implement the Swift menu app, first-run setup, one secure Azure key field backed by macOS Keychain, bundled runtime and models, notices, build script and release documentation. Verify the app from an extracted ZIP with a clean environment and check setup screens.
14. Run quality gates, review the publishable diff and merge locally. Publish main, a new version tag and the tested ZIP as a prerelease after verifying the payload. Download the release, verify the digest, install the app and script, run acceptance checks and leave the helper running.

## Verification record
The offline route uses direct OPUS for both targets. A test revealed a currency error, so the helper checks numeric output and flags preserved text. The model exits after 20 seconds of inactivity. Local API, process, WebKit and live site tests passed. Live Azure translation and real quota probes passed. Synthetic 403001 responses reproduced the free-quota case. The WebKit tests used an adapter for Userscripts. Safari permissions remain outside this check.

## Login and updates
1. Test first-open and background behavior, release filtering, choices and script upgrades.
2. Integrate login service, GitHub checks, verified installation and script refresh.
3. Verify menu states, stable default, optional beta checkbox and preservation of edits. Run all four gates, WebKit and Swift checks before merge.

## Stable 1.0.0
Test and implement persistent Safari access and native installation. Verify the archive and all gates. Publish the stable release, exercise the beta.2 upgrade locally and recheck translation and persistence on restart.

## Missing Userscripts location
Distinguish a missing saved folder from a missing script. Recheck on opening Setup, keep login silent, and show recovery actions in Setup and a warning in the menu bar. Verify both themes and recovery without changing the installed copy.

## Stable 1.1.0
Verify recovery messages, the packaged helper and compatibility with the 1.0.0 updater. Publish the Apple silicon ZIP and verify the stable GitHub asset digest.

## Stable 1.2.0
Reproduce Brno iD ticket rows with synthetic data in WebKit. Test both targets, providers, split nodes, safe fallback and restoration. Implement site-specific terminology and keep numeric values intact. Verify the app, packaged script, stable updater and ZIP before publishing 1.2.0.

## 1.3.0
Integrate the supplied iOS port in a release branch. Run failing tests first,
review shared page logic and storage, rebuild pinned assets and compare with
the supplied archive. Require all four quality gates, desktop/mobile WebKit
checks and package verification before merging. Publish main, v1.3.0 and
both archives with checksums and disclose physical-device coverage.

## 1.4.0
Share the smaller draggable button between editions. Verify click and drag separation, saved position, viewport bounds, rotation and panel placement in WebKit. Review both themes, run all four gates, rebuild both archives and check offline translation, signatures and checksums before local merge and tagging. Keep publication separate.

## 1.4.1
Test release note formatting, update handoff and backup retention. Implement visible install activity, automatic launch and helper confirmation. Recheck the existing drag gesture in WebKit. Build and verify the Mac patch locally without changing the installed app or publishing.
Show byte progress and restart status. Exercise safe cleanup after interruption.

## 1.4.2
Test the perimeter constraint during movement and docking on release on all four sides. Apply it in the shared script, migrate legacy positions on read, verify both WebKit layouts, build both archives and check the Mac package before local merge.

## 1.5.0
Deliver Mac delta updates with automatic full fallback. Test packaging, actual Swift selection, reconstruction and failure paths before implementation. Integrate build and progress UI, verify three real source versions, offline launch, cleanup and rollback. Run all four gates, WebKit and release acceptance. Merge locally without publication.

## 1.6.0
Test catalog validation, macOS ordering, search, flags, persistence, offline isolation and recovery. Implement the helper and Mac picker. Check both WebKit viewports and themes, document offline limitations in README and release notes, run quality gates, build and verify the full ZIP and three deltas. Merge locally.

## 1.6.1
Preserve the global Azure preference through page-level engine switches. Test explicit opt-out, reload and quota pause, then verify both installation paths.
