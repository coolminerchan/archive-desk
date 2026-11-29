# 0.7.8

This maintenance release preserves additional gameplay evidence throughout recording, archive reopening and export.

## Fixed

- Selected requests are retained when an account archive is reopened and exported, including illustration reward claims, chest opening and pickup, riddles, Abyss details and gameplay rewards.
- Original packet headers, connection identity, PacketId, request classification and payload checksums remain attached to these records for later inspection.
- Repeated main-data snapshots and observed response values are preserved. Missing fields, failed decoding and incomplete connections remain explicit; exchanges are not paired by time or adjacency.
- The packaged parser and its required context helper are included together in both application and dependency entry points.

## Compatibility

The existing schema version 1 life and social records are retained. Gameplay evidence uses an optional section in packet-context.json, and older archives remain readable. Headers that were never recorded are not reconstructed.

Use 0.7.8 to reopen and export backups containing the new evidence. Older versions may read the archive while discarding the additional request records or header context during export.

## Updating

Use the update action in Settings, or download the complete Windows x64 package. If an older installation cannot apply the update, finish any recording, close the application and extract the full package into a new writable directory. Keep the previous program folder and account archives until the new copy has been checked. Existing settings and backups remain associated with the Windows user.

The Windows package includes a Chinese usage guide and Capture-guide.md. Keep its runtime, resources, licenses and documentation together.

This release reuses the unchanged production Win32/WebView2 host and bundled runtimes from 0.7.7. The source archive includes the application source, component notices and matching build inputs.

Thanks to the original authors and community contributors listed in the [README](README.md).
