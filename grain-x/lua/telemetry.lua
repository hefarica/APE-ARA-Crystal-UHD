local _M = {}
function _M.emit(profile_id, verdict, bpp, floor)
  local line = string.format("GRAIN profile=%s verdict=%s bpp=%s floor=%s",
    profile_id or "-", verdict or "-", bpp and string.format("%.6f",bpp) or "NA", floor and string.format("%.6f",floor) or "NA")
  if ngx and ngx.log then
    if verdict == "GRAIN_RISK" then ngx.log(ngx.WARN, line)
    else ngx.log(ngx.INFO, line) end
  else io.stderr:write(line.."\n") end
end
return _M
