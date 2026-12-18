lui s0,0x50000
lui t0,4
addi t0,t0,0
sw t0,28(s0) # EXT = 16384
addi t0,zero,256
sw t0,32(s0) # LOCAL = 256
addi t0,zero,256
sw t0,36(s0) # LEN = 256
dma_load
addi t0,zero,0
sw t0,8(s0) # C = 0
# Dense layer 0
lui t0,4
addi t0,t0,256
sw t0,28(s0) # EXT = 16640
addi t0,zero,512
sw t0,32(s0) # LOCAL = 512
dma_load
lui t0,4
addi t0,t0,512
sw t0,28(s0) # EXT = 16896
addi t0,zero,768
sw t0,32(s0) # LOCAL = 768
addi t0,zero,64
sw t0,36(s0) # LEN = 64
dma_load
addi t0,zero,5
sw t0,24(s0) # SHIFT = 5
addi t0,zero,256
sw t0,0(s0) # A = 256
addi t0,zero,512
sw t0,4(s0) # B = 512
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,320
sw t0,0(s0) # A = 320
addi t0,zero,640
sw t0,4(s0) # B = 640
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,768
sw t0,12(s0) # BIAS = 768
vec_add_bias
vec_relu
addi t0,zero,832
sw t0,16(s0) # Q = 832
requant
addi t0,zero,256
sw t0,0(s0) # A = 256
addi t0,zero,576
sw t0,4(s0) # B = 576
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,320
sw t0,0(s0) # A = 320
addi t0,zero,704
sw t0,4(s0) # B = 704
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,800
sw t0,12(s0) # BIAS = 800
vec_add_bias
vec_relu
addi t0,zero,896
sw t0,16(s0) # Q = 896
requant
addi t0,zero,384
sw t0,0(s0) # A = 384
addi t0,zero,512
sw t0,4(s0) # B = 512
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,448
sw t0,0(s0) # A = 448
addi t0,zero,640
sw t0,4(s0) # B = 640
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,768
sw t0,12(s0) # BIAS = 768
vec_add_bias
vec_relu
addi t0,zero,960
sw t0,16(s0) # Q = 960
requant
addi t0,zero,384
sw t0,0(s0) # A = 384
addi t0,zero,576
sw t0,4(s0) # B = 576
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,448
sw t0,0(s0) # A = 448
addi t0,zero,704
sw t0,4(s0) # B = 704
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,800
sw t0,12(s0) # BIAS = 800
vec_add_bias
vec_relu
addi t0,zero,1024
sw t0,16(s0) # Q = 1024
requant
lui t0,4
addi t0,t0,576
sw t0,28(s0) # EXT = 16960
addi t0,zero,832
sw t0,32(s0) # LOCAL = 832
addi t0,zero,256
sw t0,36(s0) # LEN = 256
dma_store
fence_acc
acc_status a0
bne a0,zero,error
# Dense layer 1
lui t0,4
addi t0,t0,832
sw t0,28(s0) # EXT = 17216
addi t0,zero,1088
sw t0,32(s0) # LOCAL = 1088
addi t0,zero,128
sw t0,36(s0) # LEN = 128
dma_load
lui t0,4
addi t0,t0,960
sw t0,28(s0) # EXT = 17344
addi t0,zero,1216
sw t0,32(s0) # LOCAL = 1216
addi t0,zero,32
sw t0,36(s0) # LEN = 32
dma_load
addi t0,zero,832
sw t0,0(s0) # A = 832
addi t0,zero,1088
sw t0,4(s0) # B = 1088
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,896
sw t0,0(s0) # A = 896
addi t0,zero,1152
sw t0,4(s0) # B = 1152
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,1216
sw t0,12(s0) # BIAS = 1216
vec_add_bias
addi t0,zero,1248
sw t0,16(s0) # Q = 1248
requant
addi t0,zero,960
sw t0,0(s0) # A = 960
addi t0,zero,1088
sw t0,4(s0) # B = 1088
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,1024
sw t0,0(s0) # A = 1024
addi t0,zero,1152
sw t0,4(s0) # B = 1152
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
vec_add_bias
addi t0,zero,1312
sw t0,16(s0) # Q = 1312
requant
lui t0,4
addi t0,t0,992
sw t0,28(s0) # EXT = 17376
addi t0,zero,1248
sw t0,32(s0) # LOCAL = 1248
addi t0,zero,128
sw t0,36(s0) # LEN = 128
dma_store
fence_acc
acc_status a0
bne a0,zero,error
ebreak
error: ecall
