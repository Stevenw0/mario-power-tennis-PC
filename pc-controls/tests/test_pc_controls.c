#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include "input.h"
#include "pad_map.h"
#include <stdlib.h>
#include "pc_icons.h"
static uint64_t ticks;
uint64_t time_base(void) { return ticks; }
static int checks, failures;
#define CHECK(x) do { checks++; if (!(x)) { failures++; printf("FAIL %d: %s\n", __LINE__, #x); } } while (0)
static PlayerState snapshot(int ms) { PlayerState p; ticks = (uint64_t)ms * 60750; input_snapshot(0, &p); return p; }
int main(void) {
  uint8_t pixels[4096] = {0};
  CHECK(pc_icon_id(pixels)==-1);
  for (int family=1; family<=2; family++) for (int id=0; id<7; id++) {
    pc_draw_icon(pixels,32,id,(PcFrame){.family=family,.icons=0x08040102});
    CHECK(!pixels[3] && pixels[(16*32+16)*4+3]==255);
  }
  input_connect(0, 1);
  input_gc_queue_shot(0, GC_LOB);
  CHECK(input_gc_take_shot(1) == GC_NO_SHOT);
  CHECK(input_gc_take_shot(0) == GC_LOB);
  CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
  input_gc_queue_shot(0, GC_DROP);
  ticks = 80 * 60750;
  CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
  input_gc_queue_shot(0, GC_FLAT);
  input_connect(0, 0);
  CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
  input_connect(0, 1);
  ticks = 0;
  GcCombo combo = {0};
  CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 0, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, 0, 0, 94, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_B, 0, 95, GC_COMBO_MIN_MS) == GC_LIFT);
  CHECK(pad_gc_shot(&combo, PAD_B, 0, 500, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 501, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, 0, 0, 596, GC_COMBO_MIN_MS) == GC_SLICE);
  CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 601, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 620, GC_COMBO_MIN_MS) == GC_LOB);
  CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 700, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 749, GC_COMBO_MIN_MS) == GC_DROP);
  CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 800, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_A | PAD_B, PAD_A, 825, GC_COMBO_MIN_MS) == GC_FLAT);
  CHECK(pad_gc_shot(&combo, PAD_A | PAD_B, PAD_A | PAD_B, 900, GC_COMBO_MIN_MS) == GC_FLAT);
  CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 1000, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 1080, GC_COMBO_MIN_MS) == GC_STRONG_LIFT);
  CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 1100, GC_COMBO_MIN_MS) == GC_NO_SHOT);
  CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 1180, GC_COMBO_MIN_MS) == GC_STRONG_SLICE);
  CHECK(pad_gc_shot(&combo, PAD_R | PAD_B, PAD_B, 1200, GC_COMBO_MIN_MS) == GC_POWER_ATTACK);
  CHECK(pad_gc_shot(&combo, PAD_R | PAD_A, PAD_A, 1300, GC_COMBO_MIN_MS) == GC_POWER_DEFENSE);
  const unsigned windows[] = {GC_COMBO_MIN_MS, GC_COMBO_DEFAULT_MS, GC_COMBO_MAX_MS};
  for (size_t i = 0; i < sizeof windows / sizeof windows[0]; i++) {
    unsigned window = windows[i];
    combo = (GcCombo){0};
    CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 0, window) == GC_NO_SHOT);
    CHECK(pad_gc_shot(&combo, 0, 0, window - 1, window) == GC_NO_SHOT);
    CHECK(pad_gc_shot(&combo, 0, 0, window, window) == GC_LIFT);
    CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 500, window) == GC_NO_SHOT);
    CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 500 + window, window) == GC_DROP);
    CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 1000, window) == GC_NO_SHOT);
    CHECK(pad_gc_shot(&combo, PAD_B, PAD_B, 1001 + window, window) == GC_SLICE);
    CHECK(pad_gc_shot(&combo, 0, 0, 1001 + 2 * window, window) == GC_LIFT);
  }
  combo = (GcCombo){0};
  CHECK(!pad_gc_shot(&combo, PAD_B, PAD_B, 0, 250));
  CHECK(pad_gc_shot(&combo, PAD_A|PAD_B, PAD_A, 70, 250) == GC_FLAT);
  CHECK(!pad_gc_shot(&combo, PAD_B, PAD_B, 100, 250));
  CHECK(pad_gc_shot(&combo, PAD_A|PAD_B, PAD_A, 171, 250) == GC_LOB);
  CHECK(!pad_gc_shot(&combo, PAD_A, PAD_A, 400, 250));
  CHECK(pad_gc_shot(&combo, PAD_A, PAD_A, 650, 250) == GC_STRONG_SLICE);
  input_pc_publish(0,(PcFrame){.family=2, .buttons=BUTTON_A});
  input_pc_publish(0,(PcFrame){.family=2});
  PcFrame frame = input_pc_read(0,1);
  CHECK(frame.family==2 && frame.down==BUTTON_A && frame.up==BUTTON_A);
  CHECK(!input_pc_read(0,1).down);
  input_gc_queue_shot(0,GC_LOB);
  ticks = 199 * 60750;
  CHECK(input_pc_request(0,PC_PLAY,0)==GC_NO_SHOT);
  CHECK(input_pc_request(0,PC_PLAY,1)==GC_LOB);
  CHECK(input_pc_mode(0)==PC_PLAY);
  input_gc_queue_shot(0,GC_DROP);
  ticks += 200 * 60750;
  CHECK(input_pc_mode(0)==PC_MENU);
  CHECK(input_pc_request(0,PC_PLAY,1)==GC_NO_SHOT);
  input_gc_queue_shot(0,GC_FLAT);
  CHECK(input_pc_request(0,PC_SERVE,1)==GC_NO_SHOT);
  CHECK(input_pc_request(0,PC_PLAY,1)==GC_NO_SHOT);
  input_pc_publish(0,(PcFrame){0});
  ticks = 0;
  PadInput pad = {0};
  // Positional Xbox/PS confirm and cancel; gesture buttons never hold Wii A/B.
  pad.buttons = PAD_B; CHECK(pad_wii_buttons(&pad, PAD_AS_PC_REMOTE) == BUTTON_A);
  pad.buttons = PAD_A; CHECK(pad_wii_buttons(&pad, PAD_AS_PC_REMOTE) == BUTTON_B);
  pad.buttons = PAD_ZR | PAD_ZL | PAD_R | PAD_L | PAD_Y | PAD_X;
  CHECK(pad_wii_buttons(&pad, PAD_AS_PC_REMOTE) == 0);
  pad.buttons = PAD_PLUS | PAD_LEFT_STICK | PAD_RIGHT_STICK;
  CHECK(pad_wii_buttons(&pad, PAD_AS_PC_REMOTE) == (BUTTON_PLUS | BUTTON_NUNCHUK_C | BUTTON_NUNCHUK_Z));
  // The legacy layout is unchanged.
  pad.buttons = PAD_A | PAD_ZR; CHECK(pad_wii_buttons(&pad, PAD_AS_REMOTE) == (BUTTON_A | BUTTON_B));
  const uint32_t buttons[] = {PAD_ZR, PAD_R, PAD_L, PAD_ZL, PAD_Y, PAD_X};
  const float directions[][3] = {{-1,0,1},{-1,0,1},{1,0,1},{0,0,1},{0,0,1},{0,0,-1}};
  for (int i=0;i<6;i++) {
    int held=0; float d[3]; pad=(PadInput){.buttons=buttons[i]};
    CHECK(pad_pc_swing(&pad,buttons[i],&held,d));
    for (int j=0;j<3;j++) CHECK(d[j]==directions[i][j]);
    CHECK(!pad_pc_swing(&pad,0,&held,d));
  }
  // Stick hysteresis: one gesture per flick, rearmed near centre, diagonals kept.
  int held=0; float d[3]; pad=(PadInput){.right={1,1}};
  CHECK(pad_pc_swing(&pad,0,&held,d) && held && d[0]==1 && d[2]==1);
  CHECK(!pad_pc_swing(&pad,0,&held,d));
  pad.right[0]=0.4f; pad.right[1]=0; CHECK(!pad_pc_swing(&pad,0,&held,d) && held);
  pad.right[0]=0.1f; CHECK(!pad_pc_swing(&pad,0,&held,d) && !held);
  pad.right[0]=-1; CHECK(pad_pc_swing(&pad,0,&held,d) && d[0]==-1);
  // Physical output: strong directed stroke, gentle braking, exact return to rest.
  ticks=0; CHECK(input_swing(0,-1,0,0));
  PlayerState p=snapshot(60); CHECK(p.accel[0]<-3.79f && p.accel[1]==0 && p.accel[2]==1);
  p=snapshot(270); CHECK(p.accel[0]>1.51f && p.accel[0]<1.53f);
  p=snapshot(420); CHECK(p.accel[0]==0 && p.accel[2]==1);
  // Equal and opposite impulse, independent of start time, all axes isolated.
  for(int axis=0;axis<3;axis++) {
    ticks=(uint64_t)1000*60750; float v[3]={0}; v[axis]=1;
    CHECK(input_swing(0,v[0],v[1],v[2]));
    double impulse=0;
    for(int ms=0;ms<=420;ms++) { p=snapshot(1000+ms); for(int j=0;j<3;j++) {
      float a=p.accel[j]-(j==2?1:0); CHECK(isfinite(a) && fabsf(a)<3.81f);
      if(j==axis) impulse+=a; else CHECK(fabsf(a)<0.00001f);
    }}
    // One-millisecond numerical integration, expressed in g seconds.
    CHECK(fabs(impulse * 0.001)<0.0001);
  }
  ticks=2000*60750; CHECK(input_run_command("swing -1 0 1\n"));
  p=snapshot(2060); CHECK(p.accel[0]<-2.68f && p.accel[2]>3.68f);
  // New presses replace pending strokes; no stale acceleration on another player.
  CHECK(input_swing(0,0,0,-1)); p=snapshot(2120); CHECK(p.accel[0]==0 && p.accel[2]<-2.79f);
  input_snapshot(1,&p); CHECK(p.accel[0]==0 && p.accel[2]==1);
  CHECK(!input_swing(-1,1,0,0)); CHECK(!input_swing(4,1,0,0));
  CHECK(!input_swing(0,0,0,0)); CHECK(!input_swing(0,NAN,0,0)); CHECK(!input_swing(0,INFINITY,0,0));
  printf("%d checks, %d failures\n",checks,failures); return failures!=0;
}
