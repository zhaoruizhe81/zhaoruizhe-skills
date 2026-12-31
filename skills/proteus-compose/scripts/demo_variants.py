"""Rebuild single-variable diagnostic copies without modifying either shipping target."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path
import demo_build as b

FLAGS = {'base': '', 'full':'FULL_SCREEN', 'copy':'COPY_PEER', 'div':'DIV_START', 'quiet':'QUIET_START', 'startup':''}

def build(folder, uv, name):
    folder.mkdir(parents=True)
    work=folder/'work'
    source=b.inspect(b.SOURCE)
    record=dict(case=name,define=FLAGS[name],source=source,files={})
    for rel in source['inputsLF']:
        dest=work/rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(b.SOURCE/rel,dest)
    if name=='startup':
        start=work/'App/start.s'
        # Select the vector table via the reset alias instead of explicitly relocating VTOR.
        code=start.read_text()
        begin=code.index('        LDR R0, =0xE000ED08')
        start.write_text(code[:begin]+code[code.index('        B __main',begin):])
    if name=='full':
        # The diagnostic branch writes complete pages and needs no dirty-run scratch space.
        oled=work/'App/oled.c'
        code=oled.read_text()
        code=code[:code.index('static int draw_run')]+code[code.index('void oled_service'):]
        code=code.replace('unsigned row,col,first;\n    char wanted[DISPLAY_COLS];','unsigned row,col;')
        oled.write_text(code)
    if name=='quiet':
        node=work/'App/node.c'
        node.write_text(node.read_text().replace('    for (;;) node_foreground();',''))
    for index,node in enumerate(b.NODES,1):
        _,proj=b.paths(work,node)
        if FLAGS[name]:
            old=f'NODE={index}</Define>'.encode()
            data=proj.read_bytes()
            b.check(data.count(old)==1,'Unexpected compiler definitions')
            proj.write_bytes(data.replace(old,f'NODE={index},{FLAGS[name]}</Define>'.encode()))
        obj=proj.parent/node
        obj.mkdir()
        log=folder/f'{node}-build.log'
        b.run([uv,'-r',proj,'-t',node,'-o',log],proj.parent,work/f'{node}-uv4.log')
        b.read_log(log,node)
        img=folder/f'{node}.hex'
        shutil.copyfile(obj/img.name,img)
        b.image(img,node)
        asm=folder/f'{node}.asm'
        with asm.open('xb') as out:
            subprocess.run([uv.parents[1]/'ARM/ARMCC/bin/fromelf.exe','--text','-c',obj/f'{node}.axf'],stdout=out,check=True)
        for f in (img,log,asm):record['files'][f.name]=b.digest(f)
    (folder/'build.json').write_text(json.dumps(record,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('-o',type=Path,required=True)
    parser.add_argument('--uv4',type=Path,default=Path('E:/Tools/Keil_v5/UV4/UV4.exe'))
    parser.add_argument('names',nargs='*')
    args=parser.parse_args()
    for name in args.names or FLAGS:
        print(name,flush=True)
        build(args.o.resolve()/name,args.uv4.resolve(),name)
