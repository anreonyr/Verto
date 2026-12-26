.text
.option norvc
.option norelax
lbu t1,1(a0)
lbu t2,0(a0)
sb t1,0(a0)
sb t2,1(a0)
addi t0,zero,52
slli t0,t0,8
addi t0,t0,52
sh t0,2(a0)
addi t0,zero,44
sw t0,4(a0)
addi t0,zero,44
sd t0,8(a0)
jalr zero,0(ra)
