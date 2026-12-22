.text
.option norvc
.option norelax
lbu t0,2(a0)
andi t1,t0,1
beq t1,zero,.Lsecond
lbu a0,0(a0)
jalr zero,0(ra)
.Lsecond:
lbu a0,1(a0)
jalr zero,0(ra)
