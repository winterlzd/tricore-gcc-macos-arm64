# Hardware check only. The miniWiggler handshake resets the attached board.
gdb port disabled
tcl port disabled
telnet port disabled
if {[adapter name] ne "miniwiggler"} { error "Use the direct miniWiggler build" }
if {[catch {init} reason]} {
    # One read for diagnostics. Never interpret failed transactions as IDs.
    catch {echo [miniwiggler probeocmts 0xf0036140]}
    error "TC26x initialization failed. No chip identification: $reason"
}
targets
set chip [lindex [read_memory 0xf0036140 32 1] 0]
echo [format "SCU_CHIPID = 0x%08x" $chip]
if {($chip & 0xf0c0) != 0x6040} { error "Unexpected TC26x CHIPID" }
foreach {core address signature} {0 0xf881fe18 0xb7c000 1 0xf883fe18 0xc0c000} {
    set id [lindex [read_memory $address 32 1] 0]
    echo [format "CPU%d_ID = 0x%08x" $core $id]
    if {($id & 0xffff00) != $signature} { error "Unexpected CPU ID" }
}
echo "AURIX TC26x identified"
shutdown
