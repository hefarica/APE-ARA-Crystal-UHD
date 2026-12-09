<?php
declare(strict_types=1);
/**
 * APE resuelve calidad — reinvención alineada al LAB/SSOT (2026-12-09).
 *
 * Contrato (respeta al llamador existente: `/resolve_quality_unified.php` hace
 * require de este fichero para la rama M3U):
 *   GET ch, p, url, mode[=json], name
 *   - rama M3U (por defecto): fragmento para OTT, SIN #EXTM3U (evita el 512),
 *     con `video-track` = pista real del perfil, `bl-video-track` = veto de las
 *     resoluciones SUPERIORES (nunca la propia), sin atributo `codec` (OTT usa su
 *     ajuste global; el vocabulario no está verificado), EXTHTTP mínimo y 3
 *     EXTVLCOPT.
 *   - rama JSON (`mode=json`): decisión {ok, profile, resolution, fps, source}.
 *
 * Principios:
 *   - El perfil lo fija el LAB/SSOT (P0=8K, P1=4K, .5 misma pista real).
 *   - Sin mapa de 28 MB en la ruta caliente: si `url` viene en la petición, se
 *     responde con O(1). El mapa solo se consulta (y se cachea) si falta `url`.
 *   - Fail-visible: perfil desconocido -> P3 con X-APE-Profile-Source=fallback;
 *     sin url válida -> 400 JSON, nunca un fragmento roto.
 */

const APE_VERSION = 'ape.resolve/2.0';
const APE_UA = 'OTTNavigator/1.7.6.1 (Linux; Android 14)';
const APE_CACHE_TTL = 30;

/** Pista real de decodificación por perfil (LAB/SSOT). */
const APE_TRACK = [
    'P0' => '7680x4320', 'P0.5' => '7680x4320',
    'P1' => '3840x2160', 'P1.5' => '3840x2160',
    'P2' => '3840x2160', 'P2.5' => '3840x2160',
    'P3' => '1920x1080', 'P3.5' => '1920x1080',
    'P4' => '1280x720',  'P4.5' => '1280x720',
    'P5' => '854x480',   'P5.5' => '854x480',
];

/** FPS nominal del perfil (SSOT §4). */
const APE_FPS = [
    'P0' => 30, 'P0.5' => 60, 'P1' => 60, 'P1.5' => 60,
    'P2' => 30, 'P2.5' => 60, 'P3' => 60, 'P3.5' => 60,
    'P4' => 30, 'P4.5' => 60, 'P5' => 30, 'P5.5' => 60,
];

/** Escalera canónica de resoluciones (para bl-video-track). */
const APE_LADDER = ['854x480', '1280x720', '1920x1080', '2560x1440',
                    '3840x2160', '5760x3240', '7680x4320'];

function ape_q(string $k, string $def = ''): string {
    return isset($_GET[$k]) && is_string($_GET[$k]) ? trim($_GET[$k]) : $def;
}

function ape_norm_profile(string $p): string {
    $p = strtoupper(trim($p));
    $p = str_replace([' ', 'P'], '', $p);
    if ($p === '') return '';
    if (!preg_match('/^[0-5](\.5)?$/', $p)) return '';
    return 'P' . $p;
}

function ape_auto_profile(string $name): string {
    $n = strtoupper($name);
    if (str_contains($n, '8K') || str_contains($n, '4320')) return 'P0';
    if (str_contains($n, '4K') || str_contains($n, 'UHD') || str_contains($n, '2160')) return 'P1';
    if (str_contains($n, 'FHD') || str_contains($n, '1080')) return 'P3';
    if (str_contains($n, 'HD') || str_contains($n, '720')) return 'P4';
    if (str_contains($n, 'SD') || str_contains($n, '480')) return 'P5';
    return 'P3';
}

/** Resuelve perfil pedido, AUTO por nombre y fallback visible. */
function ape_profile(string $requested, string $name, string $ch): array {
    $norm = ape_norm_profile($requested);
    if ($norm !== '') {
        return [$norm, 'request'];
    }
    if (strtoupper(trim($requested)) === 'AUTO' || trim($requested) === '') {
        return [ape_auto_profile($name !== '' ? $name : $ch), 'auto'];
    }
    return ['P3', 'fallback'];
}

/**
 * `bl-video-track` es una VETO-list de pistas: se listan las resoluciones
 * estrictamente SUPERIORES a la pista del perfil (las 4 inmediatas), nunca la
 * propia ni las inferiores. Asi OTT no puede subir por encima del techo y P3/P4/P5
 * dejan de vetarse a si mismos (defecto medido en el resolver anterior).
 */
function ape_bl_track(string $track): string {
    [$tw, $th] = array_map('intval', explode('x', $track));
    $out = [];
    foreach (APE_LADDER as $res) {
        [$w, $h] = array_map('intval', explode('x', $res));
        if ($w > $tw || $h > $th) {
            $out[] = $res;
        }
    }
    return implode(',', array_slice($out, 0, 4));
}

function ape_valid_url(string $u): bool {
    if ($u === '' || strlen($u) > 4096) return false;
    $p = parse_url($u);
    if (!is_array($p) || empty($p['scheme']) || empty($p['host'])) return false;
    return in_array(strtolower($p['scheme']), ['http', 'https'], true);
}

