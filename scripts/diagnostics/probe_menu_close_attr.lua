-- Track B regression probe: stale window attributes on screen after the item menu closes.
-- Loads MCA_STATE and opens/closes the item menu with Select only (no memory writes; #37/#41).
-- After the common menu exit 01:7798 it counts rows 0-5 / columns 0-19 of the clobbered page
-- (VRAM bank 1) that differ from the scene attribute image WRAM3:D000 while that page is the
-- displayed BG map.
local OUT=assert(os.getenv("MCA_OUT")); local ST=assert(os.getenv("MCA_STATE"))
local WINDOW=tonumber(os.getenv("MCA_WINDOW") or "45"); local LIMIT=tonumber(os.getenv("MCA_FRAMES") or "240")
local OPEN_AT=tonumber(os.getenv("MCA_OPEN_AT") or "10"); local HOLD=tonumber(os.getenv("MCA_HOLD") or "20")
local f=assert(io.open(OUT..".trace","w"))
local boot, loaded, frame, x = 0, false, 0, nil
local seen, menu_at = false, nil
local function rd3(a) local o=emu:read8(0xFF70); emu:write8(0xFF70,3); local v=emu:read8(a); emu:write8(0xFF70,o); return v end
local function vr1(a) local o=emu:read8(0xFF4F); emu:write8(0xFF4F,1); local v=emu:read8(a); emu:write8(0xFF4F,o); return v end
emu:setBreakpoint(function() if loaded then seen=true end end,0x1D8B)
emu:setBreakpoint(function() if loaded then seen=true end end,0x1B5E)
emu:setBreakpoint(function()
  if x or not loaded then return end
  local lcdc=emu:read8(0xFF40)
  x={f=frame, ly=emu:read8(0xFF44), page=((lcdc&0x40)~=0) and 0x9C00 or 0x9800, d880=emu:read8(0xD880)}
end,0x7798,1)
local maxvis, visframes, clobframes = 0, 0, 0
local function finish(status)
  local s=assert(io.open(OUT,"w"))
  s:write(string.format("status=%s\nexit_seen=%s\nmenu_frame=%d\nexit_frame=%d\nexit_ly=%d\nexit_scene=%02X\nclobbered_page=%04X\nmax_visible_stale=%d\nvisible_stale_frames=%d\nclobbered_stale_frames=%d\nwindow=%d\n",
    status, tostring(x~=nil), menu_at or -1, x and x.f or -1, x and x.ly or -1, x and x.d880 or 0, x and x.page or 0, maxvis, visframes, clobframes, WINDOW))
  s:close(); f:close(); os.exit(0)
end
callbacks:add("frame",function()
  if not loaded then
    boot=boot+1; if boot<10 then return end
    if not emu:loadStateFile(ST) then finish("load-failed") return end
    loaded=true; frame=0; seen=false; return
  end
  frame=frame+1
  local keys=0
  if not menu_at and frame>=OPEN_AT and frame<OPEN_AT+6 then keys=4 end
  if seen and not menu_at then menu_at=frame end
  seen=false
  if menu_at and not x then local t=frame-menu_at; if t>=HOLD+6 and t<HOLD+12 then keys=4 end end
  emu:setKeys(keys)
  if x and frame>x.f then
    local lcdc=emu:read8(0xFF40); local dpage=((lcdc&0x08)~=0) and 0x9C00 or 0x9800
    local clob=0
    for r=0,5 do for c=0,19 do local i=r*32+c; if vr1(x.page+i)~=rd3(0xD000+i) then clob=clob+1 end end end
    local vis=((lcdc&0x80)~=0 and dpage==x.page) and clob or 0
    if vis>maxvis then maxvis=vis end
    if vis>0 then visframes=visframes+1 end
    if clob>0 then clobframes=clobframes+1 end
    f:write(string.format("%d\t%02X\t%04X\t%d\t%d\n",frame,lcdc,dpage,clob,vis))
    if frame>=x.f+WINDOW then finish("done") return end
  end
  if frame>=LIMIT then finish(x and "done" or "no-exit") end
end)
