lui s0,0x50000
lui t0,4
addi t0,t0,0
sw t0,28(s0) # EXT = 16384
addi t0,zero,256
sw t0,32(s0) # LOCAL = 256
addi t0,zero,128
sw t0,36(s0) # LEN = 128
dma_load
addi t0,zero,0
sw t0,8(s0) # C = 0
# Dense layer 0
lui t0,4
addi t0,t0,128
sw t0,28(s0) # EXT = 16512
addi t0,zero,384
sw t0,32(s0) # LOCAL = 384
addi t0,zero,512
sw t0,36(s0) # LEN = 512
dma_load
lui t0,4
addi t0,t0,640
sw t0,28(s0) # EXT = 17024
addi t0,zero,896
sw t0,32(s0) # LOCAL = 896
addi t0,zero,128
sw t0,36(s0) # LEN = 128
dma_load
addi t0,zero,5
sw t0,24(s0) # SHIFT = 5
addi t0,zero,256
sw t0,0(s0) # A = 256
addi t0,zero,384
sw t0,4(s0) # B = 384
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
addi t0,zero,896
sw t0,12(s0) # BIAS = 896
vec_add_bias
vec_relu
addi t0,zero,1024
sw t0,16(s0) # Q = 1024
requant
addi t0,zero,256
sw t0,0(s0) # A = 256
addi t0,zero,448
sw t0,4(s0) # B = 448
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
addi t0,zero,928
sw t0,12(s0) # BIAS = 928
vec_add_bias
vec_relu
addi t0,zero,1088
sw t0,16(s0) # Q = 1088
requant
addi t0,zero,256
sw t0,0(s0) # A = 256
addi t0,zero,512
sw t0,4(s0) # B = 512
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,320
sw t0,0(s0) # A = 320
addi t0,zero,768
sw t0,4(s0) # B = 768
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,960
sw t0,12(s0) # BIAS = 960
vec_add_bias
vec_relu
addi t0,zero,1152
sw t0,16(s0) # Q = 1152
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
addi t0,zero,832
sw t0,4(s0) # B = 832
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,992
sw t0,12(s0) # BIAS = 992
vec_add_bias
vec_relu
addi t0,zero,1216
sw t0,16(s0) # Q = 1216
requant
lui t0,4
addi t0,t0,768
sw t0,28(s0) # EXT = 17152
addi t0,zero,1024
sw t0,32(s0) # LOCAL = 1024
addi t0,zero,256
sw t0,36(s0) # LEN = 256
dma_store
fence_acc
acc_status a0
bne a0,zero,error
# Dense layer 1
lui t0,4
addi t0,t0,1024
sw t0,28(s0) # EXT = 17408
addi t0,zero,1280
sw t0,32(s0) # LOCAL = 1280
addi t0,zero,512
sw t0,36(s0) # LEN = 512
dma_load
lui t0,4
addi t0,t0,1536
sw t0,28(s0) # EXT = 17920
addi t0,zero,1792
sw t0,32(s0) # LOCAL = 1792
addi t0,zero,64
sw t0,36(s0) # LEN = 64
dma_load
addi t0,zero,1024
sw t0,0(s0) # A = 1024
addi t0,zero,1280
sw t0,4(s0) # B = 1280
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,1088
sw t0,0(s0) # A = 1088
addi t0,zero,1408
sw t0,4(s0) # B = 1408
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,1152
sw t0,0(s0) # A = 1152
addi t0,zero,1536
sw t0,4(s0) # B = 1536
matmul_tile
addi t0,zero,1216
sw t0,0(s0) # A = 1216
addi t0,zero,1664
sw t0,4(s0) # B = 1664
matmul_tile
addi t0,zero,1792
sw t0,12(s0) # BIAS = 1792
vec_add_bias
vec_relu
addi t0,zero,1856
sw t0,16(s0) # Q = 1856
requant
addi t0,zero,1024
sw t0,0(s0) # A = 1024
addi t0,zero,1344
sw t0,4(s0) # B = 1344
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,1088
sw t0,0(s0) # A = 1088
addi t0,zero,1472
sw t0,4(s0) # B = 1472
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
addi t0,zero,1152
sw t0,0(s0) # A = 1152
addi t0,zero,1600
sw t0,4(s0) # B = 1600
matmul_tile
addi t0,zero,1216
sw t0,0(s0) # A = 1216
addi t0,zero,1728
sw t0,4(s0) # B = 1728
matmul_tile
addi t0,zero,1824
sw t0,12(s0) # BIAS = 1824
vec_add_bias
vec_relu
addi t0,zero,1920
sw t0,16(s0) # Q = 1920
requant
lui t0,4
addi t0,t0,1600
sw t0,28(s0) # EXT = 17984
addi t0,zero,1856
sw t0,32(s0) # LOCAL = 1856
addi t0,zero,128
sw t0,36(s0) # LEN = 128
dma_store
fence_acc
acc_status a0
bne a0,zero,error
# Dense layer 2
lui t0,4
addi t0,t0,1728
sw t0,28(s0) # EXT = 18112
addi t0,zero,1984
sw t0,32(s0) # LOCAL = 1984
dma_load
lui t0,4
addi t0,t0,1856
sw t0,28(s0) # EXT = 18240
lui t0,1
addi t0,t0,-1984
sw t0,32(s0) # LOCAL = 2112
addi t0,zero,32
sw t0,36(s0) # LEN = 32
dma_load
addi t0,zero,1856
sw t0,0(s0) # A = 1856
addi t0,zero,1984
sw t0,4(s0) # B = 1984
addi t0,zero,0
sw t0,20(s0) # ACC = 0
matmul_tile
addi t0,zero,1920
sw t0,0(s0) # A = 1920
lui t0,1
addi t0,t0,-2048
sw t0,4(s0) # B = 2048
addi t0,zero,1
sw t0,20(s0) # ACC = 1
matmul_tile
lui t0,1
addi t0,t0,-1984
sw t0,12(s0) # BIAS = 2112
vec_add_bias
lui t0,1
addi t0,t0,-1952
sw t0,16(s0) # Q = 2144
requant
lui t0,4
addi t0,t0,1888
sw t0,28(s0) # EXT = 18272
lui t0,1
addi t0,t0,-1952
sw t0,32(s0) # LOCAL = 2144
addi t0,zero,64
sw t0,36(s0) # LEN = 64
dma_store
fence_acc
acc_status a0
bne a0,zero,error
ebreak
error: ecall
