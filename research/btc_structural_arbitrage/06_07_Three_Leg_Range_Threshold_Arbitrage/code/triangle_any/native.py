import ctypes as c,numpy as np,os
lib=c.CDLL(os.path.dirname(__file__)+'/fastparse.so')
lib.parse.argtypes=[c.c_char_p,c.c_size_t,c.c_int64,c.c_int];lib.parse.restype=c.c_void_p
for name,typ in [('rows_ptr',c.POINTER(c.c_int64)),('rows_len',c.c_size_t),('p_ptr',c.POINTER(c.c_int16)),('q_ptr',c.POINTER(c.c_int64)),('depth_len',c.c_size_t),('count_raw',c.c_int64),('count_bad',c.c_int64),('count_errors',c.c_int64),('destroy',None)]:
 f=getattr(lib,name);f.argtypes=[c.c_void_p];f.restype=typ

def parse(blob,close,full=False):
 r=lib.parse(blob,len(blob),close,int(full));n=lib.rows_len(r);m=lib.depth_len(r)
 try:
  a=np.ctypeslib.as_array(lib.rows_ptr(r),shape=(n,)).copy().reshape((-1,4 if full else 5)) if n else np.empty((0,4 if full else 5),np.int64)
  p=np.ctypeslib.as_array(lib.p_ptr(r),shape=(m,)).copy() if m else np.empty(0,np.int16);q=np.ctypeslib.as_array(lib.q_ptr(r),shape=(m,)).copy() if m else np.empty(0,np.int64)
  return a,p,q,lib.count_raw(r),lib.count_bad(r),lib.count_errors(r)
 finally:lib.destroy(r)