function ape_host(string $u): string {
    $h = parse_url($u, PHP_URL_HOST);
    return is_string($h) ? $h : '';
}

/** Fragmento M3U mínimo, sin #EXTM3U. */
function ape_fragment(string $url, string $profile, string $name): string {
    $track = APE_TRACK[$profile];
    $bl = ape_bl_track($track);
    $host = ape_host($url);
    $label = $name !== '' ? $name : 'APE ' . $profile;
    $attrs = sprintf('video-track="%s"', $track);
    if ($bl !== '') {
        $attrs .= sprintf(' bl-video-track="%s"', $bl);
    }
    $http = json_encode([
        'User-Agent' => APE_UA,
        'Referer' => 'http://' . $host . '/',
        'Origin' => 'http://' . $host,
    ], JSON_UNESCAPED_SLASHES);
    $vlc = [
        '#EXTVLCOPT:http-user-agent=' . APE_UA,
        '#EXTVLCOPT:http-referrer=http://' . $host . '/',
        '#EXTVLCOPT:http-origin=http://' . $host,
    ];
    return '#EXTINF:-1 ' . $attrs . ',' . $label . "\n"
        . '#EXTHTTP:' . $http . "\n"
        . implode("\n", $vlc) . "\n"
        . $url . "\n";
}

/** Consulta del mapa SOLO si falta url; cachea en APCu cuando exista. */
function ape_lookup_url(string $ch): string {
    $key = 'ape_url_' . sha1($ch);
    if (function_exists('apcu_fetch')) {
        $hit = apcu_fetch($key, $ok);
        if ($ok && is_string($hit)) return $hit;
    }
    $path = getenv('APE_CHANNEL_MAP') ?: '/var/www/html/prisma/channels_map.json';
    if (!is_file($path)) return '';
    $raw = file_get_contents($path);
    if ($raw === false) return '';
    $map = json_decode($raw, true);
    if (!is_array($map)) return '';
    $url = '';
    if (isset($map[$ch]['url']) && is_string($map[$ch]['url'])) {
        $url = $map[$ch]['url'];
    } elseif (isset($map['channels'][$ch]['url'])) {
        $url = (string)$map['channels'][$ch]['url'];
    }
    if (function_exists('apcu_store') && $url !== '') {
        apcu_store($key, $url, APE_CACHE_TTL * 60);
    }
    return $url;
}

function ape_json_out(array $payload, int $code = 200): void {
    if (PHP_SAPI !== 'cli') {
        http_response_code($code);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
    }
    echo json_encode($payload, JSON_UNESCAPED_SLASHES);
}

function ape_main(): void {
    $t0 = microtime(true);
    $ch = ape_q('ch');
    $p = ape_q('p', 'AUTO');
    $url = ape_q('url');
    $mode = strtolower(ape_q('mode'));
    $name = ape_q('name');

    if ($url === '' && $ch !== '') {
        $url = ape_lookup_url($ch);
        if ($url !== '') {
            $mode = $mode === '' ? '' : $mode;
        }
    }

    [$profile, $source] = ape_profile($p, $name, $ch);
    $resolution = APE_TRACK[$profile];
    $fps = APE_FPS[$profile];

    if (!ape_valid_url($url)) {
        ape_json_out([
            'ok' => false, 'error' => 'url_required',
            'profile' => $profile, 'resolution' => $resolution,
            'source' => APE_VERSION,
        ], 400);
        return;
    }

    if ($mode === 'json') {
        ape_json_out([
            'ok' => true, 'profile' => $profile, 'resolution' => $resolution,
            'fps' => $fps, 'track' => $resolution, 'bl_track' => ape_bl_track($resolution),
            'profile_source' => $source, 'url_present' => true,
            'elapsed_ms' => round((microtime(true) - $t0) * 1000, 3),
            'source' => APE_VERSION,
        ]);
        return;
    }

    $key = 'ape_frag_' . sha1($ch . '|' . $profile . '|' . $url . '|' . $name);
    $cache = 'BYPASS';
    $body = '';
    if (function_exists('apcu_fetch')) {
        $hit = apcu_fetch($key, $ok);
        if ($ok && is_string($hit)) {
            $body = $hit;
            $cache = 'HIT';
        }
    }
    if ($body === '') {
        $body = ape_fragment($url, $profile, $name);
        if (function_exists('apcu_store')) {
            apcu_store($key, $body, APE_CACHE_TTL);
        }
        $cache = 'MISS';
    }

    if (PHP_SAPI !== 'cli') {
        http_response_code(200);
        header('Content-Type: application/x-mpegURL; charset=utf-8');
        header('Cache-Control: no-store');
        header('X-APE-Version: ' . APE_VERSION);
        header('X-APE-Profile: ' . $profile);
        header('X-APE-Profile-Source: ' . $source);
        header('X-APE-Track: ' . $resolution);
        header('X-APE-Cache: ' . $cache);
        header('X-APE-Bytes: ' . strlen($body));
    }
    echo $body;
}

if (!defined('APE_RESOLVE_NO_EXEC')) {
    ape_main();
}

