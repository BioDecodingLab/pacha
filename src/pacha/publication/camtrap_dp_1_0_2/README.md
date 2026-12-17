# Camtrap DP 1.0.2, as PACHA carries it

This folder holds the copy of Camtrap DP 1.0.2 that `pacha.publication.standard`
reads. PACHA fetches no code or schema while it runs (C17 of D-1066), so an
export validates a package against these files and never reaches the network.
Each file is the standard's own, byte for byte, and no file is edited by hand:
a test pins the digest of each.

The files come from two sources:

- `camtrap-dp-profile.json`, `deployments-table-schema.json`,
  `media-table-schema.json` and `observations-table-schema.json` come from
  `tdwg/camtrap-dp` at tag `1.0.2`, on `raw.githubusercontent.com`. They are
  under the MIT licence, whose notice is `LICENSE-camtrap-dp`.
- `data-package.json` comes from
  `https://specs.frictionlessdata.io/schemas/data-package.json`, fetched on
  17 December 2026. It is in the public domain, as `LICENSE-data-package`
  states.

The Camtrap DP profile refers to the Data Package profile and to a GeoJSON
profile by address. The GeoJSON profile is the copy that `frictionless` 5.21.0
carries in its own `assets/profiles/geojson.json`. `pacha.publication.checks`
registers both under the addresses that the Camtrap DP profile names.

To move to a later version of the standard, copy its files into a new folder
named for the version, then change `VERSION` and the folder's name in
`pacha.publication.standard`, and run the tests of the publication module.
