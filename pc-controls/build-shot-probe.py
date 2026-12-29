"""Build the RMAE01 rev0 title with input tracing and optional Xbox requests."""
import argparse
import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess

TENNIS_SHA256 = "a77bfc078a718ef4f59718ffd6165ac28145f2009f603e57a02c6eefc29f97e9"
INPUT_SOURCE = "m13_cold0007"
CONTACT_SOURCE = "m13_cold0003"

HOST = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../../runtime/input.h"
static int pc_enabled(void) {
  const char *flag = getenv("MPT_NATIVE_PAD");
  return flag && !strcmp(flag, "1");
}
'''

CONTROLLER = HOST + r'''
extern PcFrame mpt_frames[4];
// Feed the game's 12-byte controller records before its clamp, repeat and
// TContData bookkeeping. Directions are full deflections in menu mode.
static void pc_controller(unsigned index, uint32_t dst, uint32_t previous) {
  PcFrame f = mpt_frames[index];
  wr8(previous + 38, rd8(dst + 10));
  if (!f.family) return;
  unsigned b = f.buttons | f.down;
  uint16_t keys = 0;
  if (b & BUTTON_A) keys |= 0x100;
  if (b & BUTTON_B) keys |= 0x200;
  if (b & BUTTON_PLUS) keys |= 0x20;
  if (b & BUTTON_MINUS) keys |= 0x40;
  if (b & BUTTON_ONE) keys |= 0x1000;
  // ttUpdateCamera reads Z from stPadData, independently of PLAYER.
  // Forward just Z here. Keep the shot buttons private to the tennis engine.
  if ((b & BUTTON_TWO) || ((f.gc | f.gc_down) & 0x10)) keys |= 0x10;
  int x = (int)(f.x * 100), y = (int)(f.y * 100);
  if (b & (BUTTON_LEFT|BUTTON_RIGHT)) x = 127 * (!!(b & BUTTON_RIGHT) - !!(b & BUTTON_LEFT));
  if (b & (BUTTON_UP|BUTTON_DOWN)) y = 127 * (!!(b & BUTTON_UP) - !!(b & BUTTON_DOWN));
  wr16(dst, keys);
  wr8(dst + 2, (uint8_t)x);
  wr8(dst + 3, (uint8_t)y);
  wr8(dst + 6, b & BUTTON_MINUS ? 255 : 0);
  wr8(dst + 7, b & BUTTON_PLUS ? 255 : 0);
  wr8(dst + 10, 0);
}

static void pc_delivered(unsigned index, uint32_t dst) {
  if (!getenv("WII_RECOMP_PAD_TRACE") || !mpt_frames[index].family) return;
  uint16_t keys = rd16(dst), trigger = rd16(dst+4), repeat = rd16(dst+12);
  static uint16_t last[4];
  if (last[index] != keys || trigger || repeat) {
    fprintf(stderr, "PADTRACE GAME %u %u %u %u\n", index + 1, keys, trigger, repeat);
    last[index] = keys;
  }
}
'''

FRAME = HOST + r'''
PcFrame mpt_frames[4];
// RMAE01's per-channel buffer uses 132-byte records. Leave the game's
// own normal/repeat copies and the menu selection logic downstream intact.
static int pc_frame(unsigned channel, uint32_t dst) {
  static int prior[4], prior_x[4], prior_y[4];
  static uint64_t next[4];
  PcFrame f = input_pc_read(channel, 1);
  mpt_frames[channel] = f;
  if (!f.family) return 0;
  uint64_t ms = time_base() / 60750;
  uint32_t hold = f.buttons;
  if (!(hold & 15) || (f.down & 15)) next[channel] = ms + 350;
  else if (ms >= next[channel]) {
    f.down |= hold & 15;
    next[channel] = ms + 110;
  }
  for (int i = 0; i < 132; i += 4) wr32(dst + i, 0);
  wr32(dst, hold);
  wr32(dst + 4, f.down);
  wr32(dst + 8, f.up);
  wr32(dst + 16, double_to_single(-1.0));
  wr32(dst + 24, double_to_single(1.0));
  wr8(dst + 92, 1);
  wr8(dst + 95, 4);
  wr32(dst + 96, double_to_single(f.x));
  wr32(dst + 100, double_to_single(f.y));
  int x = (int)(f.x * 100), y = (int)(f.y * 100), mode = input_pc_mode(channel);
  if (f.down || f.up || prior[channel] != mode || x != prior_x[channel] || y != prior_y[channel]) {
    if (getenv("WII_RECOMP_PAD_TRACE") || f.down || f.up || prior[channel] != mode)
      fprintf(stderr, "PADTRACE PC %u %u %u %u %d %d %d\n",
          channel + 1, hold, f.down, f.up, x, y, mode);
    prior[channel] = mode;
    prior_x[channel] = x;
    prior_y[channel] = y;
  }
  return 1;
}
'''

INPUT_TRACE = HOST + r'''
extern PcFrame mpt_frames[4];
#include <stdio.h>
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>
#include "../../runtime/input.h"

