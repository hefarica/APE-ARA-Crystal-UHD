param([Parameter(Mandatory=$true)][string]$SourceRoot)
$ErrorActionPreference='Stop'
$monitor=Join-Path $SourceRoot 'app/src/main/java/com/ape/crystalagent/OttCompanionMonitor.kt'
$gradle=Join-Path $SourceRoot 'app/build.gradle.kts'
$t=[IO.File]::ReadAllText($monitor)
$g=[IO.File]::ReadAllText($gradle)
$changes=@(
  @('val obs=JSONObject().put("playing", playing).put("available_ram_mib",ram)','val obs=JSONObject().put("available_ram_mib",ram)'),
  @('if(state!=null) obs.put("source_error",state.state==PlaybackState.STATE_ERROR)','if(state!=null) { obs.put("playing", playing); obs.put("source_error",state.state==PlaybackState.STATE_ERROR) }'),
  @('val body=payload.toString().toByteArray(Charsets.UTF_8)','obs.put("sample_age_ms", (SystemClock.elapsedRealtime()-now).coerceIn(0L,120000L)); val body=payload.toString().toByteArray(Charsets.UTF_8)')
)
foreach($c in $changes){if(!$t.Contains($c[0])){throw 'Unexpected monitor source; no write'};$t=$t.Replace($c[0],$c[1])}
if(!$g.Contains('versionCode = 680')){throw 'Expected version 680'}
$g=$g.Replace('versionCode = 680','versionCode = 681').Replace('3.11.3-scot-companion-680','3.11.4-observation-681')
$utf8=[Text.UTF8Encoding]::new($false)
[IO.File]::WriteAllText($monitor,$t,$utf8)
[IO.File]::WriteAllText($gradle,$g,$utf8)
Write-Host 'Source updated. Build and verify existing signing identity before installation. No credentials included.'
