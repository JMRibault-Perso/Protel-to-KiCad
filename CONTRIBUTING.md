# Contributing

## Reporting an importer problem

Open an issue and include:

- KiCad version and operating system.
- The Protel file/document header, if it can be shared.
- `migration-report.json` and `schematic-pcb-reconciliation.json`.
- A redacted screenshot of the original and converted result.
- A minimal sample or fixture whenever possible.

Do not attach confidential customer PCB data publicly. A maintainer may request a private reduced reproduction.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m unittest discover -s tests -v
```

Run the KiCad CLI validations for changed file formats when a KiCad 10 installation is available:

```powershell
kicad-cli sch erc migrated.kicad_sch
kicad-cli pcb drc migrated.kicad_pcb
kicad-cli sym upgrade library.kicad_sym --force
kicad-cli fp upgrade library.pretty --force
```

## Versioning and releases

The Python package `src/protel_to_kicad/__init__.py` is the source of truth for the version. Update it, `pcm/metadata.json`, and `CHANGELOG.md` together. Tags use `vX.Y.Z` and follow Semantic Versioning.

```powershell
python tools\build_pcm_package.py
```

A PCM archive must have the KiCad-required structure and only advertise `status: stable` after real-user validation on a stable KiCad release. Initial/public-development builds should remain `testing`.

## KiCad contribution policy

The repository can ship and advertise a standalone open-source PCM plugin now. Inclusion in KiCad's main source is a separate process:

1. File a KiCad issue first.
2. Wait for a KiCad lead developer to accept and assign the issue.
3. Submit the C++ integration patch through KiCad's GitLab merge-request workflow.
4. Follow KiCad C++ formatting and contribution policy.

KiCad does not accept unsolicited main-tree patches from new contributors. The patch in `patches/` and the draft in [KICAD_INTEGRATION_PROPOSAL.md](KICAD_INTEGRATION_PROPOSAL.md) are therefore integration proposals, not a claim that they can be merged without maintainer review.

Reference policies:

- https://dev-docs.kicad.org/en/rules-guidelines/code-contribution/
- https://dev-docs.kicad.org/en/rules-guidelines/code-style/
- https://dev-docs.kicad.org/en/addons/

## Code standards

- Keep format parsers deterministic and dependency-free where practical.
- Preserve original extracted documents and avoid destructive migration.
- Every recognized primitive should be tested with a fixture or a documented unsupported warning.
- Do not commit customer samples, generated KiCad projects, credentials, or migration output.
