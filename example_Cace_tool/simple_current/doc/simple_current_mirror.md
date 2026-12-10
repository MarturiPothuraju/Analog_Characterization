# simple_current_mirror

- Description: Simple 2-transistor NMOS current mirror (25 uA, Vov = 200 mV) in sky130A
- PDK: sky130A

## Authorship

- Designer: None
- Company: None
- Created: None
- Last modified: None
- License: None

## Pins

- Iin
  + Description: Reference input current node
  + Type: signal
  + Direction: input
- Vout
  + Description: Mirrored output current node
  + Type: signal
  + Direction: output
- gnd_a
  + Description: Analog ground reference
  + Type: ground
  + Direction: inout

## Default Conditions

- vout
  + Description: Output drain bias voltage
  + Display: Vout
  + Unit: V
  + Typical: 0.9
- iref
  + Description: Reference bias current
  + Display: Iref
  + Unit: uA
  + Typical: 25.0
- corner
  + Description: Process corner
  + Display: Corner
  + Typical: tt
- temperature
  + Description: Ambient temperature
  + Display: Temp
  + Unit: °C
  + Typical: 27
- iterations
  + Description: Monte Carlo sample index
  + Display: Iteration
  + Typical: 1

## Symbol

![Symbol of simple_current_mirror](simple_current_mirror_symbol.svg)

## Schematic

![Schematic of simple_current_mirror](simple_current_mirror_schematic.svg)

## Layout

![Layout of simple_current_mirror with white background](simple_current_mirror_w.png)
![Layout of simple_current_mirror with black background](simple_current_mirror_b.png)
