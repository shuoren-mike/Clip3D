# Cool-3D plumbing (vendored)

Source: https://github.com/iCAS-SJTU/Cool-3D at commit `07d8ab339231`, MIT
licence (`LICENSE` in this directory is the upstream notice).  Cool-3D ships
this Python layer inside its own repository rather than as a submodule, so it
is vendored here with our changes applied.  The diff against the upstream
commit is `../patches/cool3d/`.

| file | role | our change |
|---|---|---|
| `utils/run_helper.py` | launches gem5 and McPAT, collects their outputs | per-run output directories; also keeps McPAT's `out.leakage.json` |
| `utils/parse_input.py` | Cool-3D's input-file parser | L1 size options and the cache-latency arguments of the second pass (kept for completeness; `clip3d/sim/gem5.py` builds the argument list directly) |
| `utils/gem52mcpat_parser.py`, `utils/generate_template.py` | gem5 statistics to McPAT input | unchanged |
| `utils/coremem_ptrace_combine.py`, `utils/mem_power.py`, `utils/run.py` | Cool-3D's own thermal flow | unchanged, unused by CLIP-3D |
| `examples/example_0/se.py` | the gem5 SE-mode configuration script | command-line arguments that set the L1D and L2 tag, data, and response latencies after the caches are built, so a floorplan's wire and TSV delay reaches the second gem5 pass |
| `examples/example_0/3DDRAM_customized.cfg` | memory configuration referenced by the script | unchanged |
