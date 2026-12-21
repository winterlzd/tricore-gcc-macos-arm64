# Run with tc264-pflash.cfg. No programming or erase operations.
gdb port disabled
tcl port disabled
telnet port disabled
proc read_range {addr size} {
    if {![catch {read_memory $addr 32 [expr {$size / 4}]} words]} {
        if {[llength $words] != $size / 4} { error "Short read" }
        echo "DATA $addr $words"
    } elseif {$size > 32} {
        set half [expr {$size / 2}]
        read_range $addr $half
        read_range [expr {$addr + $half}] $half
    } else {
        set ecc [expr {$addr < 0xa0100000 ? 0xf8002094 : 0xf8002098}]
        echo "GAP $addr [read_memory 0xf8002010 32 1] [read_memory $ecc 32 1]"
    }
}
proc scan_flash {} {
    set id [read_memory 0xf0036140 32 1]
    if {$id != 0x05476852 && $id != 0x05466052} { error "Unexpected CHIPID" }
    echo "CHIP $id"
    foreach bank {0 1} base {0xa0000000 0xa0100000} count {23 25} {
        flash probe $bank
        set report [capture "flash erase_check $bank"]
        echo $report
        if {[string first "successfully checked erase state" $report] < 0 ||
            ([string first "Bank is erased" $report] < 0 && [string first "#" $report] < 0)} {
            error "Blank check failed"
        }
        set addr $base
        for {set i 0} {$i < $count} {incr i} {
            set size [expr {$i < 8 ? 16384 : $i < 16 ? 32768 : $i < 20 ? 65536 : $i < 23 ? 131072 : 262144}]
            if {[string first [format "#%3d:" $i] $report] >= 0} {
                for {set j 0} {$j < $size} {incr j 1024} { read_range [expr {$addr + $j}] 1024 }
            } else {
                echo "BLANK $addr $size"
            }
            incr addr $size
        }
    }
}
init
set failed [catch {scan_flash} reason]
resume
sleep 100
targets
if {$failed} { error $reason }
shutdown
