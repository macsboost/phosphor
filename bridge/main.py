# MicroPython boots this file automatically after mounting the local filesystem.
import machine
import micropython
import time

micropython.kbd_intr(-1)
try:
    import slots
    slots.select()
    import phosphor
    phosphor.run()
except Exception:
    print('{"error":"bridge startup failed"}')
    time.sleep(3)
    machine.reset()
