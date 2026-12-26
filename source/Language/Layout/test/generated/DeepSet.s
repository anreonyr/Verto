.text
.option norvc
.option norelax
lbu t0,3(a0)
ori t0,t0,2
sb t0,3(a0)
jalr zero,0(ra)
