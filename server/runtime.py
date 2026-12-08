"""Bounded, advisory QoE governor. Measurements must come from an authorized adapter.
No source switching, no player mutation, no inference from a declared resolution.
"""
import math
import re
import time
from collections import OrderedDict

class _LegacyRuntime:
    def __init__(self, profiles, policy, clock=time.monotonic):
        self.profiles = profiles
        self.policy = policy
        self.clock = clock
        self.states = OrderedDict()

    @staticmethod
    def number(value, low, high):
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError('Invalid numeric measurement')
        return float(value)

    def expire(self, now):
        for key in list(self.states):
            if now - self.states[key]['seen'] > self.policy['ttl_s']:
                del self.states[key]

    def ingest(self, sample):
        required = {'session_id','profile_id','generation','seq','download_bytes','download_ms',
                    'source_bitrate_mbps','buffer_s','render_p95_ms','presented_fps'}
        if not isinstance(sample, dict) or set(sample) != required:
            raise ValueError('Unexpected telemetry fields')
        sid, pid = sample['session_id'], sample['profile_id']
        if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9-]{16,64}',sid) or not isinstance(pid,str) or pid not in self.profiles:
            raise ValueError('Invalid session or profile')
        gen, seq = sample['generation'], sample['seq']
        if any(type(v) is not int or not 0 <= v <= 2**53-1 for v in (gen,seq)):
            raise ValueError('Invalid generation or sequence')
        amount = self.number(sample['download_bytes'],0,2**31)
        duration = self.number(sample['download_ms'],1,120000)
        bitrate = self.number(sample['source_bitrate_mbps'],0.01,10000)
        buffer = self.number(sample['buffer_s'],0,900)
        render = None if sample['render_p95_ms'] is None else self.number(sample['render_p95_ms'],0,10000)
        fps = None if sample['presented_fps'] is None else self.number(sample['presented_fps'],1,240)
        rate = amount * 8 / (duration * 1000)
        if rate > 100000: raise ValueError('Implausible throughput')
        now = self.clock()
        self.expire(now)
        old = self.states.get(sid)
        if old and (gen < old['gen'] or (gen == old['gen'] and (seq <= old['seq'] or pid != old['pid']))):
            raise RuntimeError('Stale generation, sequence, or profile')
        if old is None or gen > old['gen']:
            s = {'fast':rate,'slow':rate,'jitter':0.0,'bad':0,'good':0,'risk':True,'samples':0}
        else:
            s = old.copy()
            s['fast'] += self.policy['fast_alpha'] * (rate - s['fast'])
            s['slow'] += self.policy['slow_alpha'] * (rate - s['slow'])
            s['jitter'] += self.policy['jitter_alpha'] * (abs(rate-s['slow'])-s['jitter'])
        s['samples'] += 1
        conservative = max(0.0,min(s['fast'],s['slow'])-s['jitter'])
        coverage = conservative/bitrate
        bp = self.profiles[pid]['effective_buffer_policy']
        target = bp['target_s']
        low = bp['min_ms']/1000
        # Do not change the homologated target or request additional provider sessions.
        immediate = buffer < min(low,2.0) or coverage < 1.0
        bad = coverage < self.policy['risk_coverage'] or buffer < low
        good = coverage >= self.policy['recover_coverage'] and buffer >= low
        s['bad'] = s['bad']+1 if bad else 0
        s['good'] = s['good']+1 if good else 0
        if immediate or s['bad'] >= self.policy['bad_samples']: s['risk'] = True
        elif s['good'] >= self.policy['good_samples']: s['risk'] = False
        render_verified = render is not None and fps is not None
        overload = render_verified and render >= self.policy['render_budget_fraction']*1000/fps
        result = {'schema':'ape.ott.runtime.advice/1','session_id':sid,'generation':gen,'seq':seq,
                  'profile_id':pid,'evidence':'client_reported_unverified','samples':s['samples'],
                  'throughput_mbps':round(rate,4),'conservative_mbps':round(conservative,4),
                  'source_bitrate_mbps':bitrate,'coverage':round(coverage,4),'buffer_s':buffer,
                  'buffer_target_s':target,'buffer_min_s':low,'render_p95_ms':render,
                  'presented_fps':fps,'state':'RISK' if s['risk'] else 'STABLE_ESTIMATE',
                  'pause_speculative_prefetch':s['risk'],
                  'defer_optional_postprocessing':s['risk'] or overload or not render_verified,
                  'render_budget_measured':render_verified,
                  'foreground_sessions_max':1,'source_profile_change':False,
                  'native_cadence_first':True,'advisory_only':True,
                  'action':'protect_current_playback' if s['risk'] else 'maintain_current_playback',
                  'native_ott_integration':False,'ttl_s':self.policy['ttl_s']}
        s.update({'seen':now,'gen':gen,'seq':seq,'pid':pid,'result':result})
        self.states[sid]=s; self.states.move_to_end(sid)
        while len(self.states)>self.policy['max_sessions']: self.states.popitem(last=False)
        return result

    def get(self, sid):
        self.expire(self.clock())
        return self.states.get(sid,{}).get('result')


# Backward-compatible extension: legacy clients continue to receive their original fields.
from continuity import signals, decision
from live_continuity import validate as validate_live_segments, evaluate as evaluate_live_segments

class Runtime(_LegacyRuntime):
    def ingest(self, sample):
        if not isinstance(sample,dict):
            raise ValueError('Expected telemetry object')
        sig=signals(sample.get('signals'))
        segment_observation=validate_live_segments(sample.get('live_segments'))
        raw={k:v for k,v in sample.items() if k not in ('signals','live_segments')}
        sid=raw.get('session_id')
        old=self.states.get(sid) if isinstance(sid,str) else None
        prev=old.get('continuity_state') if old and old['gen']==raw.get('generation') and self.clock()-old['seen']<=self.policy['ttl_s'] else None
        prior_segment=old.get('live_segment_state') if old and self.clock()-old['seen']<=self.policy['ttl_s'] else None
        result=super().ingest(raw)
        policy=self.profiles[result['profile_id']].get('continuity_policy')
        if policy is not None:
            advice, state=decision(policy,raw,result,prev,sig,self.clock())
            result['continuity']=advice
            self.states[result['session_id']]['continuity_state']=state
            # Preserve legacy flags for old clients. The new advice is consumed only by compatible adapters.
        guard,checkpoint=evaluate_live_segments(segment_observation,prior_segment,self.clock(),result.get('continuity',{}).get('protection_active',True))
        result['live_segments']=guard
        self.states[result['session_id']]['live_segment_state']=checkpoint
        if guard['defer_optional_effects']:
            result['defer_optional_postprocessing']=True
            result['pause_speculative_prefetch']=True
            if 'continuity' in result:
                result['continuity']['defer_optional_effects']=True
                result['continuity']['pause_optional_prefetch']=True
        return result
