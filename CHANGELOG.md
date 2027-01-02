# Changelog

What changed in this code. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers follow
[Semantic Versioning](https://semver.org). News for players is in `inhouse/sixmans.md` and `inhouse/copilot.md`.

## [1.3.0] - 2027-01-01

### Added

- 3D viewer: a row of buttons along the top that opens every window in one click.
- 3D viewer: boost meters for all players, open from the start together with the camera settings.
- 3D viewer: trails behind supersonic cars.
- 3D viewer: click the picture to play or pause.
- README: pictures of every main feature, in sections that open with a click. The setup guide is folded the same way.

### Changed

- 3D viewer: the ball is drawn larger, and the menus are 130% by default.
- 3D viewer: new windows open in free space and in front. When there's no room, the one used longest ago closes.
- 3D viewer: new, softer sounds for hits, goals, demos and boost.

## [1.2.1] - 2027-01-01

### Fixed

- 3D viewer: the ring around a touch no longer fills the picture when the camera is close.

## [1.2.0] - 2027-01-01

### Added

- The 3D replay viewer, with its stadium, car and ball models. Credits are in `THIRD-PARTY.md`.
- 3D viewer: a menu with windows to drag, timeline markers with counts, timeline views, touch rings, field thirds, and a slider for the size of the menus.

### Changed

- 3D viewer: near-black background, better lighting and sharper shadows. Name tags are pills that show boost.

## [1.1.0] - 2027-01-01

### Added

- A support form at `/support`. The bot sends it to the owner as a direct message, with up to 3 pictures. It keeps trying if Discord is down.
- Limits on the support form, and an optional Cloudflare Turnstile box for people who aren't signed in. It's off until both keys are set.
- Icons on the website's buttons and the bot's Discord buttons.

### Changed

- Live match: cards fill the window and line up, with up to 7 columns and a layout that shows every card.

### Fixed

- Tests give the same answer on Linux and in any order.

## [1.0.0] - 2027-01-01

First public version: the Discord bot, the website, and the website half of Replay Copilot.
