# Persistence-safe package

The `output/` directory is intentionally shipped empty.

Do NOT replace an existing project's `output/` directory when upgrading. It contains the local SQLite registry, saved analysis runs, source registry, monitoring state, and provenance artifacts.

This package is safe to extract over an existing installation because it does not contain `output/registry.db` or prior run data.
