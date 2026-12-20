# Permute the 8-byte Cells within each aligned 64 MiB block.
# Odd Cells exchange the two 32 MiB halves. Even Cells stay put.
select = CellRead(d,base,k) => Block(Physical(base,k),Ld(d,G(),N0())) .
select = CellWrite(v,base,k) => Block(Physical(base,k),Sd(v,G(),N0())) .
select = Physical(base,k) => Block(Addi(G(),base,k),Slli(H(),G(),N60()),
    Srli(H(),H(),N38()),Xor(G(),G(),H())) .
