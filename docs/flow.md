# The stage sequence

One cell = one workload x one cache configuration (L1D size, L2 size; four
out-of-order X86 cores, 32 kB L1I, 45 nm).  `clip3d/flow/cell.py` runs the
stages below in order; no layout is selected by simulation.

| stage | module | output |
|---|---|---|
| 1 First pass | `sim/gem5.py`, `sim/mcpat.py` | gem5 statistics, McPAT per-unit power and area, the power-frequency split |
| 2 Block mapping | `lifting/area_model.py`, `lifting/cacti_lut.py` | per core: two L1 caches with CACTI shapes and the logic blocks of five functional clusters; L2: the CACTI bank grid |
| 3 Outline | `lifting/area_model.py` | two dies of equal outline (side about 9.33 mm), sized from the largest configuration; at most two cores per die |
| 4 Tier assignment | `floorplan/tier_assignment.py` | eight bits (four cores, four L2 bank groups) from Fiduccia-Mattheyses passes scored by the floorplanner objective |
| 5 Computed start | `floorplan/computed_start.py` | one deterministic start chosen by a scan of the objective |
| 6 Continuous solve | `floorplan/analytical.py` | block coordinates from four L-BFGS-B rounds with the overlap weight ramped |
| 7 Legalisation | `floorplan/analytical.py`, `floorplan/legalize.py` | a layout with zero overlap on a 1 um grid |
| 8 Whitespace redistribution | `floorplan/inflate.py` | logic blocks grown into adjacent whitespace at equal power, at most 1.5x area, aspect within 1:3; SRAM macros fixed |
| 9 Thermal validation | `thermal/hotspot.py` | peak temperature from one HotSpot grid solve (32 x 32) |
| 10 Sustainable clock | `thermal/closed_form.py` | f_sus clipped to [0.4, 2.0] GHz |
| 11 Wire and latency | `lifting/latency.py` | cache latencies: worst-core Manhattan distance to the L2 centroid at 200 ps/mm plus the TSV crossing, charged as a round trip |
| 12 Second pass | `sim/gem5.py` | IPC under the layout's timing; delivered throughput = IPC x f_sus |

## The objective

For block positions theta (lower-left corners, mm):

    L(theta) = - IPC_1 * f_sus_smooth(T_proxy(theta), gamma)
               + s * IPC_1 * f_0 * wire_cycles(theta)
               + lambda_ov * overlap(theta)

* `T_proxy`: ambient plus a package term plus a smooth maximum over blocks of
  the kernel-weighted local power (logsumexp, sharpness 4 per W).
* `f_sus_smooth`: the closed form with a softplus clip (sharpness 20 per GHz).
* `wire_cycles`: round-trip cycles to the worst core, a smooth maximum over
  cores of the Manhattan distance to the L2 centroid (sharpness 4 per mm).
* `s`: 0.3 x L2 accesses per instruction of the first pass.
* `overlap`: sum over same-tier pairs of softplus(ox) softplus(oy), sharpness
  100 per mm.

Outside the solve the exact operators are used: hard maximum, exact clip,
true Manhattan distance on the committed floorplan files.

## Files of a run

```
work/runs/<workload>/<arch>/
  row.json                  the numbers of the cell
  layout/floorplans/*.flp   bot_die, top_die, tim (metres)
  layout/coremem.ptrace     per-block power in HotSpot column order
  layout/_*.steady          HotSpot block temperatures (K)
  second_pass/perf/         gem5 statistics of the second pass
```
