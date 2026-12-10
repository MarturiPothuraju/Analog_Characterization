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
C {isource.sym} 10 -300 2 0 {name=I0 value=CACE\{iref\}}
C {vsource.sym} -70 -300 0 0 {name=V1 value=CACE\{vout\} savecurrent=false}
C {vsource.sym} -30 -210 0 0 {name=V2 value=0 savecurrent=false}
C {gnd.sym} -30 -160 0 0 {name=l2 lab=0}
C {lab_wire.sym} -70 -240 0 0 {name=p2 sig_type=std_logic lab=gnd_a}
C {lab_wire.sym} 10 -340 0 0 {name=p4 sig_type=std_logic lab=in_I}
C {lab_wire.sym} -70 -340 0 0 {name=p5 sig_type=std_logic lab=Vout}
C {code_shown.sym} 460 -360 0 0 {name=SPICE only_toplevel=false value="
.lib /foss/pdks/sky130A/libs.tech/ngspice/sky130.lib.spice CACE\{corner\}
.temp CACE\{temperature\}

.control
  * Sweep V1 (connected to Vout) from 0 V to 1.8 V in 10 mV steps
  dc V1 0 1.8 0.01

  * Output quantities in raw SI units (V, A, Ohm)
  let vout_swp = v(Vout)
  let iout_swp = -i(V1)
  let zout_swp = 1 / deriv(-i(V1))

  set wr_singlescale
  write tb_dc_sweep_CACE\{N\}.raw all
  wrdata tb_dc_sweep_CACE\{N\}.data vout_swp iout_swp zout_swp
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
