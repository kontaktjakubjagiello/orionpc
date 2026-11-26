"""Tlumaczy brakujacy program z pelnego kontenera DXBC (fssm_unpack -> disasm -> rdna2spirv)."""
import json
import os
import shutil
import subprocess
import sys

BASE = r'c:\Users\konta\Documents\deepseek-harness\default-workspace'
UP = os.path.join(BASE, 'upstream')
SPIRV = os.path.join(BASE, r'ctest_tmp\port\work\shaders\spirv')
MISSING = os.path.join(SPIRV, 'missing')
MINI = os.path.join(BASE, r'ctest_tmp\mini')
OUT = os.path.join(BASE, r'ctest_tmp\mini_out')

env = dict(os.environ)
env['LLVM_MC'] = r'C:\Users\konta\.leonida\llvm-mc\llvm-mc.exe'
env['LEONIDA_VK_DEVICE'] = 'nvidia'
env['PYTHONIOENCODING'] = 'utf-8'

containers = sorted(f for f in os.listdir(MISSING) if f.endswith('.dxbc'))
print('kontenerow:', len(containers))
index = json.load(open(os.path.join(SPIRV, 'index.json'), encoding='utf-8'))
added = 0

for entry in containers:
    name = entry[:-5]
    if name in index:
        continue
    stage = name.split('_', 1)[0]
    if os.path.isdir(MINI):
        shutil.rmtree(MINI)
    os.makedirs(os.path.join(MINI, 'disasm'))
    shutil.copyfile(os.path.join(MISSING, entry), os.path.join(MINI, entry))
    record = [{'name': name, 'file': entry, 'offset': 0, 'kind': 0, 'stage': stage, 'sm': '6.6', 'size': 0}]
    json.dump(record, open(os.path.join(MINI, 'index.json'), 'w', encoding='utf-8'))
    r = subprocess.run([sys.executable, '-I', 'tools/fssm_unpack.py', MINI, '--carve-index',
                        os.path.join(MINI, 'index.json')], cwd=UP, capture_output=True, text=True, env=env)
    if r.returncode:
        print('unpack FAIL', name, (r.stderr or '')[-200:])
        continue
    unpack_index = os.path.join(MINI, 'fssm_index.json')
    fssm_dir = os.path.join(MINI, 'fssm')
    if os.path.isdir(fssm_dir):
        for item in os.listdir(fssm_dir):
            shutil.copyfile(os.path.join(fssm_dir, item), os.path.join(MINI, item))
    r = subprocess.run([sys.executable, '-I', 'tools/shader_disasm.py', MINI, '--unpack-index', unpack_index,
                        '--out', os.path.join(MINI, 'disasm')], cwd=UP, capture_output=True, text=True, env=env)
    if r.returncode:
        print('disasm FAIL', name, (r.stderr or '')[-200:])
        continue
    r = subprocess.run([sys.executable, '-I', 'tools/rdna2spirv.py', os.path.join(MINI, 'disasm'),
                        '--out', OUT, '--no-asm', '--no-validate', '--wave64-emulate'],
                       cwd=UP, capture_output=True, text=True, env=env)
    if r.returncode:
        print('translate FAIL', name, (r.stderr or '')[-300:])
        continue
    part = json.load(open(os.path.join(OUT, 'index.json'), encoding='utf-8'))
    for n, meta in part.items():
        spv = os.path.join(OUT, n + '.spv')
        if os.path.isfile(spv):
            shutil.copyfile(spv, os.path.join(SPIRV, n + '.spv'))
            index[n] = meta
            added += 1
            print('dodano', n)

json.dump(index, open(os.path.join(SPIRV, 'index.json'), 'w', encoding='utf-8'))
print('dodanych:', added, 'razem:', len(index))
