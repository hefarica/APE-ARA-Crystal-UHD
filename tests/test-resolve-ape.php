<?php
declare(strict_types=1);
/**
 * Pruebas del resolver APE reinventado (sin servidor web).
 * Uso: php tests/test-resolve-ape.php
 */
define('APE_RESOLVE_NO_EXEC', true);
require __DIR__ . '/../vps/production_mirror/resolve.php';

$fail = 0;
$ok = 0;
function check(string $name, bool $cond, string $detail = ''): void {
    global $fail, $ok;
    if ($cond) { $ok++; echo "OK   $name\n"; }
    else { $fail++; echo "FAIL $name $detail\n"; }
}

// 1. normalización de perfil
check('norm p0', ape_norm_profile('p0') === 'P0');
check('norm P5.5', ape_norm_profile('P5.5') === 'P5.5');
check('norm p1.5', ape_norm_profile('p1.5') === 'P1.5');
check('norm 0.5', ape_norm_profile('0.5') === 'P0.5');
check('norm invalido', ape_norm_profile('P9') === '');
check('norm auto', ape_norm_profile('AUTO') === '');

// 2. auto por nombre
check('auto 8K', ape_auto_profile('CANAL 8K UHD') === 'P0');
check('auto 4K', ape_auto_profile('DAZN 4K') === 'P1');
check('auto FHD', ape_auto_profile('BEIN FHD') === 'P3');
check('auto HD', ape_auto_profile('ESPN HD') === 'P4');
check('auto SD', ape_auto_profile('LOCAL SD') === 'P5');
check('auto desconocido', ape_auto_profile('CANAL RARO') === 'P3');

// 3. tabla de 12 perfiles
check('12 perfiles', count(APE_TRACK) === 12 && count(APE_FPS) === 12);
check('P0 8K', APE_TRACK['P0'] === '7680x4320');
check('P1 4K', APE_TRACK['P1'] === '3840x2160');
check('P3 1080', APE_TRACK['P3'] === '1920x1080');
check('P5 480', APE_TRACK['P5'] === '854x480');
check('P0.5 misma pista que P0', APE_TRACK['P0.5'] === APE_TRACK['P0']);
check('P1.5 misma pista que P1', APE_TRACK['P1.5'] === APE_TRACK['P1']);
check('fps P0=30', APE_FPS['P0'] === 30);
check('fps P1=60', APE_FPS['P1'] === 60);

// 4. bl-video-track: veto de resoluciones SUPERIORES, nunca la propia
foreach (APE_TRACK as $prof => $track) {
    $bl = ape_bl_track($track);
    [$tw, $th] = array_map('intval', explode('x', $track));
    $self = false;
    $allHigher = true;
    foreach (array_filter(explode(',', $bl)) as $res) {
        if ($res === $track) { $self = true; }
        [$w, $h] = array_map('intval', explode('x', $res));
        if (!($w > $tw || $h > $th)) { $allHigher = false; }
    }
    check("bl sin autoconflicto $prof", !$self, $bl);
    check("bl superior $prof", $allHigher, $bl);
}
check('bl P0 vacio', ape_bl_track('7680x4320') === '');
check('bl P1 empieza por 5760', explode(',', ape_bl_track('3840x2160'))[0] === '5760x3240');
check('bl P5 no vacio', ape_bl_track('854x480') !== '');

// 5. fragmento mínimo
$url = 'http://proveedor.example/live/user/pass/27.m3u8';
$frag = ape_fragment($url, 'P1', 'CANAL UNO');
check('sin EXTM3U', !str_contains($frag, '#EXTM3U'));
check('un EXTINF', substr_count($frag, '#EXTINF') === 1);
check('video-track P1', str_contains($frag, 'video-track="3840x2160"'));
check('bl-track presente', str_contains($frag, 'bl-video-track="'));
check('sin atributo codec', !str_contains($frag, 'codec='));
check('url al final', str_contains($frag, $url));
check('EXTHTTP presente', str_contains($frag, '#EXTHTTP:'));
check('3 EXTVLCOPT', substr_count($frag, '#EXTVLCOPT:') === 3);
check('tamano razonable', strlen($frag) < 1200, (string)strlen($frag));
check('determinista', $frag === ape_fragment($url, 'P1', 'CANAL UNO'));

// 6. validación de URL
check('url https ok', ape_valid_url('https://a.example/x.m3u8'));
check('url sin host', !ape_valid_url('http:///x.m3u8'));
check('url ftp', !ape_valid_url('ftp://a.example/x'));
check('url vacia', !ape_valid_url(''));

// 7. rama JSON
$_GET = ['ch' => 'x', 'p' => 'p1', 'url' => $url, 'mode' => 'json'];
ob_start(); ape_main(); $json = ob_get_clean();
$j = json_decode($json, true);
check('json ok', is_array($j) && ($j['ok'] ?? false) === true);
check('json perfil P1', ($j['profile'] ?? '') === 'P1');
check('json resolution', ($j['resolution'] ?? '') === '3840x2160');
check('json source request', ($j['profile_source'] ?? '') === 'request');
check('json sin codec inventado', !array_key_exists('codec', (array)$j));

// 8. sin url -> 400 JSON, nunca fragmento roto
$_GET = ['ch' => 'desconocido', 'p' => 'P3'];
putenv('APE_CHANNEL_MAP=/ruta/que/no/existe.json');
ob_start(); ape_main(); $err = ob_get_clean();
$e = json_decode($err, true);
check('error url_required', is_array($e) && ($e['ok'] ?? true) === false && ($e['error'] ?? '') === 'url_required');
check('error no es m3u', !str_contains($err, '#EXTINF'));

// 9. fuente del perfil
$r = ape_profile('P4', 'CANAL', 'x');
check('fuente request', $r === ['P4', 'request']);
$r = ape_profile('AUTO', 'CANAL 4K', 'x');
check('fuente auto', $r === ['P1', 'auto']);
$r = ape_profile('P9', 'CANAL', 'x');
check('fuente fallback', $r === ['P3', 'fallback']);

echo "\n" . ($fail === 0 ? "TODO OK" : "FALLOS") . ": ok=$ok fallos=$fail\n";
exit($fail === 0 ? 0 : 1);




