# 1.0.0

miaomiao Capture 1.0.0 brings the existing capture, inspection, reanalysis, and export workflow together as a complete Windows x64 desktop utility for preserving supported client-session records.

## Added

### Account capture and inspection

- Start account recording from the native interface, locate a compatible client or supported Steam shortcut, and open the client after recording is ready. Open the relevant in-game pages and finish by exiting the client or selecting stop and save.
- Use separate sections for account backup, saved records, home decoration, and settings. Browse recorded equipment, maps, Nebula Tree data, life professions, social lists, dungeons, and scenes without navigating raw packet files.
- Inspect character and outfit records, inventory and storage, weapons, armor, equipment posters, pets, furniture, account pages, achievement groups, and other supported responses. Recorded observations are retained even when they arrive through different lists or notifications.
- Keep login UID and internal player ID separate. An archive is exported only when account identity can be established; missing login identifiers are not replaced with an unrelated internal number.

### World, life, and social records

- Inspect scene names, exploration, collection and moon observations, scenic records, timed challenges, world challenges, riddles, and the account's own recorded challenge times. Unlock markers and completion records remain distinct.
- Inspect Nebula Tree pages, active nodes, task counters, and claimed rewards while retaining the successful source snapshots. Browsing these pages does not require activating nodes or claiming rewards.
- Record all six life-profession categories, with profession levels, individual skill levels, achievements, and optional pictorial-history counts presented separately.
- Preserve friend, application, and blacklist classifications from supported request/response context. Unknown classifications remain unknown, and a successful empty list remains distinguishable from a response that was never captured.

### Home layouts and original evidence

- Collect visited-home layouts separately from account backups. Export one observed home or a collection, with ownership and individual snapshots retained. The tool does not import another player's layout into the current account.
- Inspect and export confirmed own-scene snapshots. Distinct observations remain separate rather than being combined into a fabricated final layout.
- Open supported ZIP, PCAP, and PCAPNG inputs. Reanalyse an existing archive or original recording when newer inspection details are available, saving the new result separately from the source.
- Retain original protocol data and selected gameplay request evidence, including recorded packet headers, connection identity, PacketId, request category, and payload checksums. Missing historical headers are not invented, and unrelated exchanges are not paired by timing alone.

## Fixed

- Selected gameplay requests and their original context being lost when reopening, reanalysing, or exporting supported backups.
- Inconsistent treatment of known, empty, missing, and ambiguous observations in saved reports.
- Update preparation rejecting valid Windows short-path aliases, or mishandling cancellation and prepared-update handoffs. Redirected, overlapping, and out-of-transaction paths remain rejected.
- Strengthen export and update verification so a failed operation preserves the previous valid result.

## Updating

Use **Settings → Version Update**, or fully extract **miaomiao-Capture-1.0.0-Windows-x64.zip** and run **账号采集工具.exe**. Keep the bundled `runtime`, `resources`, licenses, and guides beside the executable.

Finish recording and analysis before applying an update. Signed packages are verified before replacement; existing settings and account archives are retained, and a failed installation restores the previous application components. The original executable path and shortcuts remain usable after a successful in-place update.

Public update downloads try GitHub first and can use the configured backup route. Both routes require the same signature, complete size, and checksum checks. Account archives and game recordings are not uploaded to the update service.

The release source archive includes the application source, build-input information, component notices, and licenses. Unchanged production host and runtime components may be reused with their matching provenance; no new native rebuild is implied by a version-number change alone.

## Compatibility and recording limits

Live recording requires administrator privileges. Opening an existing archive for inspection does not require elevation. The portable Windows x64 package includes its required Node.js, Python, and TShark components; WebView2 Runtime is required for the interface. A compatible original game client must be supplied separately.

One recording is limited to **30 minutes or approximately 448 MiB of raw data**, whichever is reached first. Another session can be recorded when more source responses are needed. Keep the original recording until the exported result has been checked.

The collector preserves data actually returned during a supported session. Unvisited scenes, unopened categories, partially loaded furniture, and missing responses do not establish complete account coverage. Reanalysis can expose previously recorded information; it cannot create data that was never captured or restore progress inside a game service.

Thanks to the projects credited in the repository and the authors of the bundled parsing, runtime, and interface components. Their notices and licenses accompany the distribution.
