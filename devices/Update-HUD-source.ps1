param([Parameter(Mandatory=$true)][string]$ScotRoot,[Parameter(Mandatory=$true)][string]$AraRoot)
$ErrorActionPreference='Stop'
$u=[Text.UTF8Encoding]::new($false)
$z=(Get-ChildItem (Join-Path $ScotRoot 'src') -Recurse -Filter ZapSignal.java|Select-Object -First 1).FullName
$provider=(Get-ChildItem (Join-Path $ScotRoot 'src') -Recurse -Filter ScotStatusProvider.java|Select-Object -First 1).FullName
$bridge=Join-Path $AraRoot 'app/src/main/java/com/ape/crystalagent/ScotObservationBridge.kt'
$manifest=Join-Path $ScotRoot 'AndroidManifest.xml'
$gradle=Join-Path $AraRoot 'app/build.gradle.kts'
function Once([string]$t,[string]$a,[string]$b){if(([regex]::Matches($t,[regex]::Escape($a))).Count -ne 1){throw ('Unexpected source '+$a.Substring(0,[Math]::Min(50,$a.Length)))};return $t.Replace($a,$b)}
$t=[IO.File]::ReadAllText($z)
$t=Once $t 'static long sequence=0;' 'static volatile long sequence=0;'
$t=Once $t 'static boolean connected=false;' 'static volatile boolean connected=false;'
$t=Once $t 'static void observe(CharSequence title,CharSequence format)' 'static synchronized void observe(CharSequence title,CharSequence format)'
$t=Once $t '            } else if(format!=null){' "            }`n            if(format!=null){"
$t=Once $t 'static String qualityNow()' 'static synchronized String qualityNow()'
$t=Once $t 'static void disconnected()' 'static synchronized void disconnected()'
$t=Once $t '    static synchronized void disconnected()' "    static synchronized void appendEvidence(org.json.JSONObject out){`n        if(connected && ScotGate.allowed())HudEvidence.append(out,quality,sequence,SystemClock.elapsedRealtime()-qualityAt);`n    }`n    static synchronized void disconnected()"
$v=[IO.File]::ReadAllText($provider)
$v=Once $v 'MatrixCursor c=new MatrixCursor(new String[]{"payload"},1);c.addRow(new Object[]{ScotStatus.read().toString()});return c;' 'org.json.JSONObject status=ScotStatus.read();ZapSignal.appendEvidence(status);MatrixCursor c=new MatrixCursor(new String[]{"payload"},1);c.addRow(new Object[]{status.toString()});return c;'
$b=[IO.File]::ReadAllText($bridge)
$b=Once $b '"scot_motion_delta","scot_analysis_p95_ms","scot_sample_width","scot_sample_height")' '"scot_motion_delta","scot_analysis_p95_ms","scot_sample_width","scot_sample_height","ott_hud_epoch","ott_hud_height","ott_hud_nominal_fps","ott_hud_bitrate_mbps","ott_hud_interlaced","ott_hud_age_ms")'
$m=[IO.File]::ReadAllText($manifest)
$m=Once $m 'android:versionCode="6" android:versionName="2.4-scot"' 'android:versionCode="7" android:versionName="2.5-hud-evidence"'
$g=[IO.File]::ReadAllText($gradle)
$g=Once $g 'versionCode = 683' 'versionCode = 685'
$g=Once $g '3.11.5-adaptive-observer-683' '3.12.0-source-intelligence-685'
foreach($item in @(@($z,$t),@($provider,$v),@($bridge,$b),@($manifest,$m),@($gradle,$g))){[IO.File]::WriteAllText($item[0],$item[1],$u)}
Copy-Item (Join-Path $PSScriptRoot 'neural-v6/HudEvidence.java') (Split-Path $z -Parent)
Write-Output 'HUD source patches applied. No permission changes, no video capture or actuation changes.'
