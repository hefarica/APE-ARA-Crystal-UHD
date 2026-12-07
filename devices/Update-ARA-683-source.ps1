param([Parameter(Mandatory=$true)][string]$SourceRoot)
$ErrorActionPreference='Stop'
$monitor=Join-Path $SourceRoot 'app/src/main/java/com/ape/crystalagent/OttCompanionMonitor.kt'
$gradle=Join-Path $SourceRoot 'app/build.gradle.kts'
$t=[IO.File]::ReadAllText($monitor).Replace("`r`n","`n")
$g=[IO.File]::ReadAllText($gradle)
if(!$g.Contains('versionCode = 681') -or !$g.Contains('3.11.4-observation-681')){throw 'Expected exact version 681'}
function ReplaceOne([string]$old,[string]$new){
 if(([regex]::Matches($script:t,[regex]::Escape($old))).Count -ne 1){throw ('Unexpected monitor source: '+$old.Substring(0,[Math]::Min(55,$old.Length)))}
 $script:t=$script:t.Replace($old,$new)
}
ReplaceOne '    private var lastExchange = 0L' "    private var lastExchange = 0L`n    private var observerGrant: ObserverGrant? = null"
ReplaceOne '        publicationGeneration++' "        publicationGeneration++`n        observerGrant = null"
ReplaceOne '        priorState = state?.state ?: -1' "        if (priorState != (state?.state ?: -1)) observerGrant = null`n        priorState = state?.state ?: -1"
ReplaceOne '            backoffUntil=0; lastExchange=0' "            backoffUntil=0; lastExchange=0; observerGrant=null"
ReplaceOne '        if (inFlight || now<backoffUntil || now-lastExchange < (if(configured)1000L else 30000L) && lastExchange!=0L) return' @"
        val grant=observerGrant?.takeIf { it.active(now) }
        observerGrant=grant
        val interval=if(configured) grant?.pollMs ?: 1000L else 30000L
        if (inFlight || now<backoffUntil || now-lastExchange < interval && lastExchange!=0L) return
        val exchangeGap=if(lastExchange>0L) now-lastExchange else -1L
"@
ReplaceOne '        val sid=sessionId' @"
        if(grant!=null && ack?.optLong("seq",-1L)==grant.sequence && exchangeGap in 0L..120000L) {
            obs.put("ara_observer_seq",grant.sequence).put("ara_observer_interval_ms",grant.pollMs)
                .put("ara_observer_gap_ms",exchangeGap)
        }
        val observedGeneration=publicationGeneration
        val observedState=priorState
        val sid=sessionId
"@
ReplaceOne '            var osd: String?=null' "            var osd: String?=null`n            var nextGrant: ObserverGrant?=null"
ReplaceOne '                                action=if(result=="adapted") "adaptada a OTT nativo (sin filtro aplicado)" else cmd' @"
                                action=if(result=="adapted") "adaptada a OTT nativo (sin filtro aplicado)" else cmd
                                val effective=response.optJSONObject("effective_policy")
                                val control=effective?.optJSONObject("adaptive_quality")?.optJSONObject("observer_control")
                                if(cmd=="hold_native" && !response.optBoolean("fixture",true) &&
                                    !response.optBoolean("native_ott_control",true) &&
                                    effective?.optString("control_scope")=="ott_companion_observation" && control!=null) {
                                    nextGrant=AdaptiveObserverControl.accept(control.optString("schema"),control.optString("revision"),
                                        control.optLong("seq",-1),current,control.optString("mode"),control.optLong("poll_ms",-1),
                                        control.optLong("ttl_ms",-1),response.optLong("ttl_ms",-1),control.optString("scope"),
                                        control.optBoolean("observer_authorized",false),control.optString("video_action"),
                                        control.optBoolean("video_apply_authorized",true),now,SystemClock.elapsedRealtime())
                                }
"@
ReplaceOne '                api=status;directive=action;ack=receipt' @"
                api=status;directive=action;ack=receipt
                observerGrant=if(!reset && publicationGeneration==observedGeneration && priorState==observedState)
                    nextGrant?.takeIf { it.active(SystemClock.elapsedRealtime()) } else null
"@
ReplaceOne '                android.util.Log.i("ARA-OTT","control="+status+" directive="+action)' @"
                android.util.Log.i("ARA-OTT","control="+status+" directive="+action+
                    " observer_mode="+(observerGrant?.mode?:"normal_unleased")+
                    " observer_poll_ms="+(observerGrant?.pollMs?:1000L)+
                    " observer_seq="+(observerGrant?.sequence?:-1L))
"@
$g=$g.Replace('versionCode = 681','versionCode = 683').Replace('3.11.4-observation-681','3.11.5-adaptive-observer-683')
$utf8=[Text.UTF8Encoding]::new($false)
[IO.File]::WriteAllText($monitor,$t,$utf8)
[IO.File]::WriteAllText($gradle,$g,$utf8)
Copy-Item (Join-Path $PSScriptRoot 'ara-683/AdaptiveObserverControl.kt') (Join-Path (Split-Path $monitor -Parent) 'AdaptiveObserverControl.kt')
$testDir=Join-Path $SourceRoot 'app/src/test/java/com/ape/crystalagent'
New-Item -ItemType Directory -Force $testDir|Out-Null
Copy-Item (Join-Path $PSScriptRoot 'ara-683/AdaptiveObserverControlTest.kt') $testDir
Write-Host 'ARA 683 patch installed in source: observation scheduling only; no video or display mutation.'
