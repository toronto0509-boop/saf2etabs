import winreg
hits = []
for root, name in ((winreg.HKEY_LOCAL_MACHINE, "HKLM"), (winreg.HKEY_CURRENT_USER, "HKCU")):
    try:
        key = winreg.OpenKey(root, r"SOFTWARE\Classes")
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(key, i)
            except OSError:
                break
            if any(k in sub.lower() for k in ("archicad", "graphisoft", "gs.arch")):
                hits.append(f"{name}!{sub}")
            i += 1
    except OSError as e:
        print(name, "err", e)
print("COM ProgID hits:", hits if hits else "none")
