# INC-001 — atadenoise rechaza 0c en G3

- Estado: ABIERTO · cadena original congelada según instrucción.
- Severidad: ALTA.
- Detectado: 2026-12-07.
- Binarios comprobados: FFmpeg 8.0.1 (Windows) y 6.1.1-3ubuntu5 (VPS APE).
- Alcance: G3_upscale.

## Síntoma y reproducción
La cadena completa original, con hqdn3d, atadenoise, deband, CAS, scale, noise y formato final, falla únicamente en G3.

atadenoise=0a=0.02:0b=0.05:0c=0.05

## stderr literal — VPS
```
Error applying option '0c' to filter 'atadenoise': Option not found
[vost#0:0/wrapped_avframe @ 0x56e3af52f300] Error initializing a simple filtergraph
Error opening output file -.
Error opening output files: Option not found
```
Exit: 8.

## stderr literal — Windows
```
[fc#-1 @ 00000196d9679580] Error applying option '0c' to filter 'atadenoise': Option not found
Error opening output file -.
Error opening output files: Option not found
```
Exit: -1414549496.

## Causa raíz
0c no existe. 0b es el umbral B de luma, no el de croma.
El contrato semántico no declara el mapeo a opciones del binario.

## Corrección propuesta (NO aplicada a producción)
atadenoise=0a=0.02:0b=0.04:1a=0.05:1b=0.10:2a=0.05:2b=0.10:s=9:p=7

s=9 y p=7 confirmados como valores por defecto en ambos binarios.
La cadena completa candidata ejecutó un cuadro con exit 0 en ambos binarios.
Ratio B/A=2.0 es la política propuesta, no una restricción del binario.
No se ha certificado calidad visual, latencia real ni los 12 perfiles.
El contrato original permanece intacto; ver proposals/INC-001-chain-map.json.

## Criterio de cierre
1. stderr literal adjunto: cumplido.
2. check_options.js en verde sobre las cuatro cadenas.
3. verify_grain.js 12 PASS / 0 FAIL con el mapa real confirmado.
4. s y p explícitos.
5. Confirmar activación y consumo real de API/worker, sin tocar integraciones existentes.

## Evidencia de validación por scripts (2026-12-07)

Windows: original 29 opciones, 1 inválida (atadenoise.0c), exit 1.
Candidata: 34 opciones, 0 inválidas, exit 0. Ejecución: 4 PASS / 0 FAIL, exit 0.

VPS (entorno temporal aislado /tmp/ape-grain-inc001.isxpsRMQ):\n\n29 opciones verificadas ┬À 1 inv├ílidas\nOPCI├ôN INEXISTENTE G3_upscale.json atadenoise.0c\n\n34 opciones verificadas ┬À 0 inv├ílidas\nPASS G0_clean.json exit=0\nPASS G1_light.json exit=0\nPASS G2_heavy.json exit=0\nPASS G3_upscale.json exit=0\n4 PASS / 0 FAIL\nORIGINAL_CHECK_EXIT=1 CANDIDATE_CHECK_EXIT=0 CANDIDATE_EXEC_EXIT=0\n\nEl incidente permanece ABIERTO. No se han activado cambios en producción. Las pruebas son de cuatro fixtures, no de los doce perfiles reales.\n