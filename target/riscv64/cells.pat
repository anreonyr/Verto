# The arena is addressed in logical bytes. Only these two rules select
# physical Cell accesses. G and H are scratch for alternate placements.
select = CellRead(d,base,k) => Ld(d,base,k) .
select = CellWrite(v,base,k) => Sd(v,base,k) .
