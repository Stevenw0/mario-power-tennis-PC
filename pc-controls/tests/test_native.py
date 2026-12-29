"""Run the title-side input adapters on mock guest memory, without launching a game."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import Mock

base = Path(__file__).resolve().parents[1]
src = runpy.run_path(str(base / "build-shot-probe.py"))
harness = """
#include "input.h"
#include <assert.h>
static PcFrame source;
static uint8_t mem[512];
static PcFrame input_frame(int channel, int consume) {
  (void)channel; (void)consume; return source;
}
#define input_pc_read input_frame
#define input_pc_mode(c) PC_MENU
#define time_base() 0
static uint32_t double_to_single(double n) {union {float f; uint32_t u;} a={(float)n};return a.u;}
#define wr8(a,b) (mem[a]=(b))
#define rd8(a) mem[a]
#define wr16(a,b) do {mem[a]=(b)>>8; mem[(a)+1]=(b)&255;} while(0)
#define rd16(a) (mem[a]*256u+mem[(a)+1])
#define wr32(a,b) do {uint32_t val=(b); wr16(a,val>>16); wr16((a)+2,val);} while(0)
"""
harness += src["FRAME"].replace('#include "../../runtime/input.h"', '')
harness += src["CONTROLLER"].removeprefix(src["HOST"])
harness += """
int main(void) {
  assert(!pc_frame(0,0));
  source=(PcFrame){.buttons=BUTTON_RIGHT|BUTTON_A,.down=BUTTON_RIGHT|BUTTON_A,.family=1};
  assert(pc_frame(0,0));
  assert(mem[92]==1 && mem[94]==0 && rd16(6)==(BUTTON_A|BUTTON_RIGHT));
  pc_controller(0,160,256);
  assert(rd16(160)==0x100 && mem[162]==127);
  source=(PcFrame){.buttons=BUTTON_B|BUTTON_PLUS,.family=2,.x=-.5f,.y=.75f};
  assert(pc_frame(1,0));
  pc_controller(1,160,256);
  assert(rd16(160)==0x220 && mem[162]==206 && mem[163]==75 && mem[167]==255);
  // A brief Z click and a held trigger must reach the camera, without
  // leaking shots or shoulder buttons to menu controls.
  source=(PcFrame){.gc_down=0x311,.family=1};
  assert(pc_frame(0,0)); pc_controller(0,160,256);
  assert(rd16(160)==0x10 && !rd16(2));
  source=(PcFrame){.gc=0x4010,.family=1};
  assert(pc_frame(0,0)); pc_controller(0,160,256);
  assert(rd16(160)==0x10);
  source=(PcFrame){.gc=0x6100,.family=1};
  assert(pc_frame(0,0)); pc_controller(0,160,256);
  assert(!rd16(160));
  assert(mpt_frames[0].family==1 && mpt_frames[1].family==2);
  return 0;
}
"""
with tempfile.TemporaryDirectory(dir=base.parent / 'build') as root:
    c = Path(root) / 'test.c'
    exe = c.with_suffix('.exe')
    c.write_text(harness)
    subprocess.run([sys.argv[1], '-I', sys.argv[2], str(c), '-o', str(exe)],check=True)
    subprocess.run([str(exe)],check=True)

viewer = runpy.run_path(str(base / 'tester-xbox.pyw'))['Tester']
ui = Mock()
ui.player.get.return_value = '1'
ui.parse_tennis = lambda *args: viewer.parse_tennis(ui,*args)
for row in ('PADTRACE PC 1 2048 2048 0 0 0 1','PADTRACE GAME 1 256 256 0',
            'TENNIS TOSS pad=1','PADTRACE CHARGE 1 start','TENNIS TAUNT_BLOCKED ms=100 pad=1 trigger=0100 phase=3',
            'TENNIS TAUNT_REQUEST pad=1','TENNIS TAUNT_MANUAL ms=200 pad=1'):
    viewer.parse(ui, row)
assert [c.args[0] for c in ui.event.call_args_list] == ['Entrée PC','Contrôleur jeu','Service','Charge','Provocation','Provocation','Provocation']
assert ui.event.call_args.args[1] == 'Déclenchée par R3'
ui.last_gc = None
viewer.parse(ui, 'TENNIS GC ms=220 pad=1 phase=3 held=0200 down=0200 action=3 charge=2')
ui.shot.set.assert_called_with('B')
ui.tennis.set.assert_called_with('Lob · état 2 · code 3')
viewer.parse(ui, 'TENNIS CAMERA pad=1 view=2')
ui.event.assert_called_with('Caméra','Vue 2 sélectionnée')
print('Title frame, menu record, camera and tester parser passed')
