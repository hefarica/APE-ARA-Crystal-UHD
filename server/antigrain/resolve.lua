-- Local CLI only. No URLs, commands, network or user-provided filter strings.
local dir=arg[0]:match("^(.*[/\\\\])") or "./"
local data=dofile(dir.."profiles-data.lua")
local r=dofile(dir.."resolver.lua")
if #arg~=5 then io.stderr:write("expected: profile width height fps level\n");os.exit(2) end
local graph,id=r.resolve(data,arg[1],tonumber(arg[2]),tonumber(arg[3]),tonumber(arg[4]),arg[5])
if not graph then io.stderr:write(id.."\n");os.exit(3) end
io.write(graph.."\n")
