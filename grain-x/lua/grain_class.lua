local _M = {}
local DATA = require "profiles-data"
local CLASS = DATA.classes
function _M.of(profile_id)
  local d = ngx and ngx.shared and ngx.shared.grain_profiles
  local c = d and d:get(profile_id) or DATA.profiles[profile_id]
  if not c or not CLASS[c] then return nil, nil end
  return c, CLASS[c]
end
function _M.floor(c) return CLASS[c] and CLASS[c].bpp_floor end
return _M
