# Append-only RSS repair — staged, not production

Status: tested RSS storage change. Do not merge or run this branch as a production factory until the homepage and source-storage delta migration is validated with the existing archive. This branch contains no publication and does not touch verification settings or previously published content.

The helper now preserves the byte contents and ordering of historical RSS fragments. An append must add exactly one fresh GUID at the head; replay of the same feed is a no-op, and changed published entries are rejected. New fragments are separated by GUID. Run `python -m unittest -v test_factory_storage`.

Remaining before production: store new article and its publication date by slot in a separate source record; build only the new page, its four illustrations, card, sitemap entry and RSS include. Preserve the existing verification configuration in-place; do not send old archive/verification material again. Validate rendered homepage and feed, every old GUID and date, and all four new image URLs. Require fresh main HEAD, atomic non-force update and separate evidence of Dzen import. Do not backfill earlier slots or duplicate any previously delivered GUID. If a live slot advances main, rebase the code on the fresh HEAD and re-evaluate the migration.
