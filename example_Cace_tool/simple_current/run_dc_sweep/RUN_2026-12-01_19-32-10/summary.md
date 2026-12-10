
# CACE Summary for simple_current_mirror

**netlist source**: schematic

|      Parameter       |         Tool         |     Result      | Min Limit  |  Min Value   | Typ Target |  Typ Value   | Max Limit  |  Max Value   |  Status  |
| :------------------- | :------------------- | :-------------- | ---------: | -----------: | ---------: | -----------: | ---------: | -----------: | :------: |
| Output Current       | ngspice              | iout                 |         23.5 uA |          ​ |      25.0 uA |          ​ |      26.5 uA |          ​ |   Skip 🟧    |
| Current Mirror Error | ngspice              | gain_err             |          -5.0 % |          ​ |        0.0 % |          ​ |        5.0 % |          ​ |   Skip 🟧    |
| Output Impedance     | ngspice              | zout                 |      250.0 kOhm |          ​ |   390.0 kOhm |          ​ |            ​ |          ​ |   Skip 🟧    |
| Input Impedance      | ngspice              | zin                  |               ​ |          ​ |            ​ |          ​ |    10.0 kOhm |          ​ |   Skip 🟧    |
| Output Current       | ngspice              | iout                 |         23.5 uA |          ​ |      25.0 uA |          ​ |      26.5 uA |          ​ |   Skip 🟧    |
| Current Mirror Error | ngspice              | gain_err             |          -5.0 % |          ​ |        0.0 % |          ​ |        5.0 % |          ​ |   Skip 🟧    |
| Output Impedance     | ngspice              | zout                 |      250.0 kOhm |          ​ |   390.0 kOhm |          ​ |            ​ |          ​ |   Skip 🟧    |
| Input Impedance      | ngspice              | zin                  |               ​ |          ​ |            ​ |          ​ |    10.0 kOhm |          ​ |   Skip 🟧    |
| Minimum Compliance Voltage | ngspice              | vout_min             |               ​ |          ​ |            ​ |          ​ |        0.3 V |          ​ |   Error ❗   |
| Output Current (MC)  | ngspice              | iout                 |         23.0 uA |          ​ |      25.0 uA |          ​ |      27.0 uA |          ​ |   Skip 🟧    |
| Mismatch Error (MC)  | ngspice              | gain_err             |          -6.0 % |          ​ |            ​ |          ​ |        6.0 % |          ​ |   Skip 🟧    |

