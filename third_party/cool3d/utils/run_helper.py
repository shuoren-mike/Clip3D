"""
Cool-3D run_helper.py with per-run output directories (patched for CLIP-3D).

Changes relative to the Cool-3D original:
  1. gem52mcpat_parser.py: pass --output=outdir/mcpat_in.xml (no mv)
  2. McPAT subprocess: cwd=outdir (out.ptrace/out.area written directly into outdir)
  3. CACTI: copy cfg into per-config cacti_outdir first, run cacti against local cfg
     (the original cfg directory is shared between runs)
  4. HotSpot running dir: per-config under outdir/hotspot_running (the original
     directory is shared between runs)
  5. generate_template.py: run once per process
"""
import subprocess
import os
import glob
import shutil

# -----------------------------------------------------------------------------
# One-time template generation of
# utils/template_parser.xml)
# -----------------------------------------------------------------------------
_TEMPLATE_PREGENERATED = False

def _ensure_template_parser_xml():
    """Generate utils/template_parser.xml once per Python process."""
    global _TEMPLATE_PREGENERATED
    if _TEMPLATE_PREGENERATED:
        return
    utils_root = os.path.join(os.environ['COOL3D_ROOT'], 'utils')
    template_path = os.path.join(utils_root, 'template_parser.xml')
    if not os.path.isfile(template_path):
        subprocess.run(
            ['python3', os.path.join(utils_root, 'generate_template.py')],
            check=True,
        )
    _TEMPLATE_PREGENERATED = True


def gen_performance_trace(config_file, config_list, workload, outdir):
    # Run gem5 simulation and generate performance trace.
    # Any config_list entries prefixed with "__GEM5OPT__" are gem5.opt-level
    # flags (--param=... overrides) that must appear BEFORE the config script.
    gem5_root = os.environ['GEM5_ROOT']
    gem5_build = os.path.join(gem5_root, 'build')
    sim_exec = os.path.join(gem5_build, 'X86', 'gem5.opt')
    if type(config_list) is str:
        config_list = config_list.split()

    gem5_opts = []       # go between gem5.opt and config script
    se_args = []         # go after config script
    for arg in config_list:
        if arg.startswith("__GEM5OPT__"):
            gem5_opts.append(arg[len("__GEM5OPT__"):])
        else:
            se_args.append(arg)

    cmd = ([sim_exec, "--outdir", outdir] + gem5_opts +
           [config_file, "--cmd", workload] + se_args)
    env = os.environ.copy()
    subprocess.run(cmd, env=env, check=True)
    print("[COOL-3D] Performance trace generated at", outdir)


def gen_core_power_trace(gem5_outdir, outdir):
    # Run McPAT and generate core power trace
    mcpat_root = os.environ['MCPAT_ROOT']
    utils_root = os.path.join(os.environ['COOL3D_ROOT'], 'utils')
    os.makedirs(outdir, exist_ok=True)

    # 1. Ensure template_parser.xml exists (one-time, process-global)
    _ensure_template_parser_xml()
    template = os.path.join(utils_root, 'template_parser.xml')

    # 2. Build mcpat_in.xml directly inside outdir (no mv race)
    stats = os.path.join(gem5_outdir, 'stats.txt')
    config = os.path.join(gem5_outdir, 'config.json')
    mcpat_in_xml = os.path.join(outdir, 'mcpat_in.xml')
    subprocess.run(
        ['python3', os.path.join(utils_root, 'gem52mcpat_parser.py'),
         '-c', config, '-s', stats, '-t', template,
         '--output', mcpat_in_xml],
        check=True,
    )
    print("[COOL-3D] McPAT input prepared at", outdir)

    # 3. Run McPAT with cwd=outdir → out.ptrace / out.area / out.area_hierarchy
    #    land inside outdir automatically
    mcpat_exec = os.path.join(mcpat_root, 'mcpat')
    subprocess.run(
        [mcpat_exec, '-infile', 'mcpat_in.xml',
         '-print_level', '5', '-opt_for_clk', '1'],
        cwd=outdir, check=True,
    )
    # Rename in place (same dir, atomic)
    # CLIP-3D: also pull out.leakage.json → mcpat_leakage.json
    # so closed-form f_sus has access to per-config γ.
    for src, dst in [('out.ptrace', 'mcpat_out.ptrace'),
                     ('out.area', 'mcpat_out.area'),
                     ('out.area_hierarchy', 'mcpat_out.area_hierarchy'),
                     ('out.area_hierachy', 'mcpat_out.area_hierarchy'),  # legacy McPAT typo
                     ('out.leakage.json', 'mcpat_leakage.json')]:
        s, d = os.path.join(outdir, src), os.path.join(outdir, dst)
        if os.path.exists(s):
            os.replace(s, d)
    print("[COOL-3D] Core power trace generated at", outdir)


