import sys
import zipfile
import hashlib
import struct


def dex_header(dex: bytes):
    """读取 DEX 头部：魔数、字符串数、方法数、类数。"""
    magic = dex[:8]
    strings, methods, classes = struct.unpack_from('<III', dex, 0x38)
    return magic, strings, methods, classes


def main():
    apk = sys.argv[1]
    with zipfile.ZipFile(apk) as z:
        dex = z.read('classes.dex')

    print('dex size:', len(dex))
    print('sha256:', hashlib.sha256(dex).hexdigest())
    magic, s, m, c = dex_header(dex)
    print('magic:', magic)
    print('(strings, methods, classes):', (s, m, c))


if __name__ == '__main__':
    main()
