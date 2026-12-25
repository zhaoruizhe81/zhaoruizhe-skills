"""Check the F401 release or a second ARMCC5 build against its published Flash bytes."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from proteus_compose.arm_image import load_arm_image
from proteus_compose.profiles import profile_for


def profiles():
    for package, suffix in (('C', 'U6'), ('R', 'T6'), ('V', 'T6')):
        for density in 'BCDE':
            device = f'STM32F401{package}{density}'
            yield profile_for({'mcu': {'device': device, 'profile': (device + suffix).lower()}})


def check(directory):
    records = {}
    for line in (HERE / 'build.txt').read_text(encoding='utf-8').splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[3] == 'bytes' and len(fields[0]) == 64:
            records[fields[1]] = fields[0].lower()
    for name in ('build.ps1', 'stm32f401.sct', 'board.h', 'startup.c', 'button.c', 'blink.c', 'pll.c'):
        if sha256((HERE / name).read_bytes()).hexdigest() != records[name]:
            raise ValueError(f'{name}: source differs from the recorded build')

    targets = list(profiles())
    for app in ('button', 'blink', 'pll', 'pll25'):
        images = {ext: (directory / (app + ext)).read_bytes() for ext in ('.hex', '.elf', '.axf')}
        if images['.elf'] != images['.axf']:
            raise ValueError(f'{app}: ELF and AXF must be identical files')
        reference = load_arm_image(images['.hex'], '.hex', targets[0])
        if sorted(reference) != list(range(0x08000000, 0x08000000 + len(reference))):
            raise ValueError(f'{app}: unexpected Flash address or gap')
        flash = bytes(reference[address] for address in sorted(reference))
        digest = sha256(flash).hexdigest()
        if digest != records[app + '.bin'] or digest != records[app + '-xE.bin']:
            raise ValueError(f'{app}: Flash differs from the xC or xE ARMCC5 build')
        for ext, raw in images.items():
            if directory == HERE and sha256(raw).hexdigest() != records[app + ext]:
                raise ValueError(f'{app}{ext}: file differs from build.txt')
            for target in targets:
                if load_arm_image(raw, ext, target) != reference:
                    raise ValueError(f"{target['id']}: {app}{ext} has different Flash bytes")
        if directory != HERE:
            for suffix in ('.bin', '-xE.bin'):
                if (directory / (app + suffix)).read_bytes() != flash:
                    raise ValueError(f'{app}{suffix}: fromelf binary mismatch')
        vectors = unpack_from('<23I', flash)
        if vectors[0] != 0x20010000 or [i for i, value in enumerate(vectors) if not value] != [7, 8, 9, 10, 13]:
            raise ValueError(f'{app}: invalid stack or reserved vector')
        for slot, entry in enumerate(vectors[1:], 1):
            if entry and not (entry & 1 and entry >= 0x0800005d and entry in reference):
                raise ValueError(f'{app}: invalid Thumb vector {slot}')
        print(f'{app}: {len(targets)} profiles x 3 formats, {len(flash)} bytes, SHA256 {digest}')


if __name__ == '__main__':
    if len(sys.argv) > 2:
        raise SystemExit('usage: check_images.py [rebuild-directory]')
    check(Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else HERE)
