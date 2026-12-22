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
addi t4,zero,1
beq zero,zero,.Lcommit
.Lnone:
addi t4,zero,0
.Lcommit:
srli t1,a1,3
add t1,a0,t1
andi t2,a1,7
lbu t3,0(t1)
srl t5,t3,t2
xor t5,t5,t4
andi t5,t5,1
sll t5,t5,t2
xor t3,t3,t5
sb t3,0(t1)
ret
