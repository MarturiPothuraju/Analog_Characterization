v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
P 4 1 150 -80 {}
N 180 -270 260 -270 {lab=Iin}
N 140 -240 140 -220 {lab=gnd_a}
N 140 -220 300 -220 {lab=gnd_a}
N 300 -240 300 -220 {lab=gnd_a}
N 140 -350 140 -300 {lab=Iin}
N 220 -330 220 -270 {lab=Iin}
N 140 -330 220 -330 {lab=Iin}
N 110 -270 140 -270 {lab=gnd_a}
N 110 -270 110 -220 {lab=gnd_a}
N 110 -220 140 -220 {lab=gnd_a}
N 300 -270 340 -270 {lab=gnd_a}
N 340 -270 340 -220 {lab=gnd_a}
N 300 -220 340 -220 {lab=gnd_a}
N 300 -350 300 -300 {lab=Vout}
N 140 -360 140 -350 {lab=Iin}
C {sky130_fd_pr/nfet_01v8_lvt.sym} 160 -270 0 1 {name=M1
W=0.47
L=1
nf=1
mult=10
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')" nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_01v8_lvt
spiceprefix=X
}
C {sky130_fd_pr/nfet_01v8_lvt.sym} 280 -270 0 0 {name=M3
W=0.47
L=1
nf=1
mult=10
ad="expr('int((@nf + 1)/2) * @W / @nf * 0.29')"
pd="expr('2*int((@nf + 1)/2) * (@W / @nf + 0.29)')"
as="expr('int((@nf + 2)/2) * @W / @nf * 0.29')"
ps="expr('2*int((@nf + 2)/2) * (@W / @nf + 0.29)')"
nrd="expr('0.29 / @W ')" nrs="expr('0.29 / @W ')"
sa=0 sb=0 sd=0
model=nfet_01v8_lvt
spiceprefix=X
}
C {lab_wire.sym} 140 -340 0 0 {name=p1 sig_type=std_logic lab=Iin}
C {lab_wire.sym} 200 -220 0 0 {name=p3 sig_type=std_logic lab=gnd_a}
C {lab_wire.sym} 300 -340 0 0 {name=p6 sig_type=std_logic lab=Vout}
C {iopin.sym} -70 -300 0 0 {name=p2 lab=Iin}
C {iopin.sym} -70 -280 0 0 {name=p4 lab=Vout}
C {iopin.sym} -70 -260 0 0 {name=p5 lab=gnd_a}
