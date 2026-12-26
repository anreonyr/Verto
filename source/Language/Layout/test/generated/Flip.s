.text
.option norvc
.option norelax
lbu t0,0(a0)
andi t1,t0,1
beq t1,zero,.Lset
andi t0,t0,254
sb t0,0(a0)
jalr zero,0(ra)
.Lset:
ori t0,t0,1
sb t0,0(a0)
jalr zero,0(ra)