struct shot_probe_state {
  uint32_t player;
  uint64_t shot_tick;
  unsigned type;
  unsigned motion;
  unsigned motion_power;
  unsigned previous_window;
};

static struct shot_probe_state shot_probe_players[4];

static struct shot_probe_state *shot_probe_player(uint32_t player) {
  if (rd8(player + 0x4477) != 0) return NULL;
  unsigned pad = rd8(player + 0x4478);
  if (pad >= 4) return NULL;
  struct shot_probe_state *state = &shot_probe_players[pad];
  if (state->player != player) {
    *state = (struct shot_probe_state){.player = player, .previous_window = 2};
  }
  return state;
}

static void shot_probe_motion(uint32_t player, uint32_t stack) {
  struct shot_probe_state *state = shot_probe_player(player);
  if (!state) return;
  state->motion = rd32(stack + 52);
  state->motion_power = rd32(stack + 32);
  fprintf(stderr,
      "TENNIS CLASSIFY ms=%" PRIu64 " pad=%u motion=%u power=%.3f x=%.3f y=%.3f z=%.3f\n",
      time_base() / 60750, rd8(player + 0x4478) + 1, state->motion,
      single_to_double(state->motion_power), single_to_double(rd32(stack + 36)),
      single_to_double(rd32(stack + 40)), single_to_double(rd32(stack + 44)));
}

// Original controller path: let GAMECONTROL::inputProcess derive the edges
// and PLAYER resolve the charge, changes of shot, timing and contact.
static int pc_classic(uint32_t player) {
  const char *opt = getenv("MPT_GC_ENGINE");
  return opt && !strcmp(opt,"1") && pc_enabled() && shot_probe_player(player);
}
static void pc_classic_mode(uint32_t player) {
  unsigned pad = rd8(player + 17528);
  unsigned phase = rd32(player + 160);
  int mode = phase == 1 ? PC_SERVE : (phase == 2 || phase == 3) ? PC_PLAY : PC_MENU;
  input_pc_request(pad, mode, 0);
  wr32(player + 884, 0);
}
static uint16_t pc_classic_buttons(uint32_t player, uint16_t directional) {
  PcFrame f = mpt_frames[rd8(player + 17528)];
  return (directional & 15u) | f.gc | f.gc_down;
}
static void pc_classic_trace(uint32_t player) {
  static uint32_t previous[4], previous_phase[4], previous_charge[4];
  static uint16_t previous_keys[4];
  unsigned pad = rd8(player + 17528);
  unsigned phase = rd32(player + 160), charge = rd32(player + 316);
  unsigned action = rd32(player + 164);
  uint16_t keys = rd16(player + 800) & 0x6f10, edge = rd16(player + 802) & 0x6f10;
  if (edge || previous_keys[pad]!=keys || previous[pad]!=action ||
      previous_charge[pad]!=charge || previous_phase[pad]!=phase) {
    fprintf(stderr,"TENNIS GC ms=%" PRIu64 " pad=%u phase=%u held=%04x down=%04x action=%u charge=%u\n",
        time_base()/60750, pad+1, phase, keys, edge, action, charge);
    previous[pad]=action;
    previous_keys[pad]=keys;
    previous_phase[pad]=phase;
    previous_charge[pad]=charge;
  }
}

