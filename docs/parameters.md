# Modelling parameters

The main parameters of the flow and their values.

## Architecture and geometry

| parameter | value |
|---|---|
| cores, L1I | 4, 32 kB |
| L2 sizes, L1D sizes | 128 kB to 2 MB; 16 to 128 kB (`configs/architectures.yaml`) |
| technology | 45 nm |
| per-core area budget | 27.75 mm2, excluding L2 |
| die | two tiers of equal outline (side about 9.33 mm), sized from the largest configuration |
| core slots | at most two cores per die |
| cache geometry | CACTI (`data/cacti_lut.json`); L2 cut into its CACTI bank grid |
| coordinate grid | 1 um |

## Wire and latency

| parameter | value |
|---|---|
| global wire delay | 200 ps/mm |
| cycle conversion | at the nominal 2 GHz |
| distance | worst core, Manhattan, core centroid to L2 centroid |
| TSV | 1 cycle one way |
| accounting | charged as a round trip on the L2 latency |
| wire sensitivity in the objective | 0.3 x L2 accesses per instruction |

## Thermal and clock

| parameter | value |
|---|---|
| T_safe, T_amb | 95 C, 25 C |
| f_0, f_min | 2.0 GHz, 0.4 GHz |
| power-frequency split gamma | two-point McPAT calibration per cell |
| cooling envelopes | stressed 5.0 K/W (default), realistic 3.5 K/W (`configs/cooling/`) |
| HotSpot | grid model, 32 x 32 (`configs/stack/`) |

## Solver

| parameter | value |
|---|---|
| continuous solve | four L-BFGS-B rounds with the overlap weight ramped; forward differences with a 1 nm step |
| smooth maximum over blocks | logsumexp, 4 per W |
| smooth maximum over cores | logsumexp, 4 per mm |
| smooth clip of the clock | softplus, 20 per GHz |
| overlap penalty | softplus, 100 per mm |

## Whitespace redistribution

| parameter | value |
|---|---|
| area cap | 1.5x per logic block |
| aspect ratio | within 1:3 |
| order | power density descending |
| SRAM | fixed geometry |
| power | unchanged |
