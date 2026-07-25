import os

root = r"D:/python projects/THESIS/defense/KAGE/kage-web/src/components/brainwave"
hooks = ("useState", "useEffect", "useRef", "useLocation", "framer-motion", "Typewriter", "ScrollParallax", "MouseParallax", "onClick")

for dirpath, _, files in os.walk(root):
    for fn in files:
        if not fn.endswith(".jsx"):
            continue
        path = os.path.join(dirpath, fn)
        with open(path, encoding="utf-8") as f:
            s = f.read()
        if s.startswith('"use client"') or s.startswith("'use client'"):
            continue
        if any(h in s for h in hooks):
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write('"use client";\n\n' + s)
            print("client", path)

print("done")
