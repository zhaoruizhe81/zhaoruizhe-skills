"""Compare the distributed HAL examples or a new build with the ARMCC Flash bytes."""
from hashlib import sha256
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from proteus_compose.arm_image import load_arm_image


def check(folder):
    digests = {}
    for line in (HERE / 'build.txt').read_text(encoding='utf-8').splitlines():
        parts = line.split()
        if len(parts) == 4 and len(parts[0]) == 64 and parts[-1] == 'bytes':
            digests[parts[1]] = parts[0].lower()
    for app in ('hsi', 'pll'):
        elf = load_arm_image((folder / f'{app}.elf').read_bytes(), '.elf')
        ihex = load_arm_image((folder / f'{app}.hex').read_bytes(), '.hex')
        if elf != ihex or sorted(elf) != list(range(0x08000000, 0x08000000 + len(elf))):
            raise ValueError(f'{app}: differing Flash maps or gaps')
        flash = bytes(elf[addr] for addr in sorted(elf))
        digest = sha256(flash).hexdigest()
        if digest != digests[f'{app}.bin']:
            raise ValueError(f'{app}: Flash differs from the published ARMCC build')
        binary = folder / f'{app}.bin'
        if binary.exists() and binary.read_bytes() != flash:
            raise ValueError(f'{app}: fromelf binary differs from the ELF/HEX image')
        table = struct.unpack_from('<59I', flash)
        if table[0] != 0x20005000 or [i for i, v in enumerate(table) if not v] != [7, 8, 9, 10, 13]:
            raise ValueError(f'{app}: invalid stack or reserved vector')
        for slot, entry in enumerate(table[1:], 1):
            if entry and not (entry & 1 and 0x080000ec <= entry - 1 and entry in elf):
                raise ValueError(f'{app}: invalid handler in vector {slot}')
        if struct.unpack_from('<4I', flash, len(flash) - 16) != (8000000, 1, 16, 0):
            raise ValueError(f'{app}: unexpected HAL startup data')
        print(f'{app}: {len(flash)} bytes, SHA256 {digest}')


if __name__ == '__main__':
    if len(sys.argv) > 2:
        raise SystemExit('usage: check_images.py [build-directory]')
    check(Path(sys.argv[1]) if len(sys.argv) == 2 else HERE)
