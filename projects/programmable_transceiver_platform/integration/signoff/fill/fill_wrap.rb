# The PDK fill_all.rb hands -rd threads (a String) to TilingProcessor#threads= and dies. Convert, then load the unmodified
# PDK script.   klayout -b -r fill_wrap.rb -rd input=.. -rd output=.. -rd thr=N -rd pdkscripts=/pdk/scripts [-rd comp_seam=0]
$threads = ($thr || '1').to_i
# -rd ignore_active=1,2: metal levels whose dummy fill skips the DM.4-DM.7 spacing to the adjacent metal/Poly2 (the PDK
# fill_metal.rb switch $MetalN_ignore_active; DM.4-DM.7 are not checked by the PDK deck, dummy_metal.rb comments them out).
# pt_rf with keep-out set analog needs it on Metal1/Metal2 for M1.4/M2.4 (>= 30 % die coverage, INT-40).
($ignore_active || '').split(',').each { |m| eval("$Metal#{m.strip.to_i}_ignore_active = true") }
load File.join($pdkscripts, 'fill_all.rb')
# Second COMP pass on a 330 um tile grid (comp_seam, default on). The PDK fill drops a 5 x 5 cell that straddles a 400 um
# tile border (the grid is centred on the die), so a narrow clear area cut by a border stays empty: pt_rf plan-rf8b DCF.1a,
# 21 x 22 um between pt_lo_lf and pt_lo_pfdcp, cut by the border at y 761. The second pass reads the first pass's dummy
# COMP (3 um DCF.2a spacing) and only fills what the seams left; it runs the PDK fill_comp.rb text with the tile size changed.
if ($comp_seam || '1') != '0'
  src = File.read(File.join($pdkscripts, 'fill_comp.rb'))
  raise 'fill_comp.rb: tile_size line not found' unless src.sub!(/^tile_size = 400$/, 'tile_size = 330')
  puts 'Starting COMP seam pass (330 um tiles)...'
  eval(src, TOPLEVEL_BINDING, 'fill_comp.rb (seam pass)')
  $ly.write($output)
end
# -rd metal_dense=1,2: refill those Metal levels with a denser pattern: the PDK 2 x 2 um dummies are removed and the PDK
# fill_metal.rb text runs again per size 3, 2, 1 um (square side; pitch side + 1.2 um, DM.2a), each pass reading the
# earlier passes' dummies (DM.2b) and the same DM.3/DM.8 spacings; 3 um squares fill open area to 51 % (PDK pattern 39 %),
# the smaller passes take the gaps. Main-deck Mn.1/Mn.3 hold for 1 um squares. pt_rf keep-out set analog (INT-40).
unless ($metal_dense || '').empty?
  base = File.read(File.join($pdkscripts, 'fill_metal.rb'))
  lv = $metal_dense.split(',').map { |m| m.strip.to_i }
  lv.each { |m| c = $ly.cell("Metal#{m}_fill_cell") or raise "no Metal#{m}_fill_cell"; $ly.delete_cell(c.cell_index) }
  $ly.update
  [3.0, 2.0, 1.0].each do |side|
    src = base.dup; h = side / 2
    [[/^fc_box = RBA::DBox::new\(-1\.0, -1\.0, 1\.0, 1\.0\)$/, "fc_box = RBA::DBox::new(-#{h}, -#{h}, #{h}, #{h})"],
     [/^fill_shape = RBA::DBox::new\(-1\.0, -1\.0, 1\.0, 1\.0\)$/, "fill_shape = RBA::DBox::new(-#{h}, -#{h}, #{h}, #{h})"],
     [/^do_layers = \[.*\]$/, "do_layers = [#{lv.map { |m| "\"Metal#{m}\"" }.join(', ')}]"],
     [/2 \+ line_spaces\[metal\]/, "#{side} + line_spaces[metal]"],
     # no dummy under a bond opening (wedge bonding: only pad metal under Pad 37/0; K10): with the DM.4-DM.7 switch the
     # PDK text no longer keeps Metal1/Metal2 dummies out from under the pad stack, so exclude Pad sized 2 um here
     [/^  tp\.input\("MTPMK", .*\)$/, "\\0\n  tp.input(\"Pad\", $ly, $top_cell.cell_index, Pad)"],
     [/- OTP_MK\.sized\(space_to_OTP_MK\)/, "- OTP_MK.sized(space_to_OTP_MK) - Pad.sized(um2)"]].each do |re, rep|
      raise "fill_metal.rb: #{re.source} not found" unless src.gsub!(re, rep)
    end
    puts "Starting dense Metal pass (#{side} um dummies) on Metal#{lv.join(',')}..."
    eval(src, TOPLEVEL_BINDING, "fill_metal.rb (dense #{side})")
  end
  $ly.write($output)
end