def gen_mem_power_trace(cacti_in, gem5_output, cacti_outdir):
    # Run CACTI-3DD and generate memory power trace
    # Fix: copy cfg to per-config cacti_outdir first so .out is also written there,
    # avoiding race on shared cfg_dir across parallel workers.
    cacti_root = os.environ['CACTI_ROOT']
    utils_root = os.path.join(os.environ['COOL3D_ROOT'], 'utils')
    os.makedirs(cacti_outdir, exist_ok=True)

    # 1. Copy cfg into cacti_outdir (isolates .out destination per config)
    local_cfg = os.path.join(cacti_outdir, os.path.basename(cacti_in))
    shutil.copyfile(cacti_in, local_cfg)

    # 2. Run CACTI — it writes local_cfg + ".out" into cacti_outdir
    subprocess.run(['./cacti', '-infile', local_cfg], cwd=cacti_root, check=True)
    cacti_out = local_cfg + ".out"
    print("[COOL-3D] CACTI-3DD output generated at", cacti_outdir)

    # 3. Compute mem power trace
    stats = os.path.join(gem5_output, 'stats.txt')
    config = os.path.join(gem5_output, 'config.json')
    output = os.path.join(cacti_outdir, 'mem.ptrace')
    mem_power_calc = os.path.join(utils_root, 'mem_power.py')
    subprocess.run(
        ['python3', mem_power_calc,
         '--gem5-config', config, '--gem5-stats', stats,
         '--cacti-out', cacti_out, '--output-file', output],
        check=True,
    )
    print("[COOL-3D] Memory power trace generated at", cacti_outdir)