static GcShot shot_probe_take(uint32_t player, unsigned allowed) {
  if (!shot_probe_player(player)) return GC_NO_SHOT;
  unsigned pad = rd8(player + 0x4478);
  unsigned phase = rd32(player + 160);
  int mode = phase == 1 ? PC_SERVE : (phase == 2 || phase == 3) ? PC_PLAY : PC_MENU;
  GcShot shot = pc_enabled() ? input_pc_request(pad, mode, allowed) : input_gc_take_shot((int)pad);
  if (shot) {
    fprintf(stderr, "TENNIS DIRECT ms=%" PRIu64 " pad=%u shot=%u accepted=%u\n",
        time_base() / 60750, pad + 1, (unsigned)shot, allowed != 0);
  }
  return allowed ? shot : GC_NO_SHOT;
}

static int shot_probe_uses_xbox_power(uint32_t player) {
  const char *enabled = getenv("WII_RECOMP_GC_DIRECT");
  return enabled && !strcmp(enabled, "1") && shot_probe_player(player);
}

static void shot_probe_direct_classify(GcShot shot, uint32_t stack) {
  // Supply the existing classifier's outputs. The original code still maps these
  // into player actions, including service, shot modifiers and power eligibility.
  static const struct { unsigned motion; float power, lateral, vertical, angle; } samples[] = {
    // The simple strokes use the power and direction observed in the motion traces.
    [GC_LIFT]          = {1, 0.40f, 11.0f,   9.0f,  0.22f},
    [GC_SLICE]         = {2, 0.14f,  9.0f, -12.0f, -0.29f},
    [GC_STRONG_LIFT]   = {1, 0.85f, 10.0f,   9.0f, 10.0f},
    [GC_STRONG_SLICE]  = {2, 0.85f,  9.0f, -12.0f,  9.0f},
    [GC_LOB]          = {4, 0.33f,  0.0f,  12.0f,  0.0f},
    [GC_DROP]         = {3, 0.28f,  0.0f, -12.0f,  0.0f},
    [GC_FLAT]         = {5, 0.42f, 10.0f,   0.0f, 10.0f},
    [GC_POWER_ATTACK]  = {1, 0.45f, 10.0f,   9.0f, 10.0f},
    [GC_POWER_DEFENSE] = {1, 0.45f, 10.0f,   9.0f, 10.0f},
  };
  wr32(stack + 24, 0);
  wr32(stack + 28, 0);
  wr32(stack + 32, double_to_single(samples[shot].power));
  wr32(stack + 36, double_to_single(samples[shot].lateral));
  wr32(stack + 40, double_to_single(samples[shot].vertical));
  wr32(stack + 44, 0);
  wr32(stack + 48, double_to_single(samples[shot].angle));
  wr32(stack + 52, samples[shot].motion);
}

static void shot_probe_pack(uint32_t player, unsigned slot) {
  struct shot_probe_state *state = shot_probe_player(player);
  if (!state) return;
  unsigned type = rd8(player + 0x457c);
  if (type != state->type && type) {
    state->shot_tick = time_base();
    state->previous_window = 2;
    fprintf(stderr,
        "TENNIS PACK ms=%" PRIu64 " pad=%u slot=%u type=%u next=%u motion=%u motion_power=%08x style=%u,%u direction=%u flags=%u\n",
        state->shot_tick / 60750, rd8(player + 0x4478) + 1, slot + 1, type,
        rd8(player + 0x457d), state->motion, state->motion_power,
        rd8(player + 0x4584), rd8(player + 0x4585),
        rd8(player + 0x458a), rd8(player + 0x458c));
  }
  state->type = type;
  state->motion = state->motion_power = 0;
}

static void shot_probe_window(uint32_t player, unsigned allowed) {
  struct shot_probe_state *state = shot_probe_player(player);
  if (!state || !state->shot_tick) return;
  uint64_t now = time_base();
  if (now - state->shot_tick > 500 * UINT64_C(60750)) return;
  unsigned open = allowed != 0;
  if (open == state->previous_window) return;
  state->previous_window = open;
  fprintf(stderr, "TENNIS WINDOW ms=%" PRIu64 " pad=%u open=%u after_ms=%" PRIu64 "\n",
      now / 60750, rd8(player + 0x4478) + 1, open, (now - state->shot_tick) / 60750);
}
'''

CONTACT_TRACE = r'''
#include <stdio.h>
#include <inttypes.h>

