import os
import re

root = r"D:/python projects/THESIS/defense/KAGE/kage-web/src/components/brainwave"

replacements = [
    (r'from ["\']\.\./assets["\']', 'from "@/lib/brainwave/assets"'),
    (r'from ["\']\.\./\.\./assets["\']', 'from "@/lib/brainwave/assets"'),
    (r'from ["\']\.\./constants["\']', 'from "@/constants/brainwave"'),
    (r'from ["\']\.\./config["\']', 'from "@/config/brainwave"'),
    (r'from ["\']\./Button["\']', 'from "@/components/brainwave/Button"'),
    (r'from ["\']\./Section["\']', 'from "@/components/brainwave/Section"'),
    (r'from ["\']\./Heading["\']', 'from "@/components/brainwave/Heading"'),
    (r'from ["\']\./Tagline["\']', 'from "@/components/brainwave/Tagline"'),
    (r'from ["\']\./Generating["\']', 'from "@/components/brainwave/Generating"'),
    (r'from ["\']\./Notification["\']', 'from "@/components/brainwave/Notification"'),
    (r'from ["\']\./CompanyLogos["\']', 'from "@/components/brainwave/CompanyLogos"'),
    (r'from ["\']\./design/', 'from "@/components/brainwave/design/'),
    (r'from ["\']\.\./assets/svg/', 'from "@/components/brainwave/assets/svg/'),
    (r'from ["\']\.\./\.\./assets/svg/', 'from "@/components/brainwave/assets/svg/'),
]

for dirpath, _, files in os.walk(root):
    for fn in files:
        if not fn.endswith((".jsx", ".js")):
            continue
        path = os.path.join(dirpath, fn)
        with open(path, encoding="utf-8") as f:
            s = f.read()
        s2 = s
        for pat, rep in replacements:
            s2 = re.sub(pat, rep, s2)
        if s2 != s:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(s2)
            print("fixed", path)

print("done")
