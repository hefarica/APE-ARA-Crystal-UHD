local root=arg[0]:match("^(.*[/\\])") or "./"
package.path=root.."?.lua;"..package.path
local d=require "profiles-data"
local g=require "bpp_gate"
local lock=require "floor_lock"
local n=0
for id,c in pairs(d.profiles) do
 local floor=d.classes[c].bpp_floor
 assert(g.verdict(id,10*100*100*25,100,100,25)=="OK")
 assert(g.verdict(id,0.0001*100*100*25,100,100,25)=="GRAIN_RISK")
 assert(g.verdict(id,nil,100,100,25)=="NO_DATA")
 local low={bandwidth=100,width=100,height=100,fps=25}
 local hi={bandwidth=100000,width=100,height=100,fps=25}
 assert(#lock.lock(id,{low,hi})==1)
 assert(#lock.lock(id,{low})==1)
 n=n+1
end
assert(n==12);print("12/12 Lua BPP and floor-lock PASS")
