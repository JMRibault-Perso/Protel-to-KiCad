# Third-party notices

## access-parser-c

The vendored `src/protel_to_kicad/_vendor/access_parser_c` package is based on
[access-parser-c](https://github.com/McSash/access_parser_c), version 0.0.7,
licensed under the Apache License 2.0. The original license is included as
`src/protel_to_kicad/_vendor/LICENSE.access-parser-c`.

The local copy adds preservation of Jet OLE fields and traversal of Jet LVAL
type-2 multi-page values required to extract documents from Protel DDB files.

## protel2kicad

The Protel binary primitive and PCB readers in `src/protel_to_kicad/binary_primitive.py` and
`src/protel_to_kicad/binary_pcb.py` are adapted from
[protel2kicad](https://github.com/einergehtnochrein/protel2kicad), copyright DF9DQ,
licensed under the MIT License. The original license is included as
`src/protel_to_kicad/_vendor/LICENSE.protel2kicad`.

## Construct

The vendored `src/protel_to_kicad/_vendor/construct` package is Construct 2.10.70,
licensed under the MIT License. The original license is included as
`src/protel_to_kicad/_vendor/LICENSE.construct`.