def gen_temperature_trace(mcpat_outdir, cacti_outdir, inputs_dir, is_core_list,
                          banks_per_layer, hotspot_outdir,
                          microfluidic_cooling=False):
    # Run HotSpot in a per-run directory.
    utils_root = os.path.join(os.environ['COOL3D_ROOT'], 'utils')
    os.makedirs(hotspot_outdir, exist_ok=True)

    # 1. Combine core + mem ptraces
    core_ptrace = os.path.join(mcpat_outdir, 'mcpat_out.ptrace')
    mem_ptrace = os.path.join(cacti_outdir, 'mem.ptrace')
    coremem_ptrace = os.path.join(mcpat_outdir, 'coremem.ptrace')
    subprocess.run(
        ['python3', os.path.join(utils_root, 'coremem_ptrace_combine.py'),
         '--core-ptrace', core_ptrace,
         '--mem-ptrace', mem_ptrace,
         '--coremem-ptrace', coremem_ptrace,
         '--is-core', is_core_list,
         '--banks-per-layer', banks_per_layer],
        check=True,
    )
    print("[COOL-3D] Core and memory ptraces combined at", mcpat_outdir)

    # 2. Per-config running dir (was $HOTSPOT_ROOT/cool_3d_thermal — shared!)
    hotspot_running_dir = os.path.join(hotspot_outdir, 'hotspot_running')
    if os.path.exists(hotspot_running_dir):
        shutil.rmtree(hotspot_running_dir)
    shutil.copytree(inputs_dir, hotspot_running_dir)

    config = glob.glob(os.path.join(hotspot_running_dir, '*.config'))[0]
    materials = glob.glob(os.path.join(hotspot_running_dir, '*.materials'))[0]
    stack = glob.glob(os.path.join(hotspot_running_dir, '*.lcf'))[0]
    shutil.copy(coremem_ptrace, hotspot_running_dir)

    # 3. Run HotSpot in per-config dir
    running_outputs = os.path.join(hotspot_running_dir, 'outputs')
    if os.path.exists(running_outputs):
        shutil.rmtree(running_outputs)
    os.makedirs(running_outputs)

    # HotSpot binary lives at $HOTSPOT_ROOT/hotspot — use absolute path now
    # (can't rely on '../hotspot' because cwd is per-config, not under HOTSPOT_ROOT)
    hotspot_bin = os.path.join(os.environ['HOTSPOT_ROOT'], 'hotspot')
    cmd = [hotspot_bin,
           '-p', 'coremem.ptrace',
           '-c', config,
           '-materials_file', materials,
           '-grid_layer_file', stack,
           '-model_type', 'grid',
           '-detailed_3D', 'on',
           '-steady_file', 'outputs/coremem.steady',
           '-grid_steady_file', 'outputs/coremem.grid.steady']
    if microfluidic_cooling:
        cmd += ['-use_microchannels', '1']
    subprocess.run(cmd, cwd=hotspot_running_dir, check=True)
    print("[COOL-3D] Hotspot simulation done at", hotspot_running_dir)

    # 4. Move outputs to final location, remove per-config running dir
    final_outputs_parent = os.path.dirname(hotspot_outdir) or '.'
    # hotspot_outdir may already contain hotspot_running/; move outputs out first
    for f in os.listdir(running_outputs):
        src = os.path.join(running_outputs, f)
        dst = os.path.join(hotspot_outdir, f)
        if os.path.exists(dst):
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            else:
                os.remove(dst)
        shutil.move(src, dst)
    # Clean up per-config running dir
    shutil.rmtree(hotspot_running_dir)
    print("[COOL-3D] Hotspot outputs copied to", hotspot_outdir)


def visualize(hotspot_outdir, hotspot_inputs_dir, num_layers, resolution):
    hotspot_root = os.environ['HOTSPOT_ROOT']
    hotspot_scripts_dir = os.path.join(hotspot_root, 'scripts')
    steady_trace = os.path.join(hotspot_outdir, 'coremem.grid.steady')

    split_helper = os.path.join(hotspot_scripts_dir, 'split_grid_steady.py')
    subprocess.run([split_helper, steady_trace,
                    str(num_layers), str(resolution[0]), str(resolution[1])],
                   cwd=hotspot_outdir, check=True)
    print("[COOL-3D] Steady temperature trace split for each layer in", hotspot_outdir)

    stack_file = os.path.join(hotspot_inputs_dir, 'stack.lcf')
    floorplan_list = match_layer(stack_file)

    for i, floorplan in enumerate(floorplan_list):
        layer_name = os.path.basename(floorplan).split('.')[0]
        subprocess.run(
            ['python3',
             os.path.join(hotspot_scripts_dir, 'grid_thermal_map.py'),
             os.path.join(hotspot_inputs_dir, floorplan),
             os.path.join(hotspot_outdir, 'coremem_layer' + str(i) + '.grid.steady'),
             str(resolution[0]), str(resolution[1]),
             os.path.join(hotspot_outdir, 'layer' + str(i) + '_' + layer_name + '.png')],
            check=True,
        )
        print("[COOL-3D] Generated thermal map for layer", i)


def match_layer(stack_file):
    floorplans = []
    with open(stack_file, 'r') as f:
        for line in f:
            if line.startswith('#') or line.startswith('\n'):
                continue
            else:
                layer_idx = line.strip()
                f.readline()
                f.readline()
                f.readline()
                f.readline()
                possible_floorplan = f.readline()
                floorplan = f.readline()

                if floorplan == '\n':
                    floorplan = possible_floorplan

                floorplans.append(floorplan.strip())
                print("[COOL-3D] Layer", layer_idx, "has floorplan file at", floorplan.strip())

    return floorplans
