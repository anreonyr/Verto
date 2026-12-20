"""One-shot evaluator for B0. N5 supplies an Image in its 8-byte Cell format.
No ISA data, layout, symbol resolution or code generation is implemented here."""
import sys, struct, collections
from pathlib import Path

def read(path):
    data=Path(path).read_bytes()
    regs=struct.unpack_from('<32Q',data)
    start=len(data)-8*regs[6]
    def decode(v):
        k,n,p=v>>62,(v>>32)&0x3fffffff,v&0xffffffff
        if k==0: return p
        if k==1: return data[256+p:256+p+n].decode('ascii')
        assert k==2
        return tuple(map(decode,struct.unpack_from('<%dQ'%n,data,start+p*8)))
    return decode(regs[15])

mask=2**64-1
mem={}
out=bytearray(2**20)
def put(p,v):
    if p>=2**25: struct.pack_into('<Q',out,p-2**25,v)
    else: mem[p]=v
    return v
def write(p,v,n):
    i=p-2**25
    assert 0<=i<=len(out)-n
    out[i:i+n]=(v&mask).to_bytes(8,'little')[:n]
    return v
def ensure(ok,value):
    if not ok: raise ValueError('assert failed',value)
    return value
ops=dict(nil=lambda:(),cons=lambda x,t:(x,)+t, cat=lambda a,b:a+b,
    split=lambda v:('Cons',v[0],v[1:]) if v else ('Nil',), size=len,number=int,
    add=lambda a,b:(a+b)&mask,sub=lambda a,b:(a-b)&mask,
    shl=lambda a,b:(a<<(b&63))&mask,shr=lambda a,b:a>>(b&63),
    band=lambda a,b:a&b,bor=lambda a,b:a|b,lt=lambda a,b:int(a<b),eq=lambda a,b:int(a==b),
    same=lambda a,b:int(a==b),pick=lambda c,a,b:a if c else b,seq=lambda a,b:b,
    ensure=ensure,head=lambda v:v[0],nth=lambda v,k:v[k],rest=lambda v:v[1:],
    octet=lambda v,k:ord(v[k]),typeOf=lambda v:2 if isinstance(v,tuple) else int(isinstance(v,str)),
    load=lambda a:mem.get(a,0),put=put,byte=lambda a,v:write(a,v,1),word=lambda a,v:write(a,v,4))
def interpret(image):
    # Specialize only the Python interpreter's operand access. The vocabulary
    # is fixed, and all source names are quoted constants, never Python names.
    rules=collections.defaultdict(dict)
    def call(name,v):
        return rules[name][v[0],len(v)-1](v)
    for _,name,p,body in image[1]:
        if p[0]!='Term' or name in ('reg','word','effect'):continue
        bindings={x[1]:f'v[{j+1}]' for j,x in enumerate(p[2])}
        stack=[]
        for op,arg,*extra in body:
            if op=='Load':
                stack.append(bindings[arg]);continue
            if op!='Invoke':raise ValueError(op)
            arity=extra[0]
            args=','.join(stack[len(stack)-arity:])
            del stack[len(stack)-arity:]
            if arg[0].isupper():expr=f'({arg!r},{args})'
            elif arg in ops:expr=f'ops[{arg!r}]({args})'
            elif arg.startswith('n') and arg[1:].isdigit():expr=str(int(arg[1:]))
            else:expr=f'call({arg!r},{args})'
            stack.append(expr)
        assert len(stack)==1
        rules[name][p[1],len(p[2])]=eval(compile('lambda v: '+stack[0],name+' '+p[1],'eval'),{'ops':ops,'call':call,'__builtins__':{}})
    return call('build',image)

if __name__=='__main__':
    sys.setrecursionlimit(500000)
    result=interpret(read(sys.argv[1]))
    print('seed output',result>>32,result&0xffffffff)
    Path(sys.argv[2]).write_bytes(out[:result&0xffffffff])
