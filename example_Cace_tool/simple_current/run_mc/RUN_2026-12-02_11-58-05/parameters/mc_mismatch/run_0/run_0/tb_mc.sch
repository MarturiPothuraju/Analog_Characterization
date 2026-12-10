v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
B 2 730 -910 1530 -510 {flags=graph,unlocked
y1=4400
y2=440000
ypos1=0
ypos2=2
divy=5
subdivy=4
unity=1
x1=-0.18
x2=1.62
divx=5
subdivx=4
xlabmag=1.0
ylabmag=1.0
legendmag=1.0
dataset=-1
unitx=1
logx=0
logy=0
autoload=1
sim_type=dc
color=1
node=rout
vlegend=1}
B 2 -390 -930 410 -530 {flags=graph
y1=-5.9e-35
y2=2.8e-05
ypos1=0
ypos2=2
divy=5
subdivy=1
unity=u
x1=1.3877788e-17
x2=1.8
divx=5
subdivx=1
xlabmag=1.0
ylabmag=1.0
legendmag=1.0
node=i(iout)
color=7
dataset=-1
unitx=1
logx=0
logy=0
hilight_wave=-1}
P 4 1 150 -80 {}
N -70 -270 -70 -240 {lab=gnd_a}
N -70 -240 10 -240 {lab=gnd_a}
N 10 -270 10 -240 {lab=gnd_a}
N -70 -350 -70 -330 {lab=Vout}
N 10 -350 10 -330 {lab=in_I}
N -30 -180 -30 -160 {lab=0}
N 200 -370 200 -330 {lab=in_I}
N 220 -370 220 -330 {lab=Vout}
N 250 -230 250 -190 {lab=gnd_a}
C {isource.sym} 10 -300 2 0 {name=I0 value=2.4999999999999998e-05}
C {vsource.sym} -70 -300 0 0 {name=V1 value=0.9 savecurrent=false}
C {vsource.sym} -30 -210 0 0 {name=V2 value=0 savecurrent=false}
C {gnd.sym} -30 -160 0 0 {name=l2 lab=0}
C {lab_wire.sym} -70 -240 0 0 {name=p2 sig_type=std_logic lab=gnd_a}
C {lab_wire.sym} 10 -340 0 0 {name=p4 sig_type=std_logic lab=in_I}
C {lab_wire.sym} -70 -340 0 0 {name=p5 sig_type=std_logic lab=Vout}
C {code_shown.sym} 460 -360 0 0 {name=SPICE only_toplevel=false value="
.lib /foss/pdks/sky130A/libs.tech/ngspice/sky130.lib.spice tt_mm
.temp 27
.option seed=1.0

.control
  * 1. Nominal Operating Point (creates 1-point plot 'op1')
  op
  let iout_nom = -i(V1)
  let gerr_nom = ((iout_nom - 2.4999999999999998e-05) / 2.4999999999999998e-05)
  set iout_s = $&iout_nom
  set gerr_s = $&gerr_nom

  * 2. Small-signal Zin via tiny 0.1uA DC sweep on I0 (creates plot 'dc1')
  let i_start = 2.4999999999999998e-05 - 0.05e-6
  let i_stop  = 2.4999999999999998e-05 + 0.05e-6
  dc I0 $&i_start $&i_stop 0.1e-6
  let v_in_swp = v(in_I)
  let zin_val  = (v_in_swp[1] - v_in_swp[0]) / 0.1e-6
  set zin_s = $&zin_val

  * 3. Small-signal Zout via tiny 2mV DC sweep on V1 (creates plot 'dc2')
  let v_start = 0.9 - 0.001
  let v_stop  = 0.9 + 0.001
  dc V1 $&v_start $&v_stop 0.002
  let i_swp = -i(V1)
  let zout_val = 0.002 / (i_swp[1] - i_swp[0])
  set zout_s = $&zout_val

  * 4. Switch back to 1-point plot 'op1' so wrdata writes 1 scalar value per variable
  setplot op1
  let iout = $iout_s
  let gain_err = $gerr_s
  let zout = $zout_s
  let zin = $zin_s

  set wr_singlescale
  write tb_mc_0.raw all
  wrdata tb_mc_0.data iout gain_err zout zin
  quit
.endc
"}
C {launcher.sym} 630 -970 0 0 {name=h5
descr="Rout wave dorm"
tclcommand="xschem raw_read $netlist_dir/current_mirror.raw tran"
}
C {lab_wire.sym} 220 -370 0 0 {name=p1 sig_type=std_logic lab=Vout}
C {lab_wire.sym} 200 -340 0 0 {name=p3 sig_type=std_logic lab=in_I}
C {lab_wire.sym} 250 -200 0 0 {name=p6 sig_type=std_logic lab=gnd_a}
C {/foss/designs/experiments/current_mirror/simple_current/schem/simple_current_mirror.sym} 220 -280 0 0 {name=x1}
C {sky130_fd_pr/annotate_fet_params.sym} -1270 -600 0 0 {name=annot1 ref=M1}