static void shot_probe_contact(uint32_t hitball) {
  uint32_t player = rd32(hitball + 100);
  if (!player || rd8(player + 0x4477) != 0 || rd8(player + 0x4478) >= 4) return;
  fprintf(stderr, "TENNIS CONTACT ms=%" PRIu64 " pad=%u type=%u\n",
      time_base() / 60750, rd8(player + 0x4478) + 1, rd8(player + 0x457c));
}
'''


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError(f"Expected one occurrence of {old!r}")
    return source.replace(old, new)


def compile_probe(build, ninja):
    module = build / "disc/files/rso/tennis.rso"
    if hashlib.sha256(module.read_bytes()).hexdigest() != TENNIS_SHA256:
        raise RuntimeError("The generated title must use tennis.rso from RMAE01 rev0")
    recipes = subprocess.check_output(
        [ninja, "-t", "commands", "title.dll"], cwd=build, text=True
    ).splitlines()
    link, = [recipe for recipe in recipes if " -o title.dll -shared " in recipe]

    for stem, header in [(INPUT_SOURCE, INPUT_TRACE), (CONTACT_SOURCE, CONTACT_TRACE), ("cold0007", FRAME), ("cold0001", CONTROLLER), ("m13_cold0004", HOST)]:
        source_name = f"generated/{stem}.c"
        object_name = f"obj/{stem}.o"
        probe_source = f"generated/{stem}_probe.c"
        probe_object = f"obj/{stem}_probe.o"
        source = (build / source_name).read_text(encoding="utf-8")
        include = '#include "m13_functions.h"\n'
        if stem in ("cold0007", "cold0001"):
            include = '#include "functions.h"\n'
        source = replace_once(source, include, include + header)
        if stem == "cold0001":
            read = " if (1) { cpu.lr = 0x8000de8cu; f_800361b0(); }"
            done = " if (1) { cpu.lr = 0x8000e2b4u; f_80013120(); }"
            if source.count(read) != 16 or source.count(done) != 16:
                raise RuntimeError("Unexpected controller loop layout")
            source = source.replace(read, """
 if (pc_enabled()) {
   pc_controller(cpu.r[24], cpu.r[29], cpu.r[28]);
   if (mpt_frames[cpu.r[24]].family) cpu.r[27] |= 0x80000000u >> cpu.r[24];
   goto L_8000e214;
 }
""" + read)
            source = source.replace(done, done + """
 if (pc_enabled()) pc_delivered(cpu.r[24], cpu.r[26]);
""")
        elif stem == "cold0007":
            probe = " if (1) { cpu.lr = 0x80035794u; f_800990b8(); }"
            read = " if (1) { cpu.lr = 0x800357e8u; f_800a5dac(); }"
            source = replace_once(source, probe, """
 if (pc_enabled()) {
   int connected = input_pc_read(cpu.r[23], 0).family != 0;
   wr32(cpu.r[28], connected ? 1u : 253u);
   cpu.r[3] = connected ? 0u : (uint32_t)-1;
 } else """ + probe)
            source = replace_once(source, read, """
 if (pc_enabled()) cpu.r[3] = pc_frame(cpu.r[23], cpu.r[25]);
 else """ + read)
        elif stem == "m13_cold0004":
            camera = "wr8((cpu.r[3] + 68), cpu.r[0]);\nL_c0427d58:;"
            source = replace_once(source, camera, r"""wr8((cpu.r[3] + 68), cpu.r[0]);
if (pc_enabled()) fprintf(stderr,"TENNIS CAMERA pad=%u view=%u\n",
    (unsigned)rd8(cpu.r[10]+17528)+1, (unsigned)rd8(cpu.r[11]+120));
L_c0427d58:;""")
        elif stem == INPUT_SOURCE:
            function = "void f_c044e6ec(void) { POLL_COUNTED(1135);"
            live_gate = "L_c044eb78:;"
            after_motion = " if (1) { cpu.lr = (m13_code + 0x5ebccu); f_c044e070(); }"
            # Offer R3 solely to the inlined provocation branch. Never set
            # a face-button bit in the player's actual shot or menu input.
            entry = "void f_c0447c60(void) { POLL_COUNTED(1097);"
            source = replace_once(source, entry, entry + """
int pc_appeal = 0;
if (pc_enabled() && shot_probe_player(cpu.r[3])) {
  unsigned pad = rd8(cpu.r[3] + 17528);
  pc_appeal = input_pc_take_appeal(pad);
  if (pc_appeal < 0 && rd32(cpu.r[3] + 308) > 0) wr32(cpu.r[3] + 308, 0);
  if (pc_appeal > 0) fprintf(stderr, "TENNIS TAUNT_REQUEST pad=%u\\n", pad + 1);
}
""")
            trigger = """cpu.r[0] = rotl(cpu.r[29], 0) & 0xf00u;cpu.cr[0] = cr_compare((int32_t)cpu.r[0], 0);
 if (cr_bit(2)) { goto L_c0447ed4; }"""
            source = replace_once(source, trigger, trigger.replace("if (cr_bit(2))", "if (cr_bit(2) && pc_appeal <= 0)"))
            taunt = """cpu.r[3] = rd32((cpu.r[31] + 17476));
cpu.r[4] = (uint32_t)(160);
 if (1) { cpu.lr = (m13_code + 0x57e74u); dispatch(m13_import[332]); }"""
            source = replace_once(source, taunt, r"""
if (pc_appeal > 0 && !(cpu.r[29] & 0xf00u) && !rd8(cpu.r[31] + 17788)) {
  fprintf(stderr, "TENNIS TAUNT_MANUAL ms=%" PRIu64 " pad=%u\n", time_base()/60750, rd8(cpu.r[31]+17528)+1);
} else if (pc_enabled() && shot_probe_player(cpu.r[31])) {
  fprintf(stderr, "TENNIS TAUNT_BLOCKED ms=%" PRIu64 " pad=%u trigger=%04x phase=%u\n",
      time_base() / 60750, rd8(cpu.r[31] + 17528) + 1, (unsigned)cpu.r[29],
      rd32(cpu.r[31] + 160));
  goto L_c0447ed4;
}
""" + taunt)
            before_pack = " if (1) { cpu.lr = (m13_code + 0x5f2a4u); f_c044f9e8(); }"
            after_window = " if (1) { cpu.lr = (m13_code + 0x580f4u); f_c03f4d94(); }"
            special_buttons = "L_c044ef88:;\ncpu.r[3] = rd32((cpu.r[17] + 0));"
            power_eligible = """cpu.f[0] = cpu.p[0] = single_to_double(rd32((cpu.r[21] + 812)));
cpu.cr[0] = cr_float(cpu.f[20], cpu.f[0]);
 if (!cr_bit(2)) { goto L_c044efb8; }
"""
            source = replace_once(source, function, function + "\nGcShot pc_shot = GC_NO_SHOT;")
            # Switch only live local human slots. Leave CPU/replay logic intact.
            frame = "L_c044e98c:;"
            source = replace_once(source, frame, frame + """
if (pc_classic(cpu.r[21])) pc_classic_mode(cpu.r[21]);
""")
            keys = """cpu.r[0] = rd16((cpu.r[30] + cpu.r[0]));
wr16((cpu.r[21] + 800), cpu.r[0]);
 if (1) { cpu.lr = (m13_code + 0x5f220u); f_c044f998(); }"""
            source = replace_once(source, keys, keys.replace("wr16(", """
if (pc_classic(cpu.r[21])) cpu.r[0] = pc_classic_buttons(cpu.r[21],cpu.r[0]);
wr16(""") + """
if (pc_classic(cpu.r[21])) goto L_c044f238;
""")
            edge = "wr16((cpu.r[5] + 802), cpu.r[7]);"
            source = replace_once(source, edge, edge + """
if (pc_classic(cpu.r[5])) pc_classic_trace(cpu.r[5]);
""")
            source = replace_once(source, live_gate, live_gate + """
pc_shot = shot_probe_take(cpu.r[21], cpu.r[16]);
if (pc_shot) goto L_c044eba8;
if (pc_enabled() && shot_probe_player(cpu.r[21])) goto L_c044ef28;
""")
            toss_edge = "cpu.r[0] = rd32((cpu.r[17] + 4));\ncpu.r[0] = rotl(cpu.r[0], 0) & 0xc00u;"
            source = replace_once(source, toss_edge, """
if (pc_enabled() && shot_probe_player(cpu.r[21]))
  cpu.r[0] = mpt_frames[rd8(cpu.r[21] + 17528)].down;
else cpu.r[0] = rd32((cpu.r[17] + 4));
cpu.r[0] = rotl(cpu.r[0], 0) & 0xc00u;""")
            toss = "wr8((cpu.r[21] + 17788), cpu.r[24]);\nwr8((cpu.r[21] + 17801), cpu.r[26]);\nL_c044ef48:;"
            source = replace_once(source, toss, """
if (pc_enabled()) fprintf(stderr, "TENNIS TOSS pad=%u\\n", rd8(cpu.r[21] + 17528) + 1);
""" + toss)
            source = replace_once(source, after_motion, """
if (pc_shot) shot_probe_direct_classify(pc_shot, cpu.r[1]);
else { cpu.lr = (m13_code + 0x5ebccu); f_c044e070(); }
shot_probe_motion(cpu.r[21], cpu.r[1]);
""")
            source = replace_once(source, special_buttons, special_buttons + """
if (pc_shot == GC_POWER_ATTACK) cpu.r[3] = BUTTON_A;
if (pc_shot == GC_POWER_DEFENSE) cpu.r[3] = BUTTON_B;
""")
            source = replace_once(source, power_eligible, power_eligible + """
if (shot_probe_uses_xbox_power(cpu.r[21])) {
  if (pc_shot == GC_POWER_ATTACK || pc_shot == GC_POWER_DEFENSE) goto L_c044ef88;
  fprintf(stderr, "TENNIS POWER ms=%" PRIu64 " pad=%u ordinary_type=%u\\n",
      time_base() / 60750, rd8(cpu.r[21] + 0x4478) + 1, rd8(cpu.r[21] + 0x457c));
  goto L_c044efb8;
}
""")
            source = replace_once(source, before_pack, "shot_probe_pack(cpu.r[21], cpu.r[18]);\n" + before_pack)
            source = replace_once(source, after_window, after_window + "\nshot_probe_window(cpu.r[24], cpu.r[3]);")
        else:
            before_contact = " if (1) { cpu.lr = (m13_code + 0x292acu); f_c03f2b14(); }"
            if source.count(before_contact) != 11:
                raise RuntimeError("Unexpected number of translated BALL::shot call sites")
            source = source.replace(before_contact, "shot_probe_contact(cpu.r[25]);\n" + before_contact)

        (build / probe_source).write_text(source, encoding="utf-8")
        compile_recipe, = [recipe for recipe in recipes if f" -c {source_name} " in recipe]
        compile_recipe = replace_once(compile_recipe, source_name, probe_source)
        compile_recipe = replace_once(compile_recipe, object_name, probe_object)
        subprocess.run(compile_recipe, cwd=build, check=True)
        link = replace_once(link, object_name, probe_object)

    title = build / "title-shot-probe.dll"
    subprocess.run(replace_once(link, " -o title.dll ", f" -o {title.name} "), cwd=build, check=True)
    return title


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("ninja", type=Path)
    parser.add_argument("original_image", type=Path)
    parser.add_argument("probe_image", type=Path)
    args = parser.parse_args()
    if args.original_image.resolve() == args.probe_image.resolve():
        parser.error("Use a separate output image for the probe")
    title = compile_probe(args.build, args.ninja)
    packer = runpy.run_path(str(args.build.parent / "tools/make_disc.py"))
    temporary = args.probe_image.with_suffix(".wrd.partial")
    try:
        shutil.copyfile(args.original_image, temporary)
        if not packer["replace_native"](temporary, [("windows-x86_64", title)]):
            raise RuntimeError("The disc image does not have a replaceable native section")
        temporary.replace(args.probe_image)
    finally:
        temporary.unlink(missing_ok=True)
    print(args.probe_image)


if __name__ == "__main__":
    main()
