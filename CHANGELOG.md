# Changelog

What changed in this code. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers follow
[Semantic Versioning](https://semver.org). News for players is in `inhouse/sixmans.md` and `inhouse/copilot.md`.

## [1.5.0] - 2027-01-02

### Added

- `charts/`: the graphs and the Queues page in React and TypeScript, with Motion for animation and Vitest tests. `npm run build` writes the files the site serves.
- Left-hand menu on every page, in two halves: 6mans and Replay Copilot.
- Front page for signed-out visitors, and a Features page.
- MMR graphs for 6mans and for ranked.
- Replay Copilot: Why you win, a season in 3D, a shared match timeline, a shot field you can turn, and a fast game list with search.
- Live match: resizable cards, and undo and redo while editing the layout.

### Changed

- Recap compares a session with your usual for the same team sizes.
- Under pressure shows the range luck allows around each win rate.
- Wins vs losses and Over time are one page. Who had the ball is part of Team against team.

### Fixed

- 3D viewer: cars no longer shake, the camera glides between players, and 4v4 games use the 4v4 field.

## [1.4.1] - 2027-01-01

### Changed

- Players whose replay has an account code instead of a name get the name from your other games, or "Unnamed". Saved games are corrected too.
- The app guide's pictures are more than twice as sharp and show the current app. Its text uses the current button names.
- App card: a failed upload offers Try again instead of saying it's still uploading.

## [1.4.0] - 2027-01-01

### Added

- 3D viewer: a slider for the size of the ball.
- Match pages: the stats beside the 3D view can be dragged wider or narrower.
- Match pages: everyone's rank before and after a ranked match, sent by the next version of the app (`/api/lab/app/matchranks`).

### Changed

- README: 6mans comes first now, and Replay Copilot has its own section after it.
- Replay Copilot's pages use up to 2,480 px of a wide window, up from 1,840.
- Players page: smaller cards, highlights and sorting. Stat leaders and ranked leaders are one tab.
- 3D viewer: Highlights, Copy link and Stats are in the top row, which uses the full width. The menus are 115% by default.

### Fixed

- 3D viewer: the ball was too big. It has the game's size next to the cars again.
- 3D viewer: cars surged back and forth, because replays save some positions late or twice. `motion.js` evens them out.
- 3D viewer: demoed cars stood still instead of disappearing.
- Session pages: the goals map collapsed on wide screens, teammates' rows were too tall, and the table was cut off.
- Recap, Leaders and the setup steps were wider than a phone.
- Apps were told they weren't connected any more while the bot was starting. They now get a 503 and try again.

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
