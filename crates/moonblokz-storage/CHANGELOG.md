# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog and this project uses Semantic Versioning.

## [Unreleased]

### Added
- `StorageTrait::mark_block` and `StorageTrait::is_marked`: a mark programmed into a stored block's slot without an erase.
- `StorageTrait::take_repair_failure` (default: no failure) and `BackendIo` code 214: a control-plane copy that could not be repaired.
- `std` example project for storage lifecycle flow (`examples/moonblokz-storage-std-example`).
- RP2040 embedded example project for storage lifecycle flow with LED signaling (`examples/moonblokz-storage-embedded-example`).
- README example build/run documentation.

### Changed
- A stored chain configuration that does not parse answers `ControlPlaneIncompatible` (was `ControlPlaneCorrupted`) and no longer withholds the private key.

### Fixed
- A control-plane copy that missed the chain configuration is no longer read before one that has it, and is repaired.
- A failed repair of a control-plane copy no longer withholds the valid record or the reason of a refused `set_chain_configuration`.

### Removed
