#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
test-crystal-upscale-mandate.py — Suite de validacion del CRYSTAL_UPSCALE_MANDATE (APE v9.5.0)
Convencion del repo hefarica/APE-ARA-Crystal-UHD (tests/). Ejecucion: python3 test-crystal-upscale-mandate.py <lab.json>
Nivel verificado: filtergraph (estructura + ejecutabilidad). Nivel on-device (ADB) queda para el host del operador.
"""
import json, re, subprocess, sys, os

LAB = sys.argv[1] if len(sys.argv) > 1 else None
if LAB is None:
    # Default CI: el LAB v9.5.0 dentro de lab/ (nombre canonico del repo); fallback local.
    import glob, os
    cands = sorted(glob.glob('lab/LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0*.json')) + \
            sorted(glob.glob('lab/*.json')) + \
            sorted(glob.glob('LAB Maestro Oficial*.json*'))
    if not cands:
        sys.exit('FAIL: ningun LAB encontrado en lab/ ni en la raiz')
    LAB = cands[0]
ORDER = ['P0','P0.5','P1','P1.5','P2','P2.5','P3','P3.5','P4','P4.5','P5','P5.5']
fails = []
def check(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + (f' — {detail}' if detail and not cond else ''))
    if not cond: fails.append((name, detail))

lab = json.load(open(LAB, encoding='utf-8'))
mand = lab.get('upscale_mandate', {})

# --- 1. Mandato inmutable presente y vinculante ---
check('mandate.binding', mand.get('binding') is True)
check('mandate.immutable_by_agents', mand.get('immutable_by_agents') is True)
check('mandate.issued_by_operador', mand.get('issued_by') == 'Hector Fabio Riascos Castro')
check('mandate.hard_floor_1080p', mand.get('hard_floor',{}).get('min_output_px') == [1920,1080])
check('mandate.never_below_input', mand.get('hard_floor',{}).get('never_below_input') is True)

def split_filters(chain):
    segs, buf, depth, q = [], [], 0, None
    for ch in chain:
        if q:
            buf.append(ch)
            if ch == q: q = None
            continue
        if ch in ("'", '"'): q = ch; buf.append(ch); continue
        if ch in '([': depth += 1
        elif ch in ')]': depth -= 1
        if ch == ',' and depth == 0:
            segs.append(''.join(buf).strip()); buf = []
        else:
            buf.append(ch)
    if buf: segs.append(''.join(buf).strip())
    return [s for s in segs if s]

for pid in ORDER:
    prof = lab['profiles'][pid]
    ie = prof['image_engine']
    vf = prof['vlcopt']['video-filter']
    canvas = prof['output_scale']['canvas_px']
    segs = split_filters(vf)

    # --- 2. Canvas >= 4K (peldano 1 del mandato) ---
    check(f'{pid}.canvas>=4K', canvas[0] >= 3840 and canvas[1] >= 2160, str(canvas))

    # --- 3. Escalera completa y ordenada ---
    lad = ie.get('upscale_cascade',{}).get('ladder',[])
    want = [f'{canvas[0]}x{canvas[1]}'] + [s for s in ['3840x2160','2560x1440','1920x1080'] if f'{canvas[0]}x{canvas[1]}' != s]
    check(f'{pid}.ladder', lad == want, f'{lad} != {want}')
    px = [int(s.split('x')[0])*int(s.split('x')[1]) for s in lad]
    check(f'{pid}.ladder.monotonica', px == sorted(px, reverse=True), str(px))

    # --- 4. Cabeceras del mandato ---
    h = prof['headerOverrides']
    check(f'{pid}.hdr.ladder', h.get('X-APE-UPSCALE-LADDER') == ';'.join(want))
    check(f'{pid}.hdr.active', h.get('X-APE-UPSCALE-LADDER-ACTIVE') == want[0])
    check(f'{pid}.hdr.master_rate_120', h.get('X-APE-MASTER-RATE') == '120')
    check(f'{pid}.hdr.crystal_grade', 'ZERO_GRAIN' in (h.get('X-APE-CRYSTAL-GRADE') or ''))

    # --- 5. Barra de calidad en la cadena: DNR primero, dither presente, MEMC ultimo ---
    check(f'{pid}.dnr_primero', segs[0].split('=')[0] in ('nlmeans','hqdn3d'), segs[0][:40])
    check(f'{pid}.atadenoise', any(s.startswith('atadenoise') for s in segs))
    check(f'{pid}.dither', any('dither=error_diffusion' in s for s in segs))
    check(f'{pid}.memc_ultimo_scd5', segs[-1].startswith('minterpolate') and segs[-1].endswith('scd=5'), segs[-1][-30:])
    check(f'{pid}.master_rate_engine', ie.get('master_rate',{}).get('synthetic_cadence_fps') == 120)

    # --- 6. Anti-regresion: canvas declarado == pad de la cadena (escala ejecutable) ---
    pads = re.findall(r'pad=w=(\d+):h=(\d+)', vf)
    check(f'{pid}.scale_ejecutable_coincide_canvas', pads and [int(pads[-1][0]), int(pads[-1][1])] == canvas, f'{pads} vs {canvas}')

print()
print(f'RESULTADO: {len(fails)} fallos de {12*16+5} checks' if fails else 'RESULTADO: TODOS LOS CHECKS EN PASS')
sys.exit(1 if fails else 0)
