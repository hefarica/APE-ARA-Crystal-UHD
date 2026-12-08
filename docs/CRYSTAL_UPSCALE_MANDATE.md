# CRYSTAL UPSCALE MANDATE v1.0.0 (APE v9.5.0)

**Emitido por:** Hector Fabio Riascos Castro · **Fecha:** 2026-12-08 · **Binding:** inmutable por agentes (`ape.upscale.mandate/1`)

## Regla raíz
Toda señal de entrada se lleva SIEMPRE al peldaño de upscaling más alto sostenible. Canvas nominal >= 4K en los 12 perfiles (6K en ruta `prefer_6k`).

## Escalera por perfil (degradación declarada, nunca silenciosa)
`[1] canvas del perfil (6K/4K) -> [2] 4K 3840x2160 -> [3] 2K 2560x1440 -> [4] 1080p 1920x1080`
Se baja de peldaño SOLO si el anterior no sostiene el throughput del perfil; el peldaño activo se declara en `X-APE-UPSCALE-LADDER-ACTIVE`.

## Suelo duro
salida >= max(resolución de entrada, 1080p). Prohibido downscale por debajo de la entrada y prohibido entregar < 1080p.

## Ejemplo (480p en P5)
480p -> intento 1: 4K (obligatorio) -> fallback: 2K -> último recurso: 1080p.

## Barra de calidad Crystal
| Requisito | Implementación |
|---|---|
| 0 imagen arenosa | DNR calibrado por perfil (nlmeans/hqdn3d) + atadenoise ANTES de escalar |
| Piel y contornos perfectos | lanczos contain + CAS contrast-adaptive + unsharp por nivel |
| Panoramas / fondo tonal sin pixelarse | gradfun + atadenoise (debanding) + dither error_diffusion |
| 0 judder / 0 blur a cualquier fps | MEMC minterpolate mci/aobmc/vsbmc scd=5 a 120 fps + bwdif |

## Cabeceras del mandato
`X-APE-UPSCALE-LADDER` · `X-APE-UPSCALE-LADDER-ACTIVE` · `X-APE-MASTER-RATE=120` · `X-APE-CRYSTAL-GRADE=ZERO_GRAIN;ANTI_BANDING;DITHER_ERROR_DIFFUSION;MEMC_SCD5_120FPS;CAS_CRYSTAL`

## Verificación
- **Nivel filtergraph:** suite `tests/test-crystal-upscale-mandate.py` (197 checks, PASS 2026-12-08; ejecución ffmpeg de la cadena P5 pendiente: `minterpolate` defectuoso en el build del sandbox).
- **Nivel on-device:** ciclo ADB del operador (reproducir -> observar -> ajustar -> reproducir). Pendiente; no se declara calidad validada en pantalla hasta completarlo.
