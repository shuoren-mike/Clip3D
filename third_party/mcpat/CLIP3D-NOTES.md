# McPAT (vendored)

This is the McPAT copy shipped inside Cool-3D (`07d8ab339231`), itself a
modified McPAT 1.3 (see `README.md`; the Hewlett-Packard licence terms are in
the headers of the source files).  Cool-3D does not carry McPAT as a
submodule, so the sources are vendored here with our change applied.  The
diff against the Cool-3D copy is `../patches/mcpat/leakage-breakdown.patch`:
`main.cc`, `processor.cc`, and `processor.h` gain `dump_leakage_summary`,
which writes `out.leakage.json` with the chip, core, and L2 leakage and
runtime-dynamic power so the leakage share of the closed-form clock is read
from the same run that produces the power trace.  Build artefacts are not
committed; `make` in this directory produces the `mcpat` binary.
