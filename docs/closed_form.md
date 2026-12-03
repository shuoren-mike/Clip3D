# The closed-form sustainable clock

For a layout with peak steady-state temperature T_max(f_0) at the nominal
clock f_0, ambient T_amb, thermal limit T_safe, and non-scaling power share
gamma:

    f_sus = clip( f_0 / (1 - gamma) * [ (T_safe - T_amb) / (T_max(f_0) - T_amb) - gamma ],  f_min, f_0 )

If T_max(f_0) <= T_safe the design does not throttle and f_sus = f_0.

## Why it holds

1. HotSpot's steady state solves G dT = P with a constant conductance matrix
   G, so the temperature rise above ambient is linear in the power vector.
2. At fixed activity, CMOS power splits into a frequency-proportional part and
   a frequency-independent part: P(f) = P_0 [gamma + (1 - gamma) f / f_0].
   The scalar form below takes one gamma for the whole design.

Together: T_max(f) - T_amb = [gamma + (1 - gamma) f / f_0] (T_max(f_0) - T_amb).
Setting T_max(f) = T_safe and solving for f gives the expression.  One
HotSpot solve at f_0 is enough to evaluate it.

## gamma

McPAT's leakage share understates the non-scaling share because its runtime
dynamic power carries a frequency-independent part.  `clip3d/sim/mcpat.py`
measures the share directly: McPAT is run twice on the same activity counts,
at the native clock and with every core clock field halved; the affine law
through the two points gives gamma_eff = P(0) / P(f_0).  The value is stored
per cell in `gamma_calibration.json` and used by the clock.

## In the floorplanner

The clip is replaced by a softplus pair (sharpness 20 per GHz) and the peak
temperature by the proximity proxy, so the objective is differentiable across
the throttling boundary (`clip3d/thermal/closed_form.sustainable_clock_smooth`).
The exact form scores the committed layout.
