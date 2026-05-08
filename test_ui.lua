local gpu_address = next(component.list("gpu"))
local screen_address = next(component.list("screen"))

component.invoke(gpu_address, "bind", screen_address)
component.invoke(gpu_address, "fill", 1, 1, 80, 25, " ")
component.invoke(gpu_address, "set", 10, 5, "Hello World from Lua GPU!")
component.invoke(gpu_address, "set", 10, 7, "Click anywhere to exit.")

while true do
  local name, addr, x, y, button, player = computer.pullSignal()
  if name == "touch" then
    component.invoke(gpu_address, "set", 10, 9, "Touched at: " .. tostring(x) .. ", " .. tostring(y))
    break
  end
end
