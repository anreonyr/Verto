using System;
using System.Text;
using System.IO;
using System.Collections.Generic;
public static class Probe {
  public static byte[] E(string s){return Encoding.UTF8.GetBytes(s);}
  public static string D(byte[] s){return Encoding.UTF8.GetString(s);}
  [ThreadStatic] public static long steps,heap,stack,total; [ThreadStatic] public static byte[] packet;
  [ThreadStatic] public static int status;
  public static byte[] Run(byte[] elf,byte[] input) {
    long peak=0; int pc=65536+416, end=65536+elf.Length, ri=0;
    var output=new MemoryStream();
    var ins=new int[(elf.Length+3)/4];Buffer.BlockCopy(elf,0,ins,0,elf.Length);
    if(ins[0]!=0x464c457f||ins[6]!=pc||elf.Length>0x1ff0000)throw new Exception("elf");
    long[] x=new long[32]; x[2]=0x200000000L-4096;
    const int sh=20,mask=(1<<(sh-3))-1; var mem=new long[8192][];
    for(int m=0;m<((end+1048575)>>20);m++)mem[m]=new long[mask+1];
    for(int j=0;j<elf.Length;j+=8)Buffer.BlockCopy(elf,j,mem[(65536+j)>>sh],(65536+j)&1048575,Math.Min(8,elf.Length-j));
    mem[8191]=new long[mask+1]; mem[8191][mask-511]=1;
    for(long n=1;n<=65000000000L;n++){
      if((pc&3)!=0||pc<65536+176||pc>end-4)throw new Exception("pc");
      int u=ins[(pc-65536)>>2],d=u>>7&31,fn=u>>12&7;long r=x[u>>15&31],q=x[u>>20&31],loc,v;pc+=4;
      switch(u&127){
 case 19: if(fn==0)v=r+(u>>20);else if(fn==1&&(u>>26)==0)v=r<<((u>>20)&63);else if(fn==5&&(u>>26)==0)v=(long)((ulong)r>>((u>>20)&63));else throw new Exception("shift");break;
 case 55:v=u&(-4096);break;
 case 99:
 if(fn!=0&&fn!=1&&fn!=6)throw new Exception("branch");if(fn==6 ? (ulong)r<(ulong)q : (r==q)==(fn==0))pc+=((u>>31<<12)|((u>>7&1)<<11)|((u>>25&63)<<5)|((u>>8&15)<<1))-4;continue;
 case 111:v=pc;pc+=((u>>31<<20)|(u&0xff000)|((u>>20&1)<<11)|((u>>21&1023)<<1))-4;break;
        case 51: if(fn!=0||(u>>25)!=0)throw new Exception("add");v=unchecked(r+q);break;
        case 3: loc=r+(u>>20);if((fn!=3&&fn!=6)||(loc&7)!=0||loc<65536||(loc>end-8&&loc<33554432)||loc>8589934584L)throw new Exception("ld");var seg=mem[loc>>sh]; v=seg==null?0:seg[(loc>>3)&mask];if(fn==6)v=(uint)v;break;
        case 35:loc=r+((u>>25<<5)|d);if(fn!=3||(loc&7)!=0||loc<33554432||loc>8589934584L)throw new Exception("sd");
          if(mem[loc>>sh]==null)mem[loc>>sh]=new long[mask+1]; mem[loc>>sh][(loc>>3)&mask]=q;continue;
        case 103: if(fn!=0||(ulong)(r+(u>>20))>0x1FFFFFF)throw new Exception("jump");v=pc;pc=(int)(r+(u>>20))&~1;break;
        case 115:
          if(u!=115)throw new Exception("sys");
          if(x[17]==93){steps=n;total+=n;heap=x[19]-268435456;stack=peak-33554688;status=(int)x[10]&255;return output.ToArray();}
          loc=x[11];if(x[12]!=1||loc<33554432||loc>=8589934592L)throw new Exception("io");
          if(mem[loc>>sh]==null)mem[loc>>sh]=new long[mask+1];
          int shift=(int)(loc&7)*8;long val=mem[loc>>sh][(loc>>3)&mask];
          if(x[17]==63&&x[10]==0){
            if(ri==input.Length){x[10]=0;continue;}
            mem[loc>>sh][(loc>>3)&mask]=(val&~(255L<<shift))|((long)input[ri++]<<shift);
          }else if(x[17]==64&&x[10]==1){output.WriteByte((byte)(val>>shift));}else throw new Exception("unexpected syscall");
          x[10]=1;continue;
        default:throw new Exception("op");
      }
      if(d!=0)x[d]=v;if(d==18&&v>peak)peak=v;
    }
    throw new Exception("fuel");
  }
}
