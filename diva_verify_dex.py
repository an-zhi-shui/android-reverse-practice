import sys
import zipfile
import struct


def read_dex(path: str) -> bytes:
    if path.endswith(('.zip', '.jar')):
        with zipfile.ZipFile(path) as z:
            return z.read('classes.dex')
    return open(path, 'rb').read()


def main():
    dex = read_dex(sys.argv[1])
    print('dex size:', len(dex))
    print('magic:', dex[:8])
    strings, methods, classes = struct.unpack_from('<III', dex, 0x38)
    print('(strings, methods, classes):', (strings, methods, classes))
    print('contains jakhar/aseem:', b'jakhar/aseem' in dex)

    # 传入基线类数，对账壳注入的垃圾类数量
    if len(sys.argv) > 2:
        baseline = int(sys.argv[2])
        print('classes - baseline =', classes - baseline, '(壳注入垃圾类)')


if __name__ == '__main__':
    main()
#（注：内容由AI生成）
