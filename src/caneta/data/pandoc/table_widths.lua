-- Wide "simple" Markdown tables have no column widths: Word and LaTeX then size each column to its
-- longest line and the table runs past the margin. Give such tables relative widths (proportional to
-- the longest text of each column) that add up to the text width; text wraps inside cells. No column gets
-- narrower than its longest word, which Word would cut in the middle ("Transpar/ência").

local FLOOR = 0.10    -- no column narrower than 10% of the text width
local LINE = 75       -- characters that fit in the text width, on average
local WORD_MAX = 0.35 -- a long link does not take the whole table
local MIN_CHARS = 70  -- tables whose longest row is shorter than this keep automatic widths

local function text_len(blocks)
  local s = pandoc.utils.stringify(blocks)
  return utf8.len(s) or #s
end

local function longest_word(blocks)
  local most = 1
  for word in pandoc.utils.stringify(blocks):gmatch("%S+") do most = math.max(most, utf8.len(word) or #word) end
  return most
end

function Table(tbl)
  local n = #tbl.colspecs
  if n == 0 then return nil end
  local given = 0  -- widths that came with the table: kept, except where a word would be cut
  for _, spec in ipairs(tbl.colspecs) do
    if spec[2] and spec[2] ~= 0 and spec[2] ~= pandoc.ColWidthDefault then given = given + spec[2] end
  end
  local longest, word = {}, {}
  for i = 1, n do longest[i], word[i] = 1, 1 end
  local function scan(rows)
    for _, row in ipairs(rows) do
      for i, cell in ipairs(row.cells) do
        if i <= n then
          longest[i] = math.max(longest[i], text_len(cell.contents))
          word[i] = math.max(word[i], longest_word(cell.contents))
        end
      end
    end
  end
  scan(tbl.head.rows)
  for _, body in ipairs(tbl.bodies) do scan(body.body) end
  local total = 0
  for i = 1, n do total = total + longest[i] end
  if total < MIN_CHARS and given == 0 then return nil end
  local widths, floor, sum, slack, cut = {}, {}, 0, 0, false
  for i = 1, n do
    floor[i] = math.max(FLOOR, math.min((word[i] + 3) / LINE, WORD_MAX))
    local own = longest[i] / total
    if given > 0 then
      own = tonumber(tbl.colspecs[i][2]) or 0
      cut = cut or own < math.min((word[i] + 3) / LINE, WORD_MAX)
    end
    widths[i] = math.max(own, floor[i])
    sum = sum + widths[i]
    slack = slack + widths[i] - floor[i]
  end
  if given > 0 and not cut then return nil end
  if sum > 1 and slack >= sum - 1 then  -- only the columns with room to spare give some of it
    local give = (sum - 1) / slack
    for i = 1, n do widths[i] = widths[i] - (widths[i] - floor[i]) * give end
    sum = 1
  end
  for i = 1, n do
    tbl.colspecs[i] = {tbl.colspecs[i][1], given > 0 and sum <= 1 and widths[i] or widths[i] / sum * 0.98}
  end
  return tbl
end
