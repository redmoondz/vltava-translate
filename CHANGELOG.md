# Changelog

This log covers user-facing changes since 1.4.0, newest first.

## Unreleased

## [1.6.1](https://github.com/redmoondz/vltava-translate/releases/tag/v1.6.1) - 2026-12-31

### Fixed

- Switching to **On this Mac** and back to **Azure** now preserves **Use Azure across sites**, including during a quota pause. Uncheck the setting to make local translation the default.

## [1.6.0](https://github.com/redmoondz/vltava-translate/releases/tag/v1.6.0) - 2026-12-31

### Added

- Search Azure translation languages by English name, native name or code. Flags help identify languages, and supported macOS preferred languages appear first.
- Safari remembers the selected language across sites and restores the Azure choice after switching back from local translation.

### Changed

- The language menu replaces the Russian and English buttons on Mac. **Original** restores Czech. **On this Mac** still supports English and Russian only, including during Azure quota pauses.

## [1.5.0](https://github.com/redmoondz/vltava-translate/releases/tag/v1.5.0) - 2026-12-31

### Added

- The Mac updater can reuse installed files and download only changes. If a delta is unavailable or fails verification, it automatically downloads the full archive.
- Updates from 1.4.2 and earlier still require the full ZIP. Delta downloads start with the next update after installing 1.5.0.

## [1.4.2](https://github.com/redmoondz/vltava-translate/releases/tag/v1.4.2) - 2026-12-31

### Changed

- On Mac, iPhone and iPad, the translation button moves within the outer 15% of the screen and snaps to the nearest edge on release.

## [1.4.1](https://github.com/redmoondz/vltava-translate/releases/tag/v1.4.1) - 2026-12-31

### Added

- The Mac updater shows download progress, verification and restart status. Setup opens after installation to show the installed version and helper status.

### Fixed

- Release notes display formatted headings and lists without visible Markdown markers.
- The updater launches the new app directly, removes the downloaded ZIP and keeps the backup until the helper is ready.

## [1.4.0](https://github.com/redmoondz/vltava-translate/releases/tag/v1.4.0) - 2026-12-31

### Added

- Drag the translation button with a mouse or finger. Safari remembers its position across sites and adjusts it after resizing or rotating the screen.

### Changed

- The button is about 30% smaller, with a redesigned icon, language code and warning badge. The iOS touch target remains 44 pixels high.
- The panel opens above or below the button according to available space.
