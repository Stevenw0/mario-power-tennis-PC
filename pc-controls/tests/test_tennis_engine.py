"""Exercise translated input edges and player shot selection with a mock player."""
import sys, tempfile, subprocess
from pathlib import Path
src=Path(sys.argv[2]).read_text()
def block(first,last):
    start=src.index(first)
    return src[start:src.index(last,start)]
code=r"""
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
static struct {uint32_t r[32],lr; int cr[8]; double f[32],p[32];} cpu;
static uint32_t mem[2048],m13_code;
#define rd32(a) mem[a]
#define rd16 rd32
#define rd8 rd32
#define wr32(a,b) (mem[a]=(b))
#define wr16 wr32
#define wr8 wr32
#define rotl(v,n) (v)
#define cr_compare(a,b) (((a)<(b))?1:((a)>(b))?2:4)
#define cr_float cr_compare
#define cr_bit(i) (cpu.cr[(i)/4]&(1<<((i)%4)))
#define single_to_double(n) ((double)(n))
#define f_c040bc3c() ((void)0)
static void tick(unsigned key) {
  mem[800]=key;
  cpu.r[0]=4; cpu.r[3]=0; cpu.r[5]=0; cpu.r[8]=3; cpu.r[10]=26;
""" + block('L_c044f3a8:;', 'cpu.r[5] = cpu.r[5] + (uint32_t)(17856);') + """
  cpu.r[28]=key;
  cpu.r[30]=1;
  cpu.r[31]=0;
  cpu.r[0]=mem[802]&0xf00;
""" + block('L_c0448780:;', 'L_c0448ae0:;') + """
L_c0448ae0:;
}
static void pair(int first,int second,int result){
  memset(mem,0,sizeof mem);
  tick(first);
  assert(mem[316]==1);
  mem[316]=2; // The surrounding player logic starts charging.
  for(int i=0;i<30;i++) tick(0);
  tick(second);
  printf("%x -> %x = %u\\n",first,second,mem[164]);
  assert(mem[164]==result);
}
int main(void){
  pair(256,0,1); pair(512,0,5);
  pair(256,256,2); pair(512,512,6);
  pair(256,512,3); pair(512,256,26);
  memset(mem,0,sizeof mem); tick(768); assert(mem[164]==14);
  memset(mem,0,sizeof mem); tick(256);
  for(int i=0;i<40;i++) tick(256);
  assert(mem[164]==1 && !mem[802]);
  puts("Gamepad selection tests passed");
}
"""
with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]/'build') as root:
    source=Path(root)/'gamepad.c'
    exe=source.with_suffix('.exe')
    source.write_text(code)
    subprocess.run([sys.argv[1],str(source),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
