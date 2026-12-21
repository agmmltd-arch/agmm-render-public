import sys, pathlib
import common_h42 as C
import denoise_h19 as D
C.patch(D.V, sys.argv[1], sys.argv[2])
C.set_keys(D.KEYS, sys.argv[1], sys.argv[2])
D.main(pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4]), sys.argv[5])
