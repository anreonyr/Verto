# V2 compact experiment only. The last 8 Mi Cells are reserved for vectors.
# Slot 8 starts at zero in the fresh ELF arena. Scratch and vector slots do not alias.
deriveCons = Prepend(x,v) => reserve(CellsFor(x,v,add(size(v),n1()),get(Slot(n8())))) .
reserve = CellsFor(x,v,n,i) => seq(set(Slot(n8(),ensure(lt(add(i,n),add(shl(n1(),n23()),n1())),add(i,n)))),
    fill(NewVector(x,v,n,add(shl(n23(),n23()),i)))) .
fill = NewVector(x,v,n,i) => fill(AtVector(x,v,add(shl(n1(),n26()),shl(i,n3())),add(add(nil(),shl(n,n32())),i))) .
fill = AtVector(x,v,p,view) => seq(put(p,x),seq(copyItems(SpanOf(v,add(p,n8()))),view)) .
copyItems = SpanOf(v,p) => copyItems(pick(size(v),CopyCell(v,p),Copied())) .
copyItems = Copied() => n0() .
copyItems = CopyCell(v,p) => seq(put(p,head(v)),copyItems(SpanOf(rest(v),add(p,n8())))) .
