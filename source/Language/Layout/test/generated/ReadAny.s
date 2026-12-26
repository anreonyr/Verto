.text
.option norvc
.option norelax
addi t0,zero,0
.Lnext:
beq t0,a1,.Lnone
andi t2,t0,7
bne t2,zero,.Lcached
srli t1,t0,3
add t1,a0,t1
lbu t1,0(t1)
.Lcached:
andi t2,t1,1
srli t1,t1,1
addi t0,t0,1
beq t2,zero,.Lnext
addi a0,zero,1
ret
.Lnone:
addi a0,zero,0
ret
