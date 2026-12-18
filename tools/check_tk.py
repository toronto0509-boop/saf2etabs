import sys, tkinter
try:
    r = tkinter.Tk()
    print("OK", r.tk.eval("info patchlevel"), sys.executable)
    r.destroy()
except Exception as e:
    print("FAIL", type(e).__name__, e)
