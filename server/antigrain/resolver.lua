-- APE Crystal AntiGrain: isolated profile resolver.
-- Adapted from ape_profile_resolver_science_safe.lua; explicit ID first, exact
-- geometry/cadence check, no default P2, no IP/shared-state/URI guessing.
local M={}
local function finite(n) return type(n)=="number" and n==n and n<math.huge and n>0 end
function M.profile_id(value)
    if type(value)~="string" then return nil end
    local p=value:upper()
    if p:match("^P[0-5]$") or p:match("^P[0-5]%.5$") then return p end
    return nil
end
function M.resolve(data,id,w,h,fps,level)
    local p=M.profile_id(id)
    if not finite(w) or not finite(h) or not finite(fps) or w%1~=0 or h%1~=0 or fps>240 then return nil,"invalid_measurement" end
    if type(level)~="string" or not level:match("^[0-4]$") then return nil,"invalid_level" end
    if p then
        local r=data.profiles[p]
        if not r or w~=r.reference_source_px[1] or h~=r.reference_source_px[2] or math.abs(fps-r.reference_fps)>.061 then
            return nil,"profile_geometry_or_cadence_mismatch"
        end
        return r.levels[level],p
    end
    if id~="unassigned" then return nil,"invalid_profile" end
    local b=h<=576 and "sd" or h<=720 and "hd" or h<=1080 and "fhd" or h<=2160 and "uhd" or h<=4320 and "8k" or nil
    if not b or w>7680 then return nil,"outside_reference" end
    return data.bands[b][level],"unassigned"
end
return M
