-- Invoked by termseries --floating and termseries pane toggle.
local function locate(view, origin)
  for _, window in ipairs(view.windows) do
    for _, layer in ipairs(window.layers) do
      for _, block in ipairs(layer.blocks) do
        if block.block_id == origin then return window end
      end
    end
  end
  error("The originating Rex block no longer exists", 0)
end

local function lookup(session, origin)
  assert(origin and origin:match("^block:[%x%-]+$"), "Missing Rex block ID")
  local view = assert(rex.session.view{})
  assert(view.session_id == session, "Rex session changed")
  local window = locate(view, origin)
  local path = os.getenv("HOME") .. "/.cache/termseries/rex/" .. origin .. ".json"
  local file = io.open(path, "r")
  if not file then return window end
  local raw = file:read("*a")
  file:close()
  local record = assert(rex.json.decode(raw))
  assert(record.session == session and record.origin == origin, "Wrong chart owner")
  if record.window ~= window.window_id then return window end
  -- Keep only live charts belonging to this origin, newest first.
  local candidates = record.previous or {}
  record.previous = nil
  table.insert(candidates, 1, record)
  local live, selected = {}, nil
  for _, item in ipairs(candidates) do
    assert(item.session == session and item.origin == origin
      and item.window == window.window_id, "Wrong chart owner")
    for _, layer in ipairs(window.layers) do
      if layer.layer_id == item.layer then
        assert(layer.kind == "floating" and #layer.blocks == 1
          and layer.blocks[1].block_id == item.block, "Chart layer has changed")
        selected = selected or layer
        item.recovered = nil
        table.insert(live, item)
      end
    end
  end
  if selected then
    local latest = table.remove(live, 1)
    if latest.layer ~= record.layer then latest.recovered = true end
    if #live > 0 then latest.previous = live end
    return window, selected, latest
  end
  return window
end

local function visibility(layer, state)
  assert(rex.session.set_layer_state{
    layer_id = layer.layer_id, state = state, focus = false,
  })
  return state
end

local args = rex.args or {}
if args.operation then
  assert(rex.block_id == args.origin, "Wrong Rex block")
  local window, layer, record = lookup(rex.session_id, args.origin)
  if args.operation == "toggle" then
    assert(layer, "Open a chart from this block with termseries --floating first")
    return visibility(layer, layer.state == "minimized" and "normal" or "minimized")
  end
  if args.operation == "rollback" then
    if layer and record.token == args.token then
      assert(rex.session.close_layer{layer_id = record.layer})
    end
    return {}
  end
  assert(args.operation == "present", "Unknown operation")
  if layer and not args.new then
    if layer.state == "minimized" then visibility(layer, "normal") end
    return record
  end
  local previous, offset = nil, 0
  if record then
    previous = record.previous or {}
    record.previous = nil
    table.insert(previous, 1, record)
    offset = (#previous % 6) * 0.06
  end
  local result = assert(rex.session.new_layer{
    window_id = window.window_id, bounds = {0, 0.6 - offset, 1, 0.4}, focus = false,
    layout = rex.layout.block{
      flavor = "com.superlogical.terminal.shell", label = "Termseries",
      options = {command = args.viewer, exit = {on_completion = true}},
    },
  })
  return {
    previous = previous, session = rex.session_id, window = window.window_id, origin = args.origin,
    layer = result.layer_id, block = result.block_ids[1], token = args.token,
  }
end
