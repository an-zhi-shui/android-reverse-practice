import sys, re
from androguard.core.dex import DEX

d = DEX(open(sys.argv[1],'rb').read())
pat = sys.argv[2] if len(sys.argv)>2 else None
for c in d.get_classes():
    cn = c.get_name()
    if pat and not re.search(pat, cn): continue
    print("CLASS", cn)
    for m in c.get_methods():
        print(f"  METHOD {m.get_access_flags_string()} {m.get_name()}{m.get_descriptor()}")
        code = m.get_code()
        if not code: continue
        try:
            for ins in code.get_bc().get_instructions():
                print("    ", ins.get_name(), ins.get_output())
        except Exception as e:
            print("    <decode failed>", e)
