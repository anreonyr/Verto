using System;
using System.Text;
using System.IO;
using System.Collections.Generic;
public static class Probe {
  public static byte[] E(string s){return Encoding.UTF8.GetBytes(s);}
  public static string D(byte[] s){return Encoding.UTF8.GetString(s);}
  [ThreadStatic] public static long steps,heap,stack,total; [ThreadStatic] public static byte[] packet;
  [ThreadStatic] public static int status;
  public static bool trace, verify;
  public static long slotBytes, fullPasses, candidates, skipped, expanded, changed, cascades, credited, revoked, highUnderPressure;
  public static long requests, recycled, sweeps, released, grants, opens, captures, maxLive, passSteps, slotsLeft, aliases, spare, writes, scanWork;
  public static List<int> events = new List<int>();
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
    long lo=BitConverter.ToInt64(elf,184);
    bool delta=(ins[1584/4]&127)==111;
    bool share=true;
    int width=delta?32:24;
    slotBytes=width;
    fullPasses=candidates=skipped=expanded=changed=cascades=credited=revoked=highUnderPressure=0;
    int[] inbound=Array.Empty<int>();
    requests=recycled=sweeps=released=grants=opens=captures=maxLive=passSteps=slotsLeft=aliases=spare=writes=scanWork=0;
    events.Clear();
    int[] ord=trace?new int[12000000]:null;
    long[] images=Array.Empty<long>();
    byte[] live=Array.Empty<byte>();
    int[] work=Array.Empty<int>();
    int used=0, head=0, tail=0;
    long scanStart=0;
    long Read(long p){var page=mem[p>>sh];return page==null?0:page[(p>>3)&mask];}
    int Index(long p){
      if(p<lo||p>=x[19]||(p-lo)%width!=0)throw new Exception("invalid heap reference "+p);
      return (int)((p-lo)/width);
    }
    void Edge(long p){
      if(p<lo && p>=0)return;
      int k=Index(p);
      if(live[k]!=0){aliases++;return;}
      live[k]=1;
      work[tail++]=k;
    }
    // A separate FIFO verifier reads the unmodified graph. It never writes guest data.
    void BeforeScan(){
      if(x[28]!=0||x[delta?30:29]!=x[19]||slotsLeft!=0)throw new Exception("premature scan");
      used=(int)((x[19]-lo)/width);
      if(live.Length<used){live=new byte[used];work=new int[used];images=new long[3*used];}
      else Array.Clear(live,0,used);
      if(delta){if(inbound.Length<used)inbound=new int[used];else Array.Clear(inbound,0,used);}
      void Permanent(long address){ Edge(address); if(delta && address>=lo)inbound[Index(address)]++; }
      head=tail=0;
      Edge(x[5]);Edge(x[9]);Edge(x[10]);Edge(x[16]);Edge(x[22]);Edge(x[26]);Edge(x[27]);
      for(long p=Read(65536+176);p<x[18];p+=8){
        long w=Read(p);
        if(w<0)Edge(w&long.MaxValue);
        else if(w<x[19])Edge(w);
        else {Edge((w>>33)*8);Edge(w&0x1ffffffffL);}
      }
      while(head<tail){
        int k=work[head++];long p=lo+(long)width*k;
        long tag=Read(p),a=Read(p+8),b=Read(p+16);
        images[3*k]=tag;images[3*k+1]=a;images[3*k+2]=b;
        if(tag==x[25]){Permanent(a);Permanent(b);}
        else if(tag==x[3])Permanent(a);
        else if(tag!=x[4] && tag!=x[24]){
          Edge(tag);
          if((ulong)a>=0x200000000UL) {Edge((long)((ulong)a>>31));Edge((long)((ulong)b>>31));}
          else {Edge(a);Edge(b);}
        }
      }
      maxLive=Math.Max(maxLive,tail);scanWork+=used;
    }
    void AfterScan(){
      int freed=0;
      for(long a=x[28];a!=0;a=Read(a)){
        int k=Index(a);
        if(live[k]!=0)throw new Exception("duplicate or still referenced");
        live[k]=2;freed++;
      }
      if(freed+tail!=used||slotsLeft!=freed)throw new Exception("incomplete partition at "+sweeps+" freed "+freed+" live "+tail+" slots "+used);
      if(delta) {
        // Check the two disjoint remaining work lists independently of their order.
        void CheckChain(long ptr, bool settled) {
          while(ptr!=x[23]){
            int k=Index(ptr);
            if(live[k]!=1)throw new Exception("duplicate or dead work item");
            long bits=Read(ptr+24)&0x1FFFFFFFFL;
            if((bits&1)!=(settled?1:0))throw new Exception("bad work bit");
            live[k]=(byte)(settled?3:4);
            ptr=bits&~1L;
          }
        }
        CheckChain(x[29],true);
        CheckChain(Read(x[23]+48),false);
      }
      for(int q0=0;q0<tail;q0++){
        int k=work[q0];long a=lo+(long)width*k;
        if(delta){
          long tag=images[3*k];
          bool stable=tag==x[25]||tag==x[3]||tag==x[24]||tag==x[4];
          int kind=stable?(inbound[k]==0?3:1):4;
          if(live[k]!=kind||(kind==1&&(Read(a+24)&0x1FFFFFFFFL)!=0))throw new Exception("wrong chain "+k+" at "+sweeps);
        }
        if(delta && (long)((ulong)Read(a+24)>>33)!=inbound[k])throw new Exception("credit at "+k+" expect "+inbound[k]+" got "+((ulong)Read(a+24)>>33)+" round "+sweeps);
        for(int word=0;word<3;word++)if(images[3*k+word]!=Read(a+8*word))throw new Exception("damaged live record");
      }
    }
    for(long n=1;n<=65000000000L;n++){
      if((pc&3)!=0||pc<65536+176||pc>end-4)throw new Exception("pc");
      if(pc<65536+3264){
        int off=pc-65536;
        if(off==648)requests++;
        if(delta){
          switch(off){
            case 2428:requests++;break;
            case 2676:
              if(scanStart!=0||slotsLeft!=0||x[28]!=0||x[30]!=x[19])throw new Exception("boundary");
              sweeps++;scanStart=n;if(verify)BeforeScan();break;
            case 2856:candidates++;break;
            case 2868:released++;slotsLeft++;skipped++;break;
            case 3016:released++;slotsLeft++;cascades++;break;
            case 2644:expanded++;break;
            case 2552:changed++;break;
            case 2588:if(x[17]>0)credited++;else revoked++;break;
            case 3064:
              if(scanStart==0)throw new Exception("unmatched boundary");
              if(verify)AfterScan();
              passSteps+=n-scanStart;scanStart=0;break;
            case 2440:
              if(slotsLeft<=0||x[28]==0)throw new Exception("unavailable slot");
              if(verify){int k=Index(x[28]);if(live[k]!=2)throw new Exception("duplicate reuse");live[k]=0;}
              slotsLeft--;recycled++;break;
            case 2472:grants++;if(x[28]!=0||slotsLeft!=0)throw new Exception("grant");break;
            case 2460:if(slotsLeft!=0||x[28]!=0||x[19]+32>x[30])throw new Exception("frontier");break;
          }
        }else if(share){
          switch(off){
            case 2396:requests++;break;
            case 2480: fullPasses++;
              if(scanStart!=0||slotsLeft!=0||x[28]!=0||x[delta?30:29]!=x[19])throw new Exception("scan with space left");
              sweeps++;scanStart=n;if(verify)BeforeScan();break;
            case 2808:released++;slotsLeft++;break;
            case 2432:
            case 2408:
              if(scanStart!=0){if(verify)AfterScan();passSteps+=n-scanStart;scanStart=0;}
              if(off==2432){
                if(slotsLeft!=0||x[28]!=0)throw new Exception("grew over free slot");
              }else{
                if(slotsLeft<=0||x[28]==0)throw new Exception("bad reuse");
                if(verify) {int k=Index(x[28]);if(live[k]!=2)throw new Exception("stale slot");live[k]=0;}
                slotsLeft--;recycled++;
              }
              break;
            case 2472:grants++;if(x[28]!=0||slotsLeft!=0||x[17]<=x[19])throw new Exception("grant");break;
            case 2420:if(slotsLeft!=0||x[28]!=0||x[19]+24>x[29])throw new Exception("unused free slot");break;
          }
        }else if(off==868||off==1668||off==1692||off==2224)requests++;
        if(off==(delta?2416:2384)){
          captures++;
          if(trace){
            long ptr=share?x[13]:x[19];
            ord[(int)((ptr-lo)/width)]=(int)captures;
            events.Add(-(int)captures);
          }
        }
        if(off==1584){
          opens++;
          if(trace){
            int k=Index(x[10]);
            if(ord[k]==0)throw new Exception("unmatched open");
            events.Add(ord[k]);ord[k]=0;
          }
        }
      }
      int u=ins[(pc-65536)>>2],d=u>>7&31,fn=u>>12&7;long r=x[u>>15&31],q=x[u>>20&31],loc,v;pc+=4;
      switch(u&127){
 case 19: if(fn==0)v=r+(u>>20);else if(fn==1&&(u>>26)==0)v=r<<((u>>20)&63);else if(fn==5&&(u>>26)==0)v=(long)((ulong)r>>((u>>20)&63));else throw new Exception("shift");break;
 case 55:v=u&(-4096);break;
 case 99:
 if(fn!=0&&fn!=1&&fn!=6)throw new Exception("branch");if(fn==6 ? (ulong)r<(ulong)q : (r==q)==(fn==0))pc+=((u>>31<<12)|((u>>7&1)<<11)|((u>>25&63)<<5)|((u>>8&15)<<1))-4;continue;
 case 111:v=pc;pc+=((u>>31<<20)|(u&0xff000)|((u>>20&1)<<11)|((u>>21&1023)<<1))-4;break;
        case 51: if(fn!=0||(u>>25)!=0)throw new Exception("add");v=unchecked(r+q);break;
        case 3: loc=r+(u>>20);if((fn!=3&&fn!=6)||(loc&7)!=0||loc<65536||(loc>end-8&&loc<33554432)||loc>8589934584L)throw new Exception("ld");var seg=mem[loc>>sh]; v=seg==null?0:seg[(loc>>3)&mask];if(fn==6)v=(uint)v;break;
        case 35:if(((u>>15)&31)==18)writes++;loc=r+((u>>25<<5)|d);if(fn!=3||(loc&7)!=0||loc<33554432||loc>8589934584L)throw new Exception("sd");
          if(mem[loc>>sh]==null)mem[loc>>sh]=new long[mask+1]; if(((u>>15)&31)==13 && loc>=x[19]&&x[19]>=lo)spare=Math.Max(spare,loc-x[19]+8);mem[loc>>sh][(loc>>3)&mask]=q;continue;
        case 103: if(fn!=0||(ulong)(r+(u>>20))>0x1FFFFFF)throw new Exception("jump");v=pc;pc=(int)(r+(u>>20))&~1;break;
        case 115:
          if(u!=115)throw new Exception("sys");
          if(x[17]==93){steps=n;total+=n;heap=x[19]-lo;stack=peak-33554688;status=(int)x[10]&255;
            if(status==0&&((requests-recycled)*width!=heap||released-recycled!=slotsLeft||scanStart!=0))throw new Exception("accounting");
            return output.ToArray();}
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
