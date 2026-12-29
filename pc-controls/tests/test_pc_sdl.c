#include <SDL3/SDL.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include "input.h"
#include "controllers.h"
#include "pads.h"
#include "gc_bindings.h"
#include "pad_map.h"
static uint64_t ticks;
static int gamecube;
static int panel_open;
int gc_menu_open(void) { return panel_open; }
void gc_menu_capture(uint32_t pressed) {
  if (pressed == PAD_Y) gc_bindings_change(GC_BIND_LIFT, pressed);
}
uint64_t time_base(void) { return ticks; }
static int checks,failures;
#define CHECK(x) do { checks++; if (!(x)) { failures++; printf("FAIL %d: %s\n",__LINE__,#x); } } while(0)
static void run(int ms) { for(int i=0;i<ms;i+=4) { pads_poll(); ticks+=4*60750; SDL_Delay(gamecube?4:1); } }
static PlayerState snap(void) { PlayerState p; input_snapshot(0,&p); return p; }
static void direct_pair(SDL_Joystick *joy, SDL_GamepadButton first, SDL_GamepadButton second, GcShot shot) {
  SDL_SetJoystickVirtualButton(joy, first, true); run(24);
  SDL_SetJoystickVirtualButton(joy, first, false); run(48);
  SDL_SetJoystickVirtualButton(joy, second, true); run(24);
  CHECK(input_gc_take_shot(0) == shot);
  CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
  SDL_SetJoystickVirtualButton(joy, second, false); run(24);
}
int main(int argc,char **argv) {
  int enabled=argc>1;
  gamecube=enabled && argv[1][0]=='g';
  if (argc > 2 && argv[2][0] == 'r') {
    CHECK(gc_binding(GC_BIND_LIFT) == PAD_Y);
    CHECK(gc_binding(GC_BIND_QUICK) == PAD_B);
    CHECK(gc_bindings_reset());
    CHECK(gc_binding(GC_BIND_LIFT) == PAD_B);
    printf("Reload and reset: %d checks, %d failures\n", checks, failures);
    return failures != 0;
  }
  _putenv_s("WII_RECOMP_PC_CONTROLS",gamecube?"gamecube":enabled?"1":"0");
  char error[256];
  // Open existing physical controllers without assigning them to any player.
  CHECK(!controllers_load_text("[player1]\nsource=none\n[player2]\nsource=none\n[player3]\nsource=none\n[player4]\nsource=none\n",error,sizeof error));
  pads_start(); run(40);
  CHECK(!controllers_load_text("[player1]\nsource=pad\n[player2]\nsource=none\n[player3]\nsource=none\n[player4]\nsource=none\n",error,sizeof error));
  input_attach(0,ATTACHMENT_NUNCHUK);
  SDL_VirtualJoystickDesc desc; SDL_INIT_INTERFACE(&desc);
  desc.type=SDL_JOYSTICK_TYPE_GAMEPAD; desc.naxes=SDL_GAMEPAD_AXIS_COUNT; desc.nbuttons=SDL_GAMEPAD_BUTTON_COUNT;
  desc.axis_mask=(1u<<SDL_GAMEPAD_AXIS_COUNT)-1; desc.button_mask=(1u<<SDL_GAMEPAD_BUTTON_COUNT)-1;
  desc.name="PC controls sensorless integration test";
  SDL_JoystickID id=SDL_AttachVirtualJoystick(&desc); CHECK(id!=0);
  SDL_Joystick *joy=SDL_OpenJoystick(id); CHECK(joy!=NULL); run(40); CHECK(input_connected(0));
  if (argc > 2 && argv[2][0] == 'e') {
    input_pc_request(0,PC_SERVE,1);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true); run(16);
    CHECK(input_pc_read(0,1).gc_down==0x100);
    input_pc_request(0,PC_PLAY,1);
    for(int i=0;i<9;i++){
      run(40);
      PcFrame f=input_pc_read(0,1);
      CHECK(f.gc==0x100 && !f.gc_down && !f.buttons);
      CHECK(input_pc_request(0,PC_PLAY,1)==GC_NO_SHOT);
    }
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,true); run(16);
    PcFrame chord=input_pc_read(0,1);
    CHECK(chord.gc==0x300 && chord.gc_down==0x200);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,false);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,false); run(16);
    CHECK(!input_pc_read(0,1).gc);
    int keys[]={SDL_GAMEPAD_BUTTON_LEFT_SHOULDER,SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER,
      SDL_GAMEPAD_BUTTON_WEST,SDL_GAMEPAD_BUTTON_NORTH,SDL_GAMEPAD_BUTTON_EAST};
    int masks[]={0x2040,0x4020,0x400,0x800,0x200};
    for(int i=0;i<5;i++){
      input_pc_request(0,PC_PLAY,1);
      SDL_SetJoystickVirtualButton(joy,keys[i],true); run(12);
      SDL_SetJoystickVirtualButton(joy,keys[i],false); run(12);
      PcFrame tap=input_pc_read(0,1);
      CHECK(tap.gc_down==masks[i] && !tap.gc && !tap.buttons);
      CHECK(!input_pc_read(0,1).gc_down);
    }
    input_pc_request(0,PC_MENU,0);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true); run(16);
    PcFrame menu=input_pc_read(0,1);
    CHECK(menu.buttons==BUTTON_A && !menu.gc);
    SDL_CloseJoystick(joy); SDL_DetachVirtualJoystick(id); run(24);
    printf("Tennis gamepad: %d checks, %d failures\n",checks,failures);
    return failures!=0;
  }
  if (argc > 2 && argv[2][0] == 'n') {
    CHECK(input_pc_read(0,1).family == 1);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, true); run(24);
    PcFrame a = input_pc_read(0,1);
    CHECK(a.down == BUTTON_A && a.buttons == BUTTON_A);
    CHECK(!input_pc_read(0,1).down && input_buttons(0) == 0);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, false); run(24);
    CHECK(input_pc_read(0,1).up == BUTTON_A);
    SDL_SetJoystickVirtualAxis(joy, SDL_GAMEPAD_AXIS_LEFTX, 30000); run(24);
    CHECK(input_pc_read(0,1).down == BUTTON_RIGHT);
    CHECK(input_pc_request(0,PC_SERVE,1) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, true); run(24);
    CHECK(input_pc_read(0,1).down == BUTTON_B);
    CHECK(input_pc_read(0,1).x > .7f);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, false); run(24);
    CHECK(input_pc_request(0,PC_PLAY,1) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, true); run(20);
    CHECK(input_pc_read(0,1).buttons == 0);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, false); run(20);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, true); run(20);
    CHECK(input_pc_request(0,PC_PLAY,0) == GC_NO_SHOT);
    CHECK(input_pc_request(0,PC_PLAY,1) == GC_STRONG_SLICE);
    CHECK(input_pc_request(0,PC_PLAY,1) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, false); run(8);
    SDL_SetJoystickVirtualAxis(joy, SDL_GAMEPAD_AXIS_LEFTX, 0); run(240);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_STICK,true); run(16);
    CHECK(input_pc_take_appeal(0)==1);
    run(16); CHECK(input_pc_take_appeal(0)==0);
    CHECK(!input_pc_read(0,1).buttons);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_STICK,false); run(12);
    for (int cancel=0; cancel<2; ++cancel) {
      input_pc_request(0,PC_PLAY,1);
      SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, true);
      for (int t=0;t<8;t++) {
        CHECK(input_pc_request(0,PC_PLAY,1) == GC_NO_SHOT);
        run(40);
      }
      SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_STICK,true); run(12);
      CHECK(input_pc_take_appeal(0)==-1);
      SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_STICK,false); run(8);
      if (cancel) {
        SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_NORTH, true);
        run(12);
      }
      SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, false);
      SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_NORTH, false);
      run(12);
      CHECK(input_pc_request(0,PC_PLAY,1) == (cancel ? GC_NO_SHOT : GC_STRONG_LIFT));
    }
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_START, true); run(24);
    CHECK(input_pc_read(0,1).down & BUTTON_PLUS);
    SDL_CloseJoystick(joy); SDL_DetachVirtualJoystick(id); run(30);
    CHECK(!input_pc_read(0,1).family);
    printf("Native pad: %d checks, %d failures\n", checks, failures);
    return failures != 0;
  }
  if (argc > 2 && argv[2][0] == 'd') {
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, true); run(24);
    CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, false); run(152);
    CHECK(input_gc_take_shot(0) == GC_LIFT);
    CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, true); run(24);
    CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, false); run(152);
    CHECK(input_gc_take_shot(0) == GC_SLICE);
    CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_WEST, true); run(24);
    CHECK(input_gc_take_shot(0) == GC_LIFT);
    CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
    PlayerState simple = snap();
    CHECK(simple.accel[0] == 0 && simple.accel[2] == 1);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_WEST, false); run(24);
    direct_pair(joy, SDL_GAMEPAD_BUTTON_SOUTH, SDL_GAMEPAD_BUTTON_EAST, GC_LOB);
    direct_pair(joy, SDL_GAMEPAD_BUTTON_EAST, SDL_GAMEPAD_BUTTON_SOUTH, GC_DROP);
    direct_pair(joy, SDL_GAMEPAD_BUTTON_SOUTH, SDL_GAMEPAD_BUTTON_SOUTH, GC_STRONG_LIFT);
    direct_pair(joy, SDL_GAMEPAD_BUTTON_EAST, SDL_GAMEPAD_BUTTON_EAST, GC_STRONG_SLICE);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, true);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, true); run(24);
    CHECK(input_gc_take_shot(0) == GC_FLAT);
    CHECK(input_gc_take_shot(0) == GC_NO_SHOT);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, false);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, false); run(24);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER, true); run(24);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, true); run(24);
    CHECK(input_gc_take_shot(0) == GC_POWER_ATTACK);
    CHECK(input_buttons(0) == 0);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_SOUTH, false); run(24);
    SDL_SetJoystickVirtualButton(joy, SDL_GAMEPAD_BUTTON_EAST, true); run(24);
    CHECK(input_gc_take_shot(0) == GC_POWER_DEFENSE);
    CHECK(input_buttons(0) == 0);
    PlayerState direct = snap();
    CHECK(direct.accel[0] == 0 && direct.accel[2] == 1);
    SDL_CloseJoystick(joy); SDL_DetachVirtualJoystick(id); run(12);
    printf("SDL direct requests: %d checks, %d failures\n", checks, failures);
    SDL_Quit(); return failures != 0;
  }
  PlayerState p;
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true); run(12);
  CHECK(input_buttons(0)==(enabled?BUTTON_A:BUTTON_B));
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,false); run(12);
  if (gamecube) run(160); // Independent menu actions, outside the shot combo window.
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,true); run(12);
  CHECK(input_buttons(0)==(enabled?BUTTON_B:BUTTON_A));
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,false); run(12);
  if (gamecube) {
    run(172); p=snap();
    CHECK(p.buttons==0 && p.accel[0]<-2.0f && p.accel[2]<-2.3f);
    run(400);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_BACK,true); run(12);
    CHECK(input_buttons(0)==0);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true); run(150); p=snap();
    CHECK(p.buttons==BUTTON_A && p.accel[0]==0 && p.accel[2]==1);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_BACK,false); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,false); run(12);
    SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTX,2000); run(20); p=snap();
    CHECK(p.pointer_x==0);
    SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTX,32767); run(100); p=snap();
    CHECK(p.pointer_x>0.08f && p.pointer_y==0);
    SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTX,0); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_STICK,true); run(12); p=snap();
    CHECK(p.pointer_x==0 && p.buttons==0);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_STICK,false); run(12);
    SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER,32767); run(12);
    CHECK(input_buttons(0)==BUTTON_A);
    SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER,0); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,true);
    run(60); p=snap();
    CHECK(p.buttons==0 && p.accel[0]<-3.5f && p.accel[2]==1);
    run(500); p=snap();
    CHECK(p.buttons==0 && p.accel[0]==0);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_START,true); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,false);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,false); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_START,false);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true); run(12);
    CHECK(input_buttons(0)==BUTTON_A);
    // A on its own produces motion without ever pressing View.
    run(172); p=snap();
    CHECK(p.buttons==0 && p.accel[0]<-1.0f && p.accel[2]>2.0f);
    run(500);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,false); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_WEST,true); run(60); p=snap();
    CHECK(p.buttons==0 && p.accel[0]<-2.4f && p.accel[2]>3.4f);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_WEST,false); run(420);
    // At 112 ms the old profile sent two singles. The new one sends a single lob.
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,true); run(16);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_SOUTH,false); run(96);
    p=snap(); CHECK(p.accel[0]==0 && p.accel[2]==1);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,true); run(60);
    p=snap(); CHECK(p.buttons==0 && p.accel[0]==0 && p.accel[2]>4.5f);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_EAST,false); run(420);
    panel_open=1; run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_WEST,true); run(12); p=snap();
    CHECK(p.buttons==0 && p.accel[0]==0);
    CHECK(gc_binding(GC_BIND_LIFT)==PAD_Y && gc_binding(GC_BIND_QUICK)==PAD_B);
    panel_open=0; run(100); p=snap();
    CHECK(p.buttons==0 && p.accel[0]==0); // Captured press stays blocked until release.
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_WEST,false); run(12);
    SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_WEST,true); run(172); p=snap();
    CHECK(p.buttons==0 && p.accel[0]<-1.0f && p.accel[2]>2.0f);
    SDL_CloseJoystick(joy); SDL_DetachVirtualJoystick(id); run(12);
    printf("SDL GameCube profile: %d checks, %d failures\n", checks, failures);
    SDL_Quit(); return failures!=0;
  }
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_LEFTX,20000); run(12); p=snap();
  CHECK(p.nunchuk_stick[0]>0.60f); SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_LEFTX,0);
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER,32767); run(60); p=snap();
  if(enabled) { CHECK(p.buttons==0); CHECK(p.accel[0]<-2.4f && p.accel[2]>3.4f); }
  else { CHECK(p.buttons==BUTTON_B); CHECK(p.accel[0]==0); }
  run(600); p=snap(); CHECK(p.accel[0]==0); // Holding never repeats.
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHT_TRIGGER,0); run(12);
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER,true); run(60); p=snap();
  if(enabled) CHECK(p.accel[0]<-2.4f && p.accel[2]>3.4f);
  else CHECK(p.accel[0]==0 && fabsf(p.accel[1])>2.4f);
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER,false); run(500);
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_LEFT_SHOULDER,true); run(60); p=snap();
  if(enabled) CHECK(p.buttons==0 && p.accel[0]>2.4f && p.accel[2]>3.4f);
  else CHECK(p.buttons==BUTTON_NUNCHUK_C);
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_LEFT_SHOULDER,false); run(500);
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_LEFT_TRIGGER,32767); run(60); p=snap();
  if(enabled) CHECK(p.buttons==0 && p.accel[0]==0 && p.accel[2]>4.5f);
  else CHECK(p.buttons==BUTTON_NUNCHUK_Z);
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_LEFT_TRIGGER,0); run(500);
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTY,32767); run(60); p=snap();
  if(enabled) CHECK(p.accel[2]<-2.5f);
  else CHECK(p.accel[2]==1);
  run(600); p=snap(); CHECK(p.accel[2]==1);
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTY,0); run(20);
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTY,-32767); run(60); p=snap();
  if(enabled) CHECK(p.accel[2]>4.5f); else CHECK(p.accel[2]==1);
  // Pause is still the Wii + button; no motion on confirm/cancel.
  SDL_SetJoystickVirtualAxis(joy,SDL_GAMEPAD_AXIS_RIGHTY,0); run(500);
  SDL_SetJoystickVirtualButton(joy,SDL_GAMEPAD_BUTTON_START,true); run(12);
  CHECK(input_buttons(0)==BUTTON_PLUS);
  SDL_CloseJoystick(joy); SDL_DetachVirtualJoystick(id); run(12);
  printf("SDL %s profile: %d checks, %d failures\n",enabled?"PC":"legacy",checks,failures);
  SDL_Quit(); return failures!=0;
}
